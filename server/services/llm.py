"""Los modelos de Workers AI, con presupuesto diario de neuronas. Si no hay ninguno disponible se lanza SinModelo y el chat sigue con las reglas."""
from __future__ import annotations

import json
import logging
import threading
import time
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from datetime import datetime, timezone
from queue import Empty, Queue
from threading import Event
from typing import Any, Callable, Iterator

import requests

from server.config import Settings

log = logging.getLogger(__name__)

# Que no se pongan a razonar en voz alta: aquí cuesta segundos y neuronas, y no mejora la respuesta
_SIN_PENSAR: dict[str, dict[str, Any]] = {
    "glm": {"chat_template_kwargs": {"enable_thinking": False}}, "gemma-4": {"chat_template_kwargs": {"enable_thinking": False}},
    "qwen3": {"chat_template_kwargs": {"enable_thinking": False}}, "gpt-oss": {"reasoning_effort": "low"},
}


class SinModelo(Exception):
    """No hay ningún modelo que pueda contestar ahora."""


class Cortado(Exception):
    """El modelo se ha quedado a medias."""


_FIN = object()


class Modelos:
    def __init__(self, s: Settings):
        self.s = s
        self._red = requests.Session()
        self._red.mount("https://", requests.adapters.HTTPAdapter(pool_connections=4, pool_maxsize=16))
        self._cerrojo = threading.Lock()
        self._hilos = ThreadPoolExecutor(16, "modelos")
        self._gasto = s.data_dir / "gasto.json"
        self._dia, self._neuronas = self._hoy(), 0.0
        self._castigo: dict[str, float] = {}                 # modelo -> no usar hasta
        self._seguidos: dict[str, int] = {}                  # fallos seguidos de cada modelo
        self.ultimo_error: str | None = None
        try:
            d = json.loads(self._gasto.read_text())
            if d["dia"] == self._dia:
                self._neuronas = float(d["neuronas"])
        except Exception:                                    # noqa: BLE001 — primer arranque
            pass

    # ---- presupuesto (el cupo gratis es de toda la cuenta y se reinicia a las 00:00 UTC) ----
    @staticmethod
    def _hoy() -> str:
        return datetime.now(timezone.utc).strftime("%Y-%m-%d")

    @property
    def gastado(self) -> float:
        with self._cerrojo:
            if self._dia != self._hoy():
                self._dia, self._neuronas = self._hoy(), 0.0
            return self._neuronas

    def _apuntar(self, n: float) -> None:
        total = self.gastado + (n or 0)
        with self._cerrojo:
            self._neuronas = total
            try:
                self._gasto.parent.mkdir(parents=True, exist_ok=True)
                self._gasto.write_text(json.dumps({"dia": self._dia, "neuronas": round(total, 1)}))
            except OSError:
                pass

    @property
    def nube(self) -> bool:
        return bool(self.s.cf_token and self.s.cf_account_id and self.gastado < self.s.daily_neurons and self._castigo.get("*", 0) < time.time())

    # ---- llamadas ----
    def _url(self, ruta: str) -> str:
        return f"https://api.cloudflare.com/client/v4/accounts/{self.s.cf_account_id}/ai/v1/{ruta}"

    @property
    def _cab(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.s.cf_token}"}

    def _fallo(self, quien: str, r: requests.Response | None, e: Exception | None = None) -> None:
        self.ultimo_error = f"{quien}: {r.status_code if r is not None else type(e).__name__}"
        # sin cupo o sin permiso no tiene sentido insistir con los demás modelos; lo demás se aparta un rato
        agotado = r is not None and (r.status_code in (401, 403) or (r.status_code == 429 and "daily" in r.text.lower()))
        self._seguidos[quien] = self._seguidos.get(quien, 0) + 1
        # Un tropiezo suelto no cuenta: ya está el suplente en paralelo, y es bastante más caro. A la segunda seguida, se aparta un rato
        if agotado or self._seguidos[quien] > 1:
            self._castigo["*" if agotado else quien] = time.time() + (900 if agotado else 40)
        log.warning("Modelo %s: %s", self.ultimo_error, (r.text[:200] if r is not None else str(e)[:200]).replace("\n", " "))

    def vectorizar(self, textos: list[str], espera: float = 60) -> list[list[float]]:
        if not self.nube:
            raise SinModelo
        r = self._red.post(self._url("embeddings"), headers=self._cab, json={"model": self.s.embed_model, "input": textos}, timeout=(4, espera))
        if not r.ok:
            self._fallo(self.s.embed_model, r)
            raise SinModelo
        self._apuntar(float(r.headers.get("cf-ai-neurons") or 0))
        return [d["embedding"] for d in r.json()["data"]]

    def vector_rapido(self, textos: list[str]) -> list[list[float]]:
        """Para las consultas: si tarda, mejor buscar por palabras que hacer esperar."""
        return self.vectorizar(textos, espera=3)

    def _uno(self, m: str, mensajes: list[dict[str, str]], maximo: int, temperatura: float, espera: float) -> str | None:
        try:
            r = self._red.post(self._url("chat/completions"), headers=self._cab, timeout=(4, espera),
                               json={"model": m, "messages": mensajes, "max_tokens": maximo, "temperature": temperatura, **self._extra(m)})
            if r.ok:
                self._seguidos[m] = 0
                self._apuntar(float(r.headers.get("cf-ai-neurons") or 0))
                return str(r.json()["choices"][0]["message"].get("content") or "").strip() or None
            self._fallo(m, r)
        except (requests.RequestException, ValueError, KeyError) as e:
            self._fallo(m, None, e)
        return None

    def preguntar(self, modelos: tuple[str, ...], mensajes: list[dict[str, str]], valido: Callable[[str], Any], maximo: int = 300, temperatura: float = 0.1) -> Any:
        """Respuesta entera, para el planificador. Si el primero tarda más de lo normal se pregunta también al siguiente y gana el que antes conteste algo válido."""
        cola = self._disponibles(modelos)
        marcha: set[Future] = set()
        while self.nube and (cola or marcha):
            if cola:
                marcha.add(self._hilos.submit(self._uno, cola.pop(0), mensajes, maximo, temperatura, 6))
            hechas, marcha = wait(marcha, timeout=1.6 if cola else 6, return_when=FIRST_COMPLETED)
            for h in hechas:
                if (t := h.result()) and (v := valido(t)) is not None:
                    return v
            if not hechas and not cola:
                break
        raise SinModelo

    def _disponibles(self, modelos: tuple[str, ...]) -> list[str]:
        """Los que acaban de fallar, al final: apartarlos a todos sería quedarse sin nadie."""
        return sorted(modelos, key=lambda m: self._castigo.get(m, 0) > time.time())

    def _dictar(self, m: str, mensajes: list[dict[str, str]], maximo: int, temperatura: float, buzon: Queue, sobra: Event) -> None:
        try:
            with self._red.post(self._url("chat/completions"), headers=self._cab, stream=True, timeout=(4, 7),
                                json={"model": m, "messages": mensajes, "max_tokens": maximo, "temperature": temperatura, "stream": True, "stream_options": {"include_usage": True}, **self._extra(m)}) as r:
                if not r.ok:
                    self._fallo(m, r)
                    return
                r.encoding = "utf-8"
                for linea in r.iter_lines(decode_unicode=True):
                    if sobra.is_set():                        # ha perdido la carrera: lo leído ya está cobrado aunque se corte aquí
                        self._apuntar(sum(len(x["content"]) for x in mensajes) / 3.6 * (0.03 if "sea-lion" in m or "120b" in m else 0.018 if "gpt-oss" in m else 0.009))
                        return
                    if not linea or not linea.startswith("data:"):
                        continue
                    if linea.endswith("[DONE]"):
                        self._seguidos[m] = 0
                        buzon.put((m, _FIN))
                        return
                    d = json.loads(linea[5:])
                    if n := (d.get("usage") or {}).get("neurons"):
                        self._apuntar(n)
                    if (trozo := ((d.get("choices") or [{}])[0].get("delta") or {}).get("content")) not in (None, ""):
                        buzon.put((m, str(trozo)))           # algunos modelos mandan los números sueltos como números
        except (requests.RequestException, ValueError) as e:
            self._fallo(m, None, e)
        finally:
            buzon.put((m, None))

    def redactar(self, modelos: tuple[str, ...], mensajes: list[dict[str, str]], maximo: int = 700, temperatura: float = 0.5, paciencia: float = 2.5) -> Iterator[str]:
        """Respuesta a trozos. Si el primero no ha empezado a hablar en `paciencia` segundos, se llama también al siguiente y escribe el que antes arranque."""
        cola, buzon, quien = self._disponibles(modelos), Queue(), None
        vivos: set[str] = set()
        sobra: dict[str, Event] = {}
        try:
            while True:
                if quien is None and cola and self.nube and (not vivos or buzon.empty()):
                    m = cola.pop(0)
                    sobra[m] = Event()
                    self._hilos.submit(self._dictar, m, mensajes, maximo, temperatura, buzon, sobra[m])
                    vivos.add(m)
                if not vivos:
                    raise SinModelo
                try:
                    m, trozo = buzon.get(timeout=paciencia if quien is None and cola else 8)
                except Empty:
                    if quien is None and cola:
                        continue
                    raise Cortado if quien else SinModelo from None
                if quien not in (None, m):
                    continue
                if trozo is None:                            # se ha caído sin llegar al final
                    vivos.discard(m)
                    if quien:
                        raise Cortado
                elif trozo is _FIN:
                    if quien:
                        return
                    vivos.discard(m)                         # ha acabado sin decir nada
                else:
                    if quien is None:
                        quien = m
                        for otro, e in sobra.items():
                            if otro != m:
                                e.set()
                    yield trozo
        finally:
            for e in sobra.values():
                e.set()

    @staticmethod
    def _extra(modelo: str) -> dict[str, Any]:
        return next((v for k, v in _SIN_PENSAR.items() if k in modelo), {})
