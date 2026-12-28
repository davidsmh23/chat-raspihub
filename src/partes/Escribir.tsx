import { useEffect, useRef, useState, type KeyboardEvent } from "react";

import { Flecha, Parar } from "./Iconos";

interface Props {
  ocupado: boolean;
  grande?: boolean;
  alEnviar: (mensaje: string) => void;
  alParar: () => void;
}

const tactil = () => matchMedia("(pointer: coarse)").matches;

export function Escribir({ ocupado, grande, alEnviar, alParar }: Props) {
  const [texto, setTexto] = useState("");
  const caja = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    if (!tactil()) caja.current?.focus({ preventScroll: true }); // en el móvil abriría el teclado sin pedirlo
  }, []);
  useEffect(() => {
    const c = caja.current;
    if (!c) return;
    c.style.height = "auto";
    c.style.height = `${Math.min(c.scrollHeight, 168)}px`;
    c.style.overflowY = c.scrollHeight > 168 ? "auto" : "hidden"; // con el zoom del navegador, un píxel de redondeo sacaba la barra
  }, [texto]);

  const enviar = () => {
    if (ocupado || !texto.trim()) return;
    alEnviar(texto);
    setTexto("");
    if (tactil()) caja.current?.blur();
  };
  const tecla = (e: KeyboardEvent) => {
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      enviar();
    }
  };

  return (
    <form
      className={`escribir${grande ? " es-grande" : ""}`}
      onSubmit={(e) => {
        e.preventDefault();
        enviar();
      }}
    >
      <label className="solo-lector" htmlFor="mensaje">
        Qué te apetece ver
      </label>
      <textarea
        id="mensaje"
        ref={caja}
        rows={1}
        maxLength={600}
        enterKeyHint="send"
        value={texto}
        placeholder={grande ? "Algo tenso y cortito…" : "Sigue contándome"}
        onChange={(e) => setTexto(e.target.value)}
        onKeyDown={tecla}
      />
      {ocupado ? (
        <button type="button" className="enviar es-parar" onClick={alParar} aria-label="Parar">
          <Parar />
        </button>
      ) : (
        <button type="submit" className="enviar" disabled={!texto.trim()} aria-label="Preguntar">
          <Flecha />
        </button>
      )}
    </form>
  );
}
