import { expect, test } from "@playwright/test";
import { execFile } from "node:child_process";
import { promisify } from "node:util";
import { existsSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

// Parcours P2 de bout en bout, contre l'API, la base et le nœud blockchain réels :
// scan du lot vedette → badge « Origine vérifiée » ; falsification en base → « Non conforme » ; restauration.
// La falsification passe par le script de démonstration du backend (accès direct à la base).

const BACKEND = join(dirname(fileURLToPath(import.meta.url)), "..", "..", "backend");
const PYTHON =
  process.env.E2E_PYTHON ??
  [join(BACKEND, ".venv", "Scripts", "python.exe"), join(BACKEND, ".venv", "bin", "python")].find((p) => existsSync(p)) ??
  "python";

const executer = promisify(execFile);

/** Appel asynchrone (ne bloque pas le navigateur) et borné dans le temps : Python démarre lentement sur certaines machines. */
async function script(...args: string[]): Promise<string> {
  const { stdout } = await executer(PYTHON, ["-m", "app.scripts.demo_alteration", ...args], {
    cwd: BACKEND,
    encoding: "utf-8",
    timeout: 180_000,
    env: { ...process.env, PYTHONIOENCODING: "utf-8" },
  });
  return stdout;
}

test.describe.configure({ mode: "serial" });

test("scan du lot vedette : vérifié, puis non conforme après falsification en base", async ({ page, request }) => {
  test.setTimeout(600_000);
  const { code } = await (await request.get("/api/v1/public/lot-vedette")).json();
  // Le travailleur d'arrière-plan ancre les empreintes : on attend que le lot vedette soit entièrement ancré
  await expect
    .poll(async () => (await (await request.get(`/api/v1/scan/${code}/verification-express`)).json()).statut, { timeout: 120_000 })
    .toBe("verifie");

  // Depuis l'accueil, sans compte : « Voir un exemple »
  await page.goto("/");
  await page.getByRole("button", { name: /Voir un exemple/ }).click();
  await expect(page).toHaveURL(new RegExp(`/scan/${code}$`));
  const statut = page.getByTestId("statut-verification");
  await expect(statut).toHaveAttribute("data-statut", "verifie");
  await expect(statut).toContainText("Origine vérifiée");
  await expect(page.getByTestId("fiche-publique")).toContainText("Savalou");
  await expect(page.getByTestId("producteur").first()).toContainText("Koffi Agbo");
  await expect(page.getByTestId("parcours-public")).toContainText("Port autonome de Cotonou");
  await expect(page.getByTestId("ancrages-publics")).toContainText("Bloc n°");
  await expect(page.getByTestId("carte")).toBeVisible();

  // Falsification directe de la base : la page passe au rouge
  await script("x", "--restaurer"); // au cas où une démo précédente n'aurait pas été restaurée
  try {
    expect(await script(code)).toContain("FRAUDE SIMULÉE");
    await page.reload();
    await expect(statut).toHaveAttribute("data-statut", "non_conforme");
    await expect(statut).toContainText("Non conforme");
    // Vérification express : feu rouge
    await page.goto("/verifier");
    await page.getByLabel("Code").fill(code);
    await page.getByRole("button", { name: "Vérifier", exact: true }).click();
    await expect(page.getByTestId("feu")).toHaveAttribute("data-couleur", "rouge");
  } finally {
    await script(code, "--restaurer");
  }
  await page.goto(`/scan/${code}`);
  await expect(page.getByTestId("statut-verification")).toHaveAttribute("data-statut", "verifie");
});

test("vérification express en moins de 5 s, page disponible en yoruba", async ({ page, request }) => {
  const { code } = await (await request.get("/api/v1/public/lot-vedette")).json();
  await page.goto("/verifier");
  const debut = Date.now();
  await page.getByLabel("Code").fill(code.toLowerCase());
  await page.getByRole("button", { name: "Vérifier", exact: true }).click();
  await expect(page.getByTestId("feu")).toHaveAttribute("data-couleur", "vert");
  expect(Date.now() - debut).toBeLessThan(5000);
  await page.getByRole("link", { name: "Voir l'histoire du produit" }).click();
  await page.getByRole("button", { name: "Yorùbá" }).click();
  await expect(page.getByTestId("statut-verification")).toContainText("Orísun ti jẹ́rìí");
  await page.getByRole("button", { name: "Français" }).click();
});
