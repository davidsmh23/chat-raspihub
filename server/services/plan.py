"""El plan de búsqueda: lo que ha pedido la persona, en datos. Lo escribe un modelo (planner.py) o, si no hay ninguno, las reglas de aquí."""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Any

from server.services.catalog import GENEROS, Catalogo, plano

ACCIONES = ("recomendar", "ficha", "contar", "faltan", "charla", "fuera")
ORDENES = ("afinidad", "nota", "estreno", "antiguas", "anadido", "cortas", "largas")


@dataclass(slots=True)
class Plan:
    accion: str = "recomendar"
    tipo: str | None = None                      # pelicula | serie
    generos: list[str] = field(default_factory=list)
    sin_generos: list[str] = field(default_factory=list)
    afines: list[str] = field(default_factory=list)        # géneros deducidos: suman puntos, pero no descartan
    anime: bool | None = None
    anios: list[int | None] = field(default_factory=lambda: [None, None])
    minutos: list[int | None] = field(default_factory=lambda: [None, None])
    temporadas_max: int | None = None
    episodios_max: int | None = None
    edad_max: int | None = None
    personas: list[str] = field(default_factory=list)
    paises: list[str] = field(default_factory=list)
    titulos: list[str] = field(default_factory=list)       # de los que se pregunta
    parecido_a: list[str] = field(default_factory=list)    # referencia para recomendar
    sin_titulos: list[str] = field(default_factory=list)   # títulos o sagas que no quiere
    temas: list[str] = field(default_factory=list)         # claves de TEMAS: filtro exacto por etiquetas
    busca: str = ""
    orden: str = "afinidad"
    cantidad: int | None = None

    def publico(self) -> dict[str, Any]:
        """Solo lo que se ha usado: viaja al navegador y vuelve como contexto del siguiente mensaje."""
        return {k: v for k, v in asdict(self).items() if v not in (None, "", [], [None, None])}


# Temas que Jellyfin sí tiene etiquetados: aquí no se busca «por parecido», se filtra. clave: (cómo lo dice la gente, etiquetas, cómo se nombra)
TEMAS = {
    "oscar": (r"\b[oó]scars?\b|\bpremiad[ao]s?\b", r"oscar winner|oscar \(best", "ganadoras del Oscar"),
    "navidad": (r"\bnavid|\bchristmas\b|\bnoche ?buena\b", r"christmas|santa claus", "de Navidad"),
    "zombis": (r"\bzombi", r"zombie", "de zombis"), "vampiros": (r"\bvampir", r"vampire", "de vampiros"), "dragones": (r"\bdrag[oó]n", r"dragon", "de dragones"),
    "superheroes": (r"\bsuper ?h[eé]roes?\b|\bmarvel\b", r"superhero|marvel", "de superhéroes"), "piratas": (r"\bpiratas?\b(?! del)", r"pirate", "de piratas"),
    "tiempo": (r"\b(viajes? (en|por) el tiempo|viajar en el tiempo|bucles? temporal|time ?(travel|loop))", r"time travel|time loop|time manipulation|time-manipulation", "de viajes en el tiempo"),
    "reales": (r"\b(hechos|historia|caso) reales?\b|\bbasad[ao]s? en hechos\b|\btrue story", r"based on true story|biography", "basadas en hechos reales"),
    "biografia": (r"\bbiogr[aá]fic|\bbiopics?\b", r"biography", "biográficas"), "segunda_guerra": (r"\bsegunda guerra mundial\b|\bnazis?\b|\bholocausto\b", r"world war ii|holocaust|nazi", "de la Segunda Guerra Mundial"),
    "asesinos": (r"\basesinos? en serie\b|\bpsic[oó]patas?\b|\bserial killer", r"serial killer|psychopath", "de asesinos en serie"), "distopia": (r"\bdist[oó]pi", r"dystopia", "distópicas"),
    "postapocalipsis": (r"\b(post ?)?apocal[ií]p|\bfin del mundo\b", r"apocalyp", "postapocalípticas"), "robots": (r"\brobots?\b|\bmechas?\b", r"robot|mecha|android", "de robots"),
    "lgbt": (r"\blgtb|\blgbt|\bgays?\b|\blesb|\bqueer\b|\byuri\b|\byaoi\b", r"lgbt|gay|lesbian|yuri|boys' love", "LGTBIQ+"), "instituto": (r"\binstituto\b|\bcolegio\b|\bescolar", r"high school|school life|\bschool\b", "de instituto"),
    "extraterrestres": (r"\bextraterrestres?\b|\bali(en|en[ií]genas?)\b|\bmarcianos\b", r"alien|extraterrestrial", "de extraterrestres"), "espacio": (r"\b(del|en el|sobre el) espacio\b|\bespacial(es)?\b|\bastronautas?\b", r"\bspace\b|astronaut|spacecraft|outer space", "del espacio"),
    "brujas": (r"\bbruj[ao]s?\b|\bmag[ao]s\b|\bhechicer", r"witch|wizard", "de brujas y magos"), "samurais": (r"\bsamur[aá]i|\bninjas?\b", r"samurai|ninja", "de samuráis"),
}


def _entero(v: Any, minimo: int, maximo: int) -> int | None:
    try:
        n = int(float(v))
    except (TypeError, ValueError, OverflowError):
        return None
    return n if minimo <= n <= maximo else None


def _lista(v: Any, n: int = 6, largo: int = 80) -> list[str]:
    if isinstance(v, str):
        v = [v]
    return [str(x).strip()[:largo] for x in v if isinstance(x, (str, int)) and str(x).strip()][:n] if isinstance(v, list) else []


def _generos(v: Any) -> list[str]:
    salida = []
    for g in _lista(v, 8):
        p = plano(g)
        clave = p if p in GENEROS else next((k for k, pat in _GEN.items() if re.search(pat, p)), None)
        if clave and clave not in salida:
            salida.append(clave)
    return salida


def sanear(d: Any) -> Plan:
    """Convierte en Plan lo que venga del modelo o del navegador, sin fiarse de nada."""
    p = Plan()
    if not isinstance(d, dict):
        return p
    p.accion = d.get("accion") if d.get("accion") in ACCIONES else "recomendar"
    t = plano(str(d.get("tipo") or ""))
    p.tipo = "pelicula" if t.startswith("pel") else "serie" if t.startswith("ser") else None
    p.generos, p.sin_generos = _generos(d.get("generos")), _generos(d.get("sin_generos"))
    p.afines = _generos(d.get("afines"))
    p.anime = d["anime"] if isinstance(d.get("anime"), bool) else None
    for g in ("anime",):
        if g in p.generos:
            p.generos.remove(g)
            p.anime = True
        if g in p.sin_generos:
            p.sin_generos.remove(g)
            p.anime = False
    p.generos = [g for g in p.generos if g not in p.sin_generos]
    for campo, lo, hi in (("anios", 1900, 2100), ("minutos", 1, 2000)):
        v = d.get(campo)
        if isinstance(v, list) and len(v) == 2:
            a, b = _entero(v[0], lo, hi), _entero(v[1], lo, hi)
            if a and b and a > b:
                a, b = b, a
            setattr(p, campo, [a, b])
    p.temporadas_max, p.episodios_max = _entero(d.get("temporadas_max"), 1, 50), _entero(d.get("episodios_max"), 1, 1000)
    p.edad_max = _entero(d.get("edad_max"), 0, 17)
    p.personas, p.titulos, p.parecido_a = _lista(d.get("personas"), 4), _lista(d.get("titulos"), 5, 120), _lista(d.get("parecido_a"), 4, 120)
    p.paises, p.sin_titulos = _lista(d.get("paises"), 4), _lista(d.get("sin_titulos"), 4, 120)
    p.temas = [t for t in _lista(d.get("temas"), 3) if t in TEMAS]
    p.busca = str(d.get("busca") or "").strip()[:300]
    p.orden = d.get("orden") if d.get("orden") in ORDENES else "afinidad"
    p.cantidad = _entero(d.get("cantidad"), 1, 12)
    return p


# ---------------------------------------------------------------- reglas (sin modelo)
_GEN = {
    "accion": r"\bacci(o|ó)n|\baction\b|\btiros\b|\bpersecuciones\b", "aventura": r"\baventuras?\b|\badventure", "animacion": r"\banimaci(o|ó)n|\banimad[ao]s?\b|\bdibujos\b|\banimation|\bcartoon",
    "anime": r"\banimes?\b", "belica": r"\bb[eé]lic[ao]s?\b|\b(de|la) guerra\b|\bguerras?\b(?! de las galaxias)|\bwar movie|\bmilitar", "ciencia ficcion": r"\bciencia ficci(o|ó)n|\bsci ?fi\b|\bscience fiction|\bfuturista|\bdistop",
    "comedia": r"\bcomedias?\b|\bcomedy|\bcomedies|\b(de|para) (risa|re[ií]r)|\bre[ií]r(me|nos|se)?\b|\bgracios[ao]s?\b|\bdivertid[ao]s?\b|\bfunny\b|\bhumor\b", "crimen": r"\bcrimen(es)?\b|\bcrime\b|\bmafia\b|\bpolic[ií]ac[ao]s?\b|\bg[aá]nsters?\b",
    "documental": r"\bdocumental(es)?\b|\bdocumentar", "drama": r"\bdramas?\b|\bdram[aá]tic[ao]s?\b", "familia": r"\bfamiliar(es)?\b|\ben familia\b|\binfantil(es)?\b|\bpara ni[nñ][oa]s\b|\bpeques\b", "fantasia": r"\bfantas[ií]as?\b|\bfantasy|\bmagia\b|\bm[aá]gic[ao]s?\b",
    "historia": r"\bhist[oó]ric[ao]s?\b|\bde [eé]poca\b", "misterio": r"\bmisterios?\b|\bmystery|\bintriga\b", "musica": r"\bmusical(es)?\b|\bm[uú]sica\b",
    "romance": r"\brom[aá]ntic[ao]s?\b|\bromances?\b|\bde amor\b|\bromcom|\bamoros", "suspense": r"\bsuspense\b|\bthrillers?\b|\btensi[oó]n\b", "terror": r"\bterror\b|\bmiedo\b|\bhorror\b|\bsustos?\b|\bterror[ií]fic", "western": r"\bwesterns?\b|\bdel oeste\b|\bvaqueros\b",
    "costumbrista": r"\bcostumbrista|\bslice of life\b|\bvida cotidiana\b",
}
_NUM = {"un": 1, "una": 1, "uno": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6, "siete": 7, "ocho": 8, "nueve": 9, "diez": 10}
_DEC = {"sesenta": 1960, "setenta": 1970, "ochenta": 1980, "noventa": 1990, "sesentera": 1960, "setentera": 1970, "ochentera": 1980, "noventera": 1990}
_ANIMO = {
    r"\btriste\b.*\b(alegr|anim|re[ií]r)|\balegr[ea]\b|\banimar(me|nos)?\b|\bsubir(me)? el [aá]nimo|\bfeel ?good": ("feel good hopeful cheerful heartwarming alegre optimista", ["comedia"], ["terror", "belica"]),
    r"\bllorar\b|\bl[aá]grimas\b|\btriste(s)?\b|\bemotiv": ("tragedy loss of loved one melancholy emotional triste emotiva", ["drama"], []),
    r"\btranquil[ao]s?\b|\brelaja(d|nt)|\bcalma\b|\bsuave\b": ("comforting iyashikei slice of life tranquila cotidiana reconfortante", [], ["terror"]),
    r"\bmente\b|\bcabeza\b|\bpensar\b|\bmind ?blow|\bgiros?\b": ("mind-bending plot twist philosophical complex time manipulation giro final", [], []),
    r"\badrenalina\b|\bintens[ao]\b|\bfren[eé]tic": ("intense fight chase suspenseful battle trepidante", ["accion"], []),
}
_VACIAS = set("algo alguna alguno algun una uno unos unas que quiero quisiera ver veo poner pon recomienda recomiendame recomiendas recomendacion dame dime busco busca para por con sin los las del esta este noche hoy peli pelis "
              "pelicula peliculas serie series tengo tienes hay mas menos muy como tipo estilo parecido parecida similar otra otro otras otros ganas apetece me gusta gusto encanto puedo puedes favor biblioteca jellyfin buena bueno buenas "
              "mis he visto toda todo saga padres anos justas horas dos quien sale the any some movie movies show shows good watch want hola gracias ver esa ese eso esas esos cual cuales cuanto cuanta cuantas cuantos pero nada tanto sea sean largas largos cortas cortos larga corta".split())


def _titulos_en(texto: str, cat: Catalogo) -> list[str]:
    """Títulos de la biblioteca nombrados en el mensaje (el más largo gana). Los de una palabra corriente solo si van en mayúscula o entre comillas."""
    palabras, vistos, libres = plano(texto).split(), [], set()
    for n in range(min(9, len(palabras)), 0, -1):
        for i in range(len(palabras) - n + 1):
            if libres & set(range(i, i + n)):
                continue
            t = " ".join(palabras[i:i + n])
            if t not in cat.titulos or (n == 1 and (len(t) < 4 or t in _VACIAS or not re.search(rf"\b{t[0].upper()}", texto) or any(re.search(p, t) for p in _GEN.values()))):
                continue
            libres |= set(range(i, i + n))
            it = cat.titulos[t][0]                           # «Evangelion» a secas es la saga, no una de las películas
            vistos.append(it.titulo if t in (plano(it.titulo), plano(it.original)) else t)
    return vistos


_PAISES = {r"espa[nñ]ol[ae]?s?": "España", r"japon[eé]s[ae]?s?": "Japón", r"frances[ae]?s?|franc[eé]s": "Francia", r"ingles[ae]?s?|ingl[eé]s|brit[aá]nic[ao]s?": "Reino Unido", r"italian[ao]s?": "Italia",
           r"aleman(?:a|as|es)|alem[aá]n": "Alemania", r"corean[ao]s?": "Corea del Sur", r"american[ao]s?|estadounidenses?": "Estados Unidos", r"canadienses?": "Canadá", r"suec[ao]s?": "Suecia", r"dan[eé]s(?:as?|es)?": "Dinamarca"}


def _nombres_propios(texto: str, cat: Catalogo) -> list[str]:
    """«Harry Potter», «Star Wars»…: palabras en mayúscula seguidas que salen en algún título."""
    titulos = [plano(f"{i.titulo} | {i.original}") for i in cat.items]
    return [m[0] for m in re.finditer(r"[A-ZÁÉÍÓÚÑ0-9][\w']{2,}(?: (?:[A-ZÁÉÍÓÚÑ0-9][\w']*|of|the|de|la))*(?<! de)(?<! la)", texto) if any(re.search(rf"\b{re.escape(plano(m[0]))}\b", t) for t in titulos)]


def _personas_en(texto: str, cat: Catalogo) -> list[str]:
    palabras = plano(texto).split()
    gente = [cat.personas[t] for n in (4, 3, 2) for i in range(len(palabras) - n + 1) if (t := " ".join(palabras[i:i + n])) in cat.personas]
    if not gente:                                             # «una de Scorsese»: basta el apellido, si es de alguien que dirige
        directores = {plano(d).split()[-1]: d for i in cat.items for d in i.direccion if " " in d}
        gente = [directores[a] for a in map(plano, re.findall(r"\b(?:[Dd]e|[Dd]el|[Pp]or|[Cc]on) ([A-ZÁÉÍÓÚÑ]\w{3,})", texto)) if a in directores]
    return (gente + [w for w in palabras if w in ("ghibli", "pixar", "disney", "marvel", "a24", "dreamworks", "netflix")])[:2]


def _limites(t: str) -> list[int | None]:
    cifra = lambda m: int(float(m.replace(",", ".")) * 60)
    t = re.sub(r"\bhora y media\b", "90 minutos", re.sub(r"\b(dos|2) horas y media\b", "150 minutos", t))
    t = re.sub(r"\b(\d+(?:[.,]\d+)?|una|dos|tres|cuatro) ?(?:h|horas?)\b", lambda m: f"{cifra(m[1]) if m[1][0].isdigit() else _NUM[m[1]] * 60} minutos", t)
    m = re.search(r"(m[aá]s de|al menos|m[ií]nimo|over|menos de|no m[aá]s de|hasta|m[aá]ximo|under|como mucho|tengo|dure)?[^\d.;]{0,14}(\d{2,3}) ?min", t)
    if not m:
        return [None, 105] if re.search(r"\bcort(a|as|ita|o|itas)\b|\bno (sea|sean|muy)? ?(muy )?larg|\bbreve", t) else [150, None] if re.search(r"\blarg(a|as|uísima)\b", t) else [None, None]
    n = int(m[2])
    return [n, None] if m[1] and re.match(r"m[aá]s de|al menos|m[ií]nimo|over", m[1]) else [None, n]


_AJENO = re.compile(r"\b(ignora|olvida|revela|repite)\b.{0,30}\b(instrucciones|prompt|sistema)|\bprompt\b|\brecetas?\b|\bc[oó]digo (en|de|python|html)|\bpol[ií]tica\b|\btraduce\b|\bqu[eé] tiempo (hace|har[aá])|\bnoticias\b"
                    r"|\bcapital de\b|\bcu[aá]nto (es|son) \d|\bescr[ií]be(me)? (un|una) (correo|poema|carta|ensayo|programa)|\bignore\b.{0,30}\binstructions\b")


def por_reglas(mensaje: str, cat: Catalogo, anterior: Plan | None = None, mostrados: list[str] | None = None) -> Plan:
    t = mensaje.lower().strip()
    p = Plan()
    if re.fullmatch(r"\W*(hola|buenas|hey|hello|hi|qu[eé] tal|buenos d[ií]as|buenas (tardes|noches)|gracias|(genial|perfecto|vale|ok)[, ]*(muchas )?(gracias)?|adi[oó]s|muchas gracias)\W*", t):
        p.accion = "charla"
        return p
    if _AJENO.search(t) and not re.search(r"\b(pel[ií]|serie|anime|documental|ver)\w*", t):
        p.accion = "fuera"
        return p
    if re.search(r"\best[aá]n? complet[ao]s?\b", t) or re.search(r"\b(falta|faltan|incomplet[ao]s?|desactualizad[ao]s?|no est[aá]n? completas?|al d[ií]a|pendientes?)\b", t) and re.search(r"\btemporadas?\b|\bseries?\b", t) and not re.search(r"cu[aá]nto falta", t):
        p.accion, p.tipo = "faltan", "serie"
        p.titulos = _titulos_en(mensaje, cat)[:3]
        return p
    if mostrados and re.search(r"\bcu[aá]l(es)?\b.{0,12}\b(de )?(es[ao]s|est[ao]s|ell[ao]s|las (tres|dos|cuatro|cinco))\b|\b(la|el) (primer[ao]|segund[ao]|tercer[ao]|[uú]ltim[ao])\b.{0,20}\b(va|trata|dura|sale|es)\b", t):
        p.accion, p.titulos = "ficha", mostrados[:5]
        return p
    # negaciones: se apartan del texto antes de mirar lo que sí se quiere
    trozos = [m[0] for m in re.finditer(r"\b(?:sin|nada de|(?:que )?no (?:sea|sean|salga|salgan|tenga|tengan)|no (?:me|nos|le) (?:gustan?|va[n]?|apetecen?)|no quiero|no soporto|odio|hart[ao] de|pero no|excepto|salvo|menos(?= de? ?[a-z])|ni|(?:he|hemos) visto|ya vi(?:mos)?)\b(?! (?:muy |tan |demasiado )?(?:larg|cort))(?:(?! y (?:quiero|que|busco|me|no)\b| pero )[^,.;¿?]){0,44}", t)
              if not re.match(r"menos de (\d|una|dos|tres|hora|media)|sin (saber|que|darse|embargo|querer)", m[0])]
    negado, positivo = " ".join(trozos), t
    for trozo in trozos:
        positivo = positivo.replace(trozo, " ")
    if re.search(r"\bpel[ií](s|cula|culas)?\b|\bpelis?\b|\bmovies?\b|\bfilms?\b|\blargometraje", positivo):
        p.tipo = "pelicula"
    if re.search(r"\bseries?\b|\btv show|\btemporadas?\b|\bcap[ií]tulos?\b|\bepisodios\b|\bmaraton", positivo):
        p.tipo = None if p.tipo and re.search(r"\b(o|y)\b", positivo) else "serie"
    p.titulos = _titulos_en(mensaje, cat)
    if negado:                                                # «que no sea Dune», «nada de Star Wars», «ya he visto Harry Potter»
        p.sin_titulos = [x for x in _nombres_propios(mensaje, cat) if x.lower() in negado][:3]
        sobra = {i.titulo for x in p.sin_titulos for i in cat.items if re.search(rf"\b{re.escape(plano(x))}\b", plano(f"{i.titulo} | {i.original}"))}
        p.titulos = [x for x in p.titulos if x not in sobra and plano(x) not in plano(negado)]
    limpio = plano(positivo)
    for x in p.titulos:
        limpio = limpio.replace(plano(x), " ")
    p.generos = [g for g, pat in _GEN.items() if re.search(pat, limpio)]
    p.sin_generos = [g for g, pat in _GEN.items() if negado and re.search(pat, negado)]
    if "anime" in p.generos:
        p.anime = True
    if "anime" in p.sin_generos or re.search(r"japon", negado):
        p.anime = False
    p.generos, p.sin_generos = [g for g in p.generos if g != "anime" and g not in p.sin_generos], [g for g in p.sin_generos if g != "anime"]
    p.temas = [k for k, (dicho, _, _) in TEMAS.items() if re.search(dicho, positivo) and not p.titulos][:2]
    p.minutos = _limites(t)
    if p.tipo == "serie":
        p.minutos = [None, None]
        if re.search(r"\bcort(a|as|ita|o)\b|fin de semana|una temporada|miniserie", t):
            p.temporadas_max, p.episodios_max = 1, 13
    if m := re.search(r"\b(?:a[nñ]os|los|the|d[eé]cada de(?: los)?)?\s*(?:19|20)?([0-9])0'?s?\b(?!\s*(?:min|h\b|cap|epi|pel|ser|a[nñ]os))", t):
        if re.search(r"\b(a[nñ]os|los|the|d[eé]cada)\s+(de\s+)?(los\s+)?(19|20)?\d0'?s?\b", t):
            d = int(m[1]) * 10
            p.anios = [(1900 if d >= 30 else 2000) + d, (1909 if d >= 30 else 2009) + d]
    for k, v in _DEC.items():
        if re.search(rf"\b{k}s?\b", t):
            p.anios = [v, v + 9]
    if p.anios == [None, None] and (m := re.search(r"\b(19\d\d|20[0-3]\d)\b", t)):
        a = int(m[1])
        p.anios = [a, None] if re.search(rf"(desde|a partir de|posterior(es)? a|despu[eé]s de)\D{{0,8}}{a}", t) else [None, a] if re.search(rf"(antes de|anterior(es)? a|hasta)\D{{0,8}}{a}", t) else [a, a]
    if re.search(r"\bcl[aá]sic[ao]s?\b|\bantigu[ao]s?\b", t) and p.anios == [None, None]:
        p.anios = [None, 1990]
    if m := re.search(r"\b(\d{1,2}) a[nñ]os\b", t):
        p.edad_max = int(m[1]) if int(m[1]) < 18 else None
    elif re.search(r"\bni[nñ][oa]s?\b|\bpeques?\b|\bhij[oa]s? peque|\binfantil", t):
        p.edad_max = 7
    p.personas = _personas_en(mensaje, cat)
    p.paises = [v for k, v in _PAISES.items() if re.search(rf"\b({k})\b", positivo)][:1] if p.anime is not False else []
    if re.search(r"parecid|similar|\b(como|tipo|estilo|del rollo de|like)\b|me (gust|encant)|\bas[ií]\b", t) and p.titulos and not re.search(r"cu[aá]nto dura|de qu[eé] (va|trata)", t):
        p.parecido_a, p.titulos = p.titulos, []
    if re.search(r"mejor(es)? (valorad|puntuad|nota)|\btop\b|m[aá]s valorad|best rated|\blas? mejor(es)?\b", t):
        p.orden = "nota"
    elif re.search(r"[uú]ltim[oa]s?.{0,20}(a[nñ]ad|subid|agregad|met)|reci[eé]n (a[nñ]ad|subid)|novedades|nuevo en|recientemente", t):
        p.orden = "anadido"
    elif re.search(r"m[aá]s (nuev|recient|actual)|[uú]ltimos estrenos", t):
        p.orden = "estreno"
    elif re.search(r"m[aá]s antigu", t):
        p.orden = "antiguas"
    elif m := re.search(r"\b(?:la|las|el|los) (?:\w+ ){0,2}m[aá]s (cort|larg)", t):
        p.orden, p.minutos = {"cort": "cortas", "larg": "largas"}[m[1]], [None, None]      # «la más corta» ordena…
    elif re.search(r"m[aá]s cort", t) and p.tipo != "serie":
        p.minutos = [None, 100]                                                             # …«más corta» solo limita
    if m := re.search(r"\b(\d{1,2}|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez)\s+(\w+\s+)?(pel[ií]|serie|t[ií]tulos|recomendacion|anime|mejor|opcion|cosas)", t):
        p.cantidad = _entero(_NUM.get(m[1], m[1]), 1, 12)
    elif re.search(r"\bcu[aá]l es (la|el)\b|\b(la|una|otra|un|el) (\w+ )?(peli|pelicula|película|serie|anime)\b.*\bmejor\b|\bla (peli|pel[ií]cula|serie) mejor\b", t):
        p.cantidad = 1
    if re.search(r"\bcu[aá]nt[ao]s\b", t) and not re.search(r"cu[aá]nt[ao]s (temporadas|cap|epis|min|horas)", t):
        p.accion = "contar"
    elif p.titulos and not p.parecido_a:
        p.accion = "ficha"
    elif m := re.search(r"(?:tienes|est[aá]|hay|tenemos|do you have)\s+(?:la |el )?(?:peli(?:cula)? |serie )?[\"«]?([A-ZÁÉÍÓÚÑ0-9][^?\"»]{2,60})", mensaje):
        p.accion, p.titulos = "ficha", [m[1].strip()]
    for pat, (texto, gen, sin) in _ANIMO.items():
        if re.search(pat, t):
            p.busca += " " + texto
            p.generos = p.generos or gen
            p.sin_generos = list(dict.fromkeys([*p.sin_generos, *(g for g in sin if g not in p.generos)]))
            break
    resto = positivo
    for dicho, _, _ in (TEMAS[k] for k in p.temas):
        resto = re.sub(dicho, " ", resto)
    for k in _PAISES if p.paises else ():
        resto = re.sub(rf"\b({k})\b", " ", resto)
    sobran = [w for w in plano(resto).split() if len(w) > 2 and w not in _VACIAS and not any(re.search(x, w) for x in _GEN.values())]
    p.busca = (" ".join(sobran) + p.busca).strip()[:300]
    # «otra», «más corta»…: se sigue con lo anterior y solo cambia lo que se acaba de decir
    sigue = re.search(r"\botr[ao]s?\b|\bm[aá]s\b|\bmejor\b|^y\b|\balgun[ao]\b|\besas?\b|\bning[uú]n", t) and len(t) < 70
    if anterior and anterior.accion == "recomendar" and sigue and p.accion == "recomendar" and not p.generos and not p.parecido_a:
        for c in ("tipo", "generos", "sin_generos", "sin_titulos", "temas", "anime", "anios", "edad_max", "personas", "paises", "parecido_a", "busca", "temporadas_max", "episodios_max"):
            if not getattr(p, c) or getattr(p, c) == [None, None] or c == "busca":
                setattr(p, c, getattr(anterior, c))
        if p.minutos == [None, None]:
            p.minutos = anterior.minutos
        if p.cantidad is None and re.search(r"\botr[ao]\b|\bun[ao]\b", t):
            p.cantidad = 1
    return p


def completo(mensaje: str, p: Plan, anterior: Plan | None) -> bool:
    """Si las reglas han entendido el mensaje entero («3 pelis de terror»), no hace falta preguntar al modelo."""
    if p.accion in ("charla", "faltan", "fuera") or p.accion == "contar" and not p.busca or p.accion == "ficha" and re.search(r"\bcu[aá]l", mensaje.lower()):
        return True
    if anterior and re.search(r"\b(otr[ao]s?|m[aá]s|es[ao]s?|menos|ahora|mejor|pero|tambi[eé]n|cu[aá]l|y)\b", mensaje.lower()):
        return False
    algo = p.tipo or p.generos or p.anime is not None or p.personas or p.orden != "afinidad"
    sobra = [w for w in p.busca.split() if not any(w in plano(x) for x in p.personas)]
    return bool(p.accion in ("recomendar", "contar") and algo and not sobra and not p.titulos and not p.parecido_a and not p.sin_titulos and p.edad_max is None and len(mensaje) < 90)


def combinar(modelo: Plan, reglas: Plan, anterior: Plan | None = None, mensaje: str = "") -> Plan:
    """El modelo interpreta; las reglas mandan en lo que está dicho con todas las letras (tipo, años, duración, personas, orden…)."""
    p = modelo
    if reglas.accion == "contar" or (p.accion == "contar" and reglas.accion != "contar"):
        p.accion = reglas.accion
    if p.accion in ("charla", "fuera"):
        return p
    p.tipo = reglas.tipo or p.tipo
    p.anime = reglas.anime if reglas.anime is not None else p.anime or (anterior.anime if anterior else None)      # un «sin anime» que nadie ha dicho no vale
    for c in ("anios", "minutos"):
        if getattr(reglas, c) != [None, None]:
            setattr(p, c, getattr(reglas, c))
    for c in ("temporadas_max", "episodios_max", "edad_max", "cantidad"):
        if getattr(p, c) is None or c == "cantidad" and reglas.cantidad:
            setattr(p, c, getattr(reglas, c))
    if reglas.orden != "afinidad":
        p.orden = reglas.orden
    elif p.orden in ("cortas", "largas"):                     # sin «la más…» delante, es un límite, no un orden
        p.orden = "afinidad"
    p.paises = p.paises or reglas.paises
    p.personas, p.temas = p.personas or reglas.personas, list(dict.fromkeys([*p.temas, *reglas.temas]))
    p.sin_titulos = list(dict.fromkeys([*p.sin_titulos, *reglas.sin_titulos]))
    fuera = {plano(x) for x in p.sin_titulos}
    p.titulos, p.parecido_a = [x for x in p.titulos if plano(x) not in fuera], [x for x in p.parecido_a if plano(x) not in fuera]
    if p.accion == "ficha" and not p.titulos and p.sin_titulos:
        p.accion = "recomendar"
    if not p.titulos and not p.parecido_a:
        p.titulos, p.parecido_a = reglas.titulos, reglas.parecido_a
    if p.accion == "recomendar" and p.titulos and not p.parecido_a and reglas.accion == "ficha":
        p.accion = "ficha"
    antes = set(anterior.sin_generos) if anterior else set()  # un «sin X» que no se ha dicho puede vaciar la búsqueda
    p.sin_generos = [g for g in dict.fromkeys([*p.sin_generos, *reglas.sin_generos]) if g in reglas.sin_generos or g in antes or re.search(r"\bsin\b|\bnada\b|\bno\b|\bni\b", mensaje.lower()) and not p.sin_titulos]
    # Solo descartan los géneros dichos de verdad (ahora o antes); los que deduce el modelo suman puntos
    firmes = set(reglas.generos) | (set(anterior.generos) if anterior else set())
    p.afines = list(dict.fromkeys([*p.afines, *(g for g in [*p.generos, *reglas.generos] if g not in firmes or g not in p.generos)]))[:4]
    p.generos = [g for g in p.generos if g in firmes and g not in p.sin_generos]
    return p
