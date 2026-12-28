import { useEffect, useRef, type CSSProperties } from "react";

import type { Ficha } from "../api";
import type { Turno as T } from "../charla";
import { Estrella, Hecho, Ojo, Play } from "./Iconos";
import { duracion, fondoMovil, mini, nota, tono } from "./util";

interface Acciones {
  vistas: string[];
  alMarcar: (id: string) => void;
  alAbrir: (f: Ficha) => void;
  alEnviar: (mensaje: string, base?: string) => void;
}

function Meta({ f, nombre }: { f: Ficha; nombre?: boolean }) {
  const n = nota(f.nota);
  return (
    <p className="meta">
      {nombre ? <b>{f.titulo}</b> : null}
      {[f.tipo === "serie" ? "Serie" : null, f.anio, duracion(f), f.generos.slice(0, 2).join(" y ") || null].filter(Boolean).map((x) => (
        <span key={String(x)}>{x}</span>
      ))}
      {n ? (
        <span className="nota">
          <Estrella />
          <span className="solo-lector">Nota: </span>
          {n}
        </span>
      ) : null}
    </p>
  );
}

function Vista({ f, vistas, alMarcar }: { f: Ficha } & Pick<Acciones, "vistas" | "alMarcar">) {
  const si = vistas.includes(f.id);
  return (
    <button type="button" className={`redondo${si ? " esta" : ""}`} aria-pressed={si} onClick={() => alMarcar(f.id)} title={si ? "Vista: no te la volveré a recomendar" : "Ya la he visto"}>
      {si ? <Hecho /> : <Ojo />}
      <span className="solo-lector">Ya la he visto: {f.titulo}</span>
    </button>
  );
}

/** La primera elección, a lo grande: su fondo, su logotipo y el porqué. */
function Destacada({ f, motivo, ...a }: { f: Ficha; motivo?: string } & Acciones) {
  return (
    <article className="destacada" style={{ backgroundColor: f.color ?? undefined }}>
      {f.fondo ? (
        <img className="destacada-fondo" src={f.fondo} srcSet={`${fondoMovil(f.fondo)} 720w, ${f.fondo} 1280w`} sizes="(max-width: 1080px) 100vw, 1080px" alt="" width="1280" height="720" decoding="async" />
      ) : null}
      <div className="destacada-texto">
        <h3>
          <button type="button" onClick={() => a.alAbrir(f)}>
            {f.logo ? <img src={f.logo} alt={f.titulo} decoding="async" /> : f.titulo}
          </button>
        </h3>
        {/* el logotipo puede venir en otro idioma: el nombre de la biblioteca va siempre */}
        <Meta f={f} nombre={Boolean(f.logo)} />
        {motivo ? <p className="motivo">{motivo}</p> : null}
        <div className="botones">
          <a className="boton es-lleno" href={f.enlace} target="_blank" rel="noopener">
            <Play />
            Ver ahora
          </a>
          <button type="button" className="boton" onClick={() => a.alEnviar(`Más como ${f.titulo}`, f.id)}>
            Más como esta
          </button>
          <Vista f={f} vistas={a.vistas} alMarcar={a.alMarcar} />
        </div>
      </div>
    </article>
  );
}

function Tarjeta({ f, motivo, ...a }: { f: Ficha; motivo?: string } & Acciones) {
  return (
    <article className="tarjeta">
      <button type="button" className="tarjeta-cartel" style={{ background: f.color ?? undefined }} onClick={() => a.alAbrir(f)} tabIndex={-1} aria-hidden="true">
        {f.cartel ? <img src={f.cartel} alt="" width="360" height="540" loading="lazy" decoding="async" /> : null}
      </button>
      <div>
        <h3>
          <button type="button" onClick={() => a.alAbrir(f)}>
            {f.titulo}
          </button>
        </h3>
        <Meta f={f} />
        {motivo ? <p className="motivo">{motivo}</p> : null}
        <div className="botones">
          <a className="redondo es-play" href={f.enlace} target="_blank" rel="noopener" title="Ver ahora">
            <Play />
            <span className="solo-lector">Ver ahora: {f.titulo}</span>
          </a>
          <Vista f={f} vistas={a.vistas} alMarcar={a.alMarcar} />
        </div>
      </div>
    </article>
  );
}

/** Mientras se busca: una baraja con carteles de verdad. */
function Baraja({ carteles }: { carteles: Ficha[] }) {
  return (
    <div className="baraja" role="status">
      <span className="baraja-mazo" aria-hidden="true">
        {carteles.slice(0, 3).map((f) => (
          <i key={f.id} style={{ backgroundColor: f.color ?? undefined, backgroundImage: `url("${mini(f.cartel)}")` }} />
        ))}
      </span>
      Buscando en la biblioteca
    </div>
  );
}

function seguir(t: T): { texto: string; base?: string }[] {
  const p = t.plan;
  const primera = t.fichas[0];
  if (!p || !primera) return [];
  if (p.accion === "faltan") return [];
  if (p.accion === "ficha") return [{ texto: `Más como ${primera.titulo}`, base: primera.id }];
  return [
    { texto: "Enséñame otras" },
    ...(!p.minutos && p.tipo !== "serie" ? [{ texto: "Más cortas" }] : []),
    ...(p.tipo === "pelicula" ? [{ texto: "¿Y alguna serie así?" }] : p.tipo === "serie" ? [{ texto: "¿Y alguna película así?" }] : []),
    ...(p.anime === undefined ? [{ texto: "Pero sin anime" }] : []),
  ].slice(0, 4);
}

interface Props extends Acciones {
  turno: T;
  ultimo: boolean;
  ocupado: boolean;
  carteles: Ficha[];
  alReintentar: () => void;
}

export function Turno({ turno: t, ultimo, ocupado, carteles, alReintentar, ...a }: Props) {
  const caja = useRef<HTMLElement>(null);
  const recien = useRef(t.estado === "pensando");
  useEffect(() => {
    // la pregunta nueva sube arriba y la respuesta crece debajo: nadie persigue el texto
    if (recien.current) caja.current?.scrollIntoView({ block: "start", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
  }, []);

  const conMotivo = Object.keys(t.motivos).length > 0;
  const compacto = t.fichas.length > 2 && !conMotivo && t.plan?.accion === "ficha"; // una saga entera: en fila y por orden
  const [primera, ...resto] = t.fichas;
  return (
    <section className={`turno${ultimo ? " es-ultimo" : ""}`} ref={caja} style={{ "--tono": primera ? tono(primera.color) : "transparent" } as CSSProperties} aria-busy={t.estado === "pensando" || t.estado === "escribiendo"}>
      <h2 className={t.pregunta.length > 60 ? "es-larga" : undefined}>{t.pregunta}</h2>
      {t.estado === "pensando" && !t.texto ? <Baraja carteles={carteles} /> : null}
      <div aria-live="polite" aria-atomic="false">
        {t.texto.trim() ? (
          <div className="respuesta">
            {t.texto
              .trim()
              .split(/\n+/)
              .map((x, i) => (
                <p key={i}>{x}</p>
              ))}
          </div>
        ) : null}
        {compacto ? (
          <ol className="saga">
            {t.fichas.map((f) => (
              <li key={f.id}>
                <button type="button" onClick={() => a.alAbrir(f)}>
                  <img src={f.cartel ?? undefined} alt="" width="360" height="540" loading="lazy" style={{ background: f.color ?? undefined }} />
                  <b>{f.titulo}</b>
                  <small>{[f.anio, duracion(f)].filter(Boolean).join(" · ")}</small>
                </button>
              </li>
            ))}
          </ol>
        ) : primera ? (
          <>
            <Destacada key={primera.id} f={primera} motivo={t.motivos[primera.id]} {...a} />
            {resto.length ? (
              <div className="tarjetas">
                {resto.map((f) => (
                  <Tarjeta key={f.id} f={f} motivo={t.motivos[f.id]} {...a} />
                ))}
              </div>
            ) : null}
          </>
        ) : null}
      </div>
      {t.sinIa ? <p className="sin-ia">La IA no contesta ahora mismo. Esto lo he elegido solo con los datos de la biblioteca.</p> : null}
      {t.estado === "error" ? (
        <div className="fallo" role="alert">
          <p>{t.error}</p>
          {ultimo ? (
            <button type="button" className="boton" onClick={alReintentar}>
              Probar otra vez
            </button>
          ) : null}
        </div>
      ) : null}
      {ultimo && !ocupado && t.estado === "listo" ? (
        <ul className="ideas" aria-label="Para seguir">
          {seguir(t).map((s) => (
            <li key={s.texto}>
              <button type="button" className="ficha-idea" onClick={() => a.alEnviar(s.texto, s.base)}>
                {s.texto}
              </button>
            </li>
          ))}
        </ul>
      ) : null}
    </section>
  );
}
