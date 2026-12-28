import type { SVGProps } from "react";

const I = ({ d, ...p }: { d: string } & SVGProps<SVGSVGElement>) => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" {...p}>
    <path d={d} />
  </svg>
);

export const Flecha = () => <I d="M12 19V5M5.500 11.500 12 5l6.500 6.500" />;
export const Parar = () => (
  <svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
    <rect x="6.500" y="6.500" width="11" height="11" rx="2.500" />
  </svg>
);
export const Play = () => (
  <svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
    <path d="M7.500 5.200v13.600a1 1 0 0 0 1.500.9l11-6.800a1 1 0 0 0 0-1.700L9 4.300a1 1 0 0 0-1.500.9Z" />
  </svg>
);
export const Ojo = () => <I d="M2.500 12S6 5.500 12 5.500 21.500 12 21.500 12 18 18.500 12 18.500 2.500 12 2.500 12ZM12 14.800a2.800 2.800 0 1 0 0-5.600 2.800 2.800 0 0 0 0 5.600Z" />;
export const Hecho = () => <I d="m5 12.500 4.500 4.500L19 7.500" />;
export const Cerrar = () => <I d="M6 6l12 12M18 6 6 18" />;
export const Mas = () => <I d="M12 5v14M5 12h14" />;
export const Estrella = () => (
  <svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
    <path d="m12 3 2.700 5.700 6.300.8-4.600 4.300 1.200 6.200L12 17l-5.600 3 1.200-6.200L3 9.500l6.300-.8L12 3Z" />
  </svg>
);
