import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { Bouton } from "../composants/Bouton";
import { ChoixLangue } from "../composants/ChoixLangue";
import { Accueil } from "../pages/Accueil";

describe("design system", () => {
  it("le bouton a une cible tactile d'au moins 48 px (classe min-h-14 = 56 px) et un texte", () => {
    render(<Bouton icone="entrer">Se connecter</Bouton>);
    const bouton = screen.getByRole("button", { name: "Se connecter" });
    expect(bouton.className).toContain("min-h-14");
    expect(bouton.querySelector("svg")).not.toBeNull();
  });

  it("le choix de langue traduit l'interface et mémorise le choix", async () => {
    render(
      <MemoryRouter>
        <ChoixLangue />
        <Accueil />
      </MemoryRouter>,
    );
    expect(screen.getByRole("button", { name: /Se connecter/ })).toBeInTheDocument();
    await userEvent.click(screen.getAllByRole("button", { name: "Yorùbá" })[0]);
    expect(screen.getByRole("button", { name: /Wọlé/ })).toBeInTheDocument();
    expect(localStorage.getItem("tracabenin.langue")).toBe("yo");
    await userEvent.click(screen.getAllByRole("button", { name: "English" })[0]);
    expect(screen.getByRole("button", { name: /Sign in/ })).toBeInTheDocument();
  });

  it("l'accueil affiche les quatre filières", () => {
    render(
      <MemoryRouter>
        <Accueil />
      </MemoryRouter>,
    );
    // Chaque tuile porte une classe de couleur littérale (sinon Tailwind ne génère pas la couleur : texte invisible)
    const tuiles: [string, string][] = [
      ["Anacarde", "bg-anacarde"],
      ["Ananas", "bg-ananas"],
      ["Soja", "bg-soja"],
      ["Karité", "bg-karite"],
    ];
    for (const [nom, classe] of tuiles) expect(screen.getByText(nom)).toHaveClass(classe);
  });
});
