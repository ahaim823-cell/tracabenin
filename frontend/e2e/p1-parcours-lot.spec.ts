import { expect, test, type APIRequestContext, type Page } from "@playwright/test";

// Parcours de bout en bout P1 sur un écran de 360 px, contre l'API et la base réelles :
// créer une parcelle (marche GPS) → déclarer une récolte → créer un lot → QR → transport simulé
// (avec déviation) → alerte → preuve de livraison. Puis la carte des 400 parcelles de démonstration.

test.use({ viewport: { width: 360, height: 780 } });

const PNG = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==",
  "base64",
);

async function codeOtp(request: APIRequestContext, telephone: string): Promise<string> {
  const r = await request.post("/api/v1/auth/otp/demande", { data: { telephone } });
  expect(r.ok()).toBeTruthy();
  return (await r.json()).code_demo;
}

async function jetonApi(request: APIRequestContext, telephone: string): Promise<string> {
  const code = await codeOtp(request, telephone);
  const r = await request.post("/api/v1/auth/otp/verifie", { data: { telephone, code } });
  return (await r.json()).jeton_acces;
}

async function seConnecter(page: Page, telephone: string) {
  await page.goto("/connexion");
  await page.getByLabel("Numéro de téléphone").fill(telephone);
  await page.getByRole("button", { name: "Recevoir un code" }).click();
  const code = (await page.getByTestId("code-demo").textContent())!.trim();
  await page.getByLabel("Code reçu par SMS").fill(code);
  await page.getByRole("button", { name: "Valider" }).click();
  await expect(page.getByTestId("menu")).toBeVisible();
}

test("parcelle → récolte → lot → QR → transport → livraison", async ({ page, request, context }) => {
  test.setTimeout(120_000);
  // Préparation par l'API : un producteur dont la pièce d'identité est validée par l'administrateur
  const tel = `+22965${String(Date.now()).slice(-6)}`;
  expect((await request.post("/api/v1/auth/inscription", { data: { telephone: tel, nom: "Sèna Kpadé", type_acteur: "producteur", commune: "Dassa-Zoumè" } })).ok()).toBeTruthy();
  const jeton = await jetonApi(request, tel);
  const moi = await (await request.get("/api/v1/moi", { headers: { Authorization: `Bearer ${jeton}` } })).json();
  const piece = await request.post(`/api/v1/organisations/${moi.organisation.id}/kyc`, {
    headers: { Authorization: `Bearer ${jeton}` },
    multipart: { type: "piece_identite", fichier: { name: "cni.png", mimeType: "image/png", buffer: PNG } },
  });
  // Validation par le validateur de démonstration (Bureau Certif Bénin) : l'OTP de l'admin reste disponible
  // pour les autres parcours (3 codes par numéro et par 10 minutes, A17.2)
  const validateur = await jetonApi(request, "+22997000006");
  expect(
    (await request.post(`/api/v1/kyc/${(await piece.json()).id}/valider`, { headers: { Authorization: `Bearer ${validateur}` }, data: { decision: "verifie" } })).ok(),
  ).toBeTruthy();

  await seConnecter(page, tel);

  // 1. Parcelle relevée en marchant : le GPS du téléphone est simulé par Playwright
  await context.grantPermissions(["geolocation"]);
  const lat0 = 7.2 + Math.random() * 0.4;
  const lon0 = 2.5 + Math.random() * 0.3;
  await page.getByRole("link", { name: "Mes parcelles" }).click();
  await page.getByRole("button", { name: "Nouvelle parcelle" }).click();
  await page.getByRole("button", { name: "Créer mon exploitation" }).click();
  await page.getByLabel("Nom de la parcelle").fill("Champ du bas-fond");
  for (const [dlat, dlon] of [[0, 0], [0, 0.001], [0.001, 0.001], [0.001, 0]]) {
    await context.setGeolocation({ latitude: lat0 + dlat, longitude: lon0 + dlon });
    const avant = await page.getByTestId("nb-points").textContent();
    await page.getByRole("button", { name: "Ajouter ma position" }).click();
    await expect(page.getByTestId("nb-points")).not.toHaveText(avant!);
  }
  await expect(page.getByTestId("nb-points")).toHaveText("4 points relevés");
  await expect(page.getByTestId("apercu-superficie")).toContainText("ha");
  await page.getByRole("button", { name: "Vérifier le contour" }).click();
  await expect(page.getByText("Contour accepté")).toBeVisible();
  await page.getByRole("button", { name: "Enregistrer la parcelle" }).click();
  await expect(page.getByTestId("superficie")).toContainText(/1[,.]2\d ha/);

  // 2. Récolte
  const recoltes = page.getByTestId("recoltes");
  await recoltes.getByLabel("Quantité (kg)").fill("800");
  await recoltes.getByRole("button", { name: "Déclarer une récolte" }).click();
  await expect(recoltes).toContainText("800 kg");

  // 3. Lot à partir de la parcelle
  await page.goto("/lots/nouveau");
  await page.getByLabel(/Champ du bas-fond/).fill("750");
  await page.getByRole("button", { name: "Créer le lot" }).click();
  await expect(page).toHaveURL(/\/lots\/TB-ACJ-\d{4}-[A-Z0-9]{6}$/);
  const code = page.url().split("/").pop()!;
  await expect(page.getByTestId("quantite")).toHaveText("750 kg");
  await expect(page.getByTestId("qr")).toBeVisible();
  await expect(page.getByTestId("integrite")).toContainText("Chaîne intègre");

  // 4. Transport simulé Savalou → Cotonou avec une déviation de 12 km
  await page.getByRole("button", { name: "Organiser le transport" }).click();
  await page.getByLabel("Immatriculation du véhicule").fill("BJ 7788 RB");
  await page.getByLabel("Chauffeur").fill("Rodrigue Ahouandjinou");
  await page.getByRole("button", { name: "Nouveau transport" }).click();
  await expect(page).toHaveURL(/\/transports\/[0-9a-f-]{36}$/);
  await page.getByLabel("Déviation simulée (km)").fill("12");
  await page.getByRole("button", { name: "Simuler le trajet" }).click();
  await expect(page.getByTestId("resume-simulation")).toContainText("30 positions GPS");
  await expect(page.getByTestId("alertes-transport")).toContainText("s'écarte de");

  // 5. Preuve de livraison : code scanné (saisi), nom, signature, photo
  await page.getByLabel("Code du lot scanné").fill(code);
  await page.getByLabel("Nom de la personne qui reçoit").fill("Magasinier du port");
  const toile = page.getByLabel("Signez dans le cadre");
  const boite = (await toile.boundingBox())!;
  await page.mouse.move(boite.x + 20, boite.y + 40);
  await page.mouse.down();
  await page.mouse.move(boite.x + 150, boite.y + 80);
  await page.mouse.up();
  await page.locator('input[type="file"]').setInputFiles({ name: "livraison.png", mimeType: "image/png", buffer: PNG });
  await page.getByRole("button", { name: "Confirmer la livraison" }).click();
  await expect(page.getByText(/Livré le/)).toBeVisible();

  // L'historique du lot contient le transport et la livraison ; l'alerte apparaît dans la liste
  await page.goto(`/lots/${code}`);
  await expect(page.getByTestId("historique")).toContainText("Livraison");
  await expect(page.getByTestId("integrite")).toContainText("Chaîne intègre");
  await page.goto("/alertes");
  await expect(page.getByTestId("liste-alertes")).toContainText("Déviation d'itinéraire");
});

test("l'auditeur (ministère) affiche la carte des 400 parcelles de démonstration en moins de 2 s", async ({ page }) => {
  await seConnecter(page, "+22997000009");
  await page.getByRole("link", { name: "Carte des parcelles" }).click();
  const info = page.getByTestId("nb-parcelles-carte");
  await expect(info).toBeVisible();
  const [, n, ms] = /(\d+) parcelles affichées · Chargée en (\d+) ms/.exec((await info.textContent())!)!;
  expect(Number(n)).toBeGreaterThanOrEqual(400);
  expect(Number(ms)).toBeLessThan(2000);
});
