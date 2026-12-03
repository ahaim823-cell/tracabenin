import { defineConfig, devices } from "@playwright/test";

// Tests de bout en bout : l'API et la base doivent tourner (docker compose up, ou backend local).
// P7 : par défaut, les parcours tournent sur le BUILD de production servi par `vite preview` (port 4173, /api relayé
// vers le backend), comme nginx en Docker : c'est ce qui est livré, le service worker y gère le vrai hors ligne, et
// le serveur de développement (centaines de modules, rechargement à chaud) était trop lent sur la machine de
// développement. E2E_BASE_URL permet de cibler un autre frontend (ex. docker compose : http://localhost:5173).
const baseURL = process.env.E2E_BASE_URL ?? "http://localhost:4173";

export default defineConfig({
  testDir: "./e2e",
  timeout: 30_000,
  retries: 0,
  // Un seul navigateur à la fois : les parcours partagent la base, le nœud blockchain et les limites OTP
  workers: 1,
  reporter: [["list"]],
  use: { baseURL, trace: "retain-on-failure" },
  // Mobile d'abord : écran de petit smartphone Android
  projects: [{ name: "mobile", use: { ...devices["Pixel 5"] } }],
  webServer: process.env.E2E_BASE_URL
    ? undefined
    : {
        command: "npm run build && npx vite preview --port 4173 --strictPort",
        url: baseURL,
        reuseExistingServer: true,
        timeout: 300_000,
      },
});
