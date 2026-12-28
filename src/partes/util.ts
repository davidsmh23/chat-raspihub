import type { Ficha } from "../api";

export function duracion(f: Pick<Ficha, "tipo" | "minutos" | "temporadas" | "episodios">): string | null {
  if (f.tipo === "serie") {
    if (f.temporadas && f.temporadas > 1) return `${f.temporadas} temporadas`;
    return f.episodios ? `${f.episodios} ${f.episodios === 1 ? "capítulo" : "capítulos"}` : null;
  }
  if (!f.minutos) return null;
  const h = Math.floor(f.minutos / 60);
  const m = f.minutos % 60;
  return h ? `${h} h${m ? ` ${m} min` : ""}` : `${m} min`;
}

export const nota = (n: number | null) => (n ? n.toFixed(1).replace(".", ",") : null);

/** El mismo cartel en pequeño, para miniaturas y para la cinta. */
export const mini = (ruta: string | null) => ruta?.replace("/img/cartel/", "/img/mini/") ?? undefined;
export const fondoMovil = (ruta: string | null) => ruta?.replace("/img/fondo/", "/img/fondo-m/") ?? undefined;

const mezcla = <T,>(x: T[]) => [...x].sort(() => Math.random() - 0.5);

/** Ideas para empezar: siempre distintas, y alguna que venga a cuento de la hora o de la fecha. */
export function ideas(hoy = new Date()): string[] {
  const mes = hoy.getMonth();
  const dia = hoy.getDate();
  const hora = hoy.getHours();
  const deHoy = [
    ...((mes === 11 && dia > 5) || (mes === 0 && dia < 7) ? ["Algo navideño para ver en familia"] : []),
    ...(mes === 9 && dia > 19 ? ["Una de miedo para Halloween"] : []),
    ...(mes === 1 && dia > 8 && dia < 16 ? ["Una romántica que no sea empalagosa"] : []),
    ...(hora >= 22 || hora < 5 ? ["Algo corto, que es tarde"] : []),
    ...(hoy.getDay() === 5 || hoy.getDay() === 6 ? ["Una serie para acabarla este finde"] : []),
  ];
  const siempre = mezcla([
    "Tengo hora y media, ¿qué me pones?",
    "Quiero llorar un rato",
    "Algo como Interstellar",
    "Ciencia ficción que haga pensar",
    "Una de Ghibli para una tarde tranquila",
    "La del hombre que vive en un plató sin saberlo",
    "Suspense, pero nada de terror",
    "Lo último que ha llegado",
    "Una peli para ver con niños de 6 años",
    "He tenido un día malo, anímame",
    "Un anime corto para empezar",
    "Las cinco mejor valoradas",
  ]);
  return [...mezcla(deHoy).slice(0, 2), ...siempre].slice(0, 6);
}

export function momento(hoy = new Date()): string {
  const h = hoy.getHours();
  return h >= 20 || h < 5 ? "esta noche" : h >= 15 ? "esta tarde" : "hoy";
}

/** El color medio de un cartel suele salir apagado: se aviva para que dé luz. Si es casi gris, el violeta de la casa. */
export function tono(color: string | null | undefined): string {
  const n = color ? parseInt(color.slice(1), 16) : 0;
  const [r, g, b] = [(n >> 16) / 255, ((n >> 8) & 255) / 255, (n & 255) / 255];
  const max = Math.max(r, g, b);
  const d = max - Math.min(r, g, b);
  if (d < 0.05) return "hsl(262 60% 46%)";
  const h = max === r ? ((g - b) / d + 6) % 6 : max === g ? (b - r) / d + 2 : (r - g) / d + 4;
  return `hsl(${Math.round(h * 60)} 62% 44%)`;
}
