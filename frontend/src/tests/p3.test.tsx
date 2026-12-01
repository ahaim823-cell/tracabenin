import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { FournisseurAuth } from "../auth/ContexteAuth";
import { Courbe } from "../composants/Courbe";
import { NdviParcelle, RisqueLot } from "../composants/Ia";
import { AnalyseQualite } from "../pages/AnalyseQualite";
import { Anomalies } from "../pages/Anomalies";
import { Assistant } from "../pages/Assistant";

function reponse(statut: number, corps: unknown) {
  return Promise.resolve(new Response(JSON.stringify(corps), { status: statut }));
}

const MOI = {
  id: "u1",
  nom: "Rissikatou Gado",
  telephone: "+22997000009",
  langue: "fr",
  roles: ["auditeur"],
  organisation: { id: "o1", type_acteur: "institution", nom: "Ministère", commune: "Cotonou", departement: null, kyc_statut: "verifie", did: null },
  actif: true,
};

function rendre(chemin: string, element: React.ReactNode) {
  localStorage.setItem("tracabenin.jetons", JSON.stringify({ jeton_acces: "a", jeton_refresh: "r", expire_dans_s: 900 }));
  return render(
    <MemoryRouter initialEntries={[chemin]}>
      <FournisseurAuth>
        <Routes>
          <Route path={chemin} element={element} />
        </Routes>
      </FournisseurAuth>
    </MemoryRouter>,
  );
}

afterEach(() => {
  vi.restoreAllMocks();
  localStorage.clear();
});

describe("analyse qualité par photo", () => {
  it("envoie la photo et les mesures, puis affiche le grade, les défauts et le badge DÉMO", async () => {
    const envois: FormData[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation((url, init) => {
      const c = String(url);
      if (c.endsWith("/moi")) return reponse(200, MOI);
      if (c.endsWith("/ia/qualite") && init?.method === "POST") {
        envois.push(init.body as FormData);
        return reponse(201, {
          id: "a1", lot: null, filiere: "anacarde", modele: "m1", modele_titre: "Grade des amandes", demo: true, modele_demo: false,
          classe: "240", classe_libelle: "Amande entière, gros calibre (W240)", probabilites: { "240": 0.92, White: 0.05, Blackcashew: 0.03 },
          defauts: { moisissure_parasites: 3 }, taux_defauts_pct: 3, humidite_estimee: null, mesures: { humidite: 7.5, defauts: 3, calibre: 51.6 },
          estimations: { defauts: "estimé par l'image", calibre: "KOR estimé d'après la classe d'amande [DÉMO]" }, criteres_manquants: [], grade: "A",
        });
      }
      return reponse(200, []);
    });
    rendre("/ia/qualite", <AnalyseQualite />);
    const u = userEvent.setup();
    await u.upload(screen.getByLabelText("Photo de l'échantillon"), new File(["x"], "noix.png", { type: "image/png" }));
    // Collage plutôt que frappe touche par touche : même interaction, beaucoup plus rapide sur une machine lente
    await u.click(screen.getByLabelText("Humidité mesurée (%)"));
    await u.paste("7,5");
    await u.click(screen.getByRole("button", { name: "Analyser la photo" }));
    expect(await screen.findByTestId("grade")).toHaveTextContent("A");
    expect(screen.getByTestId("classe")).toHaveTextContent("W240");
    expect(screen.getByTestId("defauts")).toHaveTextContent("3 %");
    expect(within(screen.getByTestId("resultat-qualite")).getByTestId("badge-demo")).toBeInTheDocument();
    expect(screen.getByText(/KOR estimé/)).toBeInTheDocument();
    // La virgule décimale est convertie, la filière est envoyée
    expect(envois[0].get("humidite")).toBe("7.5");
    expect(envois[0].get("filiere")).toBe("anacarde");
  });
});

describe("anomalies (auditeur)", () => {
  it("relance la détection, affiche le rappel et confirme une anomalie", async () => {
    const appels: string[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation((url, init) => {
      const c = String(url);
      appels.push(`${init?.method ?? "GET"} ${c}`);
      if (c.endsWith("/moi")) return reponse(200, MOI);
      if (c.endsWith("/ia/anomalies/analyser"))
        return reponse(200, {
          evaluation: { fraudes_injectees: 34, fraudes_detectees: 34, rappel: 1, faux_positifs: 0, precision: 1,
            par_type: { rendement: { injectees: 10, detectees: 10, faux_positifs: 0, rappel: 1 } } },
        });  // prettier-ignore
      if (c.includes("/statut")) return reponse(200, {});
      return reponse(200, {
        total: 1,
        par_type: { rendement: 1 },
        anomalies: [{ id: "x1", type: "rendement", objet_type: "recolte", objet_id: "r1", lot_id: null, organisation_id: "o2",
          score: 1, message: "Parcelle Savalou 003 : rendement déclaré 2.40 t/ha, z = 21.9", details: {}, statut: "ouverte", detectee_le: "2026-11-30T10:00:00Z" }],
      });  // prettier-ignore
    });
    rendre("/ia/anomalies", <Anomalies />);
    const u = userEvent.setup();
    expect(await screen.findByTestId("liste-anomalies")).toHaveTextContent("z = 21.9");
    await u.click(screen.getByRole("button", { name: "Relancer la détection" }));
    expect(await screen.findByTestId("rappel")).toHaveTextContent("100 %");
    expect(screen.getByTestId("faux-positifs")).toHaveTextContent("0");
    await u.click(screen.getByRole("button", { name: "Confirmer" }));
    await waitFor(() => expect(appels).toContain("POST /api/v1/ia/anomalies/x1/statut"));
  });
});

describe("assistant (chatbot public)", () => {
  it("pose une question et affiche la réponse avec le lien vers le lot", async () => {
    const corps: unknown[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation((url, init) => {
      if (String(url).endsWith("/ia/chat")) {
        corps.push(JSON.parse(String(init?.body)));
        return reponse(200, {
          type: "lot", code: "TB-ACJ-2026-NH3XH3", reponse: "Le lot TB-ACJ-2026-NH3XH3 est un lot d'anacarde de 2318 kg.",
          langue: "fr", lien: "/scan/TB-ACJ-2026-NH3XH3", conversation_id: null,
        });  // prettier-ignore
      }
      return reponse(401, {});
    });
    render(
      <MemoryRouter initialEntries={["/assistant"]}>
        <FournisseurAuth>
          <Routes>
            <Route path="/assistant" element={<Assistant />} />
          </Routes>
        </FournisseurAuth>
      </MemoryRouter>,
    );
    const u = userEvent.setup();
    await u.click(screen.getByLabelText("Votre question"));
    await u.paste("D'où vient TB-ACJ-2026-NH3XH3 ?");
    await u.click(screen.getByRole("button", { name: "Envoyer" }));
    expect(await screen.findByTestId("reponse")).toHaveTextContent("2318 kg");
    expect(screen.getByRole("link", { name: "Voir la fiche du lot" })).toHaveAttribute("href", "/scan/TB-ACJ-2026-NH3XH3");
    expect(corps[0]).toEqual({ question: "D'où vient TB-ACJ-2026-NH3XH3 ?", langue: "fr", conversation_id: null });
  });
});

describe("NDVI et courbe", () => {
  it("affiche le statut EUDR non conforme et le marquage SIMULÉ", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(() =>
      reponse(200, {
        parcelle_id: "p1", simule: true, formule: "NDVI = (NIR − Rouge) / (NIR + Rouge)",
        serie: [{ date: "2020-12-05", ndvi: 0.78, nir: 0.3, rouge: 0.04 }, { date: "2026-11-30", ndvi: 0.3, nir: 0.08, rouge: 0.045 }],
        ndvi_2020: 0.78, ndvi_actuel: 0.3, statut_eudr: "non_conforme", baisse_30j: 0.02, stress_hydrique: false,
      }),
    );  // prettier-ignore
    render(<NdviParcelle parcelleId="p1" />);
    const statut = await screen.findByTestId("statut-eudr");
    expect(statut.dataset.statut).toBe("non_conforme");
    expect(statut).toHaveTextContent("Non conforme");
    expect(screen.getByTestId("ndvi")).toHaveTextContent("SIMULÉ");
  });

  it("la courbe trace l'historique et la prévision", () => {
    const { container } = render(
      <Courbe
        etiquettes={["a", "b", "c", "d"]}
        series={[
          { nom: "Historique", valeurs: [1, 2, null, null], couleur: "#000" },
          { nom: "Prévision", valeurs: [null, null, 3, 4], couleur: "#f00", pointilles: true },
        ]}
      />,
    );
    const chemins = container.querySelectorAll("path");
    expect(chemins).toHaveLength(2);
    expect(chemins[0].getAttribute("d")).toMatch(/^M[\d.]+,[\d.]+ L[\d.]+,[\d.]+$/);
    expect(chemins[1].getAttribute("stroke-dasharray")).toBe("6 4");
  });
});

describe("risque d'un lot", () => {
  it("affiche le score et ses anomalies", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(() =>
      reponse(200, { valeur: 0.75, formule: "R = 1 − Π(1 − s_k)", anomalies: [{ id: "a1", type: "bilan", score: 0.75, message: "écart −12 %" }] }),
    );  // prettier-ignore
    render(<RisqueLot code="TB-ACJ-2026-NH3XH3" />);
    expect(await screen.findByTestId("valeur-risque")).toHaveTextContent("0,75");
    expect(screen.getByTestId("risque-lot")).toHaveTextContent("écart −12 %");
  });

  it("une réponse inattendue ne casse pas la fiche (bloc vide, sans exception)", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(() => reponse(200, { autre: "chose" }));
    render(<RisqueLot code="TB-ACJ-2026-NH3XH3" />);
    expect(await screen.findByTestId("risque-lot")).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByTestId("valeur-risque")).not.toBeInTheDocument());
  });
});
