import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { FournisseurAuth } from "../auth/ContexteAuth";
import { ScanConformiteBlocs } from "../composants/Conformite";
import { ContratDetail } from "../pages/Contrats";
import { EspaceFinanceur, Financement, SimulateurValeur } from "../pages/Finance";
import { AnnonceDetail, Marche } from "../pages/Marche";

function reponse(statut: number, corps: unknown) {
  return Promise.resolve(new Response(JSON.stringify(corps), { status: statut }));
}

function moi(roles: string[], orgId: string) {
  return {
    id: "u1", nom: "Test", telephone: "+22997300001", langue: "fr", roles, actif: true,
    organisation: { id: orgId, type_acteur: "acheteur", nom: "Org", commune: "Savalou", departement: "Collines", kyc_statut: "verifie", did: null },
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

const ANNONCE = {
  id: "a1", type: "offre", filiere: "anacarde", lot: "TB-ACJ-2026-AAAAAA", grade: "A", quantite_kg: 1000, prix_fcfa_kg: 400,
  grade_min: "A", certifications: ["fairtrade"], commune: "Savalou", departement: "Collines", description: null,
  auteur: "Coopérative", auteur_org_id: "vendeur", statut: "ouverte", enchere: true, date_fin: "2026-12-31T12:00:00Z",
  prix_reserve_atteint: false, meilleure_offre_fcfa_kg: 420, cree_le: "2026-12-01",
  offres_enchere: [{ auteur: "Acheteur A", montant_fcfa_kg: 420, cree_le: "2026-12-01" }], correspondances: [],
};  // prettier-ignore

describe("place de marché", () => {
  it("un acheteur enchérit sur une offre aux enchères", async () => {
    const corps: unknown[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation((url, init) => {
      const c = String(url);
      if (c.endsWith("/moi")) return reponse(200, moi(["acheteur"], "acheteur"));
      if (c.endsWith("/encheres")) {
        corps.push(JSON.parse(String(init?.body)));
        return reponse(201, { ...ANNONCE, meilleure_offre_fcfa_kg: 430 });
      }
      return reponse(200, ANNONCE);
    });
    rendre("/marche/annonces/a1", "/marche/annonces/:id", <AnnonceDetail />);
    const u = userEvent.setup();
    expect(await screen.findByTestId("meilleure-offre")).toHaveTextContent("meilleure offre 420 FCFA/kg");
    expect(screen.getByText("Prix de réserve non atteint.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Clôturer l'enchère" })).not.toBeInTheDocument();
    await u.click(screen.getByLabelText("Votre offre (FCFA/kg)"));
    await u.paste("430");
    await u.click(screen.getByRole("button", { name: "Enchérir" }));
    await waitFor(() => expect(corps).toEqual([{ montant_fcfa_kg: 430 }]));
  });

  it("l'annuaire envoie les filtres (certification, région, volume)", async () => {
    const appels: string[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation((url) => {
      const c = String(url);
      appels.push(c);
      if (c.endsWith("/moi")) return reponse(200, moi(["acheteur"], "acheteur"));
      if (c.includes("/annuaire"))
        return reponse(200, [{ organisation_id: "o1", nom: "Coop Savalou", type_acteur: "cooperative", commune: "Savalou", departement: "Collines",
          kyc_verifie: true, filieres: ["anacarde"], volume_disponible_kg: 12000, nb_lots: 6, grades: ["A"], certifications: ["fairtrade"] }]);  // prettier-ignore
      return reponse(200, []);
    });
    rendre("/marche", "/marche", <Marche />);
    const u = userEvent.setup();
    await u.click(await screen.findByRole("tab", { name: "Annuaire" }));
    await u.selectOptions(screen.getByLabelText("Certification"), "fairtrade");
    expect(await screen.findByTestId("annuaire")).toHaveTextContent("12 000 kg disponibles (6 lot(s))");
    await waitFor(() => expect(appels.some((a) => a.includes("/annuaire?") && a.includes("certification=fairtrade"))).toBe(true));
  });
});

const CONTRAT = {
  id: "c1", numero: "TB-CTR-2026-ABC123", vendeur: "Coopérative", vendeur_org_id: "vendeur", acheteur: "Acheteur", acheteur_org_id: "acheteur",
  lot: "TB-ACJ-2026-AAAAAA", filiere: "anacarde", quantite_kg: 1000, prix_fcfa_kg: 410, montant_fcfa: 410000,
  conditions: { mode_paiement: "mobile_money", incoterm: "FCA", date_livraison: "2026-12-20" }, statut: "livre",
  signe_vendeur: true, signe_acheteur: true, escrow_etat: null, escrow_tx: null, liberation_tx: null, signe_le: "2026-12-01", cree_le: "2026-12-01",
  signatures_valides: true, commande: { statut: "livree" },
  facture: { id: "f1", numero: "TB-FAC-2026-XYZ", montant_fcfa: 410000, echeance: "2027-01-19", statut: "emise", pdf: "/api/v1/factures/f1.pdf" },
  paiements: [], livraison_en_attente: false, sequestre: null,
};  // prettier-ignore

describe("contrat", () => {
  it("l'acheteur paie la facture par MTN, puis l'opérateur SIMULÉ confirme", async () => {
    const appels: { url: string; corps: unknown }[] = [];
    let paiements: unknown[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation((url, init) => {
      const c = String(url);
      if (c.endsWith("/moi")) return reponse(200, moi(["acheteur"], "acheteur"));
      if (init?.method === "POST") {
        appels.push({ url: c, corps: init.body ? JSON.parse(String(init.body)) : null });
        if (c.endsWith("/paiements"))
          paiements = [{ id: "p1", reference: "PAY-MTN-AB12", objet_type: "facture", objet_id: "f1", canal: "mtn", canal_libelle: "MTN MoMo",
            montant_fcfa: 410000, telephone: "+22997****01", statut: "en_attente", motif_echec: null, payeur: "Acheteur", beneficiaire: "Coopérative", simule: true, cree_le: "2026-12-01" }];  // prettier-ignore
        return reponse(200, {});
      }
      return reponse(200, { ...CONTRAT, paiements });
    });
    rendre("/contrats/c1", "/contrats/:id", <ContratDetail />);
    const u = userEvent.setup();
    const facture = await screen.findByTestId("facture");
    expect(facture).toHaveTextContent("TB-FAC-2026-XYZ");
    expect(screen.getByTestId("contrat")).toHaveTextContent("Signatures vérifiées");
    await u.click(await within(facture).findByRole("button", { name: /^Payer 410\s000 FCFA$/ }));
    await waitFor(() =>
      expect(appels[0]).toEqual({ url: "/api/v1/paiements", corps: { objet_type: "facture", objet_id: "f1", canal: "mtn", telephone: "+22997300001" } }),
    );
    const bouton = await screen.findByRole("button", { name: "Opérateur : confirmer (SIMULÉ)" });
    expect(screen.getByTestId("paiements")).toHaveTextContent("SIMULÉ");
    await u.click(bouton);
    await waitFor(() => expect(appels[1]).toEqual({ url: "/api/v1/simulateurs/paiements/PAY-MTN-AB12", corps: { issue: "succes" } }));
  });

  it("contrat payé par séquestre : l'acheteur dépose les fonds, pas de paiement mobile money proposé", async () => {
    const appels: string[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation((url, init) => {
      const c = String(url);
      if (c.endsWith("/moi")) return reponse(200, moi(["acheteur"], "acheteur"));
      if (init?.method === "POST") appels.push(c);
      return reponse(200, { ...CONTRAT, statut: "signe", conditions: { ...CONTRAT.conditions, mode_paiement: "sequestre" } });
    });
    rendre("/contrats/c1", "/contrats/:id", <ContratDetail />);
    const u = userEvent.setup();
    await u.click(await screen.findByRole("button", { name: "Déposer les fonds en séquestre" }));
    await waitFor(() => expect(appels).toEqual(["/api/v1/contrats/c1/sequestre"]));
    expect(screen.getByTestId("sequestre")).toHaveTextContent("validateur du consortium");
    expect(screen.queryByRole("button", { name: /^Payer/ })).not.toBeInTheDocument();
  });
});

describe("financement", () => {
  it("le producteur autorise puis retire l'accès d'un financeur", async () => {
    const appels: { url: string; corps: unknown }[] = [];
    let actif = false;
    vi.spyOn(globalThis, "fetch").mockImplementation((url, init) => {
      const c = String(url);
      if (c.endsWith("/moi")) return reponse(200, moi(["producteur"], "prod"));
      if (init?.method === "POST") {
        appels.push({ url: c, corps: init.body ? JSON.parse(String(init.body)) : null });
        actif = c.endsWith("/consentements");
        return reponse(200, {});
      }
      if (c.endsWith("/financeurs")) return reponse(200, [{ id: "b1", nom: "Banque Agricole", commune: "Cotonou" }]);
      if (c.endsWith("/consentements"))
        return reponse(200, actif ? [{ id: "k1", producteur: "Moi", beneficiaire: "Banque Agricole", beneficiaire_org_id: "b1", portee: "score_credit", accorde_le: "2026-12-01", retire_le: null, actif: true }] : []);  // prettier-ignore
      return reponse(200, []);
    });
    rendre("/financement", "/financement", <Financement />);
    const u = userEvent.setup();
    const bloc = await screen.findByTestId("consentements");
    await waitFor(() => expect(within(bloc).getByLabelText("Financeur")).toHaveValue("b1"));
    await u.click(within(bloc).getByRole("button", { name: "Autoriser" }));
    await waitFor(() => expect(appels[0]).toEqual({ url: "/api/v1/consentements", corps: { beneficiaire_org_id: "b1", portee: "score_credit" } }));
    await u.click(await within(bloc).findByRole("button", { name: "Retirer" }));
    await waitFor(() => expect(appels[1].url).toBe("/api/v1/consentements/k1/retirer"));
  });

  it("le financeur accorde un crédit au taux saisi", async () => {
    const corps: unknown[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation((url, init) => {
      const c = String(url);
      if (c.endsWith("/moi")) return reponse(200, moi(["financeur"], "b1"));
      if (c.includes("/decision")) {
        corps.push(JSON.parse(String(init?.body)));
        return reponse(200, {});
      }
      return reponse(200, {
        financeur: "Banque Agricole", producteurs_consentants: [],
        credits: [{ id: "cr1", type: "microcredit", demandeur: "Koffi Agbo", demandeur_org_id: "p", financeur: "Banque", financeur_org_id: "b1",
          montant_fcfa: 600000, duree_mois: 6, taux_annuel: null, objet: "Intrants", statut: "demande", motif: null, restant_du_fcfa: 0, en_retard: false, echeances: [] }],
        indicateurs: { demandes_en_attente: 1, credits_actifs: 0, encours_fcfa: 0, credits_en_retard: 0, rembourse_fcfa: 0, montant_accorde_fcfa: 0 },
      });  // prettier-ignore
    });
    rendre("/financeur", "/financeur", <EspaceFinanceur />);
    const u = userEvent.setup();
    const demandes = await screen.findByTestId("demandes-credit");
    expect(demandes).toHaveTextContent("Koffi Agbo · 600 000 FCFA · 6 mois");
    expect(screen.getByTestId("indicateurs-financeur")).toHaveTextContent("Demandes en attente");
    await u.click(within(demandes).getByRole("button", { name: "Accorder" }));
    await waitFor(() => expect(corps).toEqual([{ accorde: true, taux_annuel: 0.12 }]));
  });
});

describe("simulateur et page de scan", () => {
  it("convertit les pourcentages et affiche le gain avec ses hypothèses", async () => {
    const corps: Record<string, unknown>[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation((_url, init) => {
      corps.push(JSON.parse(String(init?.body)));
      return reponse(200, {
        revenu_sans: 300000, revenu_avec: 401800, gain: 101800, gain_pct: 33.9, prix_effectif_sans: 300, prix_effectif_avec: 401.8,
        hypotheses: { prix_base_fcfa_kg: 400, source_prix: "saisi" }, formule: "sans = q × p × (1 − i_sans)", avertissement: "Hypothèses de démonstration",
      });  // prettier-ignore
    });
    render(
      <MemoryRouter>
        <SimulateurValeur />
      </MemoryRouter>,
    );
    const u = userEvent.setup();
    await u.click(screen.getByLabelText("Prix bord-champ (FCFA/kg, vide = prix de référence)"));
    await u.paste("400");
    await u.click(screen.getByRole("button", { name: "Calculer" }));
    expect(await screen.findByTestId("gain")).toHaveTextContent("101 800 FCFA (33,9 %)");
    expect(corps[0]).toEqual({
      filiere: "anacarde", quantite_kg: 1000, prix_base_fcfa_kg: 400, prime_qualite: 0.08, prime_certification: 0.05,
      part_intermediaires_sans: 0.25, part_intermediaires_avec: 0.1, cout_tracabilite_fcfa_kg: 5,
    });  // prettier-ignore
  });

  it("la page de scan propose de commander le lot mis en vente", () => {
    render(
      <MemoryRouter>
        <ScanConformiteBlocs
          code="TB-ACJ-2026-AAAAAA"
          donnees={{
            certifications: [],
            environnement: { carbone_kg_co2e: 1, carbone_kg_co2e_par_kg: null, carbone_par_etape: {}, carbone_perimetre: "", zero_deforestation: true,
              imagerie_simulee: true, arbres_par_ha_moyen: null, agroforesterie: [], modes: [] },
            social: { nb_producteurs: 1, part_producteur: null },
            avis: { moyenne: null, nombre: 0, commentaires: [] },
            rappel: null,
            passeport: "/passeport/TB-ACJ-2026-AAAAAA",
            commander: { annonce_id: "a1", lien: "/marche/annonces/a1" },
          }}  // prettier-ignore
        />
      </MemoryRouter>,
    );
    expect(screen.getByTestId("commander")).toHaveAttribute("href", "/marche/annonces/a1");
    expect(screen.getByTestId("commander")).toHaveTextContent("Commander ce produit");
  });
});
