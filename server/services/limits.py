"""Freno por visitante: la web es pública y cada mensaje gasta del cupo diario."""
from __future__ import annotations

import threading
import time
from collections import deque


class Freno:
    def __init__(self, por_minuto: int, por_dia: int):
        self.minuto, self.dia = por_minuto, por_dia
        self._visitas: dict[str, deque[float]] = {}
        self._cerrojo = threading.Lock()

    def pasa(self, quien: str) -> int:
        """0 si puede seguir; si no, los segundos que faltan."""
        ahora = time.time()
        with self._cerrojo:
            if len(self._visitas) > 5000:
                self._visitas = {k: v for k, v in self._visitas.items() if v and v[-1] > ahora - 86400}
            v = self._visitas.setdefault(quien, deque())
            while v and v[0] < ahora - 86400:
                v.popleft()
            if len(v) >= self.dia:
                return int(v[0] + 86400 - ahora) + 1
            if len(v) >= self.minuto and v[-self.minuto] > ahora - 60:
                return int(v[-self.minuto] + 60 - ahora) + 1
            v.append(ahora)
            return 0
