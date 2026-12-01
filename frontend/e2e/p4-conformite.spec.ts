import { expect, test, type Page } from "@playwright/test";

// Parcours P4 de bout en bout contre l'API réelle et le seed : certificat d'origine du lot vedette (PDF non
// officiel vérifiable publiquement), rappel lancé par l'administration → notification visible par la coopérative.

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
async function apiPage<T>(page: Page, chemin: string): Promise<T> {
  return page.evaluate(async (c) => {
    const jetons = JSON.parse(localStorage.getItem("tracabenin.jetons") ?? "{}");
    const r = await fetch(`/api/v1${c}`, { headers: { Authorization: `Bearer ${jetons.jeton_acces}` } });
    return r.json();
  }, chemin) as Promise<T>;
}

test("certificat d'origine du lot vedette, vérifiable sans compte", async ({ page }) => {
  test.setTimeout(180_000);
  const vedette = (await (await page.request.get("/api/v1/public/lot-vedette")).json()).code as string;
  await seConnecter(page, "+22997000005");
  await page.goto(`/lots/${vedette}`);
  await expect(page.getByTestId("checklist")).toContainText("Exigences sanitaires de l'Union européenne", { timeout: 60_000 });
  // Analyses du laboratoire de démonstration présentes dans le seed (marquées SIMULÉ)
  await expect(page.getByTestId("analyses-labo")).toContainText("Aflatoxines");
  await expect(page.getByTestId("carbone-total")).toContainText("kg CO₂e");
  await page.getByRole("button", { name: "Générer : Certificat d'origine" }).click();
  const documents = page.getByTestId("liste-documents");
  await expect(documents).toContainText("Certificat d'origine · TB-CO-", { timeout: 60_000 });
  await documents.getByRole("link", { name: "Vérifier" }).first().click();
  const verification = page.getByTestId("verification-document");
  await expect(verification).toContainText("Certificat d'origine");
  await expect(verification).toContainText("NON OFFICIEL");
  await expect(verification).toContainText(vedette);
});

test("rappel lancé par l'administration → notification visible par la coopérative", async ({ browser }) => {
  test.setTimeout(240_000);
  const coop = await (await browser.newContext()).newPage();
  await seConnecter(coop, "+22997000002");
  const moi = await apiPage<{ organisation: { id: string } }>(coop, "/moi");
  const vedette = (await (await coop.request.get("/api/v1/public/lot-vedette")).json()).code as string;
  const lots = await apiPage<{ code: string; statut: string; detenteur_org_id: string }[]>(coop, "/lots?taille=200");
  const cible = lots.find((l) => l.code !== vedette && l.detenteur_org_id === moi.organisation.id && ["cree", "stocke"].includes(l.statut));
  expect(cible, "un lot détenu par la coopérative de Savalou").toBeTruthy();

  const admin = await (await browser.newContext()).newPage();
  await seConnecter(admin, "+22990000000");
  await admin.goto(`/rappels?lot=${cible!.code}`);
  await admin.getByRole("button", { name: "Voir les lots concernés" }).click();
  await expect(admin.getByTestId("apercu-rappel")).toContainText(cible!.code);
  await admin.getByLabel("Motif du rappel").fill("Test de bout en bout : contamination suspectée");
  await admin.getByRole("button", { name: /Rappeler les \d+ lot\(s\)/ }).click();
  await expect(admin.getByTestId("rappel-lance")).toContainText("organisation(s) prévenue(s)", { timeout: 60_000 });

  // Côté coopérative : la notification du rappel est visible
  await coop.goto("/notifications");
  const notifs = coop.getByTestId("notifications");
  await expect(notifs).toContainText("RAPPEL de produits");
  await expect(notifs).toContainText(cible!.code);
  await expect(notifs).toContainText("contamination suspectée");
});
