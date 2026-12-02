import { useMemo } from "react";
import { useTranslation } from "react-i18next";
import { useParams } from "react-router-dom";
import type { Position } from "../api/types";
import type { ScanConformite } from "../api/typesConformite";
import { useDonnees } from "../api/useDonnees";
import { BoutonEcouter } from "../composants/BoutonEcouter";
import { Carte, type LigneCarte, type MarqueurCarte } from "../composants/Carte";
import { ChoixLangue } from "../composants/ChoixLangue";
import { ScanConformiteBlocs } from "../composants/Conformite";
import { Icone } from "../composants/Icone";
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

/** Page publique ouverte par le scan du QR : l'histoire du produit et sa vérification sur la blockchain. */
export function Scan() {
  const { code = "" } = useParams();
  const { t, i18n } = useTranslation();
  const fiche = useDonnees<Fiche>(`/scan/${encodeURIComponent(code)}`);
  const f = fiche.donnees;

  const marqueurs = useMemo<MarqueurCarte[]>(() => {
    if (!f) return [];
    const parcelles = f.parcelles
      .filter((p) => p.position)
      .map((p) => ({ position: p.position!, couleur: COULEUR_FILIERE[f.filiere] ?? "#0b6b3a", libelle: p.commune, rayon: 9 }));
    const etapes = f.parcours
      .filter((e) => e.lieu)
      .map((e) => ({ position: e.lieu!, couleur: "#0b6b3a", libelle: `${e.sequence}. ${t(`etape.${e.type}`)}` }));
    return [...parcelles, ...etapes];
  }, [f, t]);
  const lignes = useMemo<LigneCarte[]>(() => (f?.trajets ?? []).map((tr) => ({ points: tr.points, couleur: "#c8621b" })), [f]);

  const recit = f
    ? `${t(`filiere.${f.filiere}`)} ${t("scan.de")} ${f.communes.join(", ")}. ${f.producteurs.map((p) => p.histoire).filter(Boolean).join(" ")} ${f.verification.message}`
    : "";

  return (
    <div className="mx-auto flex min-h-dvh w-full max-w-[480px] flex-col">
      <header className="flex items-center gap-3 bg-foret px-4 py-3 text-white">
        <img src="/icone.svg" alt="" width={36} height={36} />
        <h1 className="flex-1 text-xl font-bold">{t("app.nom")}</h1>
        {f && <BoutonEcouter texte={recit} />}
      </header>
      <main className="flex flex-1 flex-col gap-4 p-4">
        <ChoixLangue />
        <Etat chargement={fiche.chargement} erreur={fiche.erreur}>
          {f && (
            <>
              <div className={`rounded-2xl p-4 ${BANDEAU[f.verification.couleur]}`} data-testid="statut-verification" data-statut={f.verification.statut}>
                <p className="flex items-center gap-2 text-2xl font-extrabold">
                  <Icone nom={f.verification.couleur === "rouge" ? "croix" : "bouclier"} taille={32} />
                  {t(`scan.statut.${f.verification.statut}`)}
                </p>
                <p className="mt-1">{f.verification.message}</p>
              </div>
              {f.alerte_contrefacon && (
                <div role="alert" className="rounded-2xl border-2 border-alerte bg-alerte/10 p-3 text-alerte">
                  {t("scan.contrefacon")} {f.alerte_contrefacon}
                </div>
              )}
              <Section titre={`${t(`filiere.${f.filiere}`)} · ${f.communes.join(", ")}`} icone="feuille" testid="fiche-publique">
                <p className="font-mono text-sm">{f.code}</p>
                <div className="mt-2 flex flex-wrap gap-2">
                  {f.grade && <Pastille teinte="vert">{t("lots.grade")} {f.grade}</Pastille>}
                  <Pastille>{t(`statut.${f.statut}`)}</Pastille>
                  {f.parcelles.some((p) => p.mode !== "conventionnel") && (
                    <Pastille teinte="vert">{t(`parcelles.mode.${f.parcelles.find((p) => p.mode !== "conventionnel")!.mode}`)}</Pastille>
                  )}
                </div>
                <dl className="mt-3 grid grid-cols-2 gap-1">
                  <dt className="text-encre/70">{t("scan.recolte")}</dt>
                  <dd>{dateCourte(f.date_recolte, i18n.language)}</dd>
                  <dt className="text-encre/70">{t("lots.quantite")}</dt>
                  <dd>{t("lots.kg", { n: nombre(f.quantite_kg) })}</dd>
                  <dt className="text-encre/70">{t("scan.parcelles")}</dt>
                  <dd>{f.nb_parcelles}</dd>
                </dl>
              </Section>

              {f.producteurs.map((p) => (
                <Section key={p.nom} titre={p.nom} icone="utilisateur" testid="producteur">
                  <p className="text-encre/70">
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
                  <p className="text-encre/70">
                    {t("acteur.cooperative")} · {c.commune}
                  </p>
                  {c.histoire && <p className="mt-2">{c.histoire}</p>}
                </Section>
              ))}

              <Carte libelle={t("scan.carte")} marqueurs={marqueurs} lignes={lignes} />

              <Section titre={t("scan.parcours")} icone="chaine" testid="parcours-public">
                <ol className="flex flex-col gap-3 border-l-4 border-foret/30 pl-4">
                  {f.parcours.map((e) => (
                    <li key={e.sequence}>
                      <p className="font-bold">
                        {t(`etape.${e.type}`)} {e.ancre && <Icone nom="chaine" taille={16} className="inline text-foret" />}
                      </p>
                      <p className="text-sm">
                        {dateCourte(e.date, i18n.language)} · {e.acteur}
                        {e.point_controle ? ` · ${e.point_controle}` : e.commune ? ` · ${e.commune}` : ""}
                      </p>
                      {e.quantite_kg !== null && <p className="text-sm">{t("lots.kg", { n: nombre(e.quantite_kg) })}</p>}
                    </li>
                  ))}
                </ol>
              </Section>

              {f.label && <LabelLot label={f.label} />}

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

              <Section titre={t("scan.blockchain")} icone="bouclier" testid="ancrages-publics">
                {f.verification.ancrages.length === 0 && <p>{t("scan.aucun_ancrage")}</p>}
                <ul className="flex flex-col gap-2 text-sm">
                  {f.verification.ancrages.map((a) => (
                    <li key={a.sequence} className="rounded-xl border-2 border-encre/10 p-2">
                      <p>
                        {t("scan.ancrage", { n: a.sequence })} · {dateHeure(a.horodatage_chaine, i18n.language)}
                      </p>
                      {a.bloc !== null && <p>{t("scan.bloc", { n: a.bloc })}</p>}
                      {a.tx_hash && <p className="truncate font-mono text-xs" title={a.tx_hash}>{a.tx_hash}</p>}
                      {a.validations > 0 && <p>{t("scan.validations", { n: a.validations })}</p>}
                    </li>
                  ))}
                </ul>
                {f.verification.reseau && (
                  <p className="mt-2 text-xs text-encre/60">
                    {t("scan.reseau", { nom: f.verification.reseau.nom, id: f.verification.reseau.chain_id })}
                  </p>
                )}
              </Section>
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
    <section className="flex items-center gap-3 rounded-2xl border-4 border-foret bg-foret/10 p-4" data-testid="label-made-in-benin">
      <Icone nom="bouclier" taille={40} className="text-foret" />
      <div>
        <p className="text-xl font-bold text-foret">{t("scan.label")}</p>
        <p className="text-sm">{t("scan.label_regle")}</p>
      </div>
    </section>
  ) : (
    <p className="text-sm text-encre/70" data-testid="label-absent">
      {t("scan.label_absent")}
    </p>
  );
}
