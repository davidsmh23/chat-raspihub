import { useMemo } from "react";

import type { Ficha, Inicio } from "../api";
import { Escribir } from "./Escribir";
import { ideas, mini, momento } from "./util";

interface Props {
  datos: Inicio | null;
  alEnviar: (mensaje: string) => void;
  alAbrir: (f: Ficha) => void;
}

function Cinta({ fichas, alReves, alAbrir }: { fichas: Ficha[]; alReves?: boolean; alAbrir: (f: Ficha) => void }) {
  return (
    <div className={`cinta${alReves ? " al-reves" : ""}`}>
      {[0, 1].map((copia) => (
        <div className="cinta-tira" key={copia} aria-hidden={copia === 1}>
          {fichas.map((f) => (
            <button key={f.id} type="button" className="cinta-cartel" tabIndex={copia ? -1 : 0} style={{ background: f.color ?? undefined }} onClick={() => alAbrir(f)} aria-label={`${f.titulo}: ver ficha`}>
              <img src={mini(f.cartel)} srcSet={`${mini(f.cartel)} 180w, ${f.cartel} 360w`} sizes="150px" alt="" width="150" height="225" decoding="async" draggable="false" />
            </button>
          ))}
        </div>
      ))}
    </div>
  );
}

export function Portada({ datos, alEnviar, alAbrir }: Props) {
  const sugerencias = useMemo(() => ideas(), []);
  // las justas para llenar cada cinta sin que se vea el final ni se repitan: más en una pantalla ancha, menos en el móvil
  const porCinta = useMemo(() => Math.max(7, Math.ceil((window.innerWidth * 1.16) / (window.innerWidth > 640 ? 166 : 134)) + 1), []);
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
            <Cinta fichas={datos.carteles.slice(0, porCinta)} alAbrir={alAbrir} />
            <Cinta fichas={datos.carteles.slice(porCinta, porCinta * 2)} alReves alAbrir={alAbrir} />
          </div>
        ) : null}
      </section>
    </main>
  );
}
