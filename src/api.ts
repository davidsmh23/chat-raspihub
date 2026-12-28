export interface Ficha {
  id: string;
  titulo: string;
  tipo: "pelicula" | "serie";
  anio: number | null;
  minutos: number | null;
  temporadas: number | null;
  episodios: number | null;
  generos: string[];
  nota: number | null;
  edad: number | null;
  color: string | null;
  cartel: string | null;
  fondo: string | null;
  logo: string | null;
  enlace: string;
}

export interface FichaCompleta extends Ficha {
  original: string | null;
  sinopsis: string;
  lema: string;
  critica: number | null;
  direccion: string[];
  reparto: { nombre: string; papel: string }[];
  paises: string[];
  terminada: boolean | null;
}

export interface Inicio {
  peliculas: number;
  series: number;
  carteles: Ficha[];
  nuevas: Ficha[];
  ia: boolean;
}

/** Lo que ha entendido el servidor. Vuelve con el mensaje siguiente para que «más corta» u «otra» tengan sentido. */
export type Plan = { accion?: string; tipo?: string; minutos?: (number | null)[]; anime?: boolean; cantidad?: number; [k: string]: unknown };

export type Evento =
  | { tipo: "plan"; plan: Plan; total: number }
  | { tipo: "texto"; texto: string }
  | { tipo: "ficha"; ficha: Ficha }
  | { tipo: "motivo"; id: string; texto: string }
  | { tipo: "borrar" }
  | { tipo: "error"; texto: string }
  | { tipo: "fin"; motor: string };

export interface Pregunta {
  mensaje: string;
  historial: { rol: "user" | "assistant"; texto: string; ids?: string[] }[];
  plan: Plan | null;
  vistas: string[];
  mostradas: string[];
  base?: string;
}

async function pedir<T>(ruta: string): Promise<T> {
  const r = await fetch(ruta);
  if (!r.ok) throw new Error(`${r.status}`);
  return r.json() as Promise<T>;
}

export const inicio = () => pedir<Inicio>("/api/inicio");
export const titulo = (id: string) => pedir<FichaCompleta>(`/api/titulo/${id}`);

const SIN_SERVIDOR = "No llego al servidor ahora mismo. Suele ser cosa de un momento.";

/** Manda la pregunta y va soltando los eventos según llegan. */
export async function preguntar(p: Pregunta, alLlegar: (e: Evento) => void, senal: AbortSignal): Promise<void> {
  let r: Response;
  try {
    r = await fetch("/api/chat", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(p), signal: senal });
  } catch (e) {
    if (senal.aborted) throw e;
    throw new Error(SIN_SERVIDOR);
  }
  if (!r.ok || !r.body) {
    const d = (await r.json().catch(() => null)) as { error?: string } | null;
    throw new Error(d?.error ?? SIN_SERVIDOR);
  }
  const lector = r.body.pipeThrough(new TextDecoderStream()).getReader();
  let resto = "";
  let acabado = false;
  for (;;) {
    const { done, value } = await lector.read();
    if (done) break;
    resto += value;
    const partes = resto.split("\n\n");
    resto = partes.pop() ?? "";
    for (const parte of partes) {
      if (!parte.startsWith("data: ")) continue;
      const e = JSON.parse(parte.slice(6)) as Evento;
      if (e.tipo === "fin") acabado = true;
      if (e.tipo === "error") throw new Error(e.texto);
      alLlegar(e);
    }
  }
  if (!acabado) throw new Error("La respuesta se ha cortado a medias.");
}
