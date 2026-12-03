import { expect, test, type Page } from "@playwright/test";

// Parcours P7 de bout en bout contre l'API réelle et le seed :
//  - hors ligne (A3.6) : en mode avion, une récolte puis un lot sont saisis ; à la reconnexion, la file IndexedDB est
//    rejouée avec des clés d'idempotence : les deux objets sont créés, une seule fois ;
//  - USSD (A3.8, SIMULÉ) : déclaration d'une récolte de bout en bout par le menu *123# du téléphone basique.
// Producteurs génériques du seed (numéros +2299610xxxx) : la limite de 3 codes OTP par numéro et par 10 minutes
// s'applique aussi aux tests, les comptes de démonstration servent déjà aux autres parcours.

async function seConnecter(page: Page, telephone: string) {
  await page.goto("/connexion");
  await page.getByLabel("Numéro de téléphone").fill(telephone);
  await page.getByRole("button", { name: "Recevoir un code" }).click();
  const code = (await page.getByTestId("code-demo").textContent())!.trim();
  await page.getByLabel("Code reçu par SMS").fill(code);
  await page.getByRole("button", { name: "Valider" }).click();
  await expect(page.getByTestId("menu")).toBeVisible();
}

/** Appel d'API authentifié depuis la page (jeton du localStorage). */
async function apiPage<T>(page: Page, chemin: string): Promise<{ corps: T; total: string | null }> {
  return (await page.evaluate(async (c) => {
    const jeton = JSON.parse(localStorage.getItem("tracabenin.jetons")!).jeton_acces;
    const r = await fetch(`/api/v1${c}`, { headers: { Authorization: `Bearer ${jeton}` }, cache: "no-store" });
    return { corps: await r.json(), total: r.headers.get("X-Total") };
  }, chemin)) as { corps: T; total: string | null };
}

/** Navigation interne sans rechargement (le routeur écoute popstate) : marche aussi en mode avion. */
async function allerA(page: Page, chemin: string) {
  // Code exécuté dans le navigateur (chaîne : les types du DOM ne sont pas chargés pour les fichiers e2e)
  await page.evaluate(`history.pushState({}, "", ${JSON.stringify(chemin)}); dispatchEvent(new PopStateEvent("popstate"));`);
}

test("hors ligne : récolte et lot saisis en mode avion, synchronisés sans doublon", async ({ page, context }) => {
  test.setTimeout(300_000);
  await seConnecter(page, "+22996100001");
  const parcelles = (await apiPage<{ id: string; nom: string }[]>(page, "/parcelles?taille=200")).corps;
  const p = parcelles[0];
  const lotsAvant = Number((await apiPage(page, "/lots?taille=1")).total);
  const kgRecolte = 300 + (Date.now() % 97); // quantité unique pour retrouver la récolte
  // En ligne d'abord : les écrans utilisés sont ouverts une fois (le service worker garde leurs données)
  await allerA(page, "/lots/nouveau");
  await expect(page.getByLabel(new RegExp(p.nom))).toBeVisible();
  await allerA(page, `/parcelles/${p.id}`);
  await expect(page.getByTestId("recoltes")).toBeVisible();

  // Mode avion
  await context.setOffline(true);
  await page.getByTestId("recoltes").getByLabel("Quantité (kg)").fill(String(kgRecolte));
  await page.getByTestId("recoltes").getByRole("button", { name: "Déclarer une récolte" }).click();
  await expect(page.getByText(/Pas de réseau : saisie enregistrée/)).toBeVisible();
  await expect(page.getByTestId("bandeau-hors-ligne")).toContainText("Hors ligne");
  await expect(page.getByTestId("bandeau-hors-ligne")).toContainText("1 saisie(s) en attente");

  await allerA(page, "/lots/nouveau");
  await page.getByLabel(new RegExp(p.nom)).fill("150");
  await page.getByRole("button", { name: "Créer le lot" }).click();
  await expect(page.getByTestId("lot-en-file")).toBeVisible();
  await expect(page.getByTestId("bandeau-hors-ligne")).toContainText("2 saisie(s) en attente");
  await page.getByRole("button", { name: "Voir" }).click();
  await expect(page.getByTestId("file-attente")).toContainText(`Récolte de ${kgRecolte} kg`);

  // Retour du réseau : synchronisation automatique (événement « online » ou nouvelle tentative toutes les 20 s),
  // dans l'ordre : la récolte avant le lot qui l'utilise
  await context.setOffline(false);
  await expect(page.getByTestId("resultat-synchro")).toContainText("2 saisie(s) envoyée(s), 0 refusée(s)", { timeout: 60_000 });

  const recoltes = (await apiPage<{ quantite_kg: number }[]>(page, `/parcelles/${p.id}/recoltes`)).corps;
  expect(recoltes.filter((r) => r.quantite_kg === kgRecolte)).toHaveLength(1);
  const lotsApres = Number((await apiPage(page, "/lots?taille=1")).total);
  expect(lotsApres).toBe(lotsAvant + 1);
});

test("USSD *123# : déclaration de récolte sur le téléphone basique (SIMULÉ)", async ({ page }) => {
  test.setTimeout(180_000);
  await seConnecter(page, "+22996100002");
  const p = (await apiPage<{ id: string; nom: string }[]>(page, "/parcelles?taille=200")).corps;
  const avant = (await apiPage<unknown[]>(page, `/parcelles/${p.sort((a, b) => a.nom.localeCompare(b.nom))[0].id}/recoltes`)).corps.length;
  await page.getByRole("link", { name: "Téléphone basique" }).click();
  await expect(page.getByText(/SIMULÉ : ce téléphone imite/)).toBeVisible();
  const saisie = page.getByLabel("Saisie du clavier");
  const ecran = page.getByTestId("ecran-ussd");
  await saisie.fill("*123#");
  await saisie.press("Enter");
  await expect(ecran).toContainText("1. Déclarer une récolte");
  await saisie.fill("1");
  await saisie.press("Enter");
  await expect(ecran).toContainText("Choisissez la parcelle");
  await saisie.fill("1");
  await saisie.press("Enter");
  await expect(ecran).toContainText("Quantité récoltée (kg)");
  await saisie.fill("180");
  await saisie.press("Enter");
  await expect(ecran).toContainText("Confirmer : 180 kg");
  await saisie.fill("1");
  await saisie.press("Enter");
  await expect(ecran).toContainText("Récolte enregistrée");
  const apres = (await apiPage<unknown[]>(page, `/parcelles/${p[0].id}/recoltes`)).corps.length;
  expect(apres).toBe(avant + 1);

  // SMS entrant : AIDE puis RECOLTE
  await page.getByRole("tab", { name: "SMS" }).click();
  await page.getByLabel("Message SMS").fill("AIDE");
  await page.getByRole("button", { name: "Envoyer le SMS" }).click();
  await expect(page.getByTestId("fil-sms")).toContainText("envoyez RECOLTE <parcelle> <kg>");
});
