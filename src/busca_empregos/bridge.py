"""Ponte JSON-lines (stdin/stdout) entre o app Tauri (Rust/React) e o núcleo Python."""

from __future__ import annotations

import json
import os
import sys
import traceback
from pathlib import Path
from typing import Any

from busca_empregos.automation.apply_engine import ApplyEngine
from busca_empregos.connectors.registry import list_connector_metadata, run_search_sync
from busca_empregos.models import (
    ApplicationMode,
    ApplicationRecord,
    ApplicationStatus,
    AppSettings,
    CandidateProfile,
    SearchQuery,
    default_data_dir,
)
from busca_empregos.services.geo import geocode_location
from busca_empregos.services.matcher import (
    evaluate_profile_readiness,
    extract_resume_text,
    generate_cover_letter,
    score_jobs,
)
from busca_empregos.storage.crypto import (
    ENV_DB_KEY,
    InvalidDatabaseKeyError,
    delete_keyring_key,
    generate_secure_key,
    get_keyring_key,
    is_keyring_available,
    is_plaintext_sqlite,
    save_keyring_key,
)
from busca_empregos.storage.database import Database


class BridgeSession:
    """Mantém o banco SQLCipher desbloqueado e o ApplyEngine durante o ciclo de vida do app Tauri."""

    def __init__(self, db_path: Path | None = None) -> None:
        self.db_path = db_path or (default_data_dir() / "busca_empregos.db")
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.db: Database | None = None
        self.engine: ApplyEngine | None = None
        self.last_diagnostics: list[dict[str, Any]] = []

    def _try_auto_unlock(self) -> bool:
        if self.db is not None:
            return True
        candidates: list[str | None] = [os.environ.get(ENV_DB_KEY)]
        if self.db_path.exists():
            candidates.append(get_keyring_key())
        for candidate in candidates:
            if candidate:
                try:
                    self.db = Database(self.db_path, key=candidate)
                    self.engine = ApplyEngine(self.db)
                    return True
                except Exception:
                    continue
        return False

    def _require_db(self) -> tuple[Database, ApplyEngine]:
        if self.db is None or self.engine is None:
            raise RuntimeError("Banco de dados bloqueado. Desbloqueie primeiro.")
        return self.db, self.engine

    def handle(self, method: str, params: dict[str, Any]) -> Any:
        if method == "db_status":
            unlocked = self._try_auto_unlock()
            return {
                "unlocked": unlocked,
                "exists": self.db_path.exists(),
                "is_plaintext": is_plaintext_sqlite(self.db_path),
                "keyring_available": is_keyring_available(),
                "db_path": str(self.db_path),
            }

        if method == "unlock_db":
            use_auto = bool(params.get("auto_keyring"))
            save_kr = bool(params.get("save_keyring"))
            key = generate_secure_key() if use_auto else str(params.get("password") or "")
            if len(key) < 4:
                raise ValueError("A senha deve ter pelo menos 4 caracteres.")
            try:
                self.db = Database(self.db_path, key=key)
            except InvalidDatabaseKeyError as exc:
                raise ValueError("Senha incorreta.") from exc
            self.engine = ApplyEngine(self.db)
            if use_auto or save_kr:
                save_keyring_key(key)
            return {"unlocked": True, "is_encrypted": self.db.is_encrypted()}

        if method == "rekey_db":
            db, _ = self._require_db()
            new_key = str(params.get("new_password") or "")
            if len(new_key) < 4:
                raise ValueError("A nova senha deve ter pelo menos 4 caracteres.")
            db.rekey(new_key)
            if get_keyring_key() is not None:
                save_keyring_key(new_key)
            return {"ok": True}

        if method == "forget_keyring":
            return {"deleted": delete_keyring_key()}

        if method == "get_state":
            return self._build_state(params)

        if method == "list_jobs":
            return self._list_jobs_payload(params)

        if method == "search_jobs_online":
            db, _ = self._require_db()
            profile = db.get_profile()
            settings = db.get_settings()
            query = SearchQuery(
                keywords=str(params.get("keywords") or ""),
                location=str(params.get("location") or ""),
                remote_only=bool(params.get("remote_only")),
                limit_per_source=int(params.get("limit_per_source") or 25),
                sources=list(params.get("sources") or []),
            )
            jobs, results = run_search_sync(query, settings)
            scored = score_jobs(jobs, profile)
            if scored:
                db.upsert_jobs(scored)
            self.last_diagnostics = [r.model_dump() for r in results]
            return {
                "fetched_count": len(scored),
                "diagnostics": self.last_diagnostics,
                "state": self._build_state(params),
            }

        if method == "clear_unsaved_jobs":
            db, _ = self._require_db()
            db.clear_jobs()
            return self._build_state(params)

        if method == "save_profile":
            db, _ = self._require_db()
            raw = dict(params.get("profile") or {})
            profile = CandidateProfile.model_validate(raw)
            if (
                profile.city_state.strip()
                and (profile.latitude is None or profile.longitude is None)
            ):
                geo = geocode_location(profile.city_state)
                if geo:
                    profile.latitude, profile.longitude = geo[0], geo[1]
            if profile.resume_path.strip() and not profile.resume_text.strip():
                try:
                    profile.resume_text = extract_resume_text(profile.resume_path)
                except Exception:
                    pass
            db.save_profile(profile)
            existing = db.list_jobs(limit=1000)
            if existing:
                db.update_job_scores(score_jobs(existing, profile))
            return self._build_state({})

        if method == "extract_resume":
            path = str(params.get("path") or "")
            text = extract_resume_text(path)
            return {"path": path, "text": text}

        if method == "geocode_location":
            query = str(params.get("query") or "")
            res = geocode_location(query)
            if not res:
                return {"found": False}
            return {"found": True, "latitude": res[0], "longitude": res[1], "label": res[2]}

        if method == "save_settings":
            db, _ = self._require_db()
            settings = AppSettings.model_validate(params.get("settings") or {})
            db.save_settings(settings)
            return self._build_state({})

        if method == "preview_cover_letter":
            db, _ = self._require_db()
            job_id = int(params["job_id"])
            job = db.get_job(job_id)
            if not job:
                raise ValueError("Vaga não encontrada.")
            app_rec = db.get_application_by_job(job_id)
            if app_rec and app_rec.cover_letter:
                return {"cover_letter": app_rec.cover_letter}
            return {"cover_letter": generate_cover_letter(job, db.get_profile())}

        if method == "save_to_kanban":
            db, _ = self._require_db()
            job_id = int(params["job_id"])
            cover = str(params.get("cover_letter") or "")
            rec = db.upsert_application(
                ApplicationRecord(
                    job_id=job_id,
                    status=ApplicationStatus.SAVED,
                    mode=ApplicationMode.MANUAL_PREP,
                    cover_letter=cover,
                    last_log="Vaga salva no Kanban.",
                )
            )
            return {"application": rec.model_dump(), "state": self._build_state({})}

        if method == "apply_job":
            db, engine = self._require_db()
            job_id = int(params["job_id"])
            mode = ApplicationMode(str(params["mode"]))
            job = db.get_job(job_id)
            if not job:
                raise ValueError("Vaga não encontrada.")
            profile = db.get_profile()
            settings = db.get_settings()
            if mode == ApplicationMode.MANUAL_PREP:
                outcome = engine.prepare_manual(job, profile, settings, open_browser=True)
            elif mode == ApplicationMode.ASSISTED:
                outcome = engine.run_assisted(job, profile, settings)
            else:
                outcome = engine.run_auto(job, profile, settings)
            return {"outcome": outcome.model_dump(), "state": self._build_state({})}

        if method == "confirm_assisted":
            _, engine = self._require_db()
            job_id = int(params.get("job_id") or engine.active_job_id() or 0)
            if not job_id:
                raise ValueError("Nenhuma sessão assistida ativa.")
            outcome = engine.confirm_assisted_submission(job_id)
            return {"outcome": outcome.model_dump(), "state": self._build_state({})}

        if method == "close_browser":
            _, engine = self._require_db()
            engine.close_active_session()
            return {"ok": True}

        if method == "open_login":
            db, engine = self._require_db()
            url = str(params.get("url") or "https://www.linkedin.com/login")
            engine.open_login_browser(db.get_settings(), url)
            return {"ok": True}

        if method == "kanban_move":
            db, _ = self._require_db()
            job_id = int(params["job_id"])
            status = ApplicationStatus(str(params["status"]))
            db.update_application_status(
                job_id, status, log_message=f"Movido para '{status.label_pt}'."
            )
            return self._build_state({})

        if method == "kanban_update":
            db, _ = self._require_db()
            job_id = int(params["job_id"])
            rec = db.get_application_by_job(job_id)
            if not rec:
                raise ValueError("Candidatura não encontrada.")
            rec.status = ApplicationStatus(str(params.get("status") or rec.status.value))
            rec.notes = str(params.get("notes") or "")
            rec.cover_letter = str(params.get("cover_letter") or "")
            rec.last_log = f"Atualizado manualmente ({rec.status.label_pt})."
            db.upsert_application(rec)
            return self._build_state({})

        if method == "kanban_delete":
            db, _ = self._require_db()
            db.delete_application(int(params["job_id"]))
            return self._build_state({})

        if method == "export_csv":
            db, _ = self._require_db()
            dest = str(params.get("path") or (default_data_dir() / "candidaturas.csv"))
            out = db.export_applications_csv(dest)
            return {"path": str(out)}

        raise ValueError(f"Método desconhecido: {method}")

    def _list_jobs_payload(self, params: dict[str, Any]) -> list[dict[str, Any]]:
        db, _ = self._require_db()
        profile = db.get_profile()
        max_dist_raw = params.get("max_distance_km")
        max_dist = float(max_dist_raw) if max_dist_raw not in (None, "", 0) else None
        min_sal_raw = params.get("min_salary_brl")
        min_sal = int(min_sal_raw) if min_sal_raw not in (None, "", 0) else None
        jobs = db.list_jobs(
            search=str(params.get("search") or ""),
            source=str(params.get("source") or "all"),
            remote_type=str(params.get("remote_type") or "all"),
            profession=str(params.get("profession") or "all"),
            tag=str(params.get("tag") or "all"),
            min_score=int(params.get("min_score") or 0),
            min_salary_brl=min_sal,
            include_unknown_salary=bool(params.get("include_unknown_salary", True)),
            max_distance_km=max_dist,
            user_lat=profile.latitude,
            user_lon=profile.longitude,
        )
        return [j.model_dump() for j in jobs]

    def _build_state(self, filter_params: dict[str, Any]) -> dict[str, Any]:
        db, engine = self._require_db()
        profile = db.get_profile()
        settings = db.get_settings()
        readiness = evaluate_profile_readiness(profile, settings)
        return {
            "profile": profile.model_dump(),
            "settings": settings.model_dump(),
            "readiness": readiness.model_dump(),
            "jobs": self._list_jobs_payload(filter_params),
            "applications": [a.model_dump() for a in db.list_applications()],
            "tags": db.list_tag_counts(),
            "professions": db.list_professions(),
            "sources": db.list_sources(),
            "connectors": list_connector_metadata(),
            "diagnostics": self.last_diagnostics,
            "is_encrypted": db.is_encrypted(),
            "keyring_available": is_keyring_available(),
            "has_keyring_key": get_keyring_key() is not None,
            "active_assisted_job_id": engine.active_job_id(),
        }

    def close(self) -> None:
        if self.engine is not None:
            self.engine.close_active_session()
        if self.db is not None:
            self.db.close()


def main() -> int:
    session = BridgeSession()
    try:
        for raw_line in sys.stdin:
            line = raw_line.strip()
            if not line:
                continue
            req_id = None
            try:
                req = json.loads(line)
                req_id = req.get("id")
                method = str(req["method"])
                params = dict(req.get("params") or {})
                result = session.handle(method, params)
                resp = {"id": req_id, "ok": True, "result": result}
            except Exception as exc:
                resp = {
                    "id": req_id,
                    "ok": False,
                    "error": str(exc),
                    "trace": traceback.format_exc(limit=3),
                }
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()
    finally:
        session.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
