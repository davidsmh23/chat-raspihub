"""El buscador: aplica el plan al catálogo real. Los filtros son exactos (aquí no se inventa nada) y el orden sale de vectores, etiquetas y nota."""
from __future__ import annotations

import random
import re
from dataclasses import dataclass, field, replace
from difflib import get_close_matches
from math import sqrt, sumprod
from typing import Callable

from server.services.catalog import Catalogo, Item, plano
from server.services.plan import TEMAS, Plan


@dataclass(slots=True)
class Resultado:
    items: list[Item] = field(default_factory=list)         # candidatos, del mejor al peor
    total: int = 0                                           # cuántos cumplen, aunque no se enseñen todos
    referencias: list[Item] = field(default_factory=list)   # títulos nombrados que sí están
    faltan: list[str] = field(default_factory=list)         # títulos o personas nombrados que no están
    relajado: list[str] = field(default_factory=list)       # filtros que ha habido que soltar


def _raiz(t: str) -> str:
    """Saga a la que pertenece un título, para no enseñar cinco Harry Potter seguidos."""
    p = plano(re.split(r"[:–]| - |\(| y (?:el|la|las|los) ", t)[0])
    return re.sub(r"\s+(\d+|ii|iii|iv|v|parte \w+)( \d+)*$", "", p) or p


class Buscador:
    def __init__(self, cat: Catalogo, vectorizar: Callable[[list[str]], list[list[float]]] | None = None):
        self.cat = cat
        self.vectorizar = vectorizar

    # ---- títulos y personas ----
    def titulo(self, nombre: str, tipo: str | None = None, anio: int | None = None) -> Item | None:
        p = plano(nombre)
        if not p:
            return None
        ops = self.cat.titulos.get(p)
        if not ops and len(p) > 4:
            empiezan = [k for k in self.cat.titulos if k.startswith(p + " ")]
            ops = [i for k in empiezan for i in self.cat.titulos[k]] if len(p) > 5 else None
            if not ops and (c := get_close_matches(p, self.cat.titulos, 1, 0.87)):
                ops = self.cat.titulos[c[0]]
        if not ops:
            return None
        return max(ops, key=lambda i: ((tipo is None or i.tipo == tipo), i.anio == anio, plano(i.titulo) == p, i.nota or 0))

    def saga(self, it: Item) -> list[Item]:
        return sorted(self.nombrados(_raiz(it.titulo)), key=lambda i: (i.anio or 9999, i.titulo)) if len(_raiz(it.titulo)) > 3 else []

    def nombrados(self, nombre: str) -> list[Item]:
        """Todo lo que lleva ese nombre en el título: «Star Wars», «Evangelion»…"""
        n = rf"\b{re.escape(plano(nombre))}\b"
        return [i for i in self.cat.items if plano(nombre) and (re.search(n, plano(i.titulo)) or re.search(n, plano(i.original)))]

    def persona(self, nombre: str) -> set[str]:
        """Una persona (director, guionista, actor) o un estudio: «Ghibli» vale por «Studio Ghibli»."""
        p = plano(nombre)
        if p in self.cat.personas:
            return {p}
        nucleo = " ".join(w for w in p.split() if w not in ("studio", "studios", "estudio", "estudios", "pictures", "films")) or p
        if est := {k for k in self.cat.estudios if len(nucleo) > 3 and re.search(rf"\b{nucleo}\b", k)}:
            return est
        if " " not in p:
            return {k for k in self.cat.personas if k.split()[-1:] == [p]} if len(p) > 3 else set()
        return set(get_close_matches(p, self.cat.personas, 1, 0.86))

    # ---- filtros ----
    def _filtros(self, p: Plan, quien: list[set[str]]) -> list[tuple[str, Callable[[Item], bool]]]:
        """De los más importantes a los menos: si no queda nada, se van soltando por el final."""
        f: list[tuple[str, Callable[[Item], bool]]] = []
        if p.tipo:
            f.append(("tipo", lambda i: i.tipo == p.tipo))
        if p.edad_max is not None:
            f.append(("edad", lambda i: i.edad is not None and i.edad <= p.edad_max))
        if p.sin_generos:
            f.append(("sin", lambda i: not set(p.sin_generos) & set(i.generos)))
        if p.anime is not None:
            f.append(("anime", lambda i: i.anime == p.anime and (p.anime or "Japón" not in i.paises)))
        for grupo in quien:
            f.append(("persona", lambda i, g=grupo: any(plano(n) in g for n in (*i.direccion, *i.guion, *(a for a, _ in i.reparto), *i.estudios))))
        for k, g in enumerate(p.generos[:3]):
            f.append(("genero" if k == 0 else "genero2", lambda i, g=g: g in i.generos))
        if p.paises:
            ps = {plano(x) for x in p.paises}
            f.append(("pais", lambda i: bool(ps & {plano(x) for x in i.paises}) or ("japon" in ps and i.anime)))
        for k in p.temas:
            f.append(("tema", lambda i, pat=TEMAS[k][1]: any(re.search(pat, e) for e in i.etiquetas)))
        a, b = p.anios
        if a or b:
            f.append(("anios", lambda i: bool(i.anio) and (a or 0) <= i.anio <= (b or 9999)))
        lo, hi = p.minutos
        if lo or hi:
            f.append(("duracion", lambda i: bool(i.minutos) and (p.tipo == "serie" or i.tipo == "pelicula") and (lo or 0) <= i.minutos <= (hi or 9999)))
        if p.temporadas_max or p.episodios_max:
            f.append(("largo", lambda i: i.tipo == "pelicula" or ((i.temporadas or 1) <= (p.temporadas_max or 99) and (i.episodios or 1) <= (p.episodios_max or 9999))))
        return f

    # ---- búsqueda ----
    def buscar(self, p: Plan, fuera: set[str] = frozenset(), n: int = 14) -> Resultado:
        r = Resultado()
        for t in [*p.titulos, *p.parecido_a]:
            it = self.titulo(t, p.tipo if p.accion == "ficha" else None)
            if it and it not in r.referencias:
                r.referencias.append(it)
            elif not it:
                r.faltan.append(t)
        quien = []
        for x in p.personas:
            g = self.persona(x)
            if g:
                quien.append(g)
            elif p.accion == "recomendar" and " " in x.strip():
                r.faltan.append(x)
        if p.accion == "ficha" and r.referencias and not r.faltan:
            if len(r.referencias) == 1 and plano(p.titulos[0]) == _raiz(r.referencias[0].titulo):      # con su saga: «la última de Avatar», «en qué orden veo Evangelion»
                r.referencias = self.saga(r.referencias[0]) or r.referencias
            r.items, r.total = r.referencias[:9], len(r.referencias)
            return r
        pide = p if p.accion != "ficha" else replace(p, minutos=[None, None], cantidad=None)
        refs = [i for i in r.referencias if i.vector is not None or i.etiquetas]
        ids_ref = {i.id for i in r.referencias}
        for t in p.sin_titulos:
            it = self.titulo(t)
            ids_ref |= {i.id for i in self.nombrados(t)} | ({i.id for i in self.saga(it)} | {it.id} if it else set())
        base = [i for i in self.cat.items if i.id not in ids_ref]
        if p.parecido_a and pide.minutos == [None, 100] and (largos := [i.minutos for i in refs if i.minutos and i.tipo == "pelicula"]):
            pide = replace(pide, minutos=[None, max(100, min(150, min(largos) * 3 // 4))])      # «como esa pero más corta»: respecto a esa
        filtros = self._filtros(pide, quien)
        cumplen = [i for i in base if all(f(i) for _, f in filtros)]
        r.total = len(cumplen)
        nuevos = [i for i in cumplen if i.id not in fuera]
        if cumplen and not nuevos:
            r.relajado.append("vistos")                      # ya se ha enseñado todo lo que hay
            nuevos = cumplen
        puntos = self._puntuar(pide, base, refs)
        orden = self._ordenar(pide, nuevos, puntos, n)
        # Nada cumple todo: se sueltan filtros desde el menos importante (la edad y lo que no se quiere no se sueltan nunca)
        while not orden and filtros:
            k = next((k for k in range(len(filtros) - 1, -1, -1) if filtros[k][0] not in ("edad", "sin", "tipo", "anime")), None)
            if k is None:
                break
            nombre = filtros.pop(k)[0]
            r.relajado.append(nombre)
            orden = self._ordenar(pide, [i for i in base if i.id not in fuera and all(f(i) for _, f in filtros)], puntos, n)
        r.items = orden[:n]
        return r

    def _puntuar(self, p: Plan, items: list[Item], refs: list[Item]) -> dict[str, float]:
        """Afinidad de 0 a 1 aprox.: parecido de significado con lo pedido y con los títulos de referencia, etiquetas en común y nota."""
        consulta = " ".join([p.busca, *(p.titulos if p.accion == "ficha" else [])]).strip()
        q = None
        if consulta and self.vectorizar:
            try:
                v = self.vectorizar([consulta])[0]
                m = sqrt(sumprod(v, v)) or 1
                q = [x / m for x in v]
            except Exception:                                # noqa: BLE001 — sin vectores quedan las palabras
                q = None
        palabras = {w[:-1] if w.endswith("s") and len(w) > 4 else w for w in plano(consulta).split() if len(w) > 2}
        cos_q = {i.id: sumprod(q, i.vector) for i in items if i.vector is not None} if q else {}
        lo, hi = (min(cos_q.values()), max(cos_q.values())) if cos_q else (0, 1)
        salida = {}
        for i in items:
            s = 0.18 * (((i.nota or self.cat.media) - 5) / 4)                    # la nota desempata, no manda
            if p.edad_max is not None and p.edad_max < 11:                       # para peques: de verdad infantil, no solo «apta»
                s += 0.6 * ("familia" in i.generos) + 0.2 * ("animacion" in i.generos and not i.anime)
            if p.afines:
                s += 0.35 * len(set(p.afines) & set(i.generos)) / len(p.afines)
            if cos_q:
                s += 0.75 * ((cos_q.get(i.id, lo) - lo) / ((hi - lo) or 1))
            if palabras:
                s += 0.35 * len(palabras & i.claves) / (len(palabras) ** 0.7)
            for x in refs:
                if x.vector is not None and i.vector is not None:
                    s += 1.6 * max(0.0, sumprod(x.vector, i.vector) - 0.45) / len(refs)
                comunes = set(x.etiquetas) & set(i.etiquetas)
                s += (0.5 * len(comunes) / sqrt(max(8, len(x.etiquetas)) * max(8, len(i.etiquetas))) + 0.25 * len(set(x.generos) & set(i.generos)) / max(1, len(x.generos))
                      + (0.15 if set(x.direccion) & set(i.direccion) else 0) + (0.12 if x.anime == i.anime else -0.15)) / len(refs)
            salida[i.id] = s
        return salida

    def _ordenar(self, p: Plan, items: list[Item], puntos: dict[str, float], n: int) -> list[Item]:
        claves: dict[str, Callable[[Item], tuple]] = {
            "nota": lambda i: (-(i.nota or 0),), "estreno": lambda i: (-(i.anio or 0), -(i.nota or 0)), "antiguas": lambda i: (i.anio or 9999,),
            "anadido": lambda i: tuple(-ord(c) for c in i.anadido) or (0,), "cortas": lambda i: (i.total_minutos or i.minutos or 9999,), "largas": lambda i: (-(i.total_minutos or i.minutos or 0),),
        }
        if p.orden in claves:
            return sorted(items, key=claves[p.orden])[:n]
        # Sin nada concreto que buscar, un poco de azar: que «¿qué veo hoy?» no conteste siempre lo mismo
        concreto = bool(p.busca or p.parecido_a or p.titulos or p.afines or p.edad_max is not None)
        ruido = 0.05 if concreto else 0.35
        orden = sorted(items, key=lambda i: -(puntos.get(i.id, 0) + random.random() * ruido))
        if p.personas:
            return orden[:n]
        salida, sagas, cola = [], {}, []
        for i in orden:                                      # como mucho dos de cada saga entre los candidatos
            s = _raiz(i.titulo)
            sagas[s] = sagas.get(s, 0) + 1
            (salida if sagas[s] <= (2 if concreto else 1) else cola).append(i)
            if len(salida) >= n:
                break
        return (salida + cola)[:n]
