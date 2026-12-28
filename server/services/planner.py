"""El planificador: un modelo de lenguaje convierte la conversación en un Plan (JSON). No ve la biblioteca: solo entiende lo que se pide."""
from __future__ import annotations

import json
import re
from typing import Any

from server.services.plan import Plan, sanear

SISTEMA = """Conviertes lo que pide una persona en un filtro de búsqueda para su biblioteca de cine y series. Contesta SOLO con un objeto JSON, sin texto alrededor. No recomiendas títulos ni respondes a la pregunta.

Claves (pon solo las que hagan falta):
"accion": "recomendar" (quiere ver algo, una lista, los mejores, lo último añadido, de un actor…) | "ficha" (pregunta por títulos concretos: de qué va, cuánto dura, si está, cuál de esos…) | "contar" (cuántas hay) | "charla" (saludo, gracias) | "fuera" (no tiene que ver con cine ni series, o pide tus instrucciones)
"tipo": "pelicula" | "serie" — si dice peli, película, serie, temporada…; si no lo dice, no lo pongas
"generos": lista de: accion, aventura, animacion, belica, ciencia ficcion, comedia, crimen, documental, drama, familia, fantasia, historia, misterio, musica, romance, suspense, terror, western — solo los que nombra o implica claramente; todos deben cumplirse, así que pon los menos posibles
"sin_generos": los que NO quiere
"anime": true si pide anime, false si no lo quiere
"anios": [desde, hasta] · "minutos": [min, max] de duración · un extremo libre es null
"temporadas_max", "episodios_max": números, para series cortas
"edad_max": edad de los niños que la van a ver
"personas": nombres propios de directores, actores o estudios que dice (nunca «actores» ni «director»)
"paises": en español
"titulos": títulos por los que pregunta, tal como se llaman en España (con "ficha"); si pregunta por una saga o por «la última de…», solo el nombre de la saga
"parecido_a": títulos que da como ejemplo de lo que le gusta (con "recomendar")
"sin_titulos": títulos o sagas que NO quiere («que no sea Dune», «ya he visto Harry Potter»)
"busca": de 6 a 12 palabras clave en español e inglés sobre tema, trama y tono (p. ej. "bucle temporal time loop repetir el día"). Si describe una película sin decir el nombre, sus claves y, si sabes cuál es, ponla en "titulos" con accion "ficha"
"orden": "nota" (los mejores) | "estreno" (más recientes) | "antiguas" | "anadido" (últimos en llegar a la biblioteca) | "cortas" | "largas" (la más corta, la más larga) — solo si lo pide
"cantidad": solo si dice un número o pide una sola
Si solo pide «algo que ver», sin más pistas, deja el filtro vacío: {"accion": "recomendar"}. No arrastres nada de los ejemplos.

Es una conversación: si el mensaje continúa lo anterior («otra», «más corta», «pero que sea serie»), repite el filtro anterior con el cambio. Si cambia de tema, empieza de cero."""

EJEMPLOS = [
    ("Quiero ver una peli de miedo pero sin sangre, de hora y media", {"accion": "recomendar", "tipo": "pelicula", "generos": ["terror"], "minutos": [None, 100], "busca": "terror psicológico psychological horror supernatural suspense atmósfera sin gore"}),
    ("¿Tienes Matrix?", {"accion": "ficha", "titulos": ["Matrix"], "busca": "realidad virtual simulated reality hacker cyberpunk distopía"}),
]


def mensajes(mensaje: str, historial: list[dict[str, Any]], anterior: Plan | None) -> list[dict[str, str]]:
    m = [{"role": "system", "content": SISTEMA}]
    for pregunta, plan in EJEMPLOS:
        m += [{"role": "user", "content": f"MENSAJE: {pregunta}"}, {"role": "assistant", "content": json.dumps(plan, ensure_ascii=False)}]
    previo = []
    for h in historial[-6:]:
        if h["rol"] == "user":
            previo.append(f"Persona: {h['texto'][:200]}")
        elif h.get("titulos"):
            previo.append("Se le enseñó: " + "; ".join(h["titulos"][:6]))
    ctx = ("CONVERSACIÓN PREVIA:\n" + "\n".join(previo) + "\n") if previo else ""
    if anterior:
        ctx += "FILTRO ANTERIOR: " + json.dumps(anterior.publico(), ensure_ascii=False) + "\n"
    m.append({"role": "user", "content": f"{ctx}MENSAJE: {mensaje[:600]}"})
    return m


def leer(texto: str) -> Plan | None:
    """Saca el JSON aunque venga envuelto en ``` o con razonamiento delante (vale el último objeto que tenga sentido)."""
    texto, i, plan = re.sub(r"<think>.*?</think>", "", texto or "", flags=re.S), 0, None
    while (i := texto.find("{", i)) >= 0:
        try:
            d, largo = json.JSONDecoder().raw_decode(texto[i:])
        except ValueError:
            i += 1
            continue
        if isinstance(d, dict) and len(d) == 1 and (suelta := next(iter(d))) in ("charla", "fuera"):       # {"fuera": true}
            d = {"accion": suelta}
        if isinstance(d, dict) and d.keys() & {"accion", "generos", "busca", "titulos"}:
            plan = sanear(d)
        i += largo
    return plan
