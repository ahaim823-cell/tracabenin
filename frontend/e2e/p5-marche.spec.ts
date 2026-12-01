import { expect, test, type Page } from "@playwright/test";

// Parcours P5 de bout en bout contre l'API réelle, le seed et le nœud Hardhat : un acheteur achète un lot payé
// par séquestre → dépôt des fonds sur la chaîne → livraison déclarée et réceptionnée → un nœud validateur du
// consortium valide la livraison ancrée → le séquestre est libéré au vendeur.

async function seConnecter(page: Page, telephone: string) {
  await page.goto("/connexion");
  await page.getByLabel("Numéro de téléphone").fill(telephone);
  await page.getByRole("button", { name: "Recevoir un code" }).click();
  const code = (await page.getByTestId("code-demo").textContent())!.trim();
  await page.getByLabel("Code reçu par SMS").fill(code);
  await page.getByRole("button", { name: "Valider" }).click();
  await expect(page.getByTestId("menu")).toBeVisible();
}

/** Appel de l'API avec le jeton de la session ouverte dans la page. */
async function apiPage<T>(page: Page, methode: string, chemin: string, corps?: unknown): Promise<T> {
  return page.evaluate(
    async ([m, c, b]) => {
      const jetons = JSON.parse(localStorage.getItem("tracabenin.jetons") ?? "{}");
      const r = await fetch(`/api/v1${c}`, {
        method: m as string,
        headers: { Authorization: `Bearer ${jetons.jeton_acces}`, "Content-Type": "application/json" },
        body: b === undefined ? undefined : JSON.stringify(b),
      });
      const d = await r.json();
      if (!r.ok) throw new Error(`${r.status} ${JSON.stringify(d)}`);
      return d;
    },
    [methode, chemin, corps] as const,
  ) as Promise<T>;
}

test("achat d'un lot payé par séquestre → livraison validée → fonds libérés au vendeur", async ({ browser }) => {
  test.setTimeout(420_000);
  // Vendeur : le producteur de démonstration crée une parcelle, déclare une récolte, crée un lot et le met en vente
  const vendeur = await (await browser.newContext()).newPage();
  await seConnecter(vendeur, "+22997000001");
  const exploitations = await apiPage<{ id: string }[]>(vendeur, "GET", "/exploitations");
  const lat = 10.6 + Math.random() * 0.3;
  const lon = 3.1 + Math.random() * 0.3;
  const anneau = [[lon, lat], [lon + 0.001, lat], [lon + 0.001, lat + 0.001], [lon, lat + 0.001], [lon, lat]];
  const parcelle = await apiPage<{ id: string }>(vendeur, "POST", "/parcelles", {
    exploitation_id: exploitations[0].id,
    nom: `Parcelle e2e ${Date.now()}`,
    filiere: "anacarde",
    varietes: ["Locale"],
    geojson: { type: "Polygon", coordinates: [anneau] },
  });
  await apiPage(vendeur, "POST", `/parcelles/${parcelle.id}/recoltes`, { date: new Date().toISOString().slice(0, 10), quantite_kg: 500 });
  const lot = await apiPage<{ code: string }>(vendeur, "POST", "/lots", { filiere: "anacarde", parcelles: [{ parcelle_id: parcelle.id, quantite_kg: 500 }] });
  const annonce = await apiPage<{ id: string }>(vendeur, "POST", "/annonces", {
    type: "offre", filiere: "anacarde", lot: lot.code, quantite_kg: 500, prix_fcfa_kg: 450,
  });  // prettier-ignore

  // Acheteur : propose un contrat payé par séquestre depuis l'annonce
  const acheteur = await (await browser.newContext()).newPage();
  await seConnecter(acheteur, "+22997000007");
  await acheteur.goto(`/marche/annonces/${annonce.id}`);
  await expect(acheteur.getByTestId("detail-annonce")).toContainText(lot.code);
  await acheteur.getByLabel("Mode de paiement").selectOption("sequestre");
  await acheteur.getByRole("button", { name: "Proposer un contrat" }).click();
  await expect(acheteur).toHaveURL(/\/contrats\/[0-9a-f-]+$/);
  const urlContrat = new URL(acheteur.url()).pathname;
  await expect(acheteur.getByTestId("contrat")).toContainText("Proposé");

  // Vendeur : signe
  await vendeur.goto(urlContrat);
  await vendeur.getByRole("button", { name: "Signer le contrat" }).click();
  await expect(vendeur.getByTestId("contrat")).toContainText("Signatures vérifiées");

  // Acheteur : dépose les fonds dans le contrat Sequestre (réseau local, monnaie de test)
  await acheteur.reload();
  await acheteur.getByRole("button", { name: "Déposer les fonds en séquestre" }).click();
  await expect(acheteur.getByTestId("sequestre")).toContainText("fonds bloqués", { timeout: 90_000 });

  // Vendeur : déclare la livraison ; acheteur : réceptionne (transferts signés, événement « livraison » ancré)
  await vendeur.reload();
  await vendeur.getByRole("button", { name: "Déclarer la livraison" }).click();
  await expect(vendeur.getByRole("button", { name: "Déclarer la livraison" })).toBeHidden();
  await acheteur.reload();
  await acheteur.getByRole("button", { name: "Confirmer la réception du lot" }).click();
  await expect(acheteur.getByTestId("contrat")).toContainText("Livré");

  // Nœud validateur (Bureau Certif Bénin) : valide la livraison dès qu'elle est ancrée → séquestre libéré
  const validateur = await (await browser.newContext()).newPage();
  await seConnecter(validateur, "+22997000006");
  await validateur.goto("/validation-livraisons");
  const ligne = validateur.locator(`li[data-lot="${lot.code}"]`);
  await expect(async () => {
    await validateur.reload();
    await expect(ligne).toBeVisible({ timeout: 5_000 });
  }).toPass({ timeout: 180_000 });
  await ligne.getByRole("button", { name: "Valider la livraison" }).click();
  await expect(validateur.getByTestId("message-validation")).toContainText("séquestre libéré", { timeout: 90_000 });

  // Contrat payé : fonds versés au vendeur par le contrat, facture payée
  await acheteur.reload();
  await expect(acheteur.getByTestId("contrat")).toContainText("Payé");
  await expect(acheteur.getByTestId("sequestre")).toContainText("fonds versés au vendeur");
  await expect(acheteur.getByTestId("facture")).toContainText("Payée");
});
