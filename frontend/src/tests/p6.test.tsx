import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { FournisseurAuth } from "../auth/ContexteAuth";
import { Diffusions, FilMessages } from "../pages/Communication";
import { AgentTerrain, ModuleFormation } from "../pages/Formation";
import { Gouvernance, LitigeDetail } from "../pages/Litiges";
import { Notifications } from "../pages/Notifications";
import { Pilotage } from "../pages/Pilotage";

// Leaflet (Canvas) ne fonctionne pas dans jsdom : la carte est remplacée, ses marqueurs restent vérifiables
vi.mock("../composants/Carte", () => ({
  Carte: ({ marqueurs = [] }: { marqueurs?: { libelle?: string }[] }) => (
    <ul data-testid="carte">
      {marqueurs.map((m) => (
        <li key={m.libelle}>{m.libelle}</li>
      ))}
    </ul>
  ),
}));

function reponse(statut: number, corps: unknown) {
  return Promise.resolve(new Response(JSON.stringify(corps), { status: statut }));
}

function moi(roles: string[], type = "producteur") {
  return {
    id: "u1", nom: "Test", telephone: "+22997000001", langue: "fr", roles, actif: true,
    organisation: { id: "o1", type_acteur: type, nom: "Org", commune: "Savalou", departement: "Collines", kyc_statut: "verifie", did: null },
  };  // prettier-ignore
}

function rendre(chemin: string, motif: string, element: React.ReactNode) {
  localStorage.setItem("tracabenin.jetons", JSON.stringify({ jeton_acces: "a", jeton_refresh: "r", expire_dans_s: 900 }));
  return render(
    <MemoryRouter initialEntries={[chemin]}>
      <FournisseurAuth>
        <Routes>
          <Route path={motif} element={element} />
          <Route path="*" element={<p data-testid="ailleurs">ailleurs</p>} />
        </Routes>
      </FournisseurAuth>
    </MemoryRouter>,
  );
}

afterEach(() => {
  vi.restoreAllMocks();
  localStorage.clear();
});

const TABLEAU = {
  role: "producteur",
  organisation: "Exploitation Koffi Agbo",
  indicateurs: {
    mes_lots: { cree: { nombre: 2, kg: 1500 } },
    mes_revenus: { ventes_payees_fcfa: 400000, contrats_payes: 1 },
    ma_conformite: { score: 0.82 },
    mes_alertes: { total: 1, dernieres: [] },
  },
  kpi: { taux_conformite: 0.6, taux_rejet: 0.25, temps_moyen_transit_h: 12.5, part_valeur_producteur: null },
  gamification: {
    points: 210, niveau: "argent", prochain_niveau: { niveau: "or", points_manquants: 90 },
    badges_obtenus: [{ code: "conforme", libelle: "Producteur conforme", points: 80, condition: "C ≥ 0,8" }],
  },
};  // prettier-ignore

describe("pilotage", () => {
  it("affiche les KPI en pourcentage, les indicateurs, les badges et télécharge le rapport", async () => {
    const appels: string[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation((url) => {
      const c = String(url);
      appels.push(c);
      if (c.endsWith("/moi")) return reponse(200, moi(["producteur"]));
      if (c.endsWith("/tableaux")) return reponse(200, { tableaux: ["producteur"] });
      if (c.includes("/tableaux/producteur")) return reponse(200, TABLEAU);
      if (c.includes("carte-thermique")) return reponse(200, { communes: [{ commune: "Savalou", kg: 12000, position: [7.9, 1.97], intensite: 1, parcelles: 40 }] });
      if (c.includes("comparaisons"))
        return reponse(200, { lignes: [{ groupe: "anacarde", volume_kg: 12000, superficie_ha: 20, rendement_kg_ha: 600, parcelles: 40 }] });
      if (c.endsWith(".pdf")) return Promise.resolve(new Response(new Blob(["%PDF"]), { status: 200 }));
      return reponse(200, {});
    });
    globalThis.URL.createObjectURL = vi.fn(() => "blob:x");
    globalThis.URL.revokeObjectURL = vi.fn();
    rendre("/pilotage", "/pilotage", <Pilotage />);
    const kpi = await screen.findByTestId("kpi");
    expect(within(kpi).getByText("60 %")).toBeInTheDocument();
    expect(within(kpi).getByText("25 %")).toBeInTheDocument();
    expect(within(kpi).getByText("12,5 h")).toBeInTheDocument();
    expect(screen.getByTestId("indicateur-mes_revenus")).toHaveTextContent("400 000");
    expect(screen.getByTestId("badges")).toHaveTextContent("Niveau argent — 210 points");
    expect(screen.getByTestId("badges")).toHaveTextContent("Encore 90 points pour le niveau or");
    expect(await screen.findByTestId("comparaisons")).toHaveTextContent("600 kg/ha");
    expect(await screen.findByTestId("carte")).toHaveTextContent("Savalou : 12 t");
    await userEvent.setup().click(screen.getByRole("button", { name: "PDF" }));
    await waitFor(() => expect(appels.some((a) => a.endsWith("/rapports/producteur.pdf"))).toBe(true));
  });
});

describe("communication", () => {
  it("une coopérative diffuse un avis ciblé par filière", async () => {
    const corps: unknown[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation((url, init) => {
      const c = String(url);
      if (c.endsWith("/moi")) return reponse(200, moi(["gestionnaire_org"], "cooperative"));
      if (c.endsWith("/diffusions") && init?.method === "POST") {
        corps.push(JSON.parse(String(init.body)));
        return reponse(201, { organisations_ciblees: 12, nb_destinataires: 14 });
      }
      return reponse(200, []);
    });
    rendre("/diffusions", "/diffusions", <Diffusions />);
    const u = userEvent.setup();
    await u.type(await screen.findByLabelText("Titre"), "Collecte samedi");
    await u.type(screen.getByLabelText("Message"), "Apportez vos noix.");
    await u.selectOptions(screen.getByLabelText("Filière ciblée"), "anacarde");
    await u.click(screen.getByRole("button", { name: "Diffuser" }));
    expect(await screen.findByTestId("diffusion-envoyee")).toHaveTextContent("Diffusé à 12 organisation(s), 14 destinataire(s).");
    expect(corps[0]).toMatchObject({ type: "avis", titre: "Collecte samedi", filiere: "anacarde", sms: false });
  });

  it("un producteur ne voit pas le formulaire de diffusion", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation((url) =>
      String(url).endsWith("/moi") ? reponse(200, moi(["producteur"])) : reponse(200, []),
    );
    rendre("/diffusions", "/diffusions", <Diffusions />);
    expect(await screen.findByText("Aucun avis.")).toBeInTheDocument();
    expect(screen.queryByTestId("form-diffusion")).not.toBeInTheDocument();
  });

  it("envoie un message dans un fil de discussion", async () => {
    const envoyes: unknown[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation((url, init) => {
      const c = String(url);
      if (c.endsWith("/moi")) return reponse(200, moi(["producteur"]));
      if (c.endsWith("/messages") && init?.method === "POST") {
        envoyes.push(JSON.parse(String(init.body)));
        return reponse(201, { id: "m2" });
      }
      return reponse(200, { avec: { id: "u2", nom: "Claire Martin", organisation: null }, messages: [{ id: "m1", de_moi: false, contenu: "Lot dispo ?", le: "2026-12-01T10:00:00Z" }] });
    });
    rendre("/messagerie/u2", "/messagerie/:id", <FilMessages />);
    const u = userEvent.setup();
    expect(await screen.findByTestId("fil")).toHaveTextContent("Lot dispo ?");
    await u.type(screen.getByLabelText("Votre message"), "Oui, 2 tonnes");
    await u.click(screen.getByRole("button", { name: "Envoyer" }));
    await waitFor(() => expect(envoyes).toEqual([{ destinataire_id: "u2", contenu: "Oui, 2 tonnes" }]));
  });

  it("préférences : canaux simulés signalés et journal d'envoi", async () => {
    const corps: unknown[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation((url, init) => {
      const c = String(url);
      if (c.endsWith("/moi")) return reponse(200, moi(["producteur"]));
      if (c.includes("/notifications/preferences") && init?.method === "PUT") {
        corps.push(JSON.parse(String(init.body)));
        return reponse(200, {});
      }
      if (c.includes("/notifications/preferences"))
        return reponse(200, { canaux: ["app", "push"], email: null, disponibles: ["app", "push", "sms", "email", "whatsapp"].map((x) => ({ canal: x, simule: ["sms", "email", "whatsapp"].includes(x) })) });
      if (c.includes("/notifications/envois")) return reponse(200, [{ canal: "whatsapp", statut: "simule", destinataire: "+22997****01", detail: null, le: "2026-12-01T10:00:00Z" }]);
      return reponse(200, { non_lues: 0, notifications: [] });
    });
    rendre("/notifications", "/notifications", <Notifications />);
    const u = userEvent.setup();
    const prefs = await screen.findByTestId("preferences");
    await within(prefs).findByLabelText(/SMS/);
    expect(within(prefs).getAllByText("SIMULÉ")).toHaveLength(3);
    expect(await screen.findByTestId("journal-envois")).toHaveTextContent("SIMULÉ (non envoyé)");
    await u.click(within(prefs).getByLabelText(/SMS/));
    await waitFor(() => expect(corps).toEqual([{ canaux: ["app", "push", "sms"] }]));
  });
});

const MODULE = {
  code: "anacarde-sechage",
  titre: { fr: "Anacarde : sécher", en: "Cashew", fon: "Kajú", yo: "Kaṣú" },
  resume: "Résumé",
  resume_local: { langue: "fon", texte: "Kɔ́n kajú", a_valider: true },
  sections: [{ titre: "Séchage", texte: "Au soleil" }],
  references: ["Règlement"],
  quiz: [
    { question: "Q1 ?", choix: ["a", "b"] },
    { question: "Q2 ?", choix: ["c", "d"] },
  ],
  seuil_reussite: 0.7,
  illustration: "/formation/anacarde-sechage.svg",
  audio: {
    fr: { url: "/formation/audio/anacarde-sechage-fr.wav", simule: false, note: "" },
    fon: { url: "/formation/audio/anacarde-sechage-fon.wav", simule: true, note: "voix de synthèse" },
  },
};

describe("formation", () => {
  it("audio fr réel et fon SIMULÉ ; quiz passé par un agent pour un producteur", async () => {
    const corps: unknown[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation((url, init) => {
      const c = String(url);
      if (c.endsWith("/moi")) return reponse(200, moi(["agent_terrain"], "cooperative"));
      if (c.endsWith("/quiz")) {
        corps.push(JSON.parse(String(init?.body)));
        return reponse(200, { score: 1, reussi: true, corrections: [true, true], attestation: "ATT-2026-ABC123", beneficiaire: "Koffi" });
      }
      return reponse(200, MODULE);
    });
    rendre("/formation/anacarde-sechage?pour=prod1", "/formation/:code", <ModuleFormation />);
    const u = userEvent.setup();
    const audio = await screen.findByTestId("audio");
    expect(within(audio).getAllByText("SIMULÉ")).toHaveLength(1);
    expect(screen.getByText(/Mode agent de terrain/)).toBeInTheDocument();
    const valider = screen.getByRole("button", { name: "Valider mes réponses" });
    expect(valider).toBeDisabled();
    await u.click(screen.getByLabelText("a"));
    await u.click(screen.getByLabelText("d"));
    await u.click(valider);
    expect(await screen.findByTestId("resultat-quiz")).toHaveTextContent("Attestation ATT-2026-ABC123 inscrite au profil de Koffi");
    expect(corps).toEqual([{ reponses: [0, 1], pour_organisation_id: "prod1" }]);
  });

  it("mode agent : liste des producteurs accompagnés et saisies tracées", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation((url) => {
      const c = String(url);
      if (c.endsWith("/moi")) return reponse(200, moi(["agent_terrain"], "cooperative"));
      if (c.includes("/agent/producteurs"))
        return reponse(200, [{ organisation_id: "p1", nom: "Koffi Agbo", commune: "Savalou", parcelles: 2, lots: 3, a_un_compte: true }]);
      if (c.includes("/agent/saisies")) return reponse(200, [{ le: "2026-12-01T10:00:00Z", producteur: "Koffi Agbo", operation: "creer_parcelle" }]);
      return reponse(200, [{ code: "soja-eudr", titre: "Soja", filiere: "soja" }]);
    });
    rendre("/agent", "/agent", <AgentTerrain />);
    const u = userEvent.setup();
    await u.click(await screen.findByRole("button", { name: /Koffi Agbo/ }));
    expect(await screen.findByRole("link", { name: "Soja" })).toHaveAttribute("href", "/formation/soja-eudr?pour=p1");
    expect(screen.getByTestId("saisies-agent")).toHaveTextContent("Koffi Agbo — creer_parcelle");
  });
});

describe("gouvernance et litiges", () => {
  it("un nœud vote une proposition ; la proposition exécutée n'a plus de bouton", async () => {
    const appels: string[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation((url, init) => {
      const c = String(url);
      if (init?.method === "POST") appels.push(c);
      if (c.endsWith("/moi")) return reponse(200, moi(["gestionnaire_org"], "cooperative"));
      if (c.endsWith("/voter")) return reponse(200, { executee: true });
      if (c.endsWith("/gouvernance/candidats")) return reponse(200, []);
      return reponse(200, {
        quorum: 2, nombre_validateurs: 2, contrat: "0x1",
        noeuds: [{ id: "n1", organisation_id: "o1", organisation: "Coop", adresse: "0xabc", actif: true, validateur_sur_la_chaine: true }],
        propositions: [
          { id: 0, organisation: "Labo", ajout: true, votes: 1, votants: ["Certif"], executee: false },
          { id: 1, organisation: "Ancien", ajout: false, votes: 2, votants: ["Certif", "Coop"], executee: true },
        ],
        regles: [{ regle: "Vote", valeur: "Un vote par nœud" }],
      });  // prettier-ignore
    });
    rendre("/gouvernance", "/gouvernance", <Gouvernance />);
    const u = userEvent.setup();
    const props = await screen.findByTestId("propositions");
    expect(within(props).getAllByRole("button", { name: "Voter pour" })).toHaveLength(1);
    expect(within(props).getByText("1 vote(s) sur 2 · Certif")).toBeInTheDocument();
    await u.click(within(props).getByRole("button", { name: "Voter pour" }));
    expect(await screen.findByTestId("message-gouvernance")).toHaveTextContent("Exécutée par le contrat");
    expect(appels.some((a) => a.endsWith("/gouvernance/propositions/0/voter"))).toBe(true);
  });

  it("l'arbitre tranche un litige en instruction avec une motivation", async () => {
    const corps: unknown[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation((url, init) => {
      const c = String(url);
      if (c.endsWith("/moi")) return reponse(200, moi(["admin"], "institution"));
      if (c.endsWith("/decider")) {
        corps.push(JSON.parse(String(init?.body)));
        return reponse(200, { suite_sequestre: null });
      }
      return reponse(200, {
        id: "l1", numero: "LIT-2026-AAAAAA", type: "litige", statut: "en_instruction", motif: "quantite", plaignant: "Export",
        defendeur: "Coop", contrat: null, lot: null, decision: null, cree_le: "2026-12-01", description: "Écart de poids",
        echanges: [{ auteur: "Afi", organisation: "Coop", arbitre: false, texte: "Pesée enregistrée", le: "2026-12-01T10:00:00Z" }],
        peut_arbitrer: true,
      });  // prettier-ignore
    });
    rendre("/litiges/l1", "/litiges/:id", <LitigeDetail />);
    const u = userEvent.setup();
    expect(await screen.findByTestId("echanges")).toHaveTextContent("Pesée enregistrée");
    const rendreDecision = screen.getByRole("button", { name: "Rendre la décision" });
    expect(rendreDecision).toBeDisabled();
    await u.selectOptions(screen.getByLabelText("Décision"), "en_faveur_plaignant");
    await u.type(screen.getByLabelText("Motivation"), "Écart confirmé par la pesée.");
    await u.click(rendreDecision);
    await waitFor(() => expect(corps).toEqual([{ decision: "en_faveur_plaignant", motivation: "Écart confirmé par la pesée." }]));
  });
});
