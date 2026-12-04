import { expect, test } from "@playwright/test";

// Vitrine (refonte) : amélioration progressive de la scène 3D. Le contenu est toujours du HTML ; la 3D est un
// bonus chargé après le premier affichage, désactivable, absente avec prefers-reduced-motion et hors ligne.

test("la 3D se charge après le premier affichage et se désactive (choix mémorisé)", async ({ page }) => {
  test.setTimeout(180_000);
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toContainText("La preuve de l'origine");
  // Chromium de test : WebGL logiciel disponible, la scène est chargée en différé
  await expect(page.getByTestId("fond-3d")).toBeVisible({ timeout: 60_000 });
  await page.getByRole("button", { name: "Désactiver les animations 3D" }).click();
  await expect(page.getByTestId("fond-3d")).toHaveCount(0);
  await page.reload();
  await expect(page.getByRole("button", { name: "Activer les animations 3D" })).toBeVisible({ timeout: 30_000 });
  await expect(page.getByTestId("fond-3d")).toHaveCount(0);
});

test("prefers-reduced-motion : version 2D, contenu complet et chiffres lus en base", async ({ page }) => {
  test.setTimeout(120_000);
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await page.waitForTimeout(3000);
  await expect(page.getByTestId("fond-3d")).toHaveCount(0);
  // Le récit est en HTML (la 3D n'est que décorative)
  await expect(page.getByRole("heading", { name: /Le fil de confiance/ })).toBeAttached();
  const chiffres = page.getByTestId("chiffres-vitrine");
  await expect(chiffres).toContainText("lots suivis", { timeout: 30_000 });
  await expect(page.getByTestId("mention-demo")).toContainText("Données de démonstration");
});

test("hors ligne : l'accueil se recharge depuis le cache et retombe en 2D", async ({ page, context }) => {
  test.setTimeout(240_000);
  await page.goto("/");
  // Le service worker s'installe et précache l'application (mais jamais la vitrine 3D)
  await page.waitForFunction(async () => (await navigator.serviceWorker.ready).active?.state === "activated", null, {
    timeout: 90_000,
  });
  await page.waitForFunction(async () => (await caches.keys()).some((k) => k.startsWith("tracabenin-appli-")), null, {
    timeout: 90_000,
  });
  await page.reload(); // la page est désormais contrôlée par le service worker
  await context.setOffline(true);
  await page.reload();
  await expect(page.getByRole("heading", { level: 1 })).toContainText("La preuve de l'origine", { timeout: 60_000 });
  // La scène n'est pas en cache : l'import échoue, la page reste entière, en 2D
  await page.waitForTimeout(5000);
  await expect(page.locator("[data-testid=scene-3d] canvas")).toHaveCount(0);
  await expect(page.getByRole("button", { name: /Se connecter/ })).toBeVisible();
  await context.setOffline(false);
});
