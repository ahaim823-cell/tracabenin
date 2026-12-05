/// <reference types="vitest/config" />
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig, type Plugin } from "vite";

/**
 * Manifeste de précache du service worker (precache.json) : tous les fichiers de l'APPLICATION produits par le build
 * (morceaux JS des écrans, CSS), pour un hors ligne complet malgré le chargement à la demande. La VITRINE (scène 3D,
 * OGL) en est exclue : elle ne doit jamais entrer dans le cache critique hors ligne (DESIGN.md, §8).
 */
function precache(): Plugin {
  return {
    name: "tracabenin-precache",
    apply: "build",
    generateBundle(_options, bundle) {
      const fichiers = Object.values(bundle)
        .filter((f) => !/vitrine|scene3d|ogl/i.test(f.fileName) && !(f.type === "chunk" && /vitrine|scene3d/i.test(f.name)))
        .map((f) => `/${f.fileName}`)
        .filter((f) => /\.(js|css)$/.test(f));
      this.emitFile({ type: "asset", fileName: "precache.json", source: JSON.stringify({ fichiers }, null, 1) });
    },
  };
}

// L'API est servie sous /api : en développement, Vite la redirige vers le backend FastAPI.
const backend = process.env.BACKEND_URL ?? "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react(), tailwindcss(), precache()],
  server: {
    host: true,
    port: 5173,
    proxy: { "/api": { target: backend, changeOrigin: true } },
  },
  // allowedHosts : autorise le lien de démonstration temporaire (Cloudflare Tunnel, *.trycloudflare.com)
  preview: { port: 4173, allowedHosts: [".trycloudflare.com"], proxy: { "/api": { target: backend, changeOrigin: true } } },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/tests/setup.ts"],
    include: ["src/**/*.test.{ts,tsx}"],
    // Machine de développement lente : 15 s par test au lieu de 5 s (aucune assertion n'est assouplie)
    testTimeout: 15_000,
  },
});
