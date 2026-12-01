import { expect, test, type Page } from "@playwright/test";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

// Parcours P3 de bout en bout, contre l'API réelle et les modèles ONNX entraînés :
// photo de noix de cajou → grade affiché ; question à l'assistant en fon ; anomalies trouvées dans le seed.

const FIXTURES = join(dirname(fileURLToPath(import.meta.url)), "fixtures");

async function seConnecter(page: Page, telephone: string) {
  await page.goto("/connexion");
  await page.getByLabel("Numéro de téléphone").fill(telephone);
  await page.getByRole("button", { name: "Recevoir un code" }).click();
  const code = (await page.getByTestId("code-demo").textContent())!.trim();
  await page.getByLabel("Code reçu par SMS").fill(code);
  await page.getByRole("button", { name: "Valider" }).click();
  await expect(page.getByTestId("menu")).toBeVisible();
}

test("photo de noix → grade affiché (producteur de démonstration)", async ({ page }) => {
  test.setTimeout(120_000);
  await seConnecter(page, "+22997000001");
  await page.getByRole("link", { name: "Analyse qualité" }).click();
  await page.getByLabel("Photo de l'échantillon").setInputFiles(join(FIXTURES, "amande_240.png"));
  await page.getByLabel("Humidité mesurée (%)").fill("7");
  await page.getByRole("button", { name: "Analyser la photo" }).click();
  await expect(page.getByTestId("grade")).toHaveText(/^[ABC]$/, { timeout: 60_000 });
  await expect(page.getByTestId("classe")).not.toBeEmpty();
  await expect(page.getByTestId("resultat-qualite")).toContainText("Grade des amandes de cajou");
});

test("question à l'assistant en fon, sans compte", async ({ page }) => {
  await page.goto("/");
  // Sélecteur de langue de l'accueil : la langue choisie est mémorisée pour les pages suivantes
  await page.locator('button[lang="fon"]').click();
  await expect(page.locator('button[lang="fon"]')).toHaveAttribute("aria-pressed", "true");
  await page.goto("/assistant");
  await page.locator("#question").fill("Nɛ̌ un na wlán nyikɔ ce gbɔn ?");
  await page.locator('button[type="submit"]').click();
  await expect(page.getByTestId("reponse")).toContainText("S'inscrire");
  await expect(page.getByTestId("reponse")).toContainText("kɔ́dù");
});

test("l'auditeur voit les anomalies du seed et le rappel des fraudes injectées", async ({ page }) => {
  test.setTimeout(600_000);
  await seConnecter(page, "+22997000009");
  await page.getByRole("link", { name: "Anomalies" }).click();
  await page.getByRole("button", { name: "Relancer la détection" }).click();
  await expect(page.getByTestId("rappel")).toContainText(/Rappel : (9\d|100)/, { timeout: 540_000 });
  await expect(page.getByTestId("liste-anomalies")).toContainText(/z = \d/);
});
