"""Geolocalização, cálculo de distância (Haversine) e extração de salário/profissão."""

from __future__ import annotations

import math
import re
import unicodedata

import httpx

# Coordenadas (lat, lon) das principais cidades e polos brasileiros para cálculo instantâneo offline
BRAZIL_CITIES_COORDS: dict[str, tuple[float, float]] = {
    "sao paulo": (-23.5505, -46.6333),
    "rio de janeiro": (-22.9068, -43.1729),
    "belo horizonte": (-19.9167, -43.9345),
    "brasilia": (-15.7975, -47.8919),
    "curitiba": (-25.4284, -49.2733),
    "porto alegre": (-30.0346, -51.2177),
    "florianopolis": (-27.5954, -48.5480),
    "campinas": (-22.9099, -47.0626),
    "salvador": (-12.9714, -38.5014),
    "recife": (-8.0476, -34.8770),
    "fortaleza": (-3.7319, -38.5267),
    "goiania": (-16.6869, -49.2648),
    "manaus": (-3.1190, -60.0217),
    "belem": (-1.4558, -48.4902),
    "vitoria": (-20.3155, -40.3128),
    "joinville": (-26.3045, -48.8487),
    "blumenau": (-26.9194, -49.0661),
    "londrina": (-23.3045, -51.1696),
    "maringa": (-23.4205, -51.9333),
    "ribeirao preto": (-21.1704, -47.8103),
    "sao jose dos campos": (-23.2237, -45.9009),
    "sorocaba": (-23.5015, -47.4526),
    "osasco": (-23.5325, -46.7917),
    "barueri": (-23.5114, -46.8761),
    "alphaville": (-23.4956, -46.8490),
    "santo andre": (-23.6639, -46.5383),
    "sao bernardo do campo": (-23.6914, -46.5646),
    "guarulhos": (-23.4543, -46.5337),
    "niteroi": (-22.8832, -43.1034),
    "uberlandia": (-18.9113, -48.2622),
    "natal": (-5.7945, -35.2110),
    "joao pessoa": (-7.1195, -34.8450),
    "maceio": (-9.6498, -35.7089),
    "aracaju": (-10.9472, -37.0731),
    "cuiaba": (-15.6014, -56.0979),
    "campo grande": (-20.4697, -54.6201),
    "sao luis": (-2.5391, -44.2829),
    "teresina": (-5.0920, -42.8038),
    "sao carlos": (-22.0174, -47.8908),
    "juiz de fora": (-21.7642, -43.3503),
    "pelotas": (-31.7654, -52.3376),
    "caxias do sul": (-29.1678, -51.1794),
    "itaqua": (-23.4864, -46.3486),
    "jundiai": (-23.1857, -46.8978),
    "piracicaba": (-22.7338, -47.6476),
    "bauru": (-22.3145, -49.0606),
    "santos": (-23.9608, -46.3336),
}

PROFESSION_KEYWORDS: list[tuple[str, tuple[str, ...]]] = [
    ("Full-Stack", ("full-stack", "fullstack", "full stack")),
    ("Dados & IA", ("data", "dados", "analytics", "bi", "ml", "machine learning", "ai", "ia", "scientist", "cientista", "etl", "spark", "airflow", "llm")),
    ("DevOps & Cloud", ("devops", "sre", "cloud", "kubernetes", "terraform", "infra", "platform", "aws", "azure", "gcp")),
    ("QA & Testes", ("qa", "quality", "teste", "tester", "automation", "cypress", "selenium", "playwright")),
    ("Mobile", ("android", "ios", "swift", "kotlin", "flutter", "react native", "mobile")),
    ("Frontend", ("frontend", "front-end", "react", "vue", "angular", "next.js", "ui developer", "css")),
    ("Backend", ("backend", "back-end", "api", "django", "fastapi", "flask", "spring", "golang", "rust", "node", "microserv")),
    ("Produto & Design", ("product", "produto", "pm", "po", "ux", "ui", "designer", "figma", "scrum")),
    ("Segurança", ("security", "seguranca", "segurança", "appsec", "cyber", "pentest", "soc")),
]


def normalize_text(text: str) -> str:
    """Remove acentos e normaliza espaços em minúsculas."""
    nfkd = unicodedata.normalize("NFKD", text or "")
    ascii_only = "".join(ch for ch in nfkd if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", ascii_only.lower()).strip()


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Distância geodésica em quilômetros entre duas coordenadas (WGS84)."""
    radius_km = 6371.0
    d_lat = math.radians(lat2 - lat1)
    d_lon = math.radians(lon2 - lon1)
    a = (
        math.sin(d_lat / 2) ** 2
        + math.cos(math.radians(lat1))
        * math.cos(math.radians(lat2))
        * math.sin(d_lon / 2) ** 2
    )
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return round(radius_km * c, 1)


def lookup_city_coords(location_text: str) -> tuple[float, float] | None:
    """Resolve coordenadas aproximadas a partir de nome de cidade conhecida no Brasil."""
    norm = normalize_text(location_text)
    if not norm:
        return None
    for city, coords in BRAZIL_CITIES_COORDS.items():
        if re.search(rf"(?<![a-z]){re.escape(city)}(?![a-z])", norm):
            return coords
    return None


def geocode_location(location_text: str) -> tuple[float, float, str] | None:
    """Tenta resolver coordenadas offline primeiro e usa OpenStreetMap Nominatim como fallback."""
    text = (location_text or "").strip()
    if not text:
        return None
    offline = lookup_city_coords(text)
    if offline is not None:
        return offline[0], offline[1], text

    try:
        resp = httpx.get(
            "https://nominatim.openstreetmap.org/search",
            params={"q": text, "format": "json", "limit": 1},
            headers={"User-Agent": "BuscaEmpregosDesktop/0.1"},
            timeout=6.0,
        )
        resp.raise_for_status()
        items = resp.json()
        if items:
            first = items[0]
            return float(first["lat"]), float(first["lon"]), str(first.get("display_name") or text)
    except Exception:
        return None
    return None


def infer_profession(title: str, tags: list[str], description: str = "") -> str:
    """Classifica a vaga em uma categoria de profissão amigável para filtros."""
    hay = normalize_text(f"{title} {' '.join(tags)} {description[:300]}")
    for label, kws in PROFESSION_KEYWORDS:
        if any(kw in hay for kw in kws):
            return label
    if any(w in hay for w in ("desenvolvedor", "developer", "engenheiro de software", "software engineer", "programador")):
        return "Desenvolvimento"
    return "Outros"


def parse_salary_brl(salary_text: str, description: str = "") -> int | None:
    """Extrai estimativa salarial mensal em BRL a partir de texto livre ou descrição."""
    combined = f"{salary_text} {description[:500]}"
    if not combined.strip():
        return None

    low = combined.lower()
    # Padrões USD anuais (comuns em RemoteOK/Remotive) -> mensal aproximado em BRL (~5.5)
    usd_match = re.search(
        r"(?:usd|\$)\s*([\d.,]+)\s*(?:k)?\s*(?:-|a|to)?\s*([\d.,]+)?\s*(k)?",
        low,
    )
    if usd_match and ("usd" in low or "$" in combined) and "r$" not in low:
        raw_num = usd_match.group(1).replace(",", "").replace(".", "")
        if raw_num.isdigit():
            val = int(raw_num)
            if usd_match.group(3) == "k" or "k" in usd_match.group(0):
                if val < 1000:
                    val *= 1000
            # Se parecer salário anual (> 15.000), divide por 12
            monthly_usd = val / 12 if val > 15000 else val
            return int(monthly_usd * 5.5)

    # Padrões BRL: R$ 8.000, R$ 12000, 10k, etc.
    brl_match = re.search(
        r"(?:r\$|brl)\s*([\d.,]+)\s*(k)?",
        low,
    )
    if brl_match:
        num_str = brl_match.group(1).replace(".", "").split(",")[0]
        if num_str.isdigit():
            val = int(num_str)
            if brl_match.group(2) == "k" or val < 100:
                val *= 1000
            return val

    return None
