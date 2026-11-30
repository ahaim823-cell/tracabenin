import { defineConfig, devices } from "@playwright/test";

// Tests de bout en bout : l'API et la base doivent tourner (docker compose up, ou backend local).
// E2E_BASE_URL permet de cibler le frontend servi par docker compose (http://localhost:5173 par défaut).
const baseURL = process.env.E2E_BASE_URL ?? "http://localhost:5173";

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
    : { command: "npm run dev", url: baseURL, reuseExistingServer: true, timeout: 60_000 },
});
