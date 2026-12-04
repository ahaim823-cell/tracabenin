// Mesures de PERF.md : poids du premier chargement (octets réellement transférés, compressés), poids de la
// vitrine différée, images/s de la scène 3D (GPU si disponible, sinon rendu logiciel SwiftShader).
// Usage : node scripts/mesures.mjs   (frontend servi par `vite preview` sur 4173, API sur 8000)
import { chromium, devices } from "@playwright/test";

const BASE = process.env.CAPTURES_URL ?? "http://localhost:4173";

async function premierChargement(navigateur, chemin, mobile) {
  const ctx = await navigateur.newContext(mobile ? { ...devices["Pixel 5"], serviceWorkers: "block" } : { serviceWorkers: "block" });
  const page = await ctx.newPage();
  const cdp = await ctx.newCDPSession(page);
  await cdp.send("Network.enable");
  const tailles = new Map();
  const urls = new Map();
  cdp.on("Network.responseReceived", (e) => urls.set(e.requestId, e.response.url));
  cdp.on("Network.loadingFinished", (e) => tailles.set(e.requestId, e.encodedDataLength));
  await page.goto(`${BASE}${chemin}`, { waitUntil: "load" });
  // Premier affichage + 1 s (la vitrine se charge en différé : on la compte à part)
  await page.waitForTimeout(1000);
  const parType = {};
  let total = 0;
  for (const [id, octets] of tailles) {
    const url = urls.get(id) ?? "";
    if (url.includes("/api/")) continue; // données (JSON) : hors budget de l'application
    const type = /vitrine3d/i.test(url) ? "vitrine (différée)" : /\.js/.test(url) ? "js" : /\.css/.test(url) ? "css" : /woff2/.test(url) ? "polices" : /\.(png|svg|ico)/.test(url) ? "images" : "html/autres";
    parType[type] = (parType[type] ?? 0) + octets;
    if (type !== "vitrine (différée)") total += octets;
  }
  await ctx.close();
  return { chemin, mobile, total_ko: +(total / 1024).toFixed(1), detail_ko: Object.fromEntries(Object.entries(parType).map(([k, v]) => [k, +(v / 1024).toFixed(1)])) };
}

async function poidsVitrine(navigateur) {
  const ctx = await navigateur.newContext({ serviceWorkers: "block" });
  const page = await ctx.newPage();
  const cdp = await ctx.newCDPSession(page);
  await cdp.send("Network.enable");
  let vitrine = 0;
  const urls = new Map();
  cdp.on("Network.responseReceived", (e) => urls.set(e.requestId, e.response.url));
  cdp.on("Network.loadingFinished", (e) => {
    if (/vitrine3d/i.test(urls.get(e.requestId) ?? "")) vitrine += e.encodedDataLength;
  });
  await page.goto(`${BASE}/`, { waitUntil: "load" });
  await page.waitForTimeout(8000);
  const charge = await page.evaluate(() => !!document.querySelector("[data-testid=scene-3d] canvas"));
  await ctx.close();
  return { vitrine_ko: +(vitrine / 1024).toFixed(1), scene_affichee: charge };
}

async function imagesParSeconde(args, libelle) {
  const nav = await chromium.launch({ args });
  const page = await nav.newPage({ viewport: { width: 1440, height: 900 } });
  await page.goto(`${BASE}/`, { waitUntil: "load" });
  await page.waitForTimeout(6000);
  const renderer = await page.evaluate(() => {
    const gl = document.createElement("canvas").getContext("webgl");
    const ext = gl?.getExtension("WEBGL_debug_renderer_info");
    return ext ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) : "inconnu";
  });
  // Défilement continu pendant 10 s (le récit anime caméra, fil et blocs)
  for (let i = 0; i < 20; i++) {
    await page.mouse.wheel(0, 180);
    await page.waitForTimeout(500);
  }
  const ips = await page.evaluate(() => window.__tracabeninIps ?? []);
  const qualite = await page.evaluate(() => window.__tracabeninScene?.qualiteActuelle ?? null);
  await nav.close();
  const utiles = ips.slice(3);
  const moyenne = utiles.length ? +(utiles.reduce((a, b) => a + b, 0) / utiles.length).toFixed(1) : null;
  return { mode: libelle, renderer, ips_moyennes: moyenne, ips_min: utiles.length ? Math.min(...utiles) : null, qualite_finale: qualite };
}

const SEULEMENT_IPS = process.argv[2] === "ips";
const nav = await chromium.launch();
const resultats = SEULEMENT_IPS ? {} : {
  premier_chargement: [
    await premierChargement(nav, "/", true),
    await premierChargement(nav, "/", false),
    await premierChargement(nav, "/connexion", true),
  ],
  vitrine: await poidsVitrine(nav),
};
await nav.close();
resultats.ips = [
  await imagesParSeconde(["--enable-gpu", "--ignore-gpu-blocklist", "--use-angle=d3d11"], "GPU (ANGLE D3D11)"),
  await imagesParSeconde(["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"], "logiciel (SwiftShader)"),
];
console.log(JSON.stringify(resultats, null, 2));
