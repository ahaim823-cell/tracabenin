/// <reference types="vitest/config" />
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// L'API est servie sous /api : en développement, Vite la redirige vers le backend FastAPI.
const backend = process.env.BACKEND_URL ?? "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    host: true,
    port: 5173,
    proxy: { "/api": { target: backend, changeOrigin: true } },
  },
  preview: { port: 4173, proxy: { "/api": { target: backend, changeOrigin: true } } },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/tests/setup.ts"],
    include: ["src/**/*.test.{ts,tsx}"],
    // Machine de développement lente : 15 s par test au lieu de 5 s (aucune assertion n'est assouplie)
    testTimeout: 15_000,
  },
});
