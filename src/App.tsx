import { useCallback, useEffect, useState } from "react";

import { inicio, type Ficha, type Inicio } from "./api";
import { useCharla } from "./charla";
import { Detalle } from "./partes/Detalle";
import { Escribir } from "./partes/Escribir";
import { Mas } from "./partes/Iconos";
import { Portada } from "./partes/Portada";
import { Turno } from "./partes/Turno";

export default function App() {
  const c = useCharla();
  const [datos, setDatos] = useState<Inicio | null>(null);
  const [abierta, setAbierta] = useState<Ficha | null>(null);
  const charlando = c.turnos.length > 0;

  useEffect(() => {
    inicio()
      .then(setDatos)
      .catch(() => {}); // sin portada bonita también se puede preguntar
  }, []);

  const enviar = useCallback((mensaje: string, base?: string) => void c.enviar(mensaje, base), [c.enviar]);
  const nueva = () => {
    c.nueva();
    window.scrollTo({ top: 0, behavior: "instant" });
  };

  return (
    <>
      <header className="barra">
        <div className="ancho">
          <a
            className="marca"
            href="/"
            onClick={(e) => {
              e.preventDefault();
              nueva();
            }}
          >
            <img src="/favicon.svg" alt="" width="30" height="30" />
            Cartelera
          </a>
          <nav>
            {charlando ? (
              <button type="button" className="pastilla" onClick={nueva}>
                <Mas />
                Empezar otra
              </button>
            ) : (
              <a className="enlace" href="https://davidsmh.es/services">
                Más servicios
              </a>
            )}
          </nav>
        </div>
      </header>

      {charlando ? (
        <main className="charla ancho">
          <h1 className="solo-lector">Conversación</h1>
          {c.turnos.map((t, i) => (
            <Turno
              key={t.id}
              turno={t}
              ultimo={i === c.turnos.length - 1}
              ocupado={c.ocupado}
              carteles={datos?.carteles ?? []}
              vistas={c.vistas}
              alMarcar={c.marcar}
              alAbrir={setAbierta}
              alEnviar={enviar}
              alReintentar={c.reintentar}
            />
          ))}
          <div className="pie-charla">
            <Escribir ocupado={c.ocupado} alEnviar={enviar} alParar={c.parar} />
            <p className="aviso">
              {c.vistas.length ? (
                <>
                  {c.vistas.length === 1 ? "1 título marcado como visto" : `${c.vistas.length} títulos marcados como vistos`}, no los recomiendo.{" "}
                  <button type="button" onClick={c.olvidar}>
                    Olvidarlos
                  </button>
                </>
              ) : (
                "Lo escribe una IA con los datos de la biblioteca: puede equivocarse en algún matiz."
              )}
            </p>
          </div>
        </main>
      ) : (
        <Portada datos={datos} alEnviar={enviar} alAbrir={setAbierta} />
      )}

      <Detalle ficha={abierta} vistas={c.vistas} alCerrar={() => setAbierta(null)} alMarcar={c.marcar} alEnviar={enviar} />
    </>
  );
}
