import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { FalsificationDemo } from "../composants/FalsificationDemo";

function reponse(corps: unknown, statut = 200) {
  return Promise.resolve(new Response(JSON.stringify(corps), { status: statut }));
}

afterEach(() => vi.restoreAllMocks());

describe("falsification de démonstration (administrateur)", () => {
  it("propose le lot vedette, falsifie puis restaure", async () => {
    let enCours = false;
    const appels: string[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation((url, init) => {
      const chemin = String(url);
      const methode = init?.method ?? "GET";
      appels.push(`${methode} ${chemin}`);
      if (chemin.endsWith("/public/lot-vedette")) return reponse({ code: "TB-ACJ-2026-2CKNV9" });
      if (methode === "POST" && chemin.endsWith("/restaurer")) enCours = false;
      else if (methode === "POST") enCours = true;
      return reponse({ en_cours: enCours, code: enCours ? "TB-ACJ-2026-2CKNV9" : null });
    });
    render(
      <MemoryRouter>
        <FalsificationDemo />
      </MemoryRouter>,
    );

    expect(await screen.findByDisplayValue("TB-ACJ-2026-2CKNV9")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Falsifier le lot/ }));

    expect(await screen.findByText(/falsifié : sa vérification est maintenant au rouge/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Voir la page de scan/ })).toHaveAttribute("href", "/scan/TB-ACJ-2026-2CKNV9");
    expect(appels).toContain("POST /api/v1/admin/demo/falsification");

    await userEvent.click(screen.getByRole("button", { name: /Restaurer la valeur d'origine/ }));
    expect(await screen.findByText(/Aucune falsification en cours/)).toBeInTheDocument();
    expect(appels).toContain("POST /api/v1/admin/demo/falsification/restaurer");
  });
});
