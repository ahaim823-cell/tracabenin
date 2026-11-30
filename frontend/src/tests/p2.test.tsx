import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { Scan } from "../pages/Scan";

// jsdom n'a pas de rendu Canvas : la carte Leaflet est remplacée par un simple conteneur dans ces tests
vi.mock("../composants/Carte", () => ({ Carte: () => <div data-testid="carte" /> }));
import { Verifier } from "../pages/Verifier";

function reponse(statut: number, corps: unknown) {
  return Promise.resolve(new Response(JSON.stringify(corps), { status: statut }));
}

const FICHE = {
  code: "TB-ACJ-2026-NH3XH3",
  filiere: "anacarde",
  statut: "exporte",
  grade: "A",
  quantite_kg: 2318,
  date_recolte: "2026-03-12",
  date_peremption: "2027-03-12",
  communes: ["Savalou"],
  nb_parcelles: 2,
  parcelles: [{ commune: "Savalou", superficie_ha: 7.6, mode: "conversion_bio", position: [7.91, 1.95] }],
  producteurs: [{ nom: "Exploitation Koffi Agbo", commune: "Savalou", verifie: true, histoire: "Producteur depuis 1998.", pratiques: ["compost"] }],
  cooperatives: [{ nom: "Coopérative de Savalou", commune: "Savalou", histoire: null }],
  parcours: [
    { sequence: 1, type: "recolte", date: "2026-03-12T08:30:00Z", acteur: "Exploitation Koffi Agbo", type_acteur: "producteur", commune: "Savalou", lieu: null, point_controle: null, quantite_kg: 2400, details: {}, ancre: true },
    { sequence: 14, type: "export", date: "2026-04-04T08:30:00Z", acteur: "Bénin Noix Export SA", type_acteur: "exportateur", commune: "Cotonou", lieu: null, point_controle: "Port autonome de Cotonou", quantite_kg: 2318, details: {}, ancre: true },
  ],
  trajets: [],
  verification: {
    statut: "verifie",
    couleur: "vert",
    message: "Origine vérifiée : l'historique correspond à l'empreinte ancrée sur la blockchain.",
    ancrages: [{ sequence: 14, tx_hash: "0xabc", bloc: 42, horodatage_chaine: "2026-04-04T09:00:00Z", validations: 1 }],
    reseau: { nom: "local", chain_id: 31337 },
  },
  alerte_contrefacon: null,
};

afterEach(() => vi.restoreAllMocks());

describe("page publique de scan (sans compte)", () => {
  it("raconte l'histoire du lot et affiche la vérification verte", async () => {
    const appels: string[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation((url) => {
      appels.push(String(url));
      return reponse(200, FICHE);
    });
    render(
      <MemoryRouter initialEntries={["/scan/TB-ACJ-2026-NH3XH3"]}>
        <Routes>
          <Route path="/scan/:code" element={<Scan />} />
        </Routes>
      </MemoryRouter>,
    );
    const statut = await screen.findByTestId("statut-verification");
    expect(statut).toHaveTextContent("Origine vérifiée");
    expect(statut.dataset.statut).toBe("verifie");
    expect(statut.className).toContain("bg-foret");
    expect(screen.getByTestId("fiche-publique")).toHaveTextContent("Grade A");
    expect(screen.getByTestId("producteur")).toHaveTextContent("Producteur depuis 1998.");
    const parcours = screen.getByTestId("parcours-public");
    expect(within(parcours).getByText("Export")).toBeInTheDocument();
    expect(parcours).toHaveTextContent("Port autonome de Cotonou");
    expect(screen.getByTestId("ancrages-publics")).toHaveTextContent("Bloc n° 42");
    // Aucun jeton n'est envoyé : la page est publique
    expect(localStorage.getItem("tracabenin.jetons")).toBeNull();
    expect(appels).toEqual(["/api/v1/scan/TB-ACJ-2026-NH3XH3"]);
  });

  it("affiche le bandeau rouge pour un lot non conforme", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(() =>
      reponse(200, { ...FICHE, verification: { ...FICHE.verification, statut: "non_conforme", couleur: "rouge", message: "ATTENTION" } }),
    );
    render(
      <MemoryRouter initialEntries={["/scan/TB-ACJ-2026-NH3XH3"]}>
        <Routes>
          <Route path="/scan/:code" element={<Scan />} />
        </Routes>
      </MemoryRouter>,
    );
    const statut = await screen.findByTestId("statut-verification");
    expect(statut).toHaveTextContent("Non conforme");
    expect(statut.className).toContain("bg-alerte");
  });
});

describe("vérification express", () => {
  it("feu vert pour un code saisi, extrait aussi d'une URL de QR", async () => {
    const appels: string[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation((url) => {
      appels.push(String(url));
      return reponse(200, { code: "TB-ACJ-2026-NH3XH3", statut: "verifie", couleur: "vert", message: "ok", duree_ms: 120 });
    });
    render(
      <MemoryRouter>
        <Verifier />
      </MemoryRouter>,
    );
    await userEvent.type(screen.getByLabelText("Code"), "http://x/scan/tb-acj-2026-nh3xh3");
    await userEvent.click(screen.getByRole("button", { name: "Vérifier" }));
    const feu = await screen.findByTestId("feu");
    expect(feu.dataset.couleur).toBe("vert");
    expect(feu).toHaveTextContent("Origine vérifiée");
    expect(feu).toHaveTextContent("Vérifié en 120 ms");
    expect(appels).toEqual(["/api/v1/scan/TB-ACJ-2026-NH3XH3/verification-express"]);
  });
});
