import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "../api/client";
import { FournisseurAuth } from "../auth/ContexteAuth";
import { BoutonEcouter, ECRANS_AUDIO } from "../composants/BoutonEcouter";
import i18n from "../i18n";
import { lettresEnNombre, quantiteDictee } from "../lib/nombresVocaux";
import { ImportExport, Jumeau, MesDonnees, pointSurLigne, TelephoneBasique } from "../pages/Finition";

vi.mock("../composants/Carte", () => ({
  Carte: ({ marqueurs = [] }: { marqueurs?: { libelle?: string }[] }) => (
    <ul data-testid="carte">
      {marqueurs.map((m, i) => (
        <li key={i}>{m.libelle}</li>
      ))}
    </ul>
  ),
}));

function reponse(statut: number, corps: unknown) {
  return Promise.resolve(new Response(JSON.stringify(corps), { status: statut }));
}

const MOI = {
  id: "u1", nom: "Koffi", telephone: "+22997000001", langue: "fr", roles: ["producteur"], actif: true,
  organisation: { id: "o1", type_acteur: "producteur", nom: "Org", commune: "Savalou", departement: "Collines", kyc_statut: "verifie", did: null },
}; // prettier-ignore

function rendre(element: React.ReactNode) {
  localStorage.setItem("tracabenin.jetons", JSON.stringify({ jeton_acces: "a", jeton_refresh: "r", expire_dans_s: 900 }));
  return render(
    <MemoryRouter initialEntries={["/x"]}>
      <FournisseurAuth>
        <Routes>
          <Route path="/x" element={element} />
          <Route path="*" element={<p data-testid="ailleurs">ailleurs</p>} />
        </Routes>
      </FournisseurAuth>
    </MemoryRouter>,
  );
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("saisie vocale : nombres dictés en français", () => {
  it("lit les nombres en chiffres et en lettres", () => {
    expect(quantiteDictee("250 kilos")).toBe(250);
    expect(quantiteDictee("1 250,5 kg")).toBe(1250.5);
    expect(quantiteDictee("1 300 kilos")).toBe(1300);
    expect(quantiteDictee("deux cent cinquante kilos")).toBe(250);
    expect(quantiteDictee("quatre-vingt-quinze")).toBe(95);
    expect(quantiteDictee("soixante et onze kilos")).toBe(71);
    expect(quantiteDictee("trois mille deux cents")).toBe(3200);
    expect(quantiteDictee("deux tonnes")).toBe(2000);
    expect(quantiteDictee("beaucoup de noix")).toBeNull();
    expect(lettresEnNombre("cent")).toBe(100);
    expect(lettresEnNombre("mille")).toBe(1000);
  });
});

describe("hors ligne", () => {
  it("envoie la clé d'idempotence dans l'en-tête Idempotency-Key", async () => {
    const appel = vi.spyOn(globalThis, "fetch").mockImplementation(() => reponse(201, { id: "r1" }));
    await api("POST", "/parcelles/p1/recoltes", { quantite_kg: 1 }, { idempotence: "cle-1234-abcd" });
    const entetes = (appel.mock.calls[0][1] as RequestInit).headers as Record<string, string>;
    expect(entetes["Idempotency-Key"]).toBe("cle-1234-abcd");
  });

  it("garde l'utilisateur connecté avec son dernier profil quand le réseau est coupé", async () => {
    localStorage.setItem("tracabenin.profil", JSON.stringify(MOI));
    vi.spyOn(globalThis, "fetch").mockImplementation(() => Promise.reject(new TypeError("Failed to fetch")));
    rendre(<MesDonnees />);
    expect(await screen.findByText("Télécharger mes données")).toBeInTheDocument();
    expect(localStorage.getItem("tracabenin.jetons")).not.toBeNull();
  });
});

describe("téléphone basique (USSD SIMULÉ)", () => {
  it("compose *123#, choisit une parcelle, saisit la quantité et confirme", async () => {
    const corps: unknown[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation((url, init) => {
      if (String(url).endsWith("/moi")) return reponse(200, MOI);
      const c = JSON.parse(String((init as RequestInit).body));
      corps.push(c);
      const ecrans: Record<string, string> = {
        "": "CON TraçaBénin\n1. Déclarer une récolte",
        "1": "CON Choisissez la parcelle\n1. Champ A (Anacarde)",
        "1*1": "CON Champ A\nQuantité récoltée (kg) :",
        "1*1*250": "CON Confirmer : 250 kg sur Champ A\n1. Confirmer\n2. Annuler",
        "1*1*250*1": "END Récolte enregistrée. Vous allez recevoir un SMS de confirmation.",
      };
      return reponse(200, { reponse: ecrans[c.texte], fin: ecrans[c.texte].startsWith("END"), simule: true });
    });
    rendre(<TelephoneBasique />);
    const u = userEvent.setup();
    const saisie = await screen.findByLabelText("Saisie du clavier");
    await u.type(saisie, "*123#{Enter}");
    expect(await screen.findByTestId("ecran-ussd")).toHaveTextContent("1. Déclarer une récolte");
    for (const touche of ["1", "1", "250", "1"]) await u.type(saisie, `${touche}{Enter}`);
    await waitFor(() => expect(screen.getByTestId("ecran-ussd")).toHaveTextContent("Récolte enregistrée"));
    expect(corps.map((c) => (c as { texte: string }).texte)).toEqual(["", "1", "1*1", "1*1*250", "1*1*250*1"]);
    // Toute la session porte le même identifiant
    expect(new Set(corps.map((c) => (c as { session_id: string }).session_id)).size).toBe(1);
    expect(screen.getByText(/SIMULÉ/)).toBeInTheDocument();
  });

  it("refuse un autre code que *123#", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(() => reponse(200, MOI));
    rendre(<TelephoneBasique />);
    const u = userEvent.setup();
    await u.type(await screen.findByLabelText("Saisie du clavier"), "*999#{Enter}");
    expect(screen.getByTestId("ecran-ussd")).toHaveTextContent("Code inconnu");
  });
});

describe("jumeau numérique", () => {
  it("interpole la position sur l'itinéraire", () => {
    expect(pointSurLigne([[0, 0], [0, 10]], 0.5)).toEqual([0, 5]);
    expect(pointSurLigne([[0, 0], [0, 10], [10, 10]], 0.75)).toEqual([5, 10]);
    expect(pointSurLigne([[1, 1]], 0.3)).toEqual([1, 1]);
  }); // prettier-ignore

  it("affiche les camions en route avec leur progression et marque l'estimation comme SIMULÉE", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation((url) => {
      if (String(url).endsWith("/moi")) return reponse(200, MOI);
      return reponse(200, {
        en_transit: 1,
        transports: [
          { id: "t1", statut: "en_cours", lot: "TB-ANA-2026-AAAAAA", filiere: "anacarde", quantite_kg: 900, origine: "Magasin de Dassa",
            destination: "Port autonome de Cotonou", vehicule: "BJ 4200 RB", itineraire: [[7.7, 2.2], [6.35, 2.43]],
            derniere_position: [7.4, 2.25], progression: 0.25 },
        ],
        flux: [{ origine: "Dassa", filiere: "anacarde", vers: "Magasin de Dassa", nb_lots: 3, kg: 2500, depart: [7.7, 2.2], arrivee: [7.69, 2.19] }],
      }); // prettier-ignore
    });
    rendre(<Jumeau />);
    expect(await screen.findByTestId("en-transit")).toHaveTextContent("1 transport(s) en route");
    expect(screen.getByTestId("transports-jumeau")).toHaveTextContent("25 % du trajet");
    expect(screen.getByTestId("carte")).toHaveTextContent("TB-ANA-2026-AAAAAA · BJ 4200 RB · position estimée");
    expect(screen.getByText("SIMULÉ")).toBeInTheDocument();
  });
});

describe("import / export", () => {
  it("envoie le fichier en vérification et affiche les erreurs par ligne", async () => {
    let urlImport = "";
    vi.spyOn(globalThis, "fetch").mockImplementation((url) => {
      if (String(url).endsWith("/moi")) return reponse(200, MOI);
      urlImport = String(url);
      return reponse(200, { lignes: 2, valides: 1, creees: 0, simulation: true, message: "Rien n'a été enregistré.",
        erreurs: [{ ligne: 3, message: "parcelle « X » inconnue" }] }); // prettier-ignore
    });
    rendre(<ImportExport />);
    const u = userEvent.setup();
    const fichier = new File(["parcelle;date;quantite_kg\nA;2026-11-01;10\nX;2026-11-01;5\n"], "r.csv", { type: "text/csv" });
    await u.upload(await screen.findByTestId("fichier-import"), fichier);
    await u.click(screen.getByRole("button", { name: /Vérifier sans enregistrer/ }));
    expect(await screen.findByTestId("rapport-import")).toHaveTextContent("Ligne 3 : parcelle « X » inconnue");
    expect(urlImport).toContain("/import/recoltes?simulation=true");
  });
});

describe("mes données", () => {
  it("n'autorise la suppression qu'après avoir tapé SUPPRIMER", async () => {
    const appels: string[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation((url) => {
      appels.push(String(url));
      if (String(url).endsWith("/moi")) return reponse(200, MOI);
      return reponse(200, { anonymise_le: "2026-12-03", organisation_anonymisee: true });
    });
    rendre(<MesDonnees />);
    const u = userEvent.setup();
    const bouton = await screen.findByRole("button", { name: /Supprimer définitivement/ });
    expect(bouton).toBeDisabled();
    await u.type(screen.getByLabelText("Tapez SUPPRIMER pour confirmer"), "SUPPRIMER");
    await u.click(bouton);
    await waitFor(() => expect(appels.some((a) => a.endsWith("/moi/suppression"))).toBe(true));
  });
});

describe("audio préenregistré fon / yoruba", () => {
  it("10 écrans clés ont un message, joué depuis un fichier en fon et en yoruba", async () => {
    expect(ECRANS_AUDIO).toHaveLength(10);
    for (const langue of ["fr", "en", "fon", "yo"]) {
      for (const ecran of ECRANS_AUDIO) expect(i18n.getResource(langue, "translation", `audio_ecran.${ecran}`)).toBeTruthy();
    }
    await i18n.changeLanguage("fon");
    render(<BoutonEcouter texte="Lot" ecran="lots" />);
    expect(screen.getByRole("button")).toHaveAttribute("data-audio", "/audio/ecrans/fon/lots.wav");
  });
});
