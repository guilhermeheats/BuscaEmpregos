"""Persistência SQLite criptografada (SQLCipher) para vagas, candidaturas, perfil e configurações."""

from __future__ import annotations

import csv
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

import sqlcipher3.dbapi2 as sqlite3

from busca_empregos.models import (
    ApplicationMode,
    ApplicationRecord,
    ApplicationStatus,
    AppSettings,
    CandidateProfile,
    JobPosting,
    RemoteType,
    default_data_dir,
)
from busca_empregos.services.geo import haversine_km
from busca_empregos.storage.crypto import (
    ENV_DB_KEY,
    DatabaseKeyRequiredError,
    InvalidDatabaseKeyError,
    is_plaintext_sqlite,
    migrate_plaintext_to_encrypted,
    quote_sql_literal,
)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


class Database:
    """Camada de acesso SQLCipher/SQLite com criptografia em repouso e migração automática."""

    def __init__(
        self,
        db_path: str | Path | None = None,
        *,
        key: str | None = None,
    ) -> None:
        if db_path is None:
            data_dir = default_data_dir()
            data_dir.mkdir(parents=True, exist_ok=True)
            db_path = data_dir / "busca_empregos.db"
        elif str(db_path) != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)

        self.db_path = str(db_path)
        self._is_memory = self.db_path == ":memory:"
        resolved_key = key if key is not None else os.environ.get(ENV_DB_KEY)

        if not self._is_memory:
            if not resolved_key:
                raise DatabaseKeyRequiredError(
                    "É necessário fornecer uma chave de criptografia para abrir o banco SQLite."
                )
            path_obj = Path(self.db_path)
            if is_plaintext_sqlite(path_obj):
                migrate_plaintext_to_encrypted(path_obj, resolved_key)

        self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row

        if not self._is_memory and resolved_key:
            self._conn.execute(f"PRAGMA key = {quote_sql_literal(resolved_key)};")
            try:
                self._conn.execute("SELECT count(*) FROM sqlite_master;").fetchone()
            except sqlite3.DatabaseError as exc:
                self._conn.close()
                raise InvalidDatabaseKeyError(
                    "Senha incorreta ou arquivo de banco de dados inválido."
                ) from exc

        self._conn.execute("PRAGMA foreign_keys = ON;")
        self._init_schema()

    def is_encrypted(self) -> bool:
        """Retorna True quando o banco em disco está criptografado com SQLCipher."""
        if self._is_memory:
            return False
        path_obj = Path(self.db_path)
        return path_obj.is_file() and not is_plaintext_sqlite(path_obj)

    def rekey(self, new_key: str) -> None:
        """Altera a senha/chave de criptografia do banco SQLCipher em execução."""
        if self._is_memory:
            return
        if not new_key:
            raise DatabaseKeyRequiredError("A nova chave de criptografia não pode ser vazia.")
        with self._conn:
            self._conn.execute(f"PRAGMA rekey = {quote_sql_literal(new_key)};")
        self._conn.execute("SELECT count(*) FROM sqlite_master;").fetchone()

    def close(self) -> None:
        self._conn.close()

    def _init_schema(self) -> None:
        self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS jobs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                external_id TEXT NOT NULL,
                source TEXT NOT NULL,
                title TEXT NOT NULL,
                company TEXT NOT NULL,
                location TEXT NOT NULL DEFAULT '',
                remote_type TEXT NOT NULL DEFAULT 'unknown',
                salary_text TEXT NOT NULL DEFAULT '',
                salary_brl INTEGER,
                profession TEXT NOT NULL DEFAULT '',
                latitude REAL,
                longitude REAL,
                url TEXT NOT NULL,
                apply_url TEXT NOT NULL DEFAULT '',
                description TEXT NOT NULL DEFAULT '',
                tags_json TEXT NOT NULL DEFAULT '[]',
                posted_at TEXT NOT NULL DEFAULT '',
                fetched_at TEXT NOT NULL,
                match_score INTEGER NOT NULL DEFAULT 0,
                matched_skills_json TEXT NOT NULL DEFAULT '[]',
                missing_skills_json TEXT NOT NULL DEFAULT '[]',
                raw_json TEXT NOT NULL DEFAULT '{}',
                UNIQUE(source, external_id)
            );

            CREATE TABLE IF NOT EXISTS applications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                job_id INTEGER NOT NULL UNIQUE,
                status TEXT NOT NULL DEFAULT 'saved',
                mode TEXT NOT NULL DEFAULT 'assisted',
                cover_letter TEXT NOT NULL DEFAULT '',
                custom_answers_json TEXT NOT NULL DEFAULT '{}',
                notes TEXT NOT NULL DEFAULT '',
                last_log TEXT NOT NULL DEFAULT '',
                screenshot_path TEXT NOT NULL DEFAULT '',
                applied_at TEXT NOT NULL DEFAULT '',
                updated_at TEXT NOT NULL,
                FOREIGN KEY(job_id) REFERENCES jobs(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS application_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                application_id INTEGER NOT NULL,
                level TEXT NOT NULL DEFAULT 'info',
                message TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY(application_id) REFERENCES applications(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS kv_store (
                key TEXT PRIMARY KEY,
                value_json TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_jobs_source ON jobs(source);
            CREATE INDEX IF NOT EXISTS idx_jobs_score ON jobs(match_score DESC);
            CREATE INDEX IF NOT EXISTS idx_apps_status ON applications(status);
            """
        )
        # Migração segura de colunas adicionadas em versões posteriores
        existing_cols = {
            row["name"]
            for row in self._conn.execute("PRAGMA table_info(jobs)").fetchall()
        }
        for col_name, col_def in (
            ("salary_brl", "INTEGER"),
            ("profession", "TEXT NOT NULL DEFAULT ''"),
            ("latitude", "REAL"),
            ("longitude", "REAL"),
        ):
            if col_name not in existing_cols:
                self._conn.execute(f"ALTER TABLE jobs ADD COLUMN {col_name} {col_def};")
        self._conn.commit()

    # ------------------------------------------------------------------
    # Jobs
    # ------------------------------------------------------------------
    def upsert_jobs(self, jobs: Iterable[JobPosting]) -> list[JobPosting]:
        """Insere ou atualiza vagas mantendo o ID persistido."""
        now = utc_now_iso()
        saved: list[JobPosting] = []
        with self._conn:
            for job in jobs:
                fetched_at = job.fetched_at or now
                self._conn.execute(
                    """
                    INSERT INTO jobs (
                        external_id, source, title, company, location, remote_type,
                        salary_text, salary_brl, profession, latitude, longitude,
                        url, apply_url, description, tags_json,
                        posted_at, fetched_at, match_score, matched_skills_json,
                        missing_skills_json, raw_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(source, external_id) DO UPDATE SET
                        title = excluded.title,
                        company = excluded.company,
                        location = excluded.location,
                        remote_type = excluded.remote_type,
                        salary_text = excluded.salary_text,
                        salary_brl = COALESCE(excluded.salary_brl, jobs.salary_brl),
                        profession = CASE
                            WHEN length(excluded.profession) > 0 THEN excluded.profession
                            ELSE jobs.profession
                        END,
                        latitude = COALESCE(excluded.latitude, jobs.latitude),
                        longitude = COALESCE(excluded.longitude, jobs.longitude),
                        url = excluded.url,
                        apply_url = excluded.apply_url,
                        description = CASE
                            WHEN length(excluded.description) > 0 THEN excluded.description
                            ELSE jobs.description
                        END,
                        tags_json = excluded.tags_json,
                        posted_at = CASE
                            WHEN length(excluded.posted_at) > 0 THEN excluded.posted_at
                            ELSE jobs.posted_at
                        END,
                        fetched_at = excluded.fetched_at,
                        match_score = excluded.match_score,
                        matched_skills_json = excluded.matched_skills_json,
                        missing_skills_json = excluded.missing_skills_json,
                        raw_json = excluded.raw_json
                    """,
                    (
                        job.external_id,
                        job.source,
                        job.title,
                        job.company,
                        job.location,
                        job.remote_type.value,
                        job.salary_text,
                        job.salary_brl,
                        job.profession,
                        job.latitude,
                        job.longitude,
                        job.url,
                        job.apply_url,
                        job.description,
                        json.dumps(job.tags, ensure_ascii=False),
                        job.posted_at,
                        fetched_at,
                        job.match_score,
                        json.dumps(job.matched_skills, ensure_ascii=False),
                        json.dumps(job.missing_skills, ensure_ascii=False),
                        json.dumps(job.raw_data, ensure_ascii=False),
                    ),
                )
                row = self._conn.execute(
                    "SELECT * FROM jobs WHERE source = ? AND external_id = ?",
                    (job.source, job.external_id),
                ).fetchone()
                if row:
                    saved.append(self._row_to_job(row))
        return saved

    def update_job_scores(self, jobs: Iterable[JobPosting]) -> None:
        with self._conn:
            for job in jobs:
                if job.id is None:
                    continue
                self._conn.execute(
                    """
                    UPDATE jobs
                    SET match_score = ?, matched_skills_json = ?, missing_skills_json = ?,
                        profession = ?, salary_brl = ?, latitude = ?, longitude = ?
                    WHERE id = ?
                    """,
                    (
                        job.match_score,
                        json.dumps(job.matched_skills, ensure_ascii=False),
                        json.dumps(job.missing_skills, ensure_ascii=False),
                        job.profession,
                        job.salary_brl,
                        job.latitude,
                        job.longitude,
                        job.id,
                    ),
                )

    def get_job(self, job_id: int) -> JobPosting | None:
        row = self._conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        return self._row_to_job(row) if row else None

    def list_jobs(
        self,
        *,
        search: str = "",
        source: str = "",
        remote_type: str = "",
        profession: str = "",
        tag: str = "",
        min_score: int = 0,
        min_salary_brl: int | None = None,
        include_unknown_salary: bool = True,
        max_distance_km: float | None = None,
        user_lat: float | None = None,
        user_lon: float | None = None,
        limit: int = 300,
    ) -> list[JobPosting]:
        clauses = ["match_score >= ?"]
        params: list[object] = [min_score]

        if search.strip():
            term = f"%{search.strip().lower()}%"
            clauses.append(
                "(lower(title) LIKE ? OR lower(company) LIKE ? OR lower(description) LIKE ? OR lower(tags_json) LIKE ? OR lower(location) LIKE ?)"
            )
            params.extend([term, term, term, term, term])
        if source and source != "all":
            clauses.append("source = ?")
            params.append(source)
        if remote_type and remote_type != "all":
            clauses.append("remote_type = ?")
            params.append(remote_type)
        if profession and profession != "all":
            clauses.append("profession = ?")
            params.append(profession)
        if min_salary_brl and min_salary_brl > 0:
            if include_unknown_salary:
                clauses.append("(salary_brl IS NULL OR salary_brl >= ?)")
            else:
                clauses.append("(salary_brl IS NOT NULL AND salary_brl >= ?)")
            params.append(min_salary_brl)

        sql = f"""
            SELECT * FROM jobs
            WHERE {' AND '.join(clauses)}
            ORDER BY match_score DESC, fetched_at DESC, id DESC
            LIMIT ?
        """
        params.append(limit)
        rows = self._conn.execute(sql, params).fetchall()
        jobs = [self._row_to_job(r, user_lat=user_lat, user_lon=user_lon) for r in rows]

        if tag.strip() and tag != "all":
            tag_low = tag.strip().lower()
            jobs = [
                j
                for j in jobs
                if any(tag_low == t.lower() for t in j.tags)
                or tag_low in (j.profession or "").lower()
            ]

        if max_distance_km is not None and user_lat is not None and user_lon is not None:
            filtered: list[JobPosting] = []
            for j in jobs:
                if j.remote_type == RemoteType.REMOTE:
                    filtered.append(j)
                elif j.distance_km is not None and j.distance_km <= max_distance_km:
                    filtered.append(j)
            jobs = filtered

        return jobs

    def list_tag_counts(self, top_n: int = 24) -> list[dict[str, object]]:
        """Retorna as tags mais frequentes entre as vagas armazenadas."""
        counts: dict[str, int] = {}
        rows = self._conn.execute("SELECT tags_json FROM jobs").fetchall()
        for row in rows:
            for tag in json.loads(row["tags_json"] or "[]"):
                clean = str(tag).strip()
                if clean:
                    counts[clean] = counts.get(clean, 0) + 1
        ordered = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0].lower()))
        return [{"tag": k, "count": v} for k, v in ordered[:top_n]]

    def list_professions(self) -> list[str]:
        rows = self._conn.execute(
            "SELECT DISTINCT profession FROM jobs WHERE length(profession) > 0 ORDER BY profession ASC"
        ).fetchall()
        return [str(r["profession"]) for r in rows]

    def list_sources(self) -> list[str]:
        rows = self._conn.execute(
            "SELECT DISTINCT source FROM jobs ORDER BY source ASC"
        ).fetchall()
        return [str(r["source"]) for r in rows]

    def clear_jobs(self) -> None:
        with self._conn:
            self._conn.execute(
                "DELETE FROM jobs WHERE id NOT IN (SELECT job_id FROM applications)"
            )

    def _row_to_job(
        self,
        row: sqlite3.Row,
        *,
        user_lat: float | None = None,
        user_lon: float | None = None,
    ) -> JobPosting:
        lat = row["latitude"]
        lon = row["longitude"]
        dist = (
            haversine_km(user_lat, user_lon, lat, lon)
            if (
                user_lat is not None
                and user_lon is not None
                and lat is not None
                and lon is not None
            )
            else None
        )
        return JobPosting(
            id=row["id"],
            external_id=row["external_id"],
            source=row["source"],
            title=row["title"],
            company=row["company"],
            location=row["location"],
            remote_type=RemoteType(row["remote_type"]),
            salary_text=row["salary_text"],
            salary_brl=row["salary_brl"],
            profession=row["profession"],
            latitude=lat,
            longitude=lon,
            distance_km=dist,
            url=row["url"],
            apply_url=row["apply_url"],
            description=row["description"],
            tags=json.loads(row["tags_json"] or "[]"),
            posted_at=row["posted_at"],
            fetched_at=row["fetched_at"],
            match_score=row["match_score"],
            matched_skills=json.loads(row["matched_skills_json"] or "[]"),
            missing_skills=json.loads(row["missing_skills_json"] or "[]"),
            raw_data=json.loads(row["raw_json"] or "{}"),
        )

    # ------------------------------------------------------------------
    # Applications (Kanban & Logs)
    # ------------------------------------------------------------------
    def upsert_application(self, app: ApplicationRecord) -> ApplicationRecord:
        now = utc_now_iso()
        applied_at = app.applied_at
        if app.status == ApplicationStatus.APPLIED and not applied_at:
            applied_at = now

        with self._conn:
            self._conn.execute(
                """
                INSERT INTO applications (
                    job_id, status, mode, cover_letter, custom_answers_json,
                    notes, last_log, screenshot_path, applied_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(job_id) DO UPDATE SET
                    status = excluded.status,
                    mode = excluded.mode,
                    cover_letter = CASE
                        WHEN length(excluded.cover_letter) > 0 THEN excluded.cover_letter
                        ELSE applications.cover_letter
                    END,
                    custom_answers_json = CASE
                        WHEN excluded.custom_answers_json != '{}' THEN excluded.custom_answers_json
                        ELSE applications.custom_answers_json
                    END,
                    notes = excluded.notes,
                    last_log = CASE
                        WHEN length(excluded.last_log) > 0 THEN excluded.last_log
                        ELSE applications.last_log
                    END,
                    screenshot_path = CASE
                        WHEN length(excluded.screenshot_path) > 0 THEN excluded.screenshot_path
                        ELSE applications.screenshot_path
                    END,
                    applied_at = CASE
                        WHEN length(excluded.applied_at) > 0 THEN excluded.applied_at
                        ELSE applications.applied_at
                    END,
                    updated_at = excluded.updated_at
                """,
                (
                    app.job_id,
                    app.status.value,
                    app.mode.value,
                    app.cover_letter,
                    json.dumps(app.custom_answers, ensure_ascii=False),
                    app.notes,
                    app.last_log,
                    app.screenshot_path,
                    applied_at,
                    now,
                ),
            )
            saved = self.get_application_by_job(app.job_id)
            assert saved is not None
            if app.last_log and saved.id is not None:
                self._conn.execute(
                    """
                    INSERT INTO application_logs (application_id, level, message, created_at)
                    VALUES (?, 'info', ?, ?)
                    """,
                    (saved.id, app.last_log, now),
                )
            return saved

    def get_application_by_job(self, job_id: int) -> ApplicationRecord | None:
        row = self._conn.execute(
            """
            SELECT a.*, j.title AS job_title, j.company AS company,
                   j.url AS job_url, j.apply_url AS apply_url,
                   j.source AS source, j.match_score AS match_score
            FROM applications a
            JOIN jobs j ON j.id = a.job_id
            WHERE a.job_id = ?
            """,
            (job_id,),
        ).fetchone()
        return self._row_to_application(row) if row else None

    def list_applications(
        self, status: ApplicationStatus | None = None
    ) -> list[ApplicationRecord]:
        sql = """
            SELECT a.*, j.title AS job_title, j.company AS company,
                   j.url AS job_url, j.apply_url AS apply_url,
                   j.source AS source, j.match_score AS match_score
            FROM applications a
            JOIN jobs j ON j.id = a.job_id
        """
        params: list[object] = []
        if status is not None:
            sql += " WHERE a.status = ?"
            params.append(status.value)
        sql += " ORDER BY a.updated_at DESC, a.id DESC"
        rows = self._conn.execute(sql, params).fetchall()
        return [self._row_to_application(r) for r in rows]

    def update_application_status(
        self,
        job_id: int,
        status: ApplicationStatus,
        *,
        log_message: str = "",
    ) -> ApplicationRecord | None:
        existing = self.get_application_by_job(job_id)
        if existing is None:
            return None
        existing.status = status
        if log_message:
            existing.last_log = log_message
        if status == ApplicationStatus.APPLIED and not existing.applied_at:
            existing.applied_at = utc_now_iso()
        return self.upsert_application(existing)

    def delete_application(self, job_id: int) -> None:
        with self._conn:
            self._conn.execute("DELETE FROM applications WHERE job_id = ?", (job_id,))

    def list_application_logs(self, application_id: int) -> list[dict[str, str]]:
        rows = self._conn.execute(
            "SELECT level, message, created_at FROM application_logs WHERE application_id = ? ORDER BY id DESC",
            (application_id,),
        ).fetchall()
        return [dict(r) for r in rows]

    def export_applications_csv(self, destination: str | Path) -> Path:
        dest = Path(destination)
        apps = self.list_applications()
        with dest.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.writer(fh)
            writer.writerow(
                [
                    "job_id",
                    "title",
                    "company",
                    "source",
                    "status",
                    "mode",
                    "match_score",
                    "applied_at",
                    "updated_at",
                    "url",
                    "notes",
                ]
            )
            for app in apps:
                writer.writerow(
                    [
                        app.job_id,
                        app.job_title,
                        app.company,
                        app.source,
                        app.status.value,
                        app.mode.value,
                        app.match_score,
                        app.applied_at,
                        app.updated_at,
                        app.job_url,
                        app.notes,
                    ]
                )
        return dest

    def _row_to_application(self, row: sqlite3.Row) -> ApplicationRecord:
        return ApplicationRecord(
            id=row["id"],
            job_id=row["job_id"],
            status=ApplicationStatus(row["status"]),
            mode=ApplicationMode(row["mode"]),
            cover_letter=row["cover_letter"],
            custom_answers=json.loads(row["custom_answers_json"] or "{}"),
            notes=row["notes"],
            last_log=row["last_log"],
            screenshot_path=row["screenshot_path"],
            applied_at=row["applied_at"],
            updated_at=row["updated_at"],
            job_title=row["job_title"],
            company=row["company"],
            job_url=row["job_url"],
            apply_url=row["apply_url"],
            source=row["source"],
            match_score=row["match_score"],
        )

    # ------------------------------------------------------------------
    # Profile & Settings (kv_store)
    # ------------------------------------------------------------------
    def get_profile(self) -> CandidateProfile:
        raw = self._get_kv("candidate_profile")
        if raw is None:
            return CandidateProfile()
        return CandidateProfile.model_validate(raw)

    def save_profile(self, profile: CandidateProfile) -> None:
        self._set_kv("candidate_profile", profile.model_dump())

    def get_settings(self) -> AppSettings:
        raw = self._get_kv("app_settings")
        if raw is None:
            return AppSettings()
        return AppSettings.model_validate(raw)

    def save_settings(self, settings: AppSettings) -> None:
        self._set_kv("app_settings", settings.model_dump())

    def _get_kv(self, key: str) -> dict | None:
        row = self._conn.execute(
            "SELECT value_json FROM kv_store WHERE key = ?", (key,)
        ).fetchone()
        if not row:
            return None
        return json.loads(row["value_json"])

    def _set_kv(self, key: str, value: dict) -> None:
        with self._conn:
            self._conn.execute(
                """
                INSERT INTO kv_store (key, value_json, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET
                    value_json = excluded.value_json,
                    updated_at = excluded.updated_at
                """,
                (key, json.dumps(value, ensure_ascii=False), utc_now_iso()),
            )
