from __future__ import annotations

import json
import logging
import random
import threading
from typing import Any, Iterator

from flask import Blueprint, Response, current_app, jsonify, request, stream_with_context

log = logging.getLogger(__name__)
api = Blueprint("api", __name__)
_a_la_vez = threading.BoundedSemaphore(6)                    # deja hilos libres para lo demás


def _x(nombre: str) -> Any:
    return current_app.extensions[nombre]


@api.get("/health")
def health():
    cat, ia = _x("catalogo"), _x("modelos")
    return jsonify({"status": "ok", "titulos": len(cat.items), "conVector": sum(i.vector is not None for i in cat.items), "jellyfin": cat.error is None, "ia": ia.nube,
                    "neuronasHoy": round(ia.gastado), "ultimoError": ia.ultimo_error})


@api.get("/inicio")
def inicio():
    """Lo que necesita la portada: cuántas hay y unos cuantos carteles buenos, distintos cada vez."""
    cat = _x("catalogo")
    if not cat.items:
        return jsonify({"error": "La biblioteca se está cargando."}), 503, {"Cache-Control": "no-store"}
    con = [i for i in cat.items if "cartel" in i.imagenes and (i.edad is None or i.edad < 18)]
    mejores = sorted(con, key=lambda i: -(i.nota or 0))[:180]
    nuevas = sorted(con, key=lambda i: i.anadido, reverse=True)[:6]
    r = jsonify({
        "peliculas": sum(i.tipo == "pelicula" for i in cat.items), "series": sum(i.tipo == "serie" for i in cat.items),
        "carteles": [cat.ficha(i) for i in random.sample(mejores, min(40, len(mejores)))], "nuevas": [cat.ficha(i) for i in nuevas], "ia": _x("modelos").nube,
    })
    r.headers["Cache-Control"] = "public, max-age=300"
    return r


@api.get("/titulo/<item_id>")
def titulo(item_id: str):
    cat = _x("catalogo")
    it = cat.por_id.get(item_id)
    if not it:
        return jsonify({"error": "Ese título ya no está."}), 404
    r = jsonify(cat.ficha(it, completa=True))
    r.headers["Cache-Control"] = "public, max-age=3600"
    return r


def _limpio(d: dict[str, Any], validos: dict[str, Any]) -> dict[str, Any]:
    """Todo esto viene del navegador: se recorta y se comprueba antes de usarlo."""
    lista = lambda x, n: [i for i in x if isinstance(i, str) and i in validos][:n] if isinstance(x, list) else []
    historial = []
    for h in (d.get("historial") if isinstance(d.get("historial"), list) else [])[-10:]:
        if isinstance(h, dict) and h.get("rol") in ("user", "assistant"):
            ids = lista(h.get("ids"), 9)
            historial.append({"rol": h["rol"], "texto": " ".join(str(h.get("texto") or "").split())[:400], "titulos": [validos[x].titulo for x in ids]})
    return {"mensaje": " ".join(str(d.get("mensaje") or "").split())[:600], "historial": historial, "anterior": d.get("plan"), "vistas": set(lista(d.get("vistas"), 1000)),
            "mostradas": set(lista(d.get("mostradas"), 200)), "base": d["base"] if isinstance(d.get("base"), str) else None}


@api.post("/chat")
def chat():
    quien = request.headers.get("X-Real-IP") or request.remote_addr or "?"
    if espera := _x("freno").pasa(quien):
        texto = "Vas muy rápido: espera unos segundos y sigue." if espera < 90 else "Por hoy ya has preguntado mucho. Mañana seguimos."
        return jsonify({"error": texto}), 429, {"Retry-After": str(espera)}
    cat, asistente = _x("catalogo"), _x("asistente")
    datos = request.get_json(silent=True)
    pedido = _limpio(datos if isinstance(datos, dict) else {}, cat.por_id)
    if not pedido["mensaje"]:
        return jsonify({"error": "Escribe algo primero."}), 400
    if not cat.items:
        return jsonify({"error": "La biblioteca se está cargando. Prueba en un momento."}), 503
    if not _a_la_vez.acquire(blocking=False):
        return jsonify({"error": "Hay mucha gente preguntando a la vez. Prueba en unos segundos."}), 503

    def eventos() -> Iterator[str]:
        try:
            for e in asistente.responder(**pedido):
                yield f"data: {json.dumps(e, ensure_ascii=False)}\n\n"
        except GeneratorExit:                                # se ha ido o ha pulsado «parar»
            raise
        except Exception:                                    # noqa: BLE001 — el detalle, al registro; a la persona, algo que entienda
            log.exception("Fallo al responder")
            yield 'data: {"tipo": "error", "texto": "Algo ha fallado al preparar la respuesta. Prueba otra vez."}\n\n'

    r = Response(stream_with_context(eventos()), mimetype="text/event-stream", headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})
    r.call_on_close(_a_la_vez.release)
    return r
