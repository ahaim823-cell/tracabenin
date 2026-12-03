import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { FournisseurAuth } from "../auth/ContexteAuth";
import { Connexion } from "../pages/Connexion";
import { TableauDeBord } from "../pages/TableauDeBord";

const MOI = {
  id: "u1",
  nom: "Koffi Agossou",
  telephone: "+22997000001",
  langue: "fr",
  roles: ["producteur"],
  organisation: { id: "o1", type_acteur: "producteur", nom: "Ferme Agossou", commune: "Savalou" },
  actif: true,
};

function reponse(statut: number, corps: unknown) {
  return Promise.resolve(new Response(JSON.stringify(corps), { status: statut }));
}

function monter() {
  render(
    <MemoryRouter initialEntries={["/connexion"]}>
      <FournisseurAuth>
        <Routes>
          <Route path="/connexion" element={<Connexion />} />
          <Route path="/tableau" element={<TableauDeBord />} />
        </Routes>
      </FournisseurAuth>
    </MemoryRouter>,
  );
}

afterEach(() => vi.restoreAllMocks());

describe("connexion par OTP", () => {
  it("parcours complet : téléphone → code SIMULÉ affiché → tableau de bord", async () => {
    const appels: string[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation((url) => {
      const chemin = String(url);
      appels.push(chemin);
      if (chemin.endsWith("/auth/otp/demande"))
        return reponse(200, { message: "ok", expire_dans_s: 300, code_demo: "123456", simule: true });
      if (chemin.endsWith("/auth/otp/verifie"))
        return reponse(200, { jeton_acces: "a", jeton_refresh: "r", expire_dans_s: 3600 });
      if (chemin.endsWith("/moi")) return reponse(200, MOI);
      return reponse(404, {});
    });
    monter();
    await userEvent.type(screen.getByLabelText("Numéro de téléphone"), "97000001");
    await userEvent.click(screen.getByRole("button", { name: "Recevoir un code" }));
    expect(await screen.findByTestId("code-demo")).toHaveTextContent("123456");
    expect(screen.getByText("SIMULÉ")).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("Code reçu par SMS"), "123456");
    await userEvent.click(screen.getByRole("button", { name: "Valider" }));
    expect(await screen.findByText("Bonjour Koffi Agossou")).toBeInTheDocument();
    expect(screen.getByTestId("organisation")).toHaveTextContent("Ferme Agossou");
    // P4 : le tableau de bord demande aussi le nombre de notifications non lues. Correction P7 : on attend que cet
    // appel soit parti (il peut suivre l'affichage du nom sur une machine chargée) ; la liste exacte est inchangée.
    await waitFor(() =>
      expect(appels).toEqual([
        "/api/v1/auth/otp/demande",
        "/api/v1/auth/otp/verifie",
        "/api/v1/moi",
        "/api/v1/notifications?limite=1",
      ]),
    );
    expect(JSON.parse(localStorage.getItem("tracabenin.jetons")!).jeton_acces).toBe("a");
  });

  it("affiche l'erreur traduite et les essais restants pour un mauvais code", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation((url) =>
      String(url).endsWith("/demande")
        ? reponse(200, { message: "ok", expire_dans_s: 300, code_demo: "123456", simule: true })
        : reponse(401, { code: "otp_invalide", message: "Code incorrect", details: { essais_restants: 4 } }),
    );
    monter();
    await userEvent.type(screen.getByLabelText("Numéro de téléphone"), "97000001");
    await userEvent.click(screen.getByRole("button", { name: "Recevoir un code" }));
    await userEvent.type(await screen.findByLabelText("Code reçu par SMS"), "000000");
    await userEvent.click(screen.getByRole("button", { name: "Valider" }));
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("Code incorrect. Essais restants : 4"));
  });

  it("signale un numéro inconnu", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(() =>
      reponse(404, { code: "inconnu", message: "x", details: {} }),
    );
    monter();
    await userEvent.type(screen.getByLabelText("Numéro de téléphone"), "96999999");
    await userEvent.click(screen.getByRole("button", { name: "Recevoir un code" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Aucun compte pour ce numéro");
  });

  it("le bouton reste désactivé tant que le numéro est trop court", async () => {
    monter();
    expect(screen.getByRole("button", { name: "Recevoir un code" })).toBeDisabled();
  });
});
