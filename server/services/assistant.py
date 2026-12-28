"""Une las piezas: entender (reglas + modelo) → buscar en el catálogo → elegir y explicar. Va soltando eventos para que la web pinte según llegan."""
from __future__ import annotations

import logging
import re
import time
from typing import Any, Iterator

from server.config import Settings
from server.services import planner, writer
from server.services.catalog import Catalogo, Item
from server.services.llm import Cortado, Modelos, SinModelo
from server.services.plan import Plan, combinar, completo, por_reglas, sanear
from server.services.search import Buscador, Resultado
from server.services.seasons import Temporadas

log = logging.getLogger(__name__)

HOLA = "Hola. Dime qué te apetece ver y te busco algo en la biblioteca: un género, un estado de ánimo, un rato libre, una peli que te gustó o una de la que solo recuerdas la trama."
DE_NADA = "Cuando quieras otra, aquí estoy."
FUERA = "De eso no sé: lo mío es ayudarte a elegir qué ver de la biblioteca. Si quieres, dime qué te apetece esta noche."


class Asistente:
    def __init__(self, s: Settings, cat: Catalogo, modelos: Modelos, temporadas: Temporadas | None = None):
        self.s, self.cat, self.ia, self.temporadas = s, cat, modelos, temporadas
        self.buscador = Buscador(cat, modelos.vector_rapido)

    def entender(self, mensaje: str, historial: list[dict[str, Any]], anterior: Plan | None) -> tuple[Plan, str]:
        ultimos = next((h["titulos"] for h in reversed(historial) if h.get("titulos")), None)
        reglas = por_reglas(mensaje, self.cat, anterior, ultimos)
        if completo(mensaje, reglas, anterior):
            return reglas, "reglas"
        try:
            p = self.ia.preguntar(self.s.planner_models, planner.mensajes(mensaje, historial, anterior), planner.leer)
            p.sin_titulos = [x for x in p.sin_titulos if x not in (ultimos or [])]      # lo ya enseñado se aparta solo
            return combinar(p, reglas, anterior, mensaje), "modelo"
        except SinModelo:
            pass
        return reglas, "reglas"

    def responder(self, mensaje: str, historial: list[dict[str, Any]], anterior: Any, vistas: set[str] = frozenset(), mostradas: set[str] = frozenset(),
                  base: str | None = None) -> Iterator[dict[str, Any]]:
        """`vistas`: las que la persona ha marcado como vistas. `mostradas`: las que ya han salido en la conversación. `base`: la del botón «Más como esta»."""
        t0 = time.time()
        previo = sanear(anterior) if isinstance(anterior, dict) and anterior else None
        referencia = self.cat.por_id.get(base or "")
        if referencia:
            p, quien = Plan(parecido_a=[referencia.titulo], tipo=None), "boton"
        else:
            p, quien = self.entender(mensaje, historial, previo)
        t1 = time.time()
        # «Las 5 mejores» son las que son, se hayan visto o no; al recomendar, o al pedir otras, no se repite
        otras = re.search(r"\botr[ao]s?\b|\bm[aá]s\b", mensaje.lower())
        fuera = set() if p.accion != "recomendar" or p.orden != "afinidad" and not otras else vistas | mostradas
        r = self.buscador.buscar(p, fuera)
        if referencia:
            r.referencias = [referencia]
        t2 = time.time()
        yield {"tipo": "plan", "plan": p.publico() if p.accion in ("recomendar", "ficha") else (previo.publico() if previo else {}), "total": r.total}

        motor = "reglas"
        if p.accion == "charla":
            yield {"tipo": "texto", "texto": DE_NADA if "racias" in mensaje else HOLA}
        elif p.accion == "fuera":
            yield {"tipo": "texto", "texto": FUERA}
        elif p.accion == "faltan":
            yield from self._faltan(p)
        elif p.accion == "contar":
            yield {"tipo": "texto", "texto": writer.contar(p, self._cumplen(p))}
        elif not r.items:
            yield {"tipo": "texto", "texto": (f"No está en la biblioteca: {'; '.join(r.faltan)}. " if r.faltan else "") + "No he encontrado nada que encaje. Prueba a quitar alguna condición o cuéntamelo de otra manera."}
        else:
            motor = yield from self._elegir(mensaje, historial, p, r)
        log.info("%s · entender %.2fs (%s) · buscar %.2fs (%d) · redactar %.2fs (%s) · %d neuronas hoy", p.accion, t1 - t0, quien, t2 - t1, r.total, time.time() - t2, motor, self.ia.gastado)
        yield {"tipo": "fin", "motor": motor}

    def _cumplen(self, p: Plan) -> list[Item]:
        grupos = [g for x in p.personas if (g := self.buscador.persona(x))]
        filtros = self.buscador._filtros(p, grupos)
        return [i for i in self.cat.items if all(f(i) for _, f in filtros)]

    def _faltan(self, p: Plan) -> Iterator[dict[str, Any]]:
        if not self.temporadas or not self.temporadas.lista:
            yield {"tipo": "texto", "texto": "Todavía no he podido comparar las temporadas con las que se han emitido. Prueba dentro de un rato."}
            return
        huecos = self.temporadas.resumen()
        if p.titulos:
            quiere = {i.id for x in p.titulos if (i := self.buscador.titulo(x, "serie"))}
            huecos = [h for h in huecos if h["item"].id in quiere]
            yield {"tipo": "texto", "texto": "Le falta algo:" if huecos else f"{' y '.join(p.titulos)}: no le falta ninguna temporada emitida."}
        else:
            n = len(huecos)
            yield {"tipo": "texto", "texto": f"A {n} {'serie' if n == 1 else 'series'} le{'' if n == 1 else 's'} falta alguna temporada ya emitida{'.' if n < 2 or n > 9 else ':'}" if n else "Ninguna: todas las series tienen todas las temporadas que se han emitido."}
            if huecos[9:]:
                yield {"tipo": "texto", "texto": "\nAdemás de las de abajo: " + "; ".join(f"{h['item'].titulo} ({h['nums'][0]}{'' if len(h['nums']) == 1 else f' a {h['nums'][-1]}' if len(h['nums']) > 3 else ' y ' + str(h['nums'][-1]) if len(h['nums']) == 2 else ', ' + ' y '.join(map(str, h['nums'][1:]))})" for h in huecos[9:]) + "."}
        for h in huecos[:9]:
            yield self._ficha(h["item"])
            yield {"tipo": "motivo", "id": h["item"].id, "texto": h["texto"]}

    def _elegir(self, mensaje: str, historial: list[dict[str, Any]], p: Plan, r: Resultado) -> Iterator[dict[str, Any]]:
        ficha = p.accion == "ficha" and not r.faltan
        if ficha and len(r.items) == 1:                       # pregunta por un título concreto: su ficha va seguro
            yield self._ficha(r.items[0])
        maximo = 0 if ficha and len(r.items) == 1 else 9 if ficha else min(p.cantidad or (3 if r.faltan else 4), len(r.items))
        textos = writer.mensajes(mensaje, historial, p, r)
        for _ in range(2):                                    # si se corta a medias, se empieza otra vez con el suplente
            lector = writer.Lector(r.items[:10] if maximo else [], maximo, seguido=ficha)
            try:
                for trozo in self.ia.redactar(self.s.writer_models, textos):
                    yield from map(self._evento, lector(trozo))
                yield from map(self._evento, lector.fin())
                if not maximo or lector.usados:
                    return "nube"
            except Cortado:
                pass
            except SinModelo:
                break
            yield {"tipo": "borrar"}                          # lo que hubiera dicho a medias no vale
            if ficha and maximo == 0:
                yield self._ficha(r.items[0])
        log.warning("Contestado sin IA (%s)", self.ia.ultimo_error or "cupo del día agotado")
        yield from self._sin_modelo(p, r, ficha, maximo)
        return "sin-ia"

    def _sin_modelo(self, p: Plan, r: Resultado, ficha: bool, maximo: int) -> Iterator[dict[str, Any]]:
        """Sin ningún modelo también se contesta: con los datos de la ficha."""
        if ficha:
            if len(r.items) == 1:
                yield {"tipo": "texto", "texto": f"{r.items[0].sinopsis[:500]} {self._medida(r.items[0])}"}
            else:
                yield from (self._ficha(i) for i in r.items[:4])
                yield {"tipo": "texto", "texto": " ".join(f"{i.titulo}: {self._medida(i)}" for i in r.items[:4])}
            return
        yield {"tipo": "texto", "texto": (f"No está en la biblioteca: {'; '.join(r.faltan)}. Lo más parecido:" if r.faltan else "No hay nada que cumpla todo; esto es lo más cercano:" if r.relajado else "Esto es lo que mejor encaja:")}
        for i in r.items[:maximo]:
            yield self._ficha(i)
            yield {"tipo": "motivo", "id": i.id, "texto": i.lema or i.sinopsis.split(". ")[0][:160]}

    @staticmethod
    def _medida(i: Item) -> str:
        dura = f"dura {i.minutos // 60} h {i.minutos % 60:02d} min" if i.tipo == "pelicula" and i.minutos else f"tiene {i.episodios} capítulos" if i.episodios else ""
        t = " y ".join(x for x in (dura, f"tiene un {str(i.nota).replace('.', ',')} de nota" if i.nota else "") if x)
        return t[:1].upper() + t[1:] + "." if t else ""

    def _ficha(self, i: Item) -> dict[str, Any]:
        return {"tipo": "ficha", "ficha": self.cat.ficha(i)}

    def _evento(self, e: dict[str, Any]) -> dict[str, Any]:
        return self._ficha(e["item"]) if e["tipo"] == "ficha" else e
