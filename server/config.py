from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _txt(nombre: str, defecto: str = "") -> str:
    return (os.getenv(nombre) or defecto).strip()


def _num(nombre: str, defecto: float) -> float:
    try:
        return float(_txt(nombre) or defecto)
    except ValueError:
        return defecto


@dataclass(frozen=True, slots=True)
class Settings:
    port: int
    dist_dir: Path
    data_dir: Path
    # Jellyfin: la URL interna es para las llamadas; la pública, para enlaces e imágenes
    jellyfin_url: str
    jellyfin_public_url: str
    jellyfin_api_key: str
    jellyfin_user_id: str
    refresh_seconds: int
    # TMDB: solo para saber qué temporadas faltan (opcional)
    tmdb_api_key: str
    # Workers AI: planificador (entiende), redactor (responde) y vectores (busca por significado)
    cf_account_id: str
    cf_token: str
    planner_models: tuple[str, ...]
    writer_models: tuple[str, ...]
    embed_model: str
    daily_neurons: float
    # Límites por visitante
    per_minute: int
    per_day: int

    @classmethod
    def from_env(cls) -> "Settings":
        raiz = Path(__file__).resolve().parent.parent
        lista = lambda s: tuple(x.strip() for x in s.split(",") if x.strip())
        return cls(
            port=int(_num("PORT", 3752)),
            dist_dir=raiz / "dist",
            data_dir=Path(_txt("DATA_DIR", str(raiz / "data"))),
            jellyfin_url=_txt("JELLYFIN_URL", "http://jellyfin:8096").rstrip("/"),
            jellyfin_public_url=_txt("JELLYFIN_PUBLIC_URL", _txt("JELLYFIN_URL", "http://jellyfin:8096")).rstrip("/"),
            jellyfin_api_key=_txt("JELLYFIN_API_KEY"),
            jellyfin_user_id=_txt("JELLYFIN_USER_ID"),
            refresh_seconds=int(_num("CACHE_REFRESH_INTERVAL_SECONDS", 3600)),
            tmdb_api_key=_txt("TMDB_API_KEY"),
            cf_account_id=_txt("CF_ACCOUNT_ID"),
            cf_token=_txt("CF_WORKERS_AI_TOKEN"),
            planner_models=lista(_txt("PLANNER_MODELS", "@cf/google/gemma-4-26b-a4b-it,@cf/meta/llama-3.1-8b-instruct-fp8-fast")),
            writer_models=lista(_txt("WRITER_MODELS", "@cf/google/gemma-4-26b-a4b-it,@cf/aisingapore/gemma-sea-lion-v4-27b-it,@cf/openai/gpt-oss-20b")),
            embed_model=_txt("EMBED_MODEL", "@cf/baai/bge-m3"),
            daily_neurons=_num("DAILY_NEURONS", 6000),
            per_minute=int(_num("LIMIT_PER_MINUTE", 12)),
            per_day=int(_num("LIMIT_PER_DAY", 150)),
        )
