"""Temporadas que faltan: compara las de Jellyfin con las ya emitidas según TMDB. Se calcula de fondo una vez al día y se guarda."""
from __future__ import annotations

import json
import logging
import threading
import time
from datetime import date
from typing import Any

import requests

from server.config import Settings
from server.services.catalog import Catalogo

log = logging.getLogger(__name__)


class Temporadas:
    def __init__(self, s: Settings, cat: Catalogo):
        self.s, self.cat = s, cat
        self._fichero = s.data_dir / "temporadas.json"
        self.faltan: dict[str, list[int]] = {}               # id de la serie -> números de temporada que no están
        self.cuando = 0.0
        try:
            d = json.loads(self._fichero.read_text())
            self.faltan, self.cuando = d["faltan"], d["cuando"]
        except (OSError, ValueError, KeyError):
            pass

    @property
    def lista(self) -> bool:
        return self.cuando > 0

    def _locales(self) -> dict[str, set[int]]:
        r = requests.get(f"{self.s.jellyfin_url}/Items", timeout=60, headers={"Authorization": f'MediaBrowser Token="{self.s.jellyfin_api_key}"'},
                         params={"userId": self.s.jellyfin_user_id, "Recursive": "true", "IncludeItemTypes": "Season"})
        r.raise_for_status()
        tiene: dict[str, set[int]] = {}
        for t in r.json().get("Items", []):
            if t.get("SeriesId") and isinstance(t.get("IndexNumber"), int):
                tiene.setdefault(t["SeriesId"], set()).add(t["IndexNumber"])
        return tiene

    def revisar(self) -> None:
        tiene, hoy, faltan = self._locales(), date.today().isoformat(), {}
        for it in [i for i in self.cat.items if i.tipo == "serie" and i.tmdb]:
            r = requests.get(f"https://api.themoviedb.org/3/tv/{it.tmdb}", params={"api_key": self.s.tmdb_api_key, "language": "es-ES"}, timeout=15)
            if r.status_code == 404:
                continue
            r.raise_for_status()
            emitidas = {t["season_number"] for t in r.json().get("seasons", []) if t.get("season_number") and t.get("episode_count") and (t.get("air_date") or "9999") <= hoy}
            if tiene.get(it.id) and (hueco := sorted(emitidas - tiene[it.id])):
                faltan[it.id] = hueco
            time.sleep(0.05)
        self.faltan, self.cuando = faltan, time.time()
        self.cat._guardar(self._fichero, json.dumps({"faltan": faltan, "cuando": self.cuando}).encode())
        log.info("Temporadas: a %d series les falta alguna", len(faltan))

    def vigilar(self) -> None:
        if not self.s.tmdb_api_key:
            return

        def bucle() -> None:
            while True:
                if self.cat.items and time.time() - self.cuando > 86400:
                    try:
                        self.revisar()
                    except Exception as e:                   # noqa: BLE001 — se queda la lista anterior; el detalle puede llevar la clave en la URL
                        log.warning("No se han podido revisar las temporadas: %s", type(e).__name__)
                        time.sleep(3600)
                time.sleep(600 if self.cat.items else 3)
        threading.Thread(target=bucle, name="temporadas", daemon=True).start()

    def resumen(self) -> list[dict[str, Any]]:
        def dicho(n: list[int]) -> str:
            t = ", ".join(map(str, n[:-1])) + (" y " if n[1:] else "") + str(n[-1])
            return f"Falta{'n' if n[1:] else ''} la{'s' if n[1:] else ''} temporada{'s' if n[1:] else ''} {t}."
        series = [(self.cat.por_id[i], n) for i, n in self.faltan.items() if i in self.cat.por_id]
        return [{"item": it, "texto": dicho(n), "nums": n} for it, n in sorted(series, key=lambda x: (-(x[0].nota or 0)))]
