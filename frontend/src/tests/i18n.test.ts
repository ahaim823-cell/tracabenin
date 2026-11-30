import { describe, expect, it } from "vitest";
import { ressources } from "../i18n";

/** Aplatit un objet de traductions en liste de clés « a.b.c ». */
function cles(objet: object, prefixe = ""): string[] {
  return Object.entries(objet).flatMap(([k, v]) =>
    typeof v === "object" && v !== null ? cles(v, `${prefixe}${k}.`) : [`${prefixe}${k}`],
  );
}

// Libellés clés qui DOIVENT exister en fon et en yoruba (parcours producteur de base)
const CLES_ESSENTIELLES = [
  "accueil.connexion",
  "accueil.inscription",
  "connexion.telephone",
  "connexion.envoyer_code",
  "connexion.code",
  "connexion.valider",
  "inscription.nom",
  "commun.ecouter",
  "commun.retour",
  "acteur.producteur",
  "acteur.cooperative",
  "filiere.anacarde",
  "filiere.ananas",
  "filiere.soja",
  "filiere.karite",
  "tableau.deconnexion",
  "erreur.otp_invalide",
  "erreur.reseau",
];

describe("traductions", () => {
  const fr = cles(ressources.fr);

  it("l'anglais couvre toutes les clés françaises", () => {
    expect(cles(ressources.en).sort()).toEqual(fr.sort());
  });

  it.each(["fon", "yo"] as const)("%s contient tous les libellés clés, non vides", (langue) => {
    const presentes = cles(ressources[langue]);
    for (const cle of CLES_ESSENTIELLES) {
      expect(presentes, cle).toContain(cle);
      const valeur = cle.split(".").reduce<unknown>((o, k) => (o as Record<string, unknown>)[k], ressources[langue]);
      expect(String(valeur).trim().length, cle).toBeGreaterThan(0);
    }
  });

  it.each(["fon", "yo"] as const)("%s ne contient aucune clé inconnue du français", (langue) => {
    const inconnues = cles(ressources[langue]).filter((c) => !fr.includes(c) && !c.startsWith("_"));
    expect(inconnues).toEqual([]);
  });

  it("les traductions fon et yoruba sont signalées comme à valider", () => {
    expect(ressources.fon._avertissement).toMatch(/relire/);
    expect(ressources.yo._avertissement).toMatch(/relire/);
  });
});

describe("clés utilisées dans le code", () => {
  it("chaque t(\"…\") littéral existe en français", async () => {
    const { readdirSync, readFileSync, statSync } = await import("node:fs");
    const { join } = await import("node:path");
    const fichiers: string[] = [];
    const parcourir = (dossier: string) => {
      for (const nom of readdirSync(dossier)) {
        const chemin = join(dossier, nom);
        if (statSync(chemin).isDirectory()) {
          if (nom !== "tests") parcourir(chemin);
        } else if (/\.tsx?$/.test(nom)) fichiers.push(chemin);
      }
    };
    parcourir(join(__dirname, ".."));
    const connues = new Set(cles(ressources.fr));
    const manquantes = new Set<string>();
    for (const f of fichiers) {
      for (const m of readFileSync(f, "utf-8").matchAll(/\bt\(\s*"([a-z_]+(?:\.[a-z_]+)+)"/g)) {
        if (!connues.has(m[1])) manquantes.add(`${m[1]} (${f.split(/[\\/]/).pop()})`);
      }
    }
    expect([...manquantes]).toEqual([]);
  });
});
