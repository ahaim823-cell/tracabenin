import { expect, test } from "@playwright/test";

// Parcours de bout en bout P0 sur un écran mobile, contre l'API et la base réelles :
// inscription d'un producteur → connexion par OTP (SMS SIMULÉ) → tableau de bord → déconnexion,
// puis connexion de l'administrateur et consultation de la page des modules simulés.

const telephoneUnique = () => `+22966${String(Date.now()).slice(-6)}`;

test("un producteur s'inscrit, se connecte par OTP et voit son tableau de bord", async ({ page }) => {
  const tel = telephoneUnique();
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "TraçaBénin" })).toBeVisible();

  await page.getByRole("button", { name: "Créer un compte" }).click();
  await page.getByLabel("Votre nom").fill("Afiavi Houngbo");
  await page.getByLabel("Numéro de téléphone").fill(tel);
  await page.getByLabel("Commune").fill("Savalou");
  await page.getByRole("button", { name: "Créer mon compte" }).click();
  await expect(page.getByText("Compte créé")).toBeVisible();

  await page.getByRole("button", { name: "Se connecter" }).click();
  await page.getByLabel("Numéro de téléphone").fill(tel);
  await page.getByRole("button", { name: "Recevoir un code" }).click();
  const code = (await page.getByTestId("code-demo").textContent())!.trim();
  expect(code).toMatch(/^\d{6}$/);
  await page.getByLabel("Code reçu par SMS").fill(code);
  await page.getByRole("button", { name: "Valider" }).click();

  await expect(page.getByRole("heading", { name: "Bonjour Afiavi Houngbo" })).toBeVisible();
  await expect(page.getByTestId("roles")).toContainText("Producteur");
  // Un producteur n'a pas accès à l'administration
  await expect(page.getByRole("button", { name: "Administration" })).toHaveCount(0);

  await page.getByRole("button", { name: "Se déconnecter" }).click();
  await expect(page.getByRole("button", { name: "Se connecter" })).toBeVisible();
  await page.goto("/tableau");
  await expect(page).toHaveURL(/\/connexion$/);
});

test("l'interface change de langue (yoruba) et le choix est mémorisé", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Yorùbá" }).click();
  await expect(page.getByRole("button", { name: "Wọlé" })).toBeVisible();
  await page.reload();
  await expect(page.getByRole("button", { name: "Wọlé" })).toBeVisible();
});

test("l'administrateur consulte les modules SIMULÉS", async ({ page }) => {
  await page.goto("/connexion");
  await page.getByLabel("Numéro de téléphone").fill(process.env.ADMIN_TELEPHONE ?? "+22990000000");
  await page.getByRole("button", { name: "Recevoir un code" }).click();
  const code = (await page.getByTestId("code-demo").textContent())!.trim();
  await page.getByLabel("Code reçu par SMS").fill(code);
  await page.getByRole("button", { name: "Valider" }).click();
  await page.getByRole("button", { name: "Administration" }).click();
  const modules = page.getByTestId("modules-simules");
  await expect(modules).toContainText("SMS / OTP");
  await expect(modules).toContainText("SIMULÉ");
});
