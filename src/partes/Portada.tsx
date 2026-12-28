import { useEffect, useMemo, useRef, useState, type CSSProperties } from "react";

import type { Ficha, Inicio } from "../api";
import { Escribir } from "./Escribir";
import { ideas, mini, momento } from "./util";

interface Props {
  datos: Inicio | null;
  alEnviar: (mensaje: string) => void;
  alAbrir: (f: Ficha) => void;
}

/** Una fila de carteles sin fin. Se repite las veces que haga falta para llenar el ancho que haya, también si la ventana cambia de tamaño. */
function Cinta({ fichas, alReves, alAbrir }: { fichas: Ficha[]; alReves?: boolean; alAbrir: (f: Ficha) => void }) {
  const caja = useRef<HTMLDivElement>(null);
  const [copias, setCopias] = useState(2);
  useEffect(() => {
    const c = caja.current;
    if (!c) return undefined;
    const medir = () => {
      const tira = (c.firstElementChild as HTMLElement | null)?.offsetWidth;
      if (tira) setCopias(Math.ceil((c.parentElement?.clientWidth ?? 0) / tira) + 1); // una de más: la que entra mientras sale la primera
    };
    medir();
    const o = new ResizeObserver(medir);
    o.observe(c.parentElement!);
    return () => o.disconnect();
  }, [fichas]);
  return (
    <div className={`cinta${alReves ? " al-reves" : ""}`} ref={caja} style={{ "--copias": copias, animationDuration: `${fichas.length * (alReves ? 6.5 : 5.5)}s` } as CSSProperties}>
      {Array.from({ length: copias }, (_, copia) => (
        <div className="cinta-tira" key={copia} aria-hidden={copia > 0}>
          {fichas.map((f) => (
            <button key={f.id} type="button" className="cinta-cartel" tabIndex={copia ? -1 : 0} style={{ background: f.color ?? undefined }} onClick={() => alAbrir(f)} aria-label={`${f.titulo}: ver ficha`}>
              <img src={mini(f.cartel)} srcSet={`${mini(f.cartel)} 180w, ${f.cartel} 360w`} sizes="(max-width: 640px) 122px, clamp(150px, 7.4vw, 210px)" alt="" width="150" height="225" loading="lazy" decoding="async" draggable="false" />
            </button>
          ))}
        </div>
      ))}
    </div>
  );
}

export function Portada({ datos, alEnviar, alAbrir }: Props) {
  const sugerencias = useMemo(() => ideas(), []);
  const filas = useMemo(() => {
    const c = datos?.carteles ?? [];
    return [c.slice(0, Math.ceil(c.length / 2)), c.slice(Math.ceil(c.length / 2))];
  }, [datos]);
  return (
    <main className="portada">
      <div className="malla" aria-hidden="true">
        <i />
        <i />
        <i />
      </div>
      <div className="ancho portada-centro">
        <img className="pieza sube" src="/pieza.webp" alt="" width="472" height="515" />
        <h1 className="sube d1">
          ¿Qué vemos <span className="grad">{momento()}?</span>
        </h1>
        <p className="entrada sube d2">
          {datos ? (
            <>
              {datos.peliculas} películas y {datos.series} series, y me las sé todas.
              <br />
            </>
          ) : null}
          Pídeme por género, por ánimo, por el rato que tengas o por una escena que recuerdes.
        </p>
        <div className="sube d3">
          <Escribir grande ocupado={false} alEnviar={alEnviar} alParar={() => {}} />
        </div>
        <ul className="ideas sube d4" aria-label="Ideas para empezar">
          {sugerencias.map((s) => (
            <li key={s}>
              <button type="button" className="ficha-idea" onClick={() => alEnviar(s)}>
                {s}
              </button>
            </li>
          ))}
        </ul>
      </div>
      <section className={`mural${datos?.carteles.length ? " es-listo" : ""}`} aria-label="Algunos títulos de la biblioteca">
        {datos?.carteles.length ? (
          <div className="mural-plano">
            <Cinta fichas={filas[0]} alAbrir={alAbrir} />
            <Cinta fichas={filas[1]} alReves alAbrir={alAbrir} />
          </div>
        ) : null}
      </section>
    </main>
  );
}
