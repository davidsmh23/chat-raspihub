"""El catálogo: baja la biblioteca de Jellyfin, la limpia (géneros en un solo idioma, edades en años, reparto) y la deja en memoria."""
from __future__ import annotations

import hashlib
import json
import logging
import re
import threading
import time
import unicodedata
from array import array
from dataclasses import dataclass, field
from math import sqrt, sumprod
from pathlib import Path
from typing import Any, Callable

import requests

from server.config import Settings

log = logging.getLogger(__name__)

CAMPOS = ("ChildCount,RecursiveItemCount,Overview,Genres,Studios,Tags,PremiereDate,CommunityRating,CriticRating,OfficialRating,"
          "RunTimeTicks,ProviderIds,OriginalTitle,Status,People,Taglines,DateCreated,ProductionLocations")

# Jellyfin mezcla géneros en inglés y en español según de dónde venga la ficha: aquí quedan en uno solo
GENEROS = {
    "accion": "Acción", "aventura": "Aventura", "animacion": "Animación", "anime": "Anime", "belica": "Bélica", "ciencia ficcion": "Ciencia ficción",
    "comedia": "Comedia", "crimen": "Crimen", "documental": "Documental", "drama": "Drama", "familia": "Familia", "fantasia": "Fantasía",
    "historia": "Historia", "misterio": "Misterio", "musica": "Música", "romance": "Romance", "suspense": "Suspense", "terror": "Terror",
    "western": "Western", "costumbrista": "Costumbrista",
}
_EQUIV = {
    "action": ["accion"], "action adventure": ["accion", "aventura"], "adventure": ["aventura"], "animation": ["animacion"], "war": ["belica"],
    "war politics": ["belica"], "science fiction": ["ciencia ficcion"], "sci fi fantasy": ["ciencia ficcion", "fantasia"], "comedy": ["comedia"],
    "crime": ["crimen"], "documentary": ["documental"], "family": ["familia"], "children": ["familia"], "kids": ["familia"], "fantasy": ["fantasia"],
    "history": ["historia"], "mystery": ["misterio"], "music": ["musica"], "musical": ["musica"], "horror": ["terror"], "thriller": ["suspense"],
    "slice of life": ["costumbrista"], "guerra": ["belica"],
}
# Edad mínima recomendada a partir de la calificación (la española o, si no hay, la de Estados Unidos)
_EDAD = {"ES-A": 0, "ES-APTA": 0, "ES-AI": 0, "ES-TP": 0, "G": 0, "TV-G": 0, "TV-Y": 0, "TV-Y7": 7, "ES-7": 7, "ES-7I": 7, "7": 7, "PG": 7, "TV-PG": 10,
         "ES-12": 12, "12": 12, "PG-13": 12, "TV-14": 14, "ES-16": 16, "16": 16, "R": 16, "ES-18": 18, "18": 18, "TV-MA": 18, "NC-17": 18}
PAISES = {"United States of America": "Estados Unidos", "Japan": "Japón", "United Kingdom": "Reino Unido", "Spain": "España", "Canada": "Canadá", "France": "Francia",
          "Germany": "Alemania", "Sweden": "Suecia", "Italy": "Italia", "Brazil": "Brasil", "Belgium": "Bélgica", "Denmark": "Dinamarca", "South Korea": "Corea del Sur",
          "Switzerland": "Suiza", "Finland": "Finlandia", "Luxembourg": "Luxemburgo", "Norway": "Noruega", "Mexico": "México", "Ireland": "Irlanda", "New Zealand": "Nueva Zelanda"}


def plano(texto: str | None) -> str:
    """Minúsculas, sin tildes ni signos: para comparar títulos, nombres y etiquetas."""
    t = unicodedata.normalize("NFKD", (texto or "").lower())
    t = "".join(c for c in t if not unicodedata.combining(c)).replace("·", "")
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def _color(blurhash: str | None) -> str | None:
    """El color medio va escrito en el propio blurhash (caracteres 3 a 6, en base 83)."""
    abc = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz#$%*+,-.:;=?@[]^_{|}~"
    try:
        n = 0
        for c in (blurhash or "")[2:6]:
            n = n * 83 + abc.index(c)
        return f"#{n:06x}" if blurhash and 0 < n < 1 << 24 else None
    except ValueError:
        return None


@dataclass(slots=True)
class Item:
    id: str
    titulo: str
    original: str
    tipo: str                      # pelicula | serie
    anio: int | None
    minutos: int | None            # película: duración; serie: un capítulo
    temporadas: int | None
    episodios: int | None
    terminada: bool | None
    generos: tuple[str, ...]       # claves de GENEROS
    etiquetas: tuple[str, ...]
    sinopsis: str
    lema: str
    nota: float | None
    critica: int | None
    edad: int | None
    direccion: tuple[str, ...]
    guion: tuple[str, ...]
    reparto: tuple[tuple[str, str], ...]
    estudios: tuple[str, ...]
    paises: tuple[str, ...]
    anadido: str
    anime: bool
    imagenes: dict[str, str]
    tmdb: str | None = None
    claves: frozenset[str] = field(default_factory=frozenset)      # palabras de título, etiquetas y géneros
    color: str | None = None                                       # color medio del cartel, para pintar algo mientras carga
    texto: str = ""                                                # lo que se convierte en vector
    vector: array | None = None

    @property
    def total_minutos(self) -> int | None:
        if self.tipo == "pelicula":
            return self.minutos
        return self.minutos * self.episodios if self.minutos and self.episodios else None


def _item(raw: dict[str, Any]) -> Item:
    tipo = "serie" if raw.get("Type") == "Series" else "pelicula"
    etiquetas = tuple(dict.fromkeys(t.strip().lower() for t in raw.get("Tags") or [] if t.strip()))
    generos: list[str] = []
    for g in raw.get("Genres") or []:
        p = plano(g)
        generos += _EQUIV.get(p, [p] if p in GENEROS else [])
    paises = tuple(PAISES.get(p, p) for p in raw.get("ProductionLocations") or [])
    anime = "anime" in generos or "anime" in etiquetas
    if anime:
        generos = [g for g in generos if g != "anime"] + ["anime"]
        if "animacion" not in generos and "live action" not in " ".join(etiquetas):
            generos.insert(0, "animacion")
    gente = raw.get("People") or []
    nombres = lambda clase, n: tuple(dict.fromkeys(p["Name"] for p in gente if p.get("Type") == clase and p.get("Name")))[:n]
    ticks = raw.get("RunTimeTicks") or 0
    minutos = round(ticks / 600_000_000) or None
    img = raw.get("ImageTags") or {}
    imagenes = {k: v for k, v in (("cartel", img.get("Primary")), ("logo", img.get("Logo")), ("fondo", (raw.get("BackdropImageTags") or [None])[0])) if v}
    nota = raw.get("CommunityRating")
    it = Item(
        id=raw["Id"], titulo=(raw.get("Name") or "").strip(), original=(raw.get("OriginalTitle") or "").strip(), tipo=tipo, anio=raw.get("ProductionYear"),
        minutos=minutos if not (tipo == "serie" and minutos and minutos > 100) else None,
        temporadas=raw.get("ChildCount") if tipo == "serie" else None, episodios=raw.get("RecursiveItemCount") if tipo == "serie" else None,
        terminada={"Ended": True, "Continuing": False}.get(raw.get("Status")) if tipo == "serie" else None,
        generos=tuple(dict.fromkeys(generos)), etiquetas=etiquetas, sinopsis=re.sub(r"\s+", " ", re.sub(r"<[^>]+>|​", " ", raw.get("Overview") or "")).strip(),
        lema=((raw.get("Taglines") or [""])[0] or "").strip(), nota=round(nota, 1) if nota else None, critica=raw.get("CriticRating"),
        edad=_EDAD.get((raw.get("OfficialRating") or "").upper().strip()), direccion=nombres("Director", 3) or nombres("Creator", 3), guion=nombres("Writer", 3),
        reparto=tuple((p["Name"], (p.get("Role") or "").replace("(voice)", "(voz)").strip()) for p in gente if p.get("Type") == "Actor" and p.get("Name"))[:30],
        estudios=tuple(s["Name"] for s in raw.get("Studios") or [] if s.get("Name")), paises=paises, anadido=(raw.get("DateCreated") or "")[:10], anime=anime, imagenes=imagenes, tmdb=(raw.get("ProviderIds") or {}).get("Tmdb"),
        color=_color(((raw.get("ImageBlurHashes") or {}).get("Primary") or {}).get(img.get("Primary"))),
    )
    it.claves = frozenset(w[:-1] if w.endswith("s") and len(w) > 4 else w for w in plano(" ".join([it.titulo, it.original, *etiquetas, *generos, *it.estudios, *paises])).split() if len(w) > 2)
    it.texto = ". ".join(x for x in (
        f"{it.titulo} ({it.anio})" if it.anio else it.titulo, it.original if it.original != it.titulo else "",
        "Serie" if tipo == "serie" else "Película", ", ".join(GENEROS[g] for g in it.generos), ", ".join(etiquetas[:25]), it.lema, it.sinopsis[:900],
        "Dirigida por " + ", ".join(it.direccion) if it.direccion else "", "Con " + ", ".join(n for n, _ in it.reparto[:5]) if it.reparto else "") if x)
    return it


class Catalogo:
    """Copia en memoria de la biblioteca. Se refresca sola; si Jellyfin falla, se sigue con la última copia buena (también tras un reinicio)."""

    def __init__(self, settings: Settings, vectorizar: Callable[[list[str]], list[list[float]]] | None = None):
        self.s = settings
        self._vectorizar = vectorizar
        self._cerrojo = threading.Lock()
        self.items: list[Item] = []
        self.por_id: dict[str, Item] = {}
        self.titulos: dict[str, list[Item]] = {}
        self.personas: dict[str, str] = {}          # nombre plano -> nombre tal cual
        self.estudios: dict[str, str] = {}
        self.actualizado: float = 0
        self.error: str | None = None
        self.media = 7.0

    # ---- carga ----
    def _pedir(self, tipo: str) -> list[dict[str, Any]]:
        r = requests.get(f"{self.s.jellyfin_url}/Items", timeout=60, headers={"Authorization": f'MediaBrowser Token="{self.s.jellyfin_api_key}"'},
                         params={"userId": self.s.jellyfin_user_id, "Recursive": "true", "IncludeItemTypes": tipo, "Fields": CAMPOS})   # sin «EnableUserData=false»: con él, Jellyfin no da los capítulos
        r.raise_for_status()
        return r.json().get("Items", [])

    def refrescar(self) -> bool:
        copia = self.s.data_dir / "biblioteca.json"
        try:
            crudos = self._pedir("Movie") + self._pedir("Series")
            if not crudos:
                raise RuntimeError("Jellyfin ha contestado sin títulos")
            self.error = None
            self._guardar(copia, json.dumps(crudos, ensure_ascii=False).encode())
        except Exception as e:                                       # noqa: BLE001 — sin Jellyfin se tira de la copia
            self.error = type(e).__name__
            log.warning("No se ha podido leer Jellyfin: %s", e)
            if self.items or not copia.exists():
                return False
            crudos = json.loads(copia.read_bytes())
        self.cargar(crudos)
        return self.error is None

    def cargar(self, crudos: list[dict[str, Any]]) -> None:
        items = []
        for raw in crudos:
            try:
                items.append(_item(raw))
            except Exception:                                        # noqa: BLE001 — una ficha rota no tumba el catálogo
                log.exception("Ficha ilegible: %s", raw.get("Name"))
        cache = self._con_vector(items)
        titulos: dict[str, list[Item]] = {}
        personas: dict[str, str] = {}
        estudios: dict[str, str] = {}
        for it in items:
            for t in {plano(it.titulo), plano(it.original), plano(re.sub(r"\([^)]*\)", "", it.titulo)), plano(it.titulo.split(":")[0])}:
                if t:
                    titulos.setdefault(t, []).append(it)
            for n in (*it.direccion, *it.guion, *(a for a, _ in it.reparto)):
                personas.setdefault(plano(n), n)
            for n in it.estudios:
                estudios.setdefault(plano(n), n)
        notas = [i.nota for i in items if i.nota]
        with self._cerrojo:
            self.items, self.por_id, self.titulos, self.personas, self.estudios = items, {i.id: i for i in items}, titulos, personas, estudios
            self.media = sum(notas) / len(notas) if notas else 7.0
            self.actualizado = time.time()
        self._vectores_nuevos(items, cache)                          # ya se puede preguntar mientras se calculan
        log.info("Catálogo: %d títulos, %d con vector", len(items), sum(i.vector is not None for i in items))

    # ---- vectores (se guardan en disco: solo se calculan los títulos nuevos o cambiados) ----
    @staticmethod
    def _huella(it: Item) -> str:
        return hashlib.sha1(it.texto.encode()).hexdigest()[:16]

    def _con_vector(self, items: list[Item]) -> dict[str, list[float]]:
        try:
            d = json.loads((self.s.data_dir / "vectores.json").read_text())
            cache = d["v"] if d.get("modelo") == self.s.embed_model else {}
        except (OSError, ValueError, KeyError):
            cache = {}
        for it in items:
            if v := cache.get(self._huella(it)):
                it.vector = array("d", v)
        return cache

    def _vectores_nuevos(self, items: list[Item], cache: dict[str, list[float]]) -> None:
        faltan = [it for it in items if it.vector is None]
        if not self._vectorizar or not faltan:
            return
        for i in range(0, len(faltan), 25):
            lote = faltan[i:i + 25]
            try:
                for it, v in zip(lote, self._vectorizar([x.texto for x in lote])):
                    n = sqrt(sumprod(v, v)) or 1
                    cache[self._huella(it)] = [round(x / n, 5) for x in v]
                    it.vector = array("d", cache[self._huella(it)])
            except Exception as e:                                   # noqa: BLE001 — sin vectores se busca por palabras; se reintenta en el próximo refresco
                log.warning("Vectores pendientes (%d): %s", len(faltan) - i, e or type(e).__name__)
                break
        vivos = {self._huella(it) for it in items}
        self._guardar(self.s.data_dir / "vectores.json", json.dumps({"modelo": self.s.embed_model, "v": {k: v for k, v in cache.items() if k in vivos}}).encode())

    def _guardar(self, ruta: Path, datos: bytes) -> None:
        try:
            ruta.parent.mkdir(parents=True, exist_ok=True)
            if ruta.exists() and ruta.stat().st_size == len(datos) and ruta.read_bytes() == datos:
                return                                               # sin cambios no se escribe: el disco lo agradece
            tmp = ruta.with_suffix(".tmp")
            tmp.write_bytes(datos)
            tmp.replace(ruta)
        except OSError as e:
            log.warning("No se puede guardar %s: %s", ruta.name, e)

    def vigilar(self) -> None:
        def bucle() -> None:
            try:                                                     # de entrada, la copia del disco: tras un reinicio se contesta en un segundo
                self.cargar(json.loads((self.s.data_dir / "biblioteca.json").read_bytes()))
            except (OSError, ValueError):
                pass
            while True:
                ok = self.refrescar()
                time.sleep(self.s.refresh_seconds if ok else 60)
        threading.Thread(target=bucle, name="catalogo", daemon=True).start()

    # ---- fichas para la web ----
    def ficha(self, it: Item, completa: bool = False) -> dict[str, Any]:
        ruta = lambda clase, cual: f"/img/{clase}/{it.id}-{it.imagenes[cual]}.webp" if cual in it.imagenes else None
        d: dict[str, Any] = {
            "id": it.id, "titulo": it.titulo, "tipo": it.tipo, "anio": it.anio, "minutos": it.minutos, "temporadas": it.temporadas, "episodios": it.episodios,
            "generos": [GENEROS[g] for g in it.generos if g != "animacion" or not it.anime][:4], "nota": it.nota, "edad": it.edad, "color": it.color,
            "cartel": ruta("cartel", "cartel"), "fondo": ruta("fondo", "fondo"), "logo": ruta("logo", "logo"),
            "enlace": f"{self.s.jellyfin_public_url}/web/#/details?id={it.id}",
        }
        if completa:
            d |= {
                "original": it.original if plano(it.original) and plano(it.original) != plano(it.titulo) else None, "sinopsis": it.sinopsis, "lema": it.lema, "critica": it.critica,
                "direccion": it.direccion, "reparto": [{"nombre": n, "papel": p} for n, p in it.reparto[:8]], "paises": it.paises, "terminada": it.terminada,
            }
        return d

    # ---- imágenes: se sirven desde aquí (Jellyfin pide verificación a quien viene de otra web) ----
    IMAGENES = {"cartel": ("Primary", "cartel", 360, 82), "mini": ("Primary", "cartel", 180, 78), "fondo": ("Backdrop/0", "fondo", 1280, 74), "fondo-m": ("Backdrop/0", "fondo", 720, 72), "logo": ("Logo", "logo", 480, 88)}

    def imagen(self, clase: str, item_id: str, etiqueta: str) -> bytes | None:
        it, que = self.por_id.get(item_id), self.IMAGENES.get(clase)
        if not it or not que or it.imagenes.get(que[1]) != etiqueta:
            return None
        r = requests.get(f"{self.s.jellyfin_url}/Items/{it.id}/Images/{que[0]}", params={"fillWidth": que[2], "quality": que[3], "format": "Webp", "tag": etiqueta}, timeout=20)
        return r.content if r.ok and r.headers.get("Content-Type", "").startswith("image/") else None
