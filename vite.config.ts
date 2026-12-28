import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

const servidor = process.env.SERVIDOR ?? "http://127.0.0.1:3752";

export default defineConfig({
  plugins: [react()],
  server: { port: 5173, proxy: { "/api": servidor, "/img": servidor } },
});
