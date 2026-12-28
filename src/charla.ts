import { useCallback, useEffect, useRef, useState } from "react";

import { preguntar, type Evento, type Ficha, type Plan } from "./api";

export interface Turno {
  id: string;
  pregunta: string;
  base?: string;
  texto: string;
  fichas: Ficha[];
  motivos: Record<string, string>;
  plan: Plan | null;
  total: number;
  sinIa?: boolean;
  estado: "pensando" | "escribiendo" | "listo" | "error";
  error?: string;
}

const CHARLA = "cartelera.charla.v1";
const VISTAS = "cartelera.vistas.v1";
const MAX_TURNOS = 20;

function leer<T>(clave: string, defecto: T): T {
  try {
    return (JSON.parse(localStorage.getItem(clave) ?? "null") as T | null) ?? defecto;
  } catch {
    return defecto;
  }
}

function guardar(clave: string, valor: unknown) {
  try {
    localStorage.setItem(clave, JSON.stringify(valor));
  } catch {
    /* navegación privada o sin sitio: se pierde al cerrar, nada más */
  }
}

function aplicar(t: Turno, e: Evento): Turno {
  switch (e.tipo) {
    case "plan":
      return { ...t, plan: e.plan, total: e.total };
    case "texto":
      return { ...t, texto: t.texto + e.texto, estado: "escribiendo" };
    case "ficha":
      return t.fichas.some((f) => f.id === e.ficha.id) ? t : { ...t, fichas: [...t.fichas, e.ficha], estado: "escribiendo" };
    case "motivo":
      return { ...t, motivos: { ...t.motivos, [e.id]: (t.motivos[e.id] ?? "") + e.texto } };
    case "borrar":
      return { ...t, texto: "", fichas: [], motivos: {}, estado: "pensando" };
    case "fin":
      return { ...t, sinIa: e.motor === "sin-ia" };
    default:
      return t;
  }
}

/** La conversación vive en el navegador: el servidor no guarda nada de quien pregunta. */
export function useCharla() {
  const [turnos, setTurnos] = useState<Turno[]>(() => leer<Turno[]>(CHARLA, []).filter((t) => t.estado === "listo"));
  const [vistas, setVistas] = useState<string[]>(() => leer<string[]>(VISTAS, []));
  const enMarcha = useRef<AbortController | null>(null);
  const ocupado = turnos.at(-1)?.estado === "pensando" || turnos.at(-1)?.estado === "escribiendo";

  useEffect(() => {
    if (!ocupado) guardar(CHARLA, turnos.filter((t) => t.estado === "listo").slice(-MAX_TURNOS));
  }, [turnos, ocupado]);
  useEffect(() => guardar(VISTAS, vistas), [vistas]);

  const enviar = useCallback(
    async (mensaje: string, base?: string, desde?: Turno[]) => {
      const pregunta = mensaje.trim().slice(0, 600);
      if (!pregunta || enMarcha.current) return;
      const previos = desde ?? turnos;
      const buenos = previos.filter((t) => t.estado === "listo");
      const nuevo: Turno = { id: crypto.randomUUID?.() ?? String(Date.now()), pregunta, base, texto: "", fichas: [], motivos: {}, plan: null, total: 0, estado: "pensando" };
      const control = new AbortController();
      enMarcha.current = control;
      setTurnos([...previos, nuevo]);

      // Los trozos llegan muy seguidos: se juntan y se pinta como mucho una vez por fotograma
      let cola: Evento[] = [];
      let pendiente = 0;
      const volcar = () => {
        pendiente = 0;
        const lote = cola;
        cola = [];
        setTurnos((ts) => ts.map((t) => (t.id === nuevo.id ? lote.reduce(aplicar, t) : t)));
      };
      const cerrar = (cambio: (t: Turno) => Turno) => {
        cancelAnimationFrame(pendiente);
        volcar();
        setTurnos((ts) => ts.map((t) => (t.id === nuevo.id ? cambio(t) : t)));
      };
      try {
        await preguntar(
          {
            mensaje: pregunta,
            base,
            plan: buenos.at(-1)?.plan ?? null,
            vistas,
            mostradas: buenos.flatMap((t) => t.fichas.map((f) => f.id)).slice(-60),
            historial: buenos.slice(-4).flatMap((t) => [
              { rol: "user" as const, texto: t.pregunta },
              { rol: "assistant" as const, texto: t.texto.trim(), ids: t.fichas.map((f) => f.id) },
            ]),
          },
          (e) => {
            cola.push(e);
            pendiente ||= requestAnimationFrame(volcar);
          },
          control.signal,
        );
        cerrar((t) => ({ ...t, estado: "listo" }));
      } catch (e) {
        cerrar((t) =>
          control.signal.aborted
            ? { ...t, estado: t.texto || t.fichas.length ? "listo" : "error", error: "Parado." }
            : { ...t, estado: "error", error: e instanceof Error ? e.message : "Algo ha fallado." },
        );
      } finally {
        enMarcha.current = null;
      }
    },
    [turnos, vistas],
  );

  const parar = useCallback(() => enMarcha.current?.abort(), []);
  const reintentar = useCallback(() => {
    const ultimo = turnos.at(-1);
    if (ultimo) void enviar(ultimo.pregunta, ultimo.base, turnos.slice(0, -1));
  }, [turnos, enviar]);
  const nueva = useCallback(() => {
    enMarcha.current?.abort();
    setTurnos([]);
  }, []);
  const marcar = useCallback((id: string) => setVistas((v) => (v.includes(id) ? v.filter((x) => x !== id) : [...v, id])), []);
  const olvidar = useCallback(() => setVistas([]), []);

  return { turnos, ocupado, vistas, enviar, parar, reintentar, nueva, marcar, olvidar };
}
