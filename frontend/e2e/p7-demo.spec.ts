import { expect, test, type Browser, type Page } from "@playwright/test";

// Script de démonstration de 5 minutes (docs/DEMO.md), automatisé de bout en bout contre l'API réelle, la base du
// seed et le nœud blockchain. Un passage vert la veille de la démo garantit que chaque étape du script fonctionne.

async function seConnecter(browser: Browser, telephone: string): Promise<Page> {
  const page = await (await browser.newContext()).newPage();
  await page.goto("/connexion");
  await page.getByLabel("Numéro de téléphone").fill(telephone);
  await page.getByRole("button", { name: "Recevoir un code" }).click();
  const code = (await page.getByTestId("code-demo").textContent())!.trim();
  await page.getByLabel("Code reçu par SMS").fill(code);
  await page.getByRole("button", { name: "Valider" }).click();
  await expect(page.getByTestId("menu")).toBeVisible();
  return page;
}

test("script de démonstration de 5 minutes", async ({ page, request, browser }) => {
  test.setTimeout(600_000);
  const { code } = await (await request.get("/api/v1/public/lot-vedette")).json();
  await expect
    .poll(async () => (await (await request.get(`/api/v1/scan/${code}/verification-express`)).json()).statut, { timeout: 180_000 })
    .toBe("verifie");

  // 0:00 — Scan du lot vedette sans compte : vérifié, histoire, label
  await page.goto("/");
  await page.getByRole("button", { name: /Voir un exemple/ }).click();
  await expect(page.getByTestId("statut-verification")).toContainText("Origine vérifiée");
  await expect(page.getByTestId("producteur").first()).toContainText("Koffi Agbo");
  await expect(page.getByTestId("parcours-public")).toContainText("Port autonome de Cotonou");
  await expect(page.getByTestId("label-made-in-benin")).toBeVisible();

  // 0:45 — Passeport UE
  await page.getByTestId("lien-passeport").click();
  await expect(page.getByTestId("passeport-carbone")).toBeVisible();

  // 1:15 — Vérification express : vert pour le lot vedette, pas vert pour un code inconnu
  await page.goto("/verifier");
  await page.getByLabel("Code", { exact: true }).fill(code);
  await page.getByRole("button", { name: "Vérifier", exact: true }).click();
  await expect(page.getByTestId("feu")).toHaveAttribute("data-couleur", "vert");
  await page.getByLabel("Code", { exact: true }).fill("TB-ACJ-2026-ZZZZZZ");
  await page.getByRole("button", { name: "Vérifier", exact: true }).click();
  await expect(page.getByTestId("feu")).not.toHaveAttribute("data-couleur", "vert");

  // 1:45 — Producteur : récolte déclarée par USSD (*123#). En démo, c'est Koffi (+22997000001) ; ici un autre
  // producteur du seed, car Koffi se connecte déjà dans les parcours P3, P5 et P6 et la limite de 3 codes OTP par
  // numéro et par 10 minutes (A17.2) s'applique aussi à la suite de tests.
  const producteur = await seConnecter(browser, "+22996100003");
  await producteur.getByRole("link", { name: "Téléphone basique" }).click();
  const saisie = producteur.getByLabel("Saisie du clavier");
  for (const touche of ["*123#", "1", "1", "250", "1"]) {
    await saisie.fill(touche);
    await saisie.press("Enter");
    await expect(saisie).toHaveValue("");
  }
  await expect(producteur.getByTestId("ecran-ussd")).toContainText("Récolte enregistrée");

  // 3:15 — Auditeur : anomalies du seed (fraudes injectées)
  const auditeur = await seConnecter(browser, "+22997000009");
  await auditeur.getByRole("link", { name: "Anomalies" }).click();
  await expect(auditeur.getByTestId("liste-anomalies")).toContainText(/z = \d/, { timeout: 60_000 });

  // 3:50 — Jumeau numérique : camions en route vers le port
  await auditeur.goto("/jumeau");
  await expect(auditeur.getByTestId("en-transit")).toContainText(/[1-9]\d* transport\(s\) en route/, { timeout: 60_000 });
  await expect(auditeur.getByTestId("transports-jumeau")).toContainText("Port autonome de Cotonou");

  // 4:20 — Pilotage
  await auditeur.goto("/pilotage");
  await expect(auditeur.getByTestId("kpi")).toBeVisible({ timeout: 60_000 });

  // 4:40 — Honnêteté : la liste des modules SIMULÉS / DÉMO
  await auditeur.goto("/admin");
  await expect(auditeur.getByTestId("modules-simules")).toContainText("USSD / SMS opérateur");
  await expect(auditeur.getByTestId("modules-simules")).toContainText("Mobile money");
});
