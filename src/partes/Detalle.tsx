import { useEffect, useRef, useState } from "react";

import { titulo, type Ficha, type FichaCompleta } from "../api";
import { Cerrar, Hecho, Ojo, Play } from "./Iconos";
import { duracion, fondoMovil, nota } from "./util";

interface Props {
  ficha: Ficha | null;
  vistas: string[];
  alCerrar: () => void;
  alMarcar: (id: string) => void;
  alEnviar: (mensaje: string, base?: string) => void;
}

const lista = new Intl.ListFormat("es", { type: "conjunction" });

export function Detalle({ ficha: f, vistas, alCerrar, alMarcar, alEnviar }: Props) {
  const dialogo = useRef<HTMLDialogElement>(null);
  const [c, setC] = useState<FichaCompleta | null>(null);

  useEffect(() => {
    if (!f) return undefined;
    let sigue = true;
    setC(null);
    dialogo.current?.showModal();
    titulo(f.id)
      .then((x) => sigue && setC(x))
      .catch(() => {});
    return () => {
      sigue = false;
    };
  }, [f]);

  if (!f) return null;
  const vista = vistas.includes(f.id);
  const cerrar = () => dialogo.current?.close();
  const datos: [string, string | null | undefined][] = [
    ["Título original", c?.original],
    [f.tipo === "serie" ? "Creada por" : "Dirección", c?.direccion.length ? lista.format(c.direccion) : null],
    ["Reparto", c?.reparto.length ? c.reparto.slice(0, 6).map((x) => x.nombre).join(", ") : null],
    ["País", c?.paises.length ? lista.format(c.paises.slice(0, 3)) : null],
    ["Crítica", c?.critica ? `${c.critica} % de reseñas positivas` : null],
    ["Edad", f.edad === null ? null : f.edad === 0 ? "Para todos los públicos" : `A partir de ${f.edad} años`],
  ];
  return (
    <dialog
      ref={dialogo}
      className="detalle"
      aria-label={f.titulo}
      onClose={alCerrar}
      onClick={(e) => {
        if (e.target === dialogo.current) cerrar();
      }}
    >
      <div className="detalle-caja">
        <div className="detalle-cabeza" style={{ backgroundColor: f.color ?? undefined }}>
          {f.fondo ? <img className="detalle-fondo" src={f.fondo} srcSet={`${fondoMovil(f.fondo)} 720w, ${f.fondo} 1280w`} sizes="(max-width: 760px) 100vw, 760px" alt="" width="1280" height="720" /> : null}
          {f.logo ? <img className="detalle-logo" src={f.logo} alt={f.titulo} /> : <h2>{f.titulo}</h2>}
        </div>
        <button type="button" className="redondo detalle-cerrar" onClick={cerrar} aria-label="Cerrar">
          <Cerrar />
        </button>
        <div className="detalle-cuerpo">
          <p className="meta">
            {[f.logo ? f.titulo : null, f.anio, duracion(f), nota(f.nota) ? `${nota(f.nota)} de nota` : null].filter(Boolean).map((x) => (
              <span key={String(x)}>{x}</span>
            ))}
          </p>
          <div className="botones">
            <a className="boton es-lleno" href={f.enlace} target="_blank" rel="noopener">
              <Play />
              Ver ahora
            </a>
            <button
              type="button"
              className="boton"
              onClick={() => {
                cerrar();
                alEnviar(`Más como ${f.titulo}`, f.id);
              }}
            >
              Más como esta
            </button>
            <button type="button" className={`boton${vista ? " esta" : ""}`} aria-pressed={vista} onClick={() => alMarcar(f.id)}>
              {vista ? <Hecho /> : <Ojo />}
              {vista ? "Vista" : "Ya la he visto"}
            </button>
          </div>
          {c?.lema ? <p className="lema">{c.lema}</p> : null}
          <p className="sinopsis">{c ? c.sinopsis : " "}</p>
          <dl>
            {datos.map(([k, v]) =>
              v ? (
                <div key={k}>
                  <dt>{k}</dt>
                  <dd>{v}</dd>
                </div>
              ) : null,
            )}
          </dl>
          {f.generos.length ? <p className="generos">{f.generos.join(" · ")}</p> : null}
        </div>
      </div>
    </dialog>
  );
}
