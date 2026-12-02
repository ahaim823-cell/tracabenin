import { expect, test, type Page } from "@playwright/test";

// Parcours P6 de bout en bout contre l'API réelle et le seed : une coopérative diffuse un avis ciblé → le
// producteur adhérent le reçoit en notification et l'ouvre ; puis il suit un module de formation, réussit le quiz
// et voit son tableau de bord et ses badges.

async function seConnecter(page: Page, telephone: string) {
  await page.goto("/connexion");
  await page.getByLabel("Numéro de téléphone").fill(telephone);
  await page.getByRole("button", { name: "Recevoir un code" }).click();
  const code = (await page.getByTestId("code-demo").textContent())!.trim();
  await page.getByLabel("Code reçu par SMS").fill(code);
  await page.getByRole("button", { name: "Valider" }).click();
  await expect(page.getByTestId("menu")).toBeVisible();
}

test("une coopérative diffuse un avis → le producteur le reçoit, puis suit une formation", async ({ browser }) => {
  test.setTimeout(420_000);
  const titre = `Pesée gratuite ${Date.now()}`;
  const coop = await (await browser.newContext()).newPage();
  await seConnecter(coop, "+22997000002");
  await coop.getByRole("link", { name: "Avis et annonces" }).click();
  await coop.getByLabel("Titre").fill(titre);
  await coop.getByLabel("Message").fill("Balance contrôlée disponible au magasin de Savalou toute la semaine.");
  await coop.getByLabel("Filière ciblée").selectOption("anacarde");
  await coop.getByRole("button", { name: "Diffuser" }).click();
  await expect(coop.getByTestId("diffusion-envoyee")).toContainText("destinataire(s)", { timeout: 60_000 });
  await expect(coop.getByTestId("diffusions")).toContainText(titre);

  const producteur = await (await browser.newContext()).newPage();
  await seConnecter(producteur, "+22997000001");
  await producteur.goto("/notifications");
  const notif = producteur.locator("li[data-type='diffusion_avis']", { hasText: titre });
  await expect(notif).toBeVisible();
  await notif.getByRole("link", { name: "Ouvrir" }).click();
  await expect(producteur.getByTestId("diffusion")).toContainText("Balance contrôlée disponible");
  // Journal d'envoi : canal app réel, SMS SIMULÉ (préférences du producteur de démonstration)
  await producteur.goto("/notifications");
  await expect(producteur.getByTestId("journal-envois")).toContainText("SIMULÉ (non envoyé)");

  // Même session (la limite de 3 codes OTP par numéro et par 10 minutes s'applique aussi aux tests) :
  // le producteur suit un module, réussit le quiz et voit son tableau de bord
  const page = producteur;
  await page.goto("/formation/pesticides-securite");
  await expect(page.getByTestId("audio").locator("audio")).toHaveCount(2);
  // Bonnes réponses du module « Traiter sans danger » : toujours le premier choix
  const quiz = page.getByTestId("quiz");
  const questions = quiz.locator("fieldset");
  for (let i = 0; i < (await questions.count()); i++) await questions.nth(i).getByRole("radio").first().check();
  await page.getByRole("button", { name: "Valider mes réponses" }).click();
  await expect(page.getByTestId("resultat-quiz")).toContainText("Réussi : 100 %");
  await page.goto("/pilotage");
  await expect(page.getByTestId("kpi")).toBeVisible({ timeout: 60_000 });
  await expect(page.getByTestId("badges")).toContainText("Producteur formé");
});
