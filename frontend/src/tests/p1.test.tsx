import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { FournisseurAuth } from "../auth/ContexteAuth";
import { codeDepuisQr } from "../composants/ScanQr";
import { distanceKm, fermerPolygone, superficieHa } from "../lib/geo";
import { Lots } from "../pages/Lots";
import { LotDetail } from "../pages/LotDetail";
import { TableauDeBord } from "../pages/TableauDeBord";

describe("géométrie (mêmes valeurs de référence que le backend)", () => {
  it("superficie d'un carré de 0,01° à l'équateur = 123,643 ha", () => {
    expect(superficieHa([[0, 0], [0, 0.01], [0.01, 0.01], [0.01, 0]])).toBeCloseTo(123.643, 1);
  });

  it("superficie d'un carré de 0,001° à Savalou à 1 % de 1,22459 ha", () => {
    const s = superficieHa([[7.93, 1.97], [7.93, 1.971], [7.931, 1.971], [7.931, 1.97]]);
    expect(Math.abs(s - 1.22459) / 1.22459).toBeLessThan(0.01);
  });

  it("une marche GPS est refermée et dédoublonnée", () => {
    expect(fermerPolygone([[1, 1], [1, 1], [1, 2], [2, 2], [1, 1]])).toEqual([[1, 1], [1, 2], [2, 2], [1, 1]]);
    expect(() => fermerPolygone([[1, 1], [1, 2]])).toThrow();
  });

  it("haversine Cotonou → Parakou ≈ 331 km", () => {
    // Calcul de référence : φ1 = 6,3654, λ1 = 2,4183 ; φ2 = 9,3370, λ2 = 2,6300 → d ≈ 331,3 km
    expect(distanceKm([6.3654, 2.4183], [9.337, 2.63])).toBeCloseTo(331.3, 0);
  });
});

describe("lecture du QR", () => {
  it("extrait le code d'une URL de scan ou d'un code seul", () => {
    expect(codeDepuisQr("http://localhost:5173/scan/TB-ACJ-2026-NH3XH3")).toBe("TB-ACJ-2026-NH3XH3");
    expect(codeDepuisQr("tb-ana-2026-abcdef")).toBe("TB-ANA-2026-ABCDEF");
    expect(codeDepuisQr("https://exemple.org")).toBeNull();
  });
});

const MOI = {
  id: "u1",
  nom: "Afi Dossa",
  telephone: "+22997000002",
  langue: "fr",
  roles: ["gestionnaire_org"],
  organisation: { id: "coop", type_acteur: "cooperative", nom: "Coop Savalou", commune: "Savalou", kyc_statut: "verifie" },
  actif: true,
};

const LOT = {
  id: "l1",
  code: "TB-ACJ-2026-NH3XH3",
  filiere: "anacarde",
  quantite_kg_initiale: 2400,
  quantite_kg_courante: 2330,
  statut: "stocke",
  etape_courante: "stockage",
  detenteur_org_id: "coop",
  proprietaire_org_id: "coop",
  detenteur_nom: "Coop Savalou",
  proprietaire_nom: "Coop Savalou",
  date_peremption: "2027-03-12",
  grade: "A",
  hash_courant: "ab".repeat(32),
  url_scan: "http://localhost:5173/scan/TB-ACJ-2026-NH3XH3",
  cree_le: "2026-03-12T08:30:00Z",
};

const EVENEMENTS = [
  { id: "e1", sequence: 1, type: "recolte", horodatage: "2026-03-12T08:30:00Z", acteur_nom: "Koffi Agbo", lieu: null, point_controle: null, donnees: {}, quantite_entree_kg: null, quantite_sortie_kg: 2400, hash_precedent: "0".repeat(64), hash: "1a".repeat(32), signatures: {}, ancre: false },
  { id: "e2", sequence: 2, type: "transfert", horodatage: "2026-03-13T08:30:00Z", acteur_nom: "Coop Savalou", lieu: null, point_controle: null, donnees: {}, quantite_entree_kg: null, quantite_sortie_kg: null, hash_precedent: "1a".repeat(32), hash: "2b".repeat(32), signatures: { cedant: "x", cessionnaire: "y" }, ancre: false },
];

function reponse(statut: number, corps: unknown) {
  return Promise.resolve(new Response(JSON.stringify(corps), { status: statut }));
}

function monter(chemin: string, routes: [string, React.ReactNode][]) {
  localStorage.setItem("tracabenin.jetons", JSON.stringify({ jeton_acces: "a", jeton_refresh: "r", expire_dans_s: 3600 }));
  render(
    <MemoryRouter initialEntries={[chemin]}>
      <FournisseurAuth>
        <Routes>
          {routes.map(([p, e]) => (
            <Route key={p} path={p} element={e} />
          ))}
        </Routes>
      </FournisseurAuth>
    </MemoryRouter>,
  );
}

beforeEach(() => {
  // jsdom ne fournit pas les URL d'objets : nécessaires à l'affichage du QR
  URL.createObjectURL = vi.fn(() => "blob:qr");
  URL.revokeObjectURL = vi.fn();
});
afterEach(() => vi.restoreAllMocks());

describe("écrans P1", () => {
  it("le tableau de bord d'une coopérative propose les modules métier", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation((url) => (String(url).endsWith("/moi") ? reponse(200, MOI) : reponse(404, {})));
    monter("/tableau", [["/tableau", <TableauDeBord key="t" />]]);
    const menu = await screen.findByTestId("menu");
    for (const libelle of ["Mes parcelles", "Lots", "Transports", "Stocks", "Alertes", "Carte des parcelles", "Mon dossier"]) {
      expect(within(menu).getByText(libelle)).toBeInTheDocument();
    }
    // Pas de validation KYC pour un gestionnaire de coopérative
    expect(within(menu).queryByText("Valider les dossiers")).toBeNull();
  });

  it("la fiche lot affiche le QR, l'intégrité de la chaîne, le bilan et l'historique signé", async () => {
    const appels: string[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation((url) => {
      const c = String(url);
      appels.push(c);
      if (c.endsWith("/moi")) return reponse(200, MOI);
      if (c.endsWith("/qr.png")) return Promise.resolve(new Response(new Blob(["png"]), { status: 200 }));
      if (c.endsWith("/evenements")) return reponse(200, EVENEMENTS);
      if (c.endsWith("/integrite")) return reponse(200, { integre: true, nb_evenements: 2, hash_courant: "x", hash_recalcule: "x" });
      if (c.endsWith("/bilan-matiere"))
        return reponse(200, { somme_entrees_kg: 2400, somme_sorties_kg: 2330, ecart: 0.029167, perte_normale_pf: 0.05, seuil_tau: 0.05, anomalie: false, sorties_superieures_aux_entrees: false, etapes: [], formule: "écart = …" });
      if (c.endsWith("/origine")) return reponse(200, { parcelles: [{ parcelle_id: "p1", parcelle: "Colline 1", commune: "Savalou", quantite_kg: 1200, via_lot: LOT.code }], parents: [], enfants: [] });
      if (c.endsWith("/filieres")) return reponse(200, [{ code: "anacarde", nom_i18n: { fr: "Anacarde" }, etapes: ["recolte", "collecte", "sechage", "stockage", "transport", "export"] }]);
      if (c.includes("/verifier/"))
        return reponse(200, { statut: "verifie", couleur: "vert", message: "ok", derniere_sequence_ancree: 2, nb_evenements: 2, ancrages: [] });
      if (c.includes("/lots/TB-ACJ-2026-NH3XH3")) return reponse(200, LOT);
      return reponse(200, []);
    });
    monter(`/lots/${LOT.code}`, [["/lots/:code", <LotDetail key="l" />]]);
    expect(await screen.findByTestId("quantite")).toHaveTextContent("2 330 kg");
    expect(await screen.findByTestId("integrite")).toHaveTextContent("Chaîne intègre : 2 événements vérifiés");
    expect(await screen.findByTestId("qr")).toHaveAttribute("src", "blob:qr");
    const bilan = await screen.findByTestId("bilan");
    expect(bilan).toHaveTextContent("2,92 %");
    expect(bilan).toHaveTextContent("Normal");
    const historique = screen.getByTestId("historique");
    expect(historique).toHaveTextContent("1. Récolte");
    expect(historique).toHaveTextContent("Signé par les deux parties");
    // Le détenteur voit les étapes suivantes possibles, pas les étapes passées
    const type = screen.getByLabelText("Type");
    const options = within(type).getAllByRole("option").map((o) => o.textContent);
    expect(options).toEqual(["Stockage", "Transport", "Export", "Pesée", "Inspection"]);
    expect(appels.some((c) => c.endsWith("/qr.png"))).toBe(true);
  });

  it("la coopérative contresigne un transfert reçu", async () => {
    const appels: { url: string; methode: string }[] = [];
    let signe = false;
    vi.spyOn(globalThis, "fetch").mockImplementation((url, init) => {
      const c = String(url);
      appels.push({ url: c, methode: init?.method ?? "GET" });
      if (c.endsWith("/moi")) return reponse(200, MOI);
      if (c.includes("/transferts?statut=en_attente"))
        return reponse(200, signe ? [] : [{ id: "t1", lot_code: LOT.code, de_nom: "Koffi Agbo", vers_nom: "Coop Savalou", de_org_id: "p", vers_org_id: "coop", type: "propriete", statut: "en_attente" }]);
      if (c.endsWith("/transferts/t1/signer")) {
        signe = true;
        return reponse(200, { id: "t1", statut: "effectif" });
      }
      if (c.includes("/lots?")) return reponse(200, [LOT]);
      return reponse(404, {});
    });
    monter("/lots", [["/lots", <Lots key="l" />]]);
    const bloc = await screen.findByTestId("transferts-a-signer");
    expect(bloc).toHaveTextContent("Koffi Agbo → Coop Savalou · La propriété");
    await userEvent.click(within(bloc).getByRole("button", { name: "Signer" }));
    await waitFor(() => expect(screen.queryByTestId("transferts-a-signer")).toBeNull());
    expect(appels.some((a) => a.url.endsWith("/transferts/t1/signer") && a.methode === "POST")).toBe(true);
    expect(await screen.findByText(LOT.code)).toBeInTheDocument();
  });
});
