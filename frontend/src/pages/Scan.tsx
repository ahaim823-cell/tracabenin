import { useMemo } from "react";
import { useTranslation } from "react-i18next";
import { Link, useParams } from "react-router-dom";
import type { Position } from "../api/types";
import type { ScanConformite } from "../api/typesConformite";
import { useDonnees } from "../api/useDonnees";
import { BoutonEcouter } from "../composants/BoutonEcouter";
import { Carte, type LigneCarte, type MarqueurCarte } from "../composants/Carte";
import { ChoixLangue } from "../composants/ChoixLangue";
import { ScanConformiteBlocs } from "../composants/Conformite";
import { AnneauScore, BadgeGrade, Frise } from "../composants/Design";
import { Icone, type NomIcone } from "../composants/Icone";
import { Logo } from "../composants/Logo";
import { BoutonTheme } from "../composants/Navigation";
import { Etat, Pastille, Section, dateCourte, dateHeure, nombre } from "../composants/Ui";
import { COULEUR_FILIERE } from "../lib/geo";

interface Fiche extends Partial<ScanConformite> {
  code: string;
  filiere: string;
  statut: string;
  grade: string | null;
  quantite_kg: number;
  date_recolte: string | null;
  communes: string[];
  nb_parcelles: number;
  parcelles: { commune: string; superficie_ha: number; mode: string; position: Position | null }[];
  producteurs: { nom: string; commune: string | null; verifie: boolean; histoire: string | null; pratiques: string[] }[];
  cooperatives: { nom: string; commune: string | null; histoire: string | null }[];
  parcours: {
    sequence: number;
    type: string;
    date: string;
    acteur: string;
    type_acteur: string;
    commune: string | null;
    lieu: Position | null;
    point_controle: string | null;
    quantite_kg: number | null;
    details: Record<string, string | number>;
    ancre: boolean;
  }[];
  trajets: { origine: string | null; destination: string | null; points: Position[] }[];
  verification: {
    statut: string;
    couleur: "vert" | "orange" | "rouge";
    message: string;
    ancrages: { sequence: number; tx_hash: string | null; bloc: number | null; horodatage_chaine: string; validations: number }[];
    reseau: { nom: string; chain_id: number } | null;
  };
  alerte_contrefacon: string | null;
  label?: { label: boolean; score_conformite_min: number | null; chaine_verifiee: boolean };
}

// Classes complètes (Tailwind ne génère que les classes écrites en entier)
const BANDEAU = {
  vert: "bg-foret text-white",
  orange: "bg-soleil text-encre",
  rouge: "bg-alerte text-white",
} as const;

// Icône de chaque étape sur la frise du parcours
const ICONE_ETAPE: Record<string, NomIcone> = {
  recolte: "graine",
  collecte: "colis",
  sechage: "soleil_theme",
  inspection: "laboratoire",
  stockage: "entrepot",
  conditionnement: "colis",
  transport: "camion",
  livraison: "coche",
  douane: "certificat",
  export: "bateau",
  transfert: "chaine",
  pesee: "balance",
};

/** Empreinte raccourcie pour l'affichage : 0x1234…abcd (l'empreinte complète reste en infobulle). */
function court(h: string) {
  return h.length > 14 ? `${h.slice(0, 8)}…${h.slice(-6)}` : h;
}

/** Page publique ouverte par le scan du QR : l'histoire du produit et sa vérification sur la blockchain.
 * Refonte : l'essentiel (verdict, produit, origine, qualité, conformité, carbone, preuve) lisible en 5 secondes,
 * puis le détail en deux colonnes sur ordinateur. Une seule requête (A9, test P2). */
export function Scan() {
  const { code = "" } = useParams();
  const { t, i18n } = useTranslation();
  const fiche = useDonnees<Fiche>(`/scan/${encodeURIComponent(code)}`);
  const f = fiche.donnees;

  const marqueurs = useMemo<MarqueurCarte[]>(() => {
    if (!f) return [];
    const parcelles = f.parcelles
      .filter((p) => p.position)
      .map((p) => ({ position: p.position!, couleur: COULEUR_FILIERE[f.filiere] ?? "#0e4d33", libelle: p.commune, rayon: 9 }));
    const etapes = f.parcours
      .filter((e) => e.lieu)
      .map((e) => ({ position: e.lieu!, couleur: "#0e4d33", libelle: `${e.sequence}. ${t(`etape.${e.type}`)}` }));
    return [...parcelles, ...etapes];
  }, [f, t]);
  const lignes = useMemo<LigneCarte[]>(() => (f?.trajets ?? []).map((tr) => ({ points: tr.points, couleur: "#b8612a" })), [f]);

  const recit = f
    ? `${t(`filiere.${f.filiere}`)} ${t("scan.de")} ${f.communes.join(", ")}. ${f.producteurs.map((p) => p.histoire).filter(Boolean).join(" ")} ${f.verification.message}`
    : "";
  const derniere = f?.verification.ancrages.at(-1);

  return (
    <div className="flex min-h-dvh w-full flex-col">
      <header className="sticky top-0 z-[800] border-b border-trait bg-papier/85 backdrop-blur">
        <div className="mx-auto flex w-full max-w-6xl items-center gap-2 px-4 py-2.5">
          <Link to="/" aria-label={t("app.nom")} className="mr-auto">
            <Logo taille={32} />
          </Link>
          {f && <BoutonEcouter texte={recit} />}
          <BoutonTheme />
        </div>
      </header>
      <main className="mx-auto flex w-full max-w-6xl flex-1 flex-col gap-5 px-4 py-5">
        <ChoixLangue />
        <Etat chargement={fiche.chargement} erreur={fiche.erreur}>
          {f && (
            <>
              {/* 1. Verdict : la première chose lue */}
              <div
                className={`relative overflow-hidden rounded-[var(--radius-grand)] p-5 shadow-[var(--shadow-releve)] sm:p-6 ${BANDEAU[f.verification.couleur]}`}
                data-testid="statut-verification"
                data-statut={f.verification.statut}
              >
                <div aria-hidden="true" className="motif-textile pointer-events-none absolute inset-0 opacity-25 mix-blend-soft-light" />
                <div className="relative flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
                  <div>
                    <p className="titre flex items-center gap-2.5 text-3xl sm:text-4xl">
                      <Icone nom={f.verification.couleur === "rouge" ? "croix" : "verifie"} taille={38} />
                      {t(`scan.statut.${f.verification.statut}`)}
                    </p>
                    <p className="mt-1.5 max-w-2xl opacity-95">{f.verification.message}</p>
                  </div>
                  {derniere?.tx_hash && (
                    <div className="flex flex-col gap-2 rounded-2xl bg-black/15 p-3 backdrop-blur-sm lg:min-w-72">
                      <p className="flex items-center gap-1.5 text-sm font-bold">
                        <Icone nom="cadenas" taille={16} />
                        {t("refonte.preuve_ancree")}
                      </p>
                      <p className="font-mono text-sm" title={derniere.tx_hash}>
                        {t("refonte.empreinte")} {court(derniere.tx_hash)}
                      </p>
                      <Link
                        to={`/verifier?code=${encodeURIComponent(f.code)}`}
                        className="inline-flex min-h-11 items-center justify-center gap-2 rounded-xl bg-white/95 px-4 font-bold text-[#0e4d33] transition hover:bg-white"
                      >
                        <Icone nom="bouclier" taille={18} />
                        {t("refonte.verifier_preuve")}
                      </Link>
                    </div>
                  )}
                </div>
              </div>
              {f.alerte_contrefacon && (
                <div role="alert" className="rounded-2xl border-2 border-alerte bg-alerte/10 p-3 text-alerte">
                  {t("scan.contrefacon")} {f.alerte_contrefacon}
                </div>
              )}

              {/* 2. L'essentiel en cinq cases */}
              <section className="surface grid grid-cols-2 gap-4 p-5 sm:grid-cols-4 sm:items-center" data-testid="fiche-publique">
                <div className="col-span-2 flex flex-col gap-1 sm:col-span-2">
                  <p className="flex items-center gap-2 text-sm font-bold tracking-wide text-ocre uppercase">
                    <span className="h-2.5 w-2.5 rounded-full" style={{ background: COULEUR_FILIERE[f.filiere] }} aria-hidden="true" />
                    {t(`filiere.${f.filiere}`)}
                  </p>
                  <h2 className="text-2xl text-encre sm:text-3xl">
                    {t(`filiere.${f.filiere}`)} · {f.communes.join(", ")}
                  </h2>
                  <p className="font-mono text-sm text-encre-doux">{f.code}</p>
                  <div className="mt-1 flex flex-wrap gap-2">
                    <Pastille>{t(`statut.${f.statut}`)}</Pastille>
                    {f.parcelles.some((p) => p.mode !== "conventionnel") && (
                      <Pastille teinte="vert">{t(`parcelles.mode.${f.parcelles.find((p) => p.mode !== "conventionnel")!.mode}`)}</Pastille>
                    )}
                  </div>
                </div>
                <div className="flex flex-col items-center gap-1">
                  {f.grade ? <BadgeGrade grade={f.grade} /> : <span className="titre text-2xl">—</span>}
                  <span className="text-sm font-bold text-encre-doux">
                    {t("lots.grade")} {f.grade ?? "—"}
                  </span>
                </div>
                <div className="flex justify-center">
                  <AnneauScore valeur={f.label?.score_conformite_min ?? null} libelle={t("refonte.score_conformite")} taille={84} />
                </div>
                <dl className="col-span-2 grid grid-cols-3 gap-2 border-t border-trait pt-3 text-sm sm:col-span-4">
                  <div>
                    <dt className="text-encre-doux">{t("scan.recolte")}</dt>
                    <dd className="font-bold">{dateCourte(f.date_recolte, i18n.language)}</dd>
                  </div>
                  <div>
                    <dt className="text-encre-doux">{t("lots.quantite")}</dt>
                    <dd className="font-bold">{t("lots.kg", { n: nombre(f.quantite_kg) })}</dd>
                  </div>
                  <div>
                    <dt className="text-encre-doux">{f.environnement ? t("refonte.carbone") : t("scan.parcelles")}</dt>
                    <dd className="font-bold">
                      {f.environnement ? `${nombre(f.environnement.carbone_kg_co2e)} kg CO₂e` : f.nb_parcelles}
                    </dd>
                  </div>
                </dl>
              </section>

              {f.label && <LabelLot label={f.label} />}

              {/* 3. Le détail, en deux colonnes sur ordinateur */}
              <div className="grid gap-5 lg:grid-cols-[1.1fr_1fr] lg:items-start">
                <div className="flex flex-col gap-5">
                  {f.producteurs.map((p) => (
                    <Section key={p.nom} titre={p.nom} icone="utilisateur" testid="producteur">
                      <p className="flex flex-wrap items-center gap-2 text-encre-doux">
                        {t("acteur.producteur")} · {p.commune} {p.verifie && <Pastille teinte="vert">{t("dossier.statut_kyc.verifie")}</Pastille>}
                      </p>
                      {p.histoire && <p className="mt-2">{p.histoire}</p>}
                      {p.pratiques.length > 0 && (
                        <ul className="mt-2 flex flex-wrap gap-2">
                          {p.pratiques.map((x) => (
                            <li key={x}>
                              <Pastille teinte="vert">{t(`production.pratiques.${x}`, { defaultValue: x })}</Pastille>
                            </li>
                          ))}
                        </ul>
                      )}
                    </Section>
                  ))}
                  {f.cooperatives.map((c) => (
                    <Section key={c.nom} titre={c.nom} icone="utilisateur">
                      <p className="text-encre-doux">
                        {t("acteur.cooperative")} · {c.commune}
                      </p>
                      {c.histoire && <p className="mt-2">{c.histoire}</p>}
                    </Section>
                  ))}
                  <div className="surface overflow-hidden p-1.5">
                    <Carte libelle={t("scan.carte")} marqueurs={marqueurs} lignes={lignes} hauteur="h-80" />
                  </div>
                  <Section titre={t("scan.parcours")} icone="chaine" testid="parcours-public">
                    <Frise
                      libelleScelle={t("refonte.scelle")}
                      etapes={f.parcours.map((e) => ({
                        cle: String(e.sequence),
                        titre: t(`etape.${e.type}`),
                        icone: ICONE_ETAPE[e.type] ?? "chaine",
                        scellee: e.ancre,
                        detail: (
                          <>
                            {dateCourte(e.date, i18n.language)} · {e.acteur}
                            {e.point_controle ? ` · ${e.point_controle}` : e.commune ? ` · ${e.commune}` : ""}
                            {e.quantite_kg !== null && ` · ${t("lots.kg", { n: nombre(e.quantite_kg) })}`}
                          </>
                        ),
                      }))}
                    />
                  </Section>
                </div>
                <div className="flex flex-col gap-5">
                  {f.environnement && f.social && f.avis && (
                    <ScanConformiteBlocs
                      code={f.code}
                      donnees={{
                        certifications: f.certifications ?? [],
                        environnement: f.environnement,
                        social: f.social,
                        avis: f.avis,
                        rappel: f.rappel ?? null,
                        passeport: f.passeport ?? `/passeport/${f.code}`,
                        commander: f.commander,
                      }}
                    />
                  )}
                  <Section titre={t("scan.blockchain")} icone="cadenas" testid="ancrages-publics">
                    <p className="mb-3 rounded-xl bg-ocre/8 p-3 text-sm text-encre">{t("refonte.nuance_blockchain")}</p>
                    {f.verification.ancrages.length === 0 && <p>{t("scan.aucun_ancrage")}</p>}
                    {(() => {
                      // Les 3 dernières preuves visibles, les autres repliées (la liste complète reste accessible)
                      const liste = f.verification.ancrages;
                      const visibles = liste.slice(-3).reverse();
                      const autres = liste.slice(0, -3).reverse();
                      const ligne = (a: (typeof liste)[number]) => (
                        <li key={a.sequence} className="flex flex-col gap-0.5 rounded-xl border border-trait p-2.5">
                          <p className="font-bold">
                            {t("scan.ancrage", { n: a.sequence })} · {dateHeure(a.horodatage_chaine, i18n.language)}
                          </p>
                          {a.bloc !== null && <p className="text-encre-doux">{t("scan.bloc", { n: a.bloc })}</p>}
                          {a.tx_hash && (
                            <p className="font-mono text-xs text-encre-doux" title={a.tx_hash}>
                              {court(a.tx_hash)}
                            </p>
                          )}
                          {a.validations > 0 && <p className="text-encre-doux">{t("scan.validations", { n: a.validations })}</p>}
                        </li>
                      );
                      return (
                        <>
                          <ul className="flex flex-col gap-2 text-sm">{visibles.map(ligne)}</ul>
                          {autres.length > 0 && (
                            <details className="mt-2 text-sm">
                              <summary className="min-h-11 cursor-pointer py-2 font-bold text-foret">
                                {t("refonte.autres_preuves", { n: autres.length })}
                              </summary>
                              <ul className="flex flex-col gap-2">{autres.map(ligne)}</ul>
                            </details>
                          )}
                        </>
                      );
                    })()}
                    {f.verification.reseau && (
                      <p className="mt-2 text-xs text-encre-doux">
                        {t("scan.reseau", { nom: f.verification.reseau.nom, id: f.verification.reseau.chain_id })}
                      </p>
                    )}
                  </Section>
                </div>
              </div>
            </>
          )}
        </Etat>
      </main>
    </div>
  );
}

/** Label « Made in Bénin certifié » (A19.6) : C ≥ 0,8 pour chaque producteur d'origine ET chaîne vérifiée.
 * Calculé par l'API dans la réponse du scan (pas de requête supplémentaire). */
function LabelLot({ label }: { label: { label: boolean } }) {
  const { t } = useTranslation();
  return label.label ? (
    <section
      className="surface relative flex items-center gap-4 overflow-hidden border-2 border-succes/50 p-4"
      data-testid="label-made-in-benin"
    >
      <span className="inline-flex h-14 w-14 shrink-0 items-center justify-center rounded-full bg-succes text-white shadow-[var(--shadow-doux)]">
        <Icone nom="sceau" taille={32} />
      </span>
      <div>
        <p className="titre text-xl text-foret">{t("scan.label")}</p>
        <p className="text-sm">{t("scan.label_regle")}</p>
      </div>
    </section>
  ) : (
    <p className="text-sm text-encre/70" data-testid="label-absent">
      {t("scan.label_absent")}
    </p>
  );
}
