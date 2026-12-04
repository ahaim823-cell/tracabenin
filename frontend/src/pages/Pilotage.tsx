import { useState } from "react";
import type { TFunction } from "i18next";
import { useTranslation } from "react-i18next";
import { Link, useSearchParams } from "react-router-dom";
import { api, apiBinaire } from "../api/client";
import { useDonnees } from "../api/useDonnees";
import { Alerte, BadgeSimule } from "../composants/Alerte";
import { Bouton } from "../composants/Bouton";
import { Carte } from "../composants/Carte";
import { Liste } from "../composants/Champ";
import { messageErreur } from "../composants/messageErreur";
import { MentionDemo } from "../composants/Design";
import { Page } from "../composants/Page";
import { Etat, Pastille, Section, nombre, ouvrirBlob } from "../composants/Ui";

type Valeur = string | number | boolean | null | undefined | Valeur[] | { [cle: string]: Valeur };

interface TableauBord {
  role: string;
  organisation?: string;
  indicateurs: Record<string, Valeur>;
  kpi: Record<string, number | null>;
  gamification?: Gamification;
  note?: string;
}

interface Badge {
  code: string;
  libelle: string;
  points: number;
  condition: string;
  obtenu?: boolean;
}

interface Gamification {
  points: number;
  niveau: string;
  prochain_niveau: { niveau: string; points_manquants: number } | null;
  badges_obtenus: Badge[];
}

interface Commune {
  commune: string;
  kg: number;
  position: [number, number];
  intensite: number;
  parcelles: number;
}

interface LigneComparaison {
  groupe: string | null;
  volume_kg: number;
  superficie_ha: number;
  rendement_kg_ha: number | null;
  parcelles: number;
  variation_volume?: number | null;
}

const KPI_POURCENT = ["taux_conformite", "taux_rejet", "part_valeur_producteur"];

function texte(v: Valeur): string {
  if (v === null || v === undefined) return "—";
  if (typeof v === "boolean") return v ? "✓" : "✗";
  if (typeof v === "number") return nombre(v, 2);
  if (Array.isArray(v)) return v.map(texte).join(", ");
  if (typeof v === "object") return Object.entries(v).map(([k, x]) => `${k} : ${texte(x)}`).join(" · ");
  return String(v);
}

/** Libellé lisible d'une clé technique : traduction si elle existe, sinon « bilan_matiere » → « Bilan matiere ». */
function libelle(t: TFunction, cle: string): string {
  const brut = cle.replaceAll("_", " ");
  return t(`pilotage.cles.${cle}`, { defaultValue: t(`filiere.${cle}`, { defaultValue: brut.charAt(0).toUpperCase() + brut.slice(1) }) });
}

/** Valeur de cellule : les codes de filière et de type d'anomalie sont traduits. */
function cellule(t: TFunction, v: Valeur): string {
  return typeof v === "string" && /^[a-z_]+$/.test(v) ? libelle(t, v) : texte(v);
}

/** Bloc d'indicateur générique : tableau pour une liste d'objets, paires clé/valeur pour un objet. */
function Indicateur({ nom, valeur }: { nom: string; valeur: Valeur }) {
  const { t } = useTranslation();
  const titre = t(`pilotage.indicateurs.${nom}`, { defaultValue: nom.replaceAll("_", " ") });
  let contenu;
  if (Array.isArray(valeur) && valeur.length > 0 && typeof valeur[0] === "object" && !Array.isArray(valeur[0])) {
    const lignes = valeur as Record<string, Valeur>[];
    const colonnes = [...new Set(lignes.flatMap((l) => Object.keys(l)))];
    contenu = (
      <div className="overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead>
            <tr>
              {colonnes.map((c) => (
                <th key={c} className="border-b border-trait p-2 text-xs font-bold tracking-wide text-encre-doux uppercase">
                  {libelle(t, c)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {lignes.slice(0, 15).map((l, i) => (
              <tr key={i} className="border-t border-trait/70 odd:bg-encre/[0.025]">
                {colonnes.map((c) => (
                  <td key={c} className="p-2 tabular-nums">
                    {cellule(t, l[c])}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    );
  } else if (Array.isArray(valeur)) {
    contenu = <p className="text-encre/70">{valeur.length ? texte(valeur) : t("pilotage.aucun")}</p>;
  } else if (valeur && typeof valeur === "object") {
    contenu = (
      <dl className="grid grid-cols-2 gap-x-3 gap-y-1 text-sm">
        {Object.entries(valeur)
          .filter(([k]) => k !== "dernieres" && k !== "simule")
          .map(([k, v]) => (
            <div key={k} className="contents">
              <dt className="text-encre-doux">{libelle(t, k)}</dt>
              <dd className="font-bold tabular-nums">{texte(v)}</dd>
            </div>
          ))}
      </dl>
    );
  } else contenu = <p className="text-xl font-bold">{texte(valeur)}</p>;
  return (
    <section className="surface p-4 sm:p-5" data-testid={`indicateur-${nom}`}>
      <h3 className="titre mb-3 flex items-center gap-2 text-lg">
        {titre}
        {valeur && typeof valeur === "object" && !Array.isArray(valeur) && valeur.simule === true && <BadgeSimule texte="SIMULÉ" />}
      </h3>
      {contenu}
    </section>
  );
}

function Kpi({ kpi }: { kpi: Record<string, number | null> }) {
  const { t } = useTranslation();
  const cles = ["taux_conformite", "taux_rejet", "temps_moyen_transit_h", "part_valeur_producteur"];
  return (
    <div className="grid grid-cols-2 gap-3" data-testid="kpi">
      {cles.map((c) => (
        <div key={c} className="rounded-2xl bg-foret/10 p-3">
          <p className="text-sm">{t(`pilotage.kpi.${c}`)}</p>
          <p className="text-2xl font-bold text-foret" data-kpi={c}>
            {kpi[c] === null || kpi[c] === undefined
              ? "—"
              : KPI_POURCENT.includes(c)
                ? `${nombre((kpi[c] as number) * 100, 1)} %`
                : `${nombre(kpi[c] as number, 1)} h`}
          </p>
        </div>
      ))}
    </div>
  );
}

export function BadgesBloc({ g }: { g: Gamification }) {
  const { t } = useTranslation();
  return (
    <Section titre={t("pilotage.badges")} icone="etincelle" testid="badges">
      <p className="text-lg">
        {t("pilotage.niveau", { niveau: t(`pilotage.niveaux.${g.niveau}`), points: g.points })}
      </p>
      {g.prochain_niveau && (
        <p className="text-sm text-encre/70">
          {t("pilotage.prochain", { niveau: t(`pilotage.niveaux.${g.prochain_niveau.niveau}`), n: g.prochain_niveau.points_manquants })}
        </p>
      )}
      <ul className="mt-2 flex flex-wrap gap-2">
        {g.badges_obtenus.map((b) => (
          <li key={b.code} title={b.condition}>
            <Pastille teinte="vert">
              {b.libelle} (+{b.points})
            </Pastille>
          </li>
        ))}
      </ul>
    </Section>
  );
}

function CarteThermique() {
  const { t } = useTranslation();
  const [filiere, setFiliere] = useState("");
  const d = useDonnees<{ communes: Commune[] }>(`/tableaux/carte-thermique${filiere ? `?filiere=${filiere}` : ""}`);
  const communes = Array.isArray(d.donnees?.communes) ? d.donnees.communes : [];
  // Rouge foncé = forte production ; rayon proportionnel à la racine du volume
  const couleur = (i: number) => `hsl(${Math.round(50 - 50 * i)}, 90%, ${Math.round(55 - 15 * i)}%)`;
  return (
    <Section titre={t("pilotage.carte")} icone="carte" testid="carte-thermique">
      <Liste libelle={t("pilotage.filiere")} value={filiere} onChange={(e) => setFiliere(e.target.value)}>
        <option value="">{t("pilotage.toutes")}</option>
        {["anacarde", "ananas", "soja", "karite"].map((f) => (
          <option key={f} value={f}>
            {t(`filiere.${f}`)}
          </option>
        ))}
      </Liste>
      <Etat chargement={d.chargement && !d.donnees} erreur={d.erreur}>
        <Carte
          libelle={t("pilotage.carte")}
          marqueurs={communes.map((c) => ({
            position: c.position,
            couleur: couleur(c.intensite),
            rayon: 6 + 18 * Math.sqrt(c.intensite),
            libelle: `${c.commune} : ${nombre(c.kg / 1000, 1)} t`,
          }))}
        />
        <ol className="mt-2 text-sm">
          {communes.slice(0, 5).map((c) => (
            <li key={c.commune}>
              {c.commune} — {nombre(c.kg / 1000, 1)} t ({c.parcelles} {t("pilotage.parcelles")})
            </li>
          ))}
        </ol>
      </Etat>
    </Section>
  );
}

function Comparaisons() {
  const { t } = useTranslation();
  const [dimension, setDimension] = useState("filiere");
  const d = useDonnees<{ lignes: LigneComparaison[] }>(`/tableaux/comparaisons?dimension=${dimension}`);
  const lignes = Array.isArray(d.donnees?.lignes) ? d.donnees.lignes : [];
  const max = Math.max(1, ...lignes.map((l) => l.volume_kg));
  return (
    <Section titre={t("pilotage.comparaisons")} icone="graphique" testid="comparaisons">
      <Liste libelle={t("pilotage.dimension")} value={dimension} onChange={(e) => setDimension(e.target.value)}>
        <option value="filiere">{t("pilotage.dimensions.filiere")}</option>
        <option value="region">{t("pilotage.dimensions.region")}</option>
        <option value="saison">{t("pilotage.dimensions.saison")}</option>
      </Liste>
      <Etat chargement={d.chargement && !d.donnees} erreur={d.erreur}>
        <ul className="mt-2 flex flex-col gap-2">
          {lignes.map((l) => (
            <li key={String(l.groupe)} data-groupe={l.groupe}>
              <div className="flex justify-between text-sm">
                <span className="font-semibold">{l.groupe ?? "—"}</span>
                <span>
                  {nombre(l.volume_kg / 1000, 1)} t · {l.rendement_kg_ha === null ? "—" : `${nombre(l.rendement_kg_ha, 0)} kg/ha`}
                  {l.variation_volume !== undefined && l.variation_volume !== null && ` · ${l.variation_volume > 0 ? "+" : ""}${nombre(l.variation_volume * 100, 0)} %`}
                </span>
              </div>
              <div className="h-3 rounded-full bg-encre/10">
                <div className="h-3 rounded-full bg-foret" style={{ width: `${(100 * l.volume_kg) / max}%` }} />
              </div>
            </li>
          ))}
        </ul>
      </Etat>
    </Section>
  );
}

function Rapports({ tableau, organisation }: { tableau: string; organisation?: string | null }) {
  const { t } = useTranslation();
  const [message, setMessage] = useState<string | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);
  const suffixe = organisation ? `?organisation_id=${organisation}` : "";
  const telecharger = async (format: string) => {
    setErreur(null);
    try {
      ouvrirBlob(await apiBinaire(`/rapports/${tableau}.${format}${suffixe}`), `rapport-${tableau}.${format}`);
    } catch (x) {
      setErreur(messageErreur(x, t));
    }
  };
  return (
    <Section titre={t("pilotage.rapports")} icone="document" testid="rapports">
      {erreur && <Alerte ton="erreur">{erreur}</Alerte>}
      {message && <p role="status">{message}</p>}
      <div className="grid grid-cols-2 gap-2">
        <Bouton variante="secondaire" icone="document" onClick={() => telecharger("pdf")}>
          PDF
        </Bouton>
        <Bouton variante="secondaire" icone="liste" onClick={() => telecharger("xlsx")}>
          Excel
        </Bouton>
      </div>
      {!organisation && (
        <Bouton
          variante="discret"
          icone="calendrier"
          onClick={async () => {
            setErreur(null);
            try {
              await api("POST", "/rapports/planifies", { tableau, format: "pdf" });
              setMessage(t("pilotage.planifie"));
            } catch (x) {
              setErreur(messageErreur(x, t));
            }
          }}
        >
          {t("pilotage.planifier")}
        </Bouton>
      )}
    </Section>
  );
}

/** Pilotage : un tableau de bord par rôle (A12.1-A12.8), KPI, carte thermique, comparaisons, rapports. */
export function Pilotage() {
  const { t } = useTranslation();
  const [params, setParams] = useSearchParams();
  const dispo = useDonnees<{ tableaux: string[] }>("/tableaux");
  const tableaux = (Array.isArray(dispo.donnees?.tableaux) ? dispo.donnees.tableaux : []).filter((x) => x !== "financeur");
  const choisi = params.get("tableau") ?? tableaux[0] ?? null;
  const organisation = params.get("organisation_id");
  const chemin = choisi ? `/tableaux/${choisi}${organisation ? `?organisation_id=${organisation}` : ""}` : null;
  const d = useDonnees<TableauBord>(chemin);
  const tb = d.donnees && d.donnees.indicateurs ? d.donnees : undefined;
  return (
    <Page titre={t("pilotage.titre")} retour="/tableau" large>
      <div className="flex flex-wrap items-center gap-3">
      <nav className="flex flex-wrap gap-2" aria-label={t("pilotage.titre")}>
        {tableaux.map((x) => (
          <button
            key={x}
            type="button"
            aria-pressed={x === choisi}
            onClick={() => setParams({ tableau: x })}
            className={`min-h-11 rounded-full border px-4 font-bold transition-colors ${x === choisi ? "border-foret bg-foret text-white" : "border-trait bg-carte text-encre hover:border-foret/50"}`}
          >
            {t(`pilotage.tableaux.${x}`)}
          </button>
        ))}
        {dispo.donnees?.tableaux?.includes("financeur") && (
          <Link to="/financeur" className="inline-flex min-h-11 items-center rounded-full border border-trait bg-carte px-4 font-bold text-encre">
            {t("pilotage.tableaux.financeur")}
          </Link>
        )}
      </nav>
      <span className="sm:ml-auto">
        <MentionDemo />
      </span>
      </div>
      <Etat chargement={(dispo.chargement && !dispo.donnees) || (d.chargement && !tb)} erreur={dispo.erreur ?? d.erreur}>
        {tb && (
          <>
            <Section titre={tb.organisation ?? t(`pilotage.tableaux.${tb.role}`)} icone="graphique" testid="tableau-de-bord">
              <Kpi kpi={tb.kpi} />
              {tb.note && <p className="mt-2 text-sm text-encre/70">{tb.note}</p>}
            </Section>
            {tb.gamification && <BadgesBloc g={tb.gamification} />}
            <div className="grid gap-4 lg:grid-cols-2 lg:items-start">
              {Object.entries(tb.indicateurs)
                .filter(([k]) => k !== "carte_production")
                .map(([k, v]) => (
                  <Indicateur key={k} nom={k} valeur={v} />
                ))}
            </div>
            {choisi && <Rapports tableau={choisi} organisation={organisation} />}
          </>
        )}
      </Etat>
      <div className="grid gap-4 lg:grid-cols-2 lg:items-start">
        <CarteThermique />
        <Comparaisons />
      </div>
    </Page>
  );
}
