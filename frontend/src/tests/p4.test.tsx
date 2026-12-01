import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { createHash } from "node:crypto";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { FournisseurAuth } from "../auth/ContexteAuth";
import { ConformiteLot, ScanConformiteBlocs } from "../composants/Conformite";
import type { ScanConformite } from "../api/typesConformite";
import { Certifications } from "../pages/Certifications";
import { Notifications } from "../pages/Notifications";
import { sha256Fichier } from "../pages/PagesPubliques";
import { Rappels } from "../pages/Rappels";
import { SaisieLabo } from "../pages/SaisieLabo";

function reponse(statut: number, corps: unknown) {
  return Promise.resolve(new Response(JSON.stringify(corps), { status: statut }));
}

function utilisateur(roles: string[], orgId = "o1") {
  return {
    id: "u1",
    nom: "Test",
    telephone: "+22997000009",
    langue: "fr",
    roles,
    organisation: { id: orgId, type_acteur: "institution", nom: "Org", commune: "Cotonou", departement: null, kyc_statut: "verifie", did: null },
    actif: true,
  };
}

function rendre(chemin: string, motif: string, element: React.ReactNode) {
  localStorage.setItem("tracabenin.jetons", JSON.stringify({ jeton_acces: "a", jeton_refresh: "r", expire_dans_s: 900 }));
  return render(
    <MemoryRouter initialEntries={[chemin]}>
      <FournisseurAuth>
        <Routes>
          <Route path={motif} element={element} />
        </Routes>
      </FournisseurAuth>
    </MemoryRouter>,
  );
}

afterEach(() => {
  vi.restoreAllMocks();
  localStorage.clear();
});

const CHECKLIST = {
  lot: "TB-ACJ-2026-AAAAAA",
  filiere: "anacarde",
  marche: "UE",
  marche_libelle: "Union européenne",
  conforme: false,
  manquantes_obligatoires: ["Exigences sanitaires : Analyse d'aflatoxines conforme"],
  normes: [
    {
      code: "ue_sanitaire",
      nom: "Exigences sanitaires de l'Union européenne",
      organisme: "UE",
      obligatoire: true,
      statut: "non_conforme",
      exigences: [
        { code: "tracabilite_complete", libelle: "Traçabilité complète", statut: "rempli", detail: "1 parcelle(s) d'origine, chaîne intègre" },
        { code: "analyse_aflatoxines", libelle: "Analyse d'aflatoxines conforme", statut: "manquant", detail: "Aucune analyse enregistrée" },
      ],
    },
  ],
  hors_champ: [{ code: "eudr", nom: "EUDR", raison: "hors champ" }],
  documents: [{ type: "certificat_origine", libelle: "Certificat d'origine", genere: false, document_id: null }],
  avertissement: "Check-list simplifiée",
};

describe("conformité d'un lot", () => {
  it("affiche la check-list, change de marché et génère un document d'export", async () => {
    const appels: string[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation((url, init) => {
      const c = String(url);
      appels.push(`${init?.method ?? "GET"} ${c}`);
      if (c.includes("/conformite/checklist")) return reponse(200, { ...CHECKLIST, marche: c.includes("USA") ? "USA" : "UE" });
      if (c.endsWith("/documents/certificat_origine")) return reponse(201, {});
      if (c.includes("/carbone"))
        return reponse(200, {
          lot: "x", formule: "E = …", perimetre: "Champ → port", e_intrants: 0, e_transport: 51.36, e_transformation: 0, e_total: 51.36,
          kg_co2e_par_kg: 0.022, par_etape: { transport: 51.36 }, postes: [], notes: [],
        });  // prettier-ignore
      return reponse(200, []);
    });
    rendre("/l", "/l", <ConformiteLot code="TB-ACJ-2026-AAAAAA" peutAgir peutRappeler />);
    const u = userEvent.setup();
    const norme = await screen.findByTestId("norme-ue_sanitaire");
    expect(norme).toHaveTextContent("Obligatoire");
    expect(within(norme).getByText(/Aucune analyse enregistrée/)).toBeInTheDocument();
    expect(screen.getByTestId("verdict-conformite").dataset.conforme).toBe("false");
    expect(screen.getByText(/Hors champ pour ce lot : EUDR/)).toBeInTheDocument();
    expect(await screen.findByTestId("carbone-total")).toHaveTextContent("51,4 kg CO₂e");
    await u.selectOptions(screen.getByLabelText("Marché de destination"), "USA");
    await waitFor(() => expect(appels.some((a) => a.includes("marche=USA"))).toBe(true));
    await u.click(screen.getByRole("button", { name: "Générer : Certificat d'origine" }));
    await waitFor(() => expect(appels).toContain("POST /api/v1/lots/TB-ACJ-2026-AAAAAA/documents/certificat_origine"));
    expect(screen.getByTestId("lien-rappel")).toHaveAttribute("href", "/rappels?lot=TB-ACJ-2026-AAAAAA");
  });
});

describe("robustesse", () => {
  it("des réponses inattendues laissent les blocs vides sans casser la fiche du lot", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(() => reponse(200, { autre: "chose" }));
    rendre("/l", "/l", <ConformiteLot code="TB-ACJ-2026-AAAAAA" peutAgir peutRappeler={false} />);
    expect(await screen.findByTestId("checklist")).toBeInTheDocument();
    await waitFor(() => expect(screen.getByTestId("carbone")).toBeInTheDocument());
    expect(screen.queryByTestId("verdict-conformite")).not.toBeInTheDocument();
    expect(screen.queryByTestId("carbone-total")).not.toBeInTheDocument();
    expect(screen.queryByTestId("lien-rappel")).not.toBeInTheDocument();
  });
});

describe("rappel", () => {
  it("montre l'aperçu des lots liés puis lance le rappel avec le motif", async () => {
    const corps: unknown[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation((url, init) => {
      const c = String(url);
      if (c.endsWith("/moi")) return reponse(200, utilisateur(["auditeur"]));
      if (c.includes("/rappels/apercu"))
        return reponse(200, {
          lot: "TB-ACJ-2026-AAAAAA", duree_ms: 12, nombre: 2,
          lots: [
            { code: "TB-ACJ-2026-AAAAAA", raison: "lot_origine", statut: "cree", quantite_kg: 400 },
            { code: "TB-ACJ-2026-BBBBBB", raison: "meme_parcelle", statut: "stocke", quantite_kg: 600 },
          ],
        });  // prettier-ignore
      if (c.endsWith("/rappels") && init?.method === "POST") {
        corps.push(JSON.parse(String(init.body)));
        return reponse(201, { id: "r1", motif: "Aflatoxines", lot_origine: "TB-ACJ-2026-AAAAAA", nombre_lots: 2, statut: "lance", organisations_notifiees: 2 });
      }
      return reponse(200, []);
    });
    rendre("/rappels?lot=TB-ACJ-2026-AAAAAA", "/rappels", <Rappels />);
    const u = userEvent.setup();
    expect(await screen.findByLabelText("Code du lot en cause")).toHaveValue("TB-ACJ-2026-AAAAAA");
    await u.click(screen.getByRole("button", { name: "Voir les lots concernés" }));
    const apercu = await screen.findByTestId("apercu-rappel");
    expect(apercu).toHaveTextContent("2 lot(s) concerné(s)");
    expect(apercu).toHaveTextContent("même parcelle, même campagne");
    await u.click(screen.getByLabelText("Motif du rappel"));
    await u.paste("Aflatoxines au-dessus de la limite");
    await u.click(screen.getByRole("button", { name: "Rappeler les 2 lot(s) et prévenir les acteurs" }));
    expect(await screen.findByTestId("rappel-lance")).toHaveTextContent("2 organisation(s) prévenue(s)");
    expect(corps[0]).toEqual({ lot: "TB-ACJ-2026-AAAAAA", motif: "Aflatoxines au-dessus de la limite" });
  });
});

describe("page de scan enrichie", () => {
  const DONNEES: ScanConformite = {
    certifications: [{ standard: "fairtrade", nom: "Fairtrade", numero: "TB-CERT-1", titulaire: "Coop", certificateur: "Bureau", expire_le: "2028-05-31", verification: "/certificat/c1" }],
    environnement: {
      carbone_kg_co2e: 51.36, carbone_kg_co2e_par_kg: 0.022, carbone_par_etape: { transport: 51.36 }, carbone_perimetre: "Champ → port",
      zero_deforestation: true, imagerie_simulee: true, arbres_par_ha_moyen: 100, agroforesterie: ["verger"], modes: ["conversion_bio"],
    },
    social: { nb_producteurs: 1, part_producteur: 0.5333 },
    avis: { moyenne: null, nombre: 0, commentaires: [] },
    rappel: { motif: "Aflatoxines", date: "2026-12-01" },
    passeport: "/passeport/TB-ACJ-2026-AAAAAA",
  };  // prettier-ignore

  it("affiche rappel, certifications, environnement SIMULÉ, part du producteur et envoie un avis", async () => {
    const corps: Record<string, unknown>[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation((_url, init) => {
      corps.push(JSON.parse(String(init?.body)));
      return reponse(201, { enregistre: true, avis: { moyenne: 4, nombre: 1, commentaires: [{ note: 4, commentaire: "Très bon", jour: "2026-12-01" }] } });
    });
    render(
      <MemoryRouter>
        <ScanConformiteBlocs code="TB-ACJ-2026-AAAAAA" donnees={DONNEES} />
      </MemoryRouter>,
    );
    const u = userEvent.setup();
    expect(screen.getByTestId("bandeau-rappel")).toHaveTextContent("PRODUIT RAPPELÉ");
    expect(screen.getByRole("link", { name: "Fairtrade" })).toHaveAttribute("href", "/certificat/c1");
    expect(screen.getByTestId("carbone-public")).toHaveTextContent("51,4 kg CO₂e");
    expect(screen.getByTestId("environnement-public")).toHaveTextContent("SIMULÉ");
    expect(screen.getByTestId("part-producteur")).toHaveTextContent("53 % du prix export payé au producteur");
    expect(screen.getByRole("button", { name: "Donner mon avis" })).toBeDisabled();
    await u.click(screen.getByRole("radio", { name: "4 étoile(s)" }));
    await u.click(screen.getByLabelText("Commentaire (facultatif)"));
    await u.paste("Très bon");
    await u.click(screen.getByRole("button", { name: "Donner mon avis" }));
    expect(await screen.findByText("Merci pour votre avis !")).toBeInTheDocument();
    expect(screen.getByTestId("note-moyenne")).toHaveTextContent("4 / 5 (1 avis)");
    expect(corps[0]).toMatchObject({ note: 4, commentaire: "Très bon", langue: "fr" });
    // L'identifiant d'appareil est anonyme, stable et renvoyé à chaque avis
    expect(corps[0].appareil).toBe(localStorage.getItem("tracabenin.appareil"));
    expect(screen.getByTestId("lien-passeport")).toHaveAttribute("href", "/passeport/TB-ACJ-2026-AAAAAA");
  });
});

describe("certifications", () => {
  it("le certificateur désigné fait avancer le workflow", async () => {
    const audits: unknown[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation((url, init) => {
      const c = String(url);
      if (c.endsWith("/moi")) return reponse(200, utilisateur(["validateur"], "certif"));
      if (c.endsWith("/certificateurs")) return reponse(200, []);
      if (c.includes("/audit")) {
        audits.push(JSON.parse(String(init?.body)));
        return reponse(200, {});
      }
      return reponse(200, [
        {
          id: "c1", standard: "bio", standard_nom: "Agriculture biologique", statut: "inspection", numero: null, titulaire: "Exploitation Test",
          organisation_id: "o2", lot: null, certificateur: "Certif", certificateur_org_id: "certif", emise_le: null, expire_le: null,
          etat_validite: "inspection", fichier_id: null, certificat_pdf: null, jeton_id: null, actions_possibles: ["valider", "refuser"], cree_le: "2026-12-01",
        },
      ]);  // prettier-ignore
    });
    rendre("/certifications", "/certifications", <Certifications />);
    const u = userEvent.setup();
    const ligne = await screen.findByTestId("certification");
    expect(ligne).toHaveTextContent("En inspection");
    // Le validateur n'a pas de rôle de demandeur : pas de formulaire de demande
    expect(screen.queryByTestId("demande-certification")).not.toBeInTheDocument();
    await u.click(within(ligne).getByRole("button", { name: "Valider (rapport conforme)" }));
    await waitFor(() => expect(audits).toEqual([{ action: "valider", rapport: { conforme: true } }]));
    expect(await screen.findByText("Demande validée")).toBeInTheDocument();
  });
});

describe("notifications et vérification de document", () => {
  it("liste les notifications et en marque une comme lue", async () => {
    const appels: string[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation((url, init) => {
      const c = String(url);
      appels.push(`${init?.method ?? "GET"} ${c}`);
      if (c.endsWith("/moi")) return reponse(200, utilisateur(["producteur"]));
      if (c.includes("/lu")) return Promise.resolve(new Response(null, { status: 204 }));
      return reponse(200, {
        non_lues: 1,
        notifications: [{ id: "n1", type: "rappel", canal: "app", titre: "RAPPEL de produits (2 lot(s))", contenu: "Motif : aflatoxines", lien: "/rappels/r1", lu: false, envoye_le: "2026-12-01T10:00:00Z" }],
      });  // prettier-ignore
    });
    rendre("/notifications", "/notifications", <Notifications />);
    const u = userEvent.setup();
    const notifs = await screen.findByTestId("notifications");
    await waitFor(() => expect(notifs).toHaveTextContent("RAPPEL de produits (2 lot(s))"));
    expect(notifs).toHaveTextContent("1 non lue(s)");
    expect(screen.getByRole("link", { name: "Ouvrir" })).toHaveAttribute("href", "/rappels/r1");
    await u.click(screen.getByRole("button", { name: "Marquer comme lu" }));
    await waitFor(() => expect(appels).toContain("POST /api/v1/notifications/n1/lu"));
  });

  it("calcule l'empreinte SHA-256 d'un fichier dans le navigateur, comme le serveur", async () => {
    const contenu = "%PDF-1.4 document de démonstration";
    const attendu = createHash("sha256").update(contenu).digest("hex");
    expect(await sha256Fichier(new Blob([contenu]))).toBe(attendu);
  });
});

describe("laboratoire", () => {
  it("saisit un résultat et affiche le dépassement de la limite UE", async () => {
    const corps: unknown[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation((url, init) => {
      if (String(url).endsWith("/moi")) return reponse(200, utilisateur(["validateur"], "labo"));
      corps.push(JSON.parse(String(init?.body)));
      return reponse(201, {
        id: "a1", lot: "TB-ACJ-2026-AAAAAA", laboratoire: "Labo", type: "aflatoxines", resultat: 9, limite: 4, unite: "µg/kg", conforme: false,
        reference_limite: "Règlement (UE) 2023/915", simule: false, preleve_le: null, cree_le: "2026-12-01",
      });  // prettier-ignore
    });
    rendre("/laboratoire", "/laboratoire", <SaisieLabo />);
    const u = userEvent.setup();
    await u.click(await screen.findByLabelText("Code du lot"));
    await u.paste("tb-acj-2026-aaaaaa");
    await u.click(screen.getByLabelText("Résultat (unité de la limite)"));
    await u.paste("9");
    await u.click(screen.getByRole("button", { name: "Enregistrer le résultat" }));
    const r = await screen.findByTestId("resultat-labo");
    expect(r.dataset.conforme).toBe("false");
    expect(r).toHaveTextContent("Dépassement");
    expect(r).toHaveTextContent("2023/915");
    expect(corps[0]).toEqual({ lot: "TB-ACJ-2026-AAAAAA", type: "aflatoxines", resultat: 9 });
  });
});
