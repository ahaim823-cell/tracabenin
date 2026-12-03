// Captures d'écran de référence (boucle visuelle de la refonte) : toutes les pages principales en 360×800 et
// 1440×900, connectées avec les comptes de démonstration du seed.
// Usage : node scripts/captures.mjs avant|apres [filtre]
//   - frontend servi par `vite preview` (http://localhost:4173) et API sur le port 8000 ;
//   - Chromium avec rendu WebGL logiciel (SwiftShader) pour capturer la scène 3D de l'accueil.
// Chaque compte ne se connecte qu'une fois par passage (limite de 3 codes OTP / 10 min, A17.2).
import { chromium } from "@playwright/test";
import { mkdirSync } from "node:fs";
import { join } from "node:path";

const BASE = process.env.CAPTURES_URL ?? "http://localhost:4173";
const DOSSIER = join(import.meta.dirname, "..", "..", "captures", process.argv[2] ?? "avant");
const FILTRE = process.argv[3] ?? "";
mkdirSync(DOSSIER, { recursive: true });

const FORMATS = { mobile: { width: 360, height: 800 }, bureau: { width: 1440, height: 900 } };

const navigateur = await chromium.launch({
  args: ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"],
});
const { code: vedette } = await (await fetch(`${BASE}/api/v1/public/lot-vedette`)).json();

async function connecter(telephone) {
  const ctx = await navigateur.newContext({ viewport: FORMATS.bureau });
  const page = await ctx.newPage();
  await page.goto(`${BASE}/connexion`);
  await page.getByLabel("Numéro de téléphone").fill(telephone);
  await page.getByRole("button", { name: "Recevoir un code" }).click();
  const code = (await page.getByTestId("code-demo").textContent()).trim();
  await page.getByLabel("Code reçu par SMS").fill(code);
  await page.getByRole("button", { name: "Valider" }).click();
  await page.getByTestId("menu").waitFor({ timeout: 60_000 });
  const etat = await ctx.storageState();
  await ctx.close();
  return etat;
}

async function capturer(nom, chemin, etat, { defilements = null } = {}) {
  if (FILTRE && !nom.includes(FILTRE)) return;
  for (const [format, taille] of Object.entries(FORMATS)) {
    const ctx = await navigateur.newContext({
      viewport: taille,
      deviceScaleFactor: 1,
      isMobile: format === "mobile",
      hasTouch: format === "mobile",
      storageState: etat ?? undefined,
    });
    const page = await ctx.newPage();
    try {
      await page.goto(`${BASE}${chemin}`, { waitUntil: "networkidle", timeout: 60_000 }).catch(() => undefined);
      // Attend la fin des chargements (squelettes) : pages lourdes sur la machine de développement
      await page.waitForFunction(() => !document.querySelector(".animate-squelette"), null, { timeout: 45_000 }).catch(() => undefined);
      await page.waitForTimeout(1500);
      if (defilements) {
        // Vitrine : une image par position de défilement (narration scroll-driven)
        const hauteur = await page.evaluate(() => document.documentElement.scrollHeight - innerHeight);
        await page.waitForTimeout(6000); // laisse la vitrine choisir 3D ou 2D (après le premier affichage)
        const window3D = await page.evaluate(() => !!document.querySelector("[data-testid=scene-3d]"));
        for (const f of defilements) {
          await page.evaluate(() => window.__tracabeninScene?.reprendre());
          await page.evaluate((y) => scrollTo(0, y), Math.round(hauteur * f));
          // Rendu logiciel (SwiftShader) très lent : on laisse la caméra rejoindre sa position, puis on fige la scène
          await page.evaluate(() => window.__tracabeninScene?.stabiliser());
          await page.waitForTimeout(window3D ? 6000 : 1800);
          await page.evaluate(() => window.__tracabeninScene?.pause());
          await page.screenshot({ path: join(DOSSIER, `${nom}-${format}-${Math.round(f * 100)}.png`), timeout: 180_000 });
        }
      } else {
        await page.screenshot({ path: join(DOSSIER, `${nom}-${format}.png`), fullPage: true, timeout: 180_000 });
      }
      const ips = await page.evaluate(() => window.__tracabeninIps ?? null).catch(() => null);
      const mode = await page.evaluate(() => (document.querySelector("[data-testid=scene-3d] canvas") ? "3d" : "2d")).catch(() => "?");
      console.log("ok", nom, format, defilements ? `vitrine=${mode} ips=${JSON.stringify(ips)}` : "");
    } catch (e) {
      console.log("ÉCHEC", nom, format, e.message.split("\n")[0]);
    }
    await ctx.close();
  }
}

await capturer("01-accueil", "/", null, { defilements: [0, 0.33, 0.66, 1] });
await capturer("02-connexion", "/connexion", null);
await capturer("03-scan-lot", `/scan/${vedette}`, null);
await capturer("04-verifier", "/verifier", null);
await capturer("05-passeport", `/passeport/${vedette}`, null);

const roles = {
  producteur: "+22997000001",
  cooperative: "+22997000002",
  exportateur: "+22997000005",
  financeur: "+22997000008",
  institution: "+22997000009",
  admin: "+22990000000",
};
const etats = {};
for (const [role, tel] of Object.entries(roles)) {
  if (FILTRE && !["tableau", "pilotage", role, "lot", "marche", "carte", "admin", "parcelles", "jumeau", "financeur"].some((x) => FILTRE.includes(x))) continue;
  try {
    etats[role] = await connecter(tel);
  } catch (e) {
    console.log("connexion impossible", role, e.message.split("\n")[0]);
  }
}

for (const role of Object.keys(roles)) if (etats[role]) await capturer(`10-tableau-${role}`, "/tableau", etats[role]);
if (etats.producteur) {
  await capturer("20-parcelles", "/parcelles", etats.producteur);
  await capturer("21-lots", "/lots", etats.producteur);
  await capturer("22-nouveau-lot", "/lots/nouveau", etats.producteur);
  await capturer("23-pilotage-producteur", "/pilotage", etats.producteur);
  await capturer("24-marche", "/marche", etats.producteur);
}
if (etats.cooperative) await capturer("25-pilotage-cooperative", "/pilotage", etats.cooperative);
if (etats.exportateur) await capturer("26-fiche-lot", `/lots/${vedette}`, etats.exportateur);
if (etats.institution) {
  await capturer("27-pilotage-institution", "/pilotage?tableau=institution", etats.institution);
  await capturer("28-jumeau", "/jumeau", etats.institution);
}
if (etats.financeur) await capturer("29-financeur", "/financeur", etats.financeur);
if (etats.admin) {
  await capturer("30-carte", "/carte", etats.admin);
  await capturer("31-administration", "/admin", etats.admin);
}
await navigateur.close();
