import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router-dom";
import { api, apiBinaire, apiFormulaire } from "../api/client";
import type { Position } from "../api/types";
import { useDonnees } from "../api/useDonnees";
import { useAuth } from "../auth/ContexteAuth";
import { Alerte } from "../composants/Alerte";
import { Bouton } from "../composants/Bouton";
import { Carte, type LigneCarte, type MarqueurCarte } from "../composants/Carte";
import { Champ } from "../composants/Champ";
import { messageErreur } from "../composants/messageErreur";
import { Page } from "../composants/Page";
import { Etat, Pastille, Section, nombre, ouvrirBlob } from "../composants/Ui";
import { COULEUR_FILIERE } from "../lib/geo";
import { nouvelleCle } from "../lib/horsLigne";

// --- Téléphone basique : USSD *123# et SMS [SIMULÉ] (SPEC A3.8) -------------------------------------------------

const TOUCHES = ["1", "2", "3", "4", "5", "6", "7", "8", "9", "*", "0", "#"];

interface ReponseUssd {
  reponse: string;
  fin: boolean;
}

/**
 * Simulateur d'un téléphone sans Internet. Le producteur compose *123#, navigue dans le menu avec le clavier et
 * déclare sa récolte. Le numéro utilisé est celui du compte connecté. Aucun opérateur réel n'est contacté.
 */
export function TelephoneBasique() {
  const { t } = useTranslation();
  const [mode, setMode] = useState<"ussd" | "sms">("ussd");
  const [saisie, setSaisie] = useState("");
  const [ecran, setEcran] = useState<string>(t("telephone.accueil"));
  const [session, setSession] = useState<string | null>(null);
  const [historique, setHistorique] = useState<string[]>([]);
  const [fin, setFin] = useState(false);
  const [erreur, setErreur] = useState<string | null>(null);
  const [sms, setSms] = useState<{ de: "moi" | "serveur"; texte: string }[]>([]);

  async function envoyer() {
    setErreur(null);
    try {
      if (session === null || fin) {
        // Nouvelle session : seul le code *123# ouvre le menu
        if (saisie.trim() !== "*123#") {
          setEcran(t("telephone.code_inconnu"));
          setSaisie("");
          return;
        }
        const id = `ussd-${nouvelleCle()}`;
        const r = await api<ReponseUssd>("POST", "/ussd/simulateur", { session_id: id, texte: "" });
        setSession(id);
        setHistorique([]);
        afficher(r);
      } else {
        const suite = [...historique, saisie.trim()];
        const r = await api<ReponseUssd>("POST", "/ussd/simulateur", { session_id: session, texte: suite.join("*") });
        setHistorique(suite);
        afficher(r);
      }
    } catch (e) {
      setErreur(messageErreur(e, t));
    }
    setSaisie("");
  }

  function afficher(r: ReponseUssd) {
    setEcran(r.reponse.replace(/^(CON|END) /, ""));
    setFin(r.fin);
  }

  async function envoyerSms(e: FormEvent) {
    e.preventDefault();
    const texte = saisie.trim();
    if (!texte) return;
    setSms((s) => [...s, { de: "moi", texte }]);
    setSaisie("");
    try {
      const r = await api<{ reponse: string }>("POST", "/sms/simulateur", { texte });
      setSms((s) => [...s, { de: "serveur", texte: r.reponse }]);
    } catch (err) {
      setErreur(messageErreur(err, t));
    }
  }

  return (
    <Page titre={t("telephone.titre")} retour="/tableau">
      <Alerte>{t("telephone.simule")}</Alerte>
      <div className="flex gap-2" role="tablist">
        {(["ussd", "sms"] as const).map((m) => (
          <button
            key={m}
            role="tab"
            aria-selected={mode === m}
            onClick={() => {
              setMode(m);
              setSaisie("");
            }}
            className={`min-h-12 flex-1 rounded-xl font-semibold ${mode === m ? "bg-foret text-white" : "bg-white"}`}
          >
            {t(`telephone.mode_${m}`)}
          </button>
        ))}
      </div>
      <div className="mx-auto w-full max-w-[300px] rounded-[2rem] border-4 border-encre bg-encre p-4 shadow-lg">
        {mode === "ussd" ? (
          <>
            <pre
              data-testid="ecran-ussd"
              className="min-h-44 whitespace-pre-wrap rounded-lg bg-[#c7d9b0] p-3 font-mono text-sm text-encre"
            >
              {ecran}
            </pre>
            <input
              aria-label={t("telephone.saisie")}
              value={saisie}
              onChange={(e) => setSaisie(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && void envoyer()}
              className="mt-2 w-full rounded bg-white px-2 py-1 text-center font-mono text-lg"
            />
            <div className="mt-2 grid grid-cols-3 gap-2">
              {TOUCHES.map((k) => (
                <button
                  key={k}
                  type="button"
                  onClick={() => setSaisie((s) => s + k)}
                  className="min-h-12 rounded-lg bg-white/90 font-mono text-xl"
                >
                  {k}
                </button>
              ))}
              <button type="button" onClick={() => setSaisie((s) => s.slice(0, -1))} className="min-h-12 rounded-lg bg-white/60">
                ⌫
              </button>
              <button
                type="button"
                onClick={() => void envoyer()}
                className="col-span-2 min-h-12 rounded-lg bg-soja font-semibold text-white"
              >
                {t("telephone.envoyer")}
              </button>
            </div>
          </>
        ) : (
          <form onSubmit={envoyerSms} className="flex flex-col gap-2">
            <ul data-testid="fil-sms" className="flex min-h-44 flex-col gap-2 rounded-lg bg-[#c7d9b0] p-2 text-sm">
              {sms.map((m, i) => (
                <li key={i} className={`rounded p-2 ${m.de === "moi" ? "self-end bg-white" : "self-start bg-soleil/70"}`}>
                  {m.texte}
                </li>
              ))}
            </ul>
            <input
              aria-label={t("telephone.message")}
              value={saisie}
              onChange={(e) => setSaisie(e.target.value)}
              className="rounded bg-white px-2 py-2"
              placeholder="RECOLTE 1 250"
            />
            <button type="submit" className="min-h-12 rounded-lg bg-soja font-semibold text-white">
              {t("telephone.envoyer_sms")}
            </button>
          </form>
        )}
      </div>
      {erreur && <Alerte ton="erreur">{erreur}</Alerte>}
      <Section titre={t("telephone.mode_emploi")} icone="telephone">
        <p>{mode === "ussd" ? t("telephone.aide_ussd") : t("telephone.aide_sms")}</p>
      </Section>
    </Page>
  );
}

// --- Jumeau numérique : carte animée des flux de lots (SPEC A19.8) ---------------------------------------------

interface TransportJumeau {
  id: string;
  statut: string;
  lot: string;
  filiere: string;
  quantite_kg: number;
  origine: string | null;
  destination: string | null;
  vehicule: string;
  itineraire: Position[];
  derniere_position: Position | null;
  progression: number;
}

interface FluxJumeau {
  origine: string;
  filiere: string;
  vers: string;
  nb_lots: number;
  kg: number;
  depart: Position;
  arrivee: Position | null;
}

interface DonneesJumeau {
  transports: TransportJumeau[];
  flux: FluxJumeau[];
  en_transit: number;
}

/** Point à la fraction f (0 → 1) d'une ligne brisée (interpolation linéaire en degrés, suffisante à cette échelle). */
export function pointSurLigne(ligne: Position[], f: number): Position {
  if (ligne.length === 0) return [0, 0];
  if (ligne.length === 1 || f <= 0) return ligne[0];
  const segments = ligne.slice(1).map((p, i) => Math.hypot(p[0] - ligne[i][0], p[1] - ligne[i][1]));
  const total = segments.reduce((s, x) => s + x, 0);
  let reste = Math.min(f, 1) * total;
  for (let i = 0; i < segments.length; i++) {
    if (reste <= segments[i] || i === segments.length - 1) {
      const r = segments[i] ? Math.min(reste / segments[i], 1) : 0;
      return [ligne[i][0] + (ligne[i + 1][0] - ligne[i][0]) * r, ligne[i][1] + (ligne[i + 1][1] - ligne[i][1]) * r];
    }
    reste -= segments[i];
  }
  return ligne[ligne.length - 1];
}

export function Jumeau() {
  const { t } = useTranslation();
  const donnees = useDonnees<DonneesJumeau>("/jumeau/flux");
  const [tic, setTic] = useState(0);
  const [lecture, setLecture] = useState(true);

  // Animation : chaque camion en route avance un peu à chaque tic, à partir de sa dernière position GPS réelle.
  // Les positions intermédiaires sont ESTIMÉES (interpolation), la dernière position reçue est affichée à part.
  useEffect(() => {
    if (!lecture) return;
    const minuterie = window.setInterval(() => setTic((x) => (x + 1) % 400), 500);
    return () => window.clearInterval(minuterie);
  }, [lecture]);

  const enRoute = useMemo(() => (donnees.donnees?.transports ?? []).filter((x) => x.statut === "en_cours"), [donnees.donnees]);

  const lignes = useMemo<LigneCarte[]>(() => {
    const d = donnees.donnees;
    if (!d) return [];
    return [
      ...d.flux
        .filter((f) => f.arrivee)
        .map((f) => ({ points: [f.depart, f.arrivee!], couleur: COULEUR_FILIERE[f.filiere] ?? "#555", pointillee: true })),
      ...d.transports.map((x) => ({ points: x.itineraire, couleur: x.statut === "en_cours" ? "#0b6b3a" : "#999999" })),
    ];
  }, [donnees.donnees]);

  const marqueurs: MarqueurCarte[] = [
    ...enRoute.map((x) => ({
      position: pointSurLigne(x.itineraire, Math.min(x.progression + tic * 0.0015, 0.99)),
      couleur: COULEUR_FILIERE[x.filiere] ?? "#0b6b3a",
      rayon: 9,
      libelle: `${x.lot} · ${x.vehicule} · ${t("jumeau.position_estimee")}`,
    })),
    ...enRoute
      .filter((x) => x.derniere_position)
      .map((x) => ({ position: x.derniere_position!, couleur: "#1d1b16", rayon: 4, libelle: t("jumeau.derniere_position_gps") })),
  ];

  return (
    <Page titre={t("jumeau.titre")} retour="/tableau">
      <Etat chargement={donnees.chargement} erreur={donnees.erreur}>
        <p data-testid="en-transit" className="text-lg font-semibold">
          {t("jumeau.en_transit", { n: donnees.donnees?.en_transit ?? 0 })}
        </p>
        <Carte libelle={t("jumeau.titre")} lignes={lignes} marqueurs={marqueurs} hauteur="h-[26rem]" />
        <div className="flex items-center gap-2">
          <Pastille teinte="jaune">{t("commun.simule")}</Pastille>
          <span className="flex-1 text-sm">{t("jumeau.legende")}</span>
          <button type="button" className="min-h-12 rounded-xl border-2 border-foret px-3 font-semibold" onClick={() => setLecture(!lecture)}>
            {lecture ? t("jumeau.pause") : t("jumeau.lecture")}
          </button>
        </div>
        <Section titre={t("jumeau.transports")} icone="camion">
          <ul data-testid="transports-jumeau" className="flex flex-col gap-2">
            {enRoute.map((x) => (
              <li key={x.id} className="rounded-xl border border-encre/10 p-2">
                <span className="font-semibold">{x.lot}</span> · {x.origine} → {x.destination}
                <div className="mt-1 h-2 rounded bg-encre/10">
                  <div className="h-2 rounded bg-foret" style={{ width: `${Math.round(x.progression * 100)}%` }} />
                </div>
                <span className="text-sm text-encre/70">{t("jumeau.progression", { n: Math.round(x.progression * 100) })}</span>
              </li>
            ))}
          </ul>
        </Section>
        <Section titre={t("jumeau.flux")} icone="carte">
          <ul className="flex flex-col gap-1 text-sm">
            {(donnees.donnees?.flux ?? []).slice(0, 12).map((f, i) => (
              <li key={i} className="flex justify-between gap-2 border-b border-encre/10 py-1">
                <span>
                  {f.origine} → {f.vers}
                </span>
                <span className="font-semibold">{t("lots.kg", { n: nombre(f.kg, 0) })}</span>
              </li>
            ))}
          </ul>
        </Section>
      </Etat>
    </Page>
  );
}

// --- Import / export CSV, Excel, GeoJSON (SPEC A18.4, A18.5) --------------------------------------------------

interface RapportImport {
  lignes: number;
  valides: number;
  erreurs: { ligne: number; message: string }[];
  creees: number;
  simulation: boolean;
  message: string | null;
}

export function ImportExport() {
  const { t } = useTranslation();
  const fichier = useRef<HTMLInputElement>(null);
  const [rapport, setRapport] = useState<RapportImport | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);

  async function telecharger(chemin: string, nom: string) {
    setErreur(null);
    try {
      ouvrirBlob(await apiBinaire(chemin), nom);
    } catch (e) {
      setErreur(messageErreur(e, t));
    }
  }

  async function importer(simulation: boolean) {
    setErreur(null);
    setRapport(null);
    const f = fichier.current?.files?.[0];
    if (!f) {
      setErreur(t("import.choisir_fichier"));
      return;
    }
    const formulaire = new FormData();
    formulaire.append("fichier", f);
    try {
      setRapport(await apiFormulaire<RapportImport>(`/import/recoltes?simulation=${simulation}`, formulaire));
    } catch (e) {
      setErreur(messageErreur(e, t));
    }
  }

  return (
    <Page titre={t("import.titre")} retour="/tableau">
      <Section titre={t("import.exporter")} icone="telecharger">
        <div className="flex flex-col gap-2">
          <Bouton icone="telecharger" variante="secondaire" onClick={() => void telecharger("/export/lots.csv", "lots.csv")}>
            {t("import.lots_csv")}
          </Bouton>
          <Bouton icone="telecharger" variante="secondaire" onClick={() => void telecharger("/export/lots.xlsx", "lots.xlsx")}>
            {t("import.lots_xlsx")}
          </Bouton>
          <Bouton
            icone="carte"
            variante="secondaire"
            onClick={() => void telecharger("/export/parcelles.geojson", "parcelles.geojson")}
          >
            {t("import.parcelles_geojson")}
          </Bouton>
        </div>
      </Section>
      <Section titre={t("import.importer_recoltes")} icone="televerser">
        <p className="mb-2 text-sm">{t("import.aide")}</p>
        <button type="button" className="mb-3 underline" onClick={() => void telecharger("/import/modele-recoltes.csv", "modele-recoltes.csv")}>
          {t("import.modele")}
        </button>
        <label className="flex flex-col gap-1 font-semibold">
          {t("import.fichier")}
          <input ref={fichier} type="file" accept=".csv,.xlsx" className="min-h-12" data-testid="fichier-import" />
        </label>
        <div className="mt-3 flex flex-col gap-2">
          <Bouton icone="coche" variante="secondaire" onClick={() => void importer(true)}>
            {t("import.verifier")}
          </Bouton>
          <Bouton icone="televerser" onClick={() => void importer(false)}>
            {t("import.importer")}
          </Bouton>
        </div>
      </Section>
      {erreur && <Alerte ton="erreur">{erreur}</Alerte>}
      {rapport && (
        <div data-testid="rapport-import">
          <Alerte ton={rapport.erreurs.length ? "erreur" : "succes"}>
            {t("import.resultat", { lignes: rapport.lignes, valides: rapport.valides, creees: rapport.creees })}
            {rapport.simulation && ` ${t("import.simulation")}`}
            {rapport.message && ` ${rapport.message}`}
          </Alerte>
          <ul className="mt-2 flex flex-col gap-1">
            {rapport.erreurs.map((e) => (
              <li key={e.ligne} className="text-alerte">
                {t("import.ligne", { n: e.ligne })} : {e.message}
              </li>
            ))}
          </ul>
        </div>
      )}
    </Page>
  );
}

// --- Mes données : export et suppression (SPEC A17.7) ----------------------------------------------------------

export function MesDonnees() {
  const { t } = useTranslation();
  const { fermerSession } = useAuth();
  const naviguer = useNavigate();
  const [confirmation, setConfirmation] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);

  async function exporter() {
    setErreur(null);
    try {
      ouvrirBlob(await apiBinaire("/moi/donnees"), "mes-donnees-tracabenin.json");
    } catch (e) {
      setErreur(messageErreur(e, t));
    }
  }

  async function supprimer(e: FormEvent) {
    e.preventDefault();
    setErreur(null);
    try {
      await api("POST", "/moi/suppression", { confirmation });
      naviguer("/");
      // La session est déjà révoquée côté serveur : la déconnexion locale suffit
      await fermerSession().catch(() => undefined);
    } catch (err) {
      setErreur(messageErreur(err, t));
    }
  }

  return (
    <Page titre={t("mes_donnees.titre")} retour="/dossier">
      <Section titre={t("mes_donnees.acces")} icone="telecharger">
        <p className="mb-3">{t("mes_donnees.acces_aide")}</p>
        <Bouton icone="telecharger" variante="secondaire" onClick={() => void exporter()}>
          {t("mes_donnees.exporter")}
        </Bouton>
      </Section>
      <Section titre={t("mes_donnees.retrait")} icone="alerte">
        <p>{t("mes_donnees.retrait_aide")}</p>
        <ul className="my-2 list-disc pl-5 text-sm">
          <li>{t("mes_donnees.efface")}</li>
          <li>{t("mes_donnees.conserve")}</li>
        </ul>
        <form onSubmit={supprimer} className="flex flex-col gap-3">
          <Champ libelle={t("mes_donnees.taper")} value={confirmation} onChange={(e) => setConfirmation(e.target.value)} />
          <Bouton type="submit" icone="croix" disabled={confirmation !== "SUPPRIMER"}>
            {t("mes_donnees.supprimer")}
          </Bouton>
        </form>
      </Section>
      {erreur && <Alerte ton="erreur">{erreur}</Alerte>}
    </Page>
  );
}
