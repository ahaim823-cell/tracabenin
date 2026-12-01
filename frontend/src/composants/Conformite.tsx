// Blocs de conformité et d'environnement (P4) réutilisés dans les fiches lot, parcelle et la page de scan.
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import { api, apiBinaire } from "../api/client";
import type {
  AnalyseLabo,
  Carbone,
  Checklist,
  DocumentExport,
  EnvironnementParcelle,
  Marche,
  PreuveDeforestation,
  ScanConformite,
} from "../api/typesConformite";
import { useDonnees } from "../api/useDonnees";
import { BadgeSimule } from "./Alerte";
import { Bouton } from "./Bouton";
import { Champ, Liste } from "./Champ";
import { Icone } from "./Icone";
import { Etat, Pastille, Section, dateCourte, nombre, ouvrirBlob } from "./Ui";
import { messageErreur } from "./messageErreur";

const MARCHES: Marche[] = ["UE", "USA", "ASIE"];

/** Check-list d'un lot pour un marché, documents d'export, analyses de laboratoire, accès au rappel. */
export function ConformiteLot({ code, peutAgir, peutRappeler }: { code: string; peutAgir: boolean; peutRappeler: boolean }) {
  const { t, i18n } = useTranslation();
  const [marche, setMarche] = useState<Marche>("UE");
  const checklist = useDonnees<Checklist>(`/conformite/checklist?lot=${encodeURIComponent(code)}&marche=${marche}`);
  const documents = useDonnees<DocumentExport[]>(`/lots/${encodeURIComponent(code)}/documents`);
  const analyses = useDonnees<AnalyseLabo[]>(`/analyses-labo?lot=${encodeURIComponent(code)}`);
  const [erreur, setErreur] = useState<string | null>(null);
  const [occupe, setOccupe] = useState(false);
  // Réponses inattendues (ancienne API, mandataire…) : les blocs restent vides au lieu de casser la fiche du lot
  const c = Array.isArray(checklist.donnees?.normes) ? checklist.donnees : undefined;
  const listeDocuments = Array.isArray(documents.donnees) ? documents.donnees : [];
  const listeAnalyses = Array.isArray(analyses.donnees) ? analyses.donnees : [];

  async function agir(action: () => Promise<unknown>) {
    setErreur(null);
    setOccupe(true);
    try {
      await action();
      checklist.recharger();
      documents.recharger();
      analyses.recharger();
    } catch (e) {
      setErreur(messageErreur(e, t));
    } finally {
      setOccupe(false);
    }
  }

  return (
    <>
      <Section titre={t("conformite.checklist")} icone="bouclier" testid="checklist">
        <Liste libelle={t("conformite.marche")} value={marche} onChange={(e) => setMarche(e.target.value as Marche)}>
          {MARCHES.map((m) => (
            <option key={m} value={m}>
              {t(`conformite.marches.${m}`)}
            </option>
          ))}
        </Liste>
        <Etat chargement={checklist.chargement && !c} erreur={checklist.erreur}>
          {c && (
            <div className="mt-3 flex flex-col gap-3">
              <p className="text-lg font-bold" data-testid="verdict-conformite" data-conforme={c.conforme}>
                <Pastille teinte={c.conforme ? "vert" : "rouge"}>{c.conforme ? t("conformite.conforme") : t("conformite.non_conforme")}</Pastille>
              </p>
              {c.normes.map((n) => (
                <div key={n.code} className="rounded-xl border-2 border-encre/10 p-3" data-testid={`norme-${n.code}`}>
                  <p className="flex flex-wrap items-center gap-2 font-bold">
                    {n.nom}
                    <Pastille teinte={n.obligatoire ? "jaune" : "gris"}>{n.obligatoire ? t("conformite.obligatoire") : t("conformite.volontaire")}</Pastille>
                  </p>
                  <ul className="mt-1 flex flex-col gap-1 text-sm">
                    {n.exigences.map((e) => (
                      <li key={e.code} className="flex gap-2" data-statut={e.statut}>
                        <Icone nom={e.statut === "rempli" ? "coche" : "croix"} taille={18} className={e.statut === "rempli" ? "text-foret" : "text-alerte"} />
                        <span>
                          {e.libelle}
                          <span className="block text-xs text-encre/60">{e.detail}</span>
                        </span>
                      </li>
                    ))}
                  </ul>
                </div>
              ))}
              {c.hors_champ.length > 0 && (
                <p className="text-xs text-encre/60">
                  {t("conformite.hors_champ")} : {c.hors_champ.map((h) => h.nom).join(" · ")}
                </p>
              )}
              <p className="text-xs text-encre/60">{c.avertissement}</p>
            </div>
          )}
        </Etat>
      </Section>

      <Section titre={t("conformite.documents")} icone="document" testid="documents-export" action={<BadgeSimule texte={t("conformite.non_officiel")} />}>
        {erreur && <p className="mb-2 text-alerte">{erreur}</p>}
        {peutAgir && c && (
          <div className="flex flex-col gap-2">
            {c.documents.map((d) => (
              <Bouton
                key={d.type}
                variante="secondaire"
                icone="document"
                disabled={occupe}
                onClick={() => agir(() => api("POST", `/lots/${encodeURIComponent(code)}/documents/${d.type}`))}
              >
                {t("conformite.generer", { libelle: d.libelle })}
              </Bouton>
            ))}
          </div>
        )}
        <ul className="mt-3 flex flex-col gap-2 text-sm" data-testid="liste-documents">
          {listeDocuments.map((d) => (
            <li key={d.id} className="flex flex-wrap items-center gap-2 rounded-xl border-2 border-encre/10 p-2">
              <span className="flex-1 font-semibold">
                {d.libelle} · {d.numero}
                <span className="block truncate font-mono text-xs text-encre/60" title={d.sha256}>
                  SHA-256 {d.sha256.slice(0, 16)}…
                </span>
              </span>
              <button
                type="button"
                className="min-h-12 rounded-full px-3 font-semibold text-foret underline"
                onClick={() => agir(async () => ouvrirBlob(await apiBinaire(d.pdf.replace("/api/v1", "")), `${d.type}-${code}.pdf`))}
              >
                PDF
              </button>
              <Link className="min-h-12 px-2 py-3 text-foret underline" to={d.verification}>
                {t("conformite.verifier")}
              </Link>
            </li>
          ))}
        </ul>
        <p className="mt-2 text-sm">
          <Link className="text-foret underline" to={`/passeport/${code}`}>
            {t("conformite.passeport")}
          </Link>
        </p>
      </Section>

      <Section titre={t("conformite.analyses")} icone="balance" testid="analyses-labo">
        <Etat chargement={analyses.chargement && !analyses.donnees} erreur={analyses.erreur}>
          {listeAnalyses.length === 0 && <p className="text-encre/70">{t("conformite.aucune_analyse")}</p>}
          <ul className="flex flex-col gap-1 text-sm">
            {listeAnalyses.map((a) => (
              <li key={a.id} className="flex flex-wrap items-center gap-2" data-conforme={a.conforme}>
                <Pastille teinte={a.conforme ? "vert" : "rouge"}>{a.conforme ? t("conformite.conforme") : t("conformite.depassement")}</Pastille>
                <span>
                  {t(`conformite.types_analyse.${a.type}`)} : {nombre(a.resultat, 3)} {a.unite} ({t("conformite.limite")} {nombre(a.limite, 3)}) ·{" "}
                  {a.laboratoire} · {dateCourte(a.cree_le, i18n.language)}
                </span>
                {a.simule && <BadgeSimule texte="SIMULÉ" />}
              </li>
            ))}
          </ul>
        </Etat>
        {peutAgir && (
          <div className="mt-3">
            <Bouton variante="secondaire" icone="balance" disabled={occupe} onClick={() => agir(() => api("POST", "/simulateurs/laboratoire", { lot: code }))}>
              {t("conformite.demander_analyse")}
            </Bouton>
          </div>
        )}
      </Section>

      <CarboneLot code={code} />

      {peutRappeler && (
        <Link
          to={`/rappels?lot=${encodeURIComponent(code)}`}
          className="flex min-h-12 items-center justify-center gap-2 rounded-full border-2 border-alerte px-4 font-bold text-alerte"
          data-testid="lien-rappel"
        >
          <Icone nom="alerte" /> {t("conformite.lancer_rappel")}
        </Link>
      )}
    </>
  );
}

/** Empreinte carbone du lot : total, répartition par étape, postes avec facteur et source. */
export function CarboneLot({ code }: { code: string }) {
  const { t } = useTranslation();
  const carbone = useDonnees<Carbone>(`/lots/${encodeURIComponent(code)}/carbone`);
  const c = typeof carbone.donnees?.e_total === "number" && Array.isArray(carbone.donnees.postes) ? carbone.donnees : undefined;
  return (
    <Section titre={t("conformite.carbone")} icone="feuille" testid="carbone">
      <Etat chargement={carbone.chargement && !c} erreur={carbone.erreur}>
        {c && (
          <div className="flex flex-col gap-2">
            <p className="text-3xl font-bold" data-testid="carbone-total">
              {nombre(c.e_total, 1)} kg CO₂e
            </p>
            {c.kg_co2e_par_kg !== null && <p className="text-sm">{t("conformite.par_kg", { n: nombre(c.kg_co2e_par_kg, 3) })}</p>}
            <dl className="grid grid-cols-2 gap-1 text-sm">
              <dt>{t("conformite.intrants")}</dt>
              <dd>{nombre(c.e_intrants, 1)} kg</dd>
              <dt>{t("conformite.transport")}</dt>
              <dd>{nombre(c.e_transport, 1)} kg</dd>
              <dt>{t("conformite.transformation")}</dt>
              <dd>{nombre(c.e_transformation, 1)} kg</dd>
            </dl>
            <details className="text-sm">
              <summary className="min-h-12 cursor-pointer py-3 font-semibold">{t("conformite.detail_postes")}</summary>
              <ul className="flex flex-col gap-2">
                {c.postes.map((p, i) => (
                  <li key={i} className="rounded-xl bg-encre/5 p-2">
                    <b>{p.poste}</b> ({t(`etape.${p.etape}`, { defaultValue: p.etape })}) : {nombre(p.kg_co2e, 2)} kg CO₂e
                    {p.facteur !== undefined && (
                      <span className="block text-xs text-encre/70">
                        {nombre(p.quantite, 3)} {p.unite} × {p.facteur} {p.facteur_unite} — {p.source}
                      </span>
                    )}
                  </li>
                ))}
              </ul>
            </details>
            {c.notes.map((n) => (
              <p key={n} className="text-xs text-encre/60">
                {n}
              </p>
            ))}
            <p className="text-xs text-encre/60">
              {c.formule} · {c.perimetre}
            </p>
          </div>
        )}
      </Etat>
    </Section>
  );
}

/** Indicateurs environnementaux d'une parcelle et preuve « zéro déforestation » (imagerie SIMULÉE). */
export function EnvironnementParcelleBloc({ parcelleId, modifiable }: { parcelleId: string; modifiable: boolean }) {
  const { t } = useTranslation();
  const env = useDonnees<EnvironnementParcelle>(`/parcelles/${parcelleId}/environnement`);
  const preuve = useDonnees<PreuveDeforestation>(`/parcelles/${parcelleId}/deforestation`);
  const [arbres, setArbres] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);
  const e = env.donnees?.eau && env.donnees.intrants_chimiques ? env.donnees : undefined;
  const p = typeof preuve.donnees?.ndvi_2020 === "number" ? preuve.donnees : undefined;
  return (
    <Section titre={t("conformite.environnement")} icone="feuille" testid="environnement">
      <Etat chargement={env.chargement && !e} erreur={env.erreur}>
        {e && (
          <dl className="grid grid-cols-2 gap-1 text-sm">
            <dt>{t("conformite.eau")}</dt>
            <dd>
              {nombre(e.eau.irrigation_m3, 1)} m³ ({nombre(e.eau.irrigation_m3_par_ha, 1)} m³/ha)
            </dd>
            <dt>{t("conformite.pesticides")}</dt>
            <dd>
              {e.intrants_chimiques.traitements_pesticides} · {nombre(e.intrants_chimiques.pesticides_kg_par_ha, 2)} kg/ha
            </dd>
            <dt>{t("conformite.engrais")}</dt>
            <dd>{nombre(e.intrants_chimiques.engrais_kg_par_ha, 1)} kg/ha</dd>
            <dt>{t("conformite.arbres")}</dt>
            <dd data-testid="arbres">
              {e.biodiversite.arbres_par_ha ?? "—"} {e.biodiversite.especes_arbres.length > 0 && `(${e.biodiversite.especes_arbres.join(", ")})`}
            </dd>
            <dt>{t("conformite.agroforesterie")}</dt>
            <dd>{t(`conformite.classes.${e.agroforesterie.classe}`, { defaultValue: e.agroforesterie.classe })}</dd>
          </dl>
        )}
      </Etat>
      {p && (
        <div className="mt-3 rounded-xl border-2 border-encre/10 p-2 text-sm" data-testid="preuve-deforestation" data-zero={p.zero_deforestation}>
          <p className="flex flex-wrap items-center gap-2 font-semibold">
            {t("conformite.zero_deforestation")} :
            <Pastille teinte={p.zero_deforestation ? "vert" : "rouge"}>{p.zero_deforestation ? t("ia.ndvi.oui") : t("ia.ndvi.non")}</Pastille>
            <BadgeSimule texte={t("ia.simule")} />
          </p>
          <p>
            NDVI 2020 {nombre(p.ndvi_2020, 2)} → {nombre(p.ndvi_actuel, 2)}
          </p>
          <p className="text-xs text-encre/60">{p.reference_reglementaire}</p>
        </div>
      )}
      {modifiable && (
        <form
          className="mt-3 flex items-end gap-2"
          onSubmit={async (ev) => {
            ev.preventDefault();
            setErreur(null);
            try {
              await api("PATCH", `/parcelles/${parcelleId}`, { arbres_par_ha: Number(arbres.replace(",", ".")) });
              setArbres("");
              env.recharger();
            } catch (x) {
              setErreur(messageErreur(x, t));
            }
          }}
        >
          <Champ libelle={t("conformite.saisir_arbres")} inputMode="decimal" value={arbres} onChange={(ev) => setArbres(ev.target.value)} required />
          <Bouton type="submit" pleineLargeur={false}>
            {t("conformite.enregistrer")}
          </Bouton>
        </form>
      )}
      {erreur && <p className="text-alerte">{erreur}</p>}
    </Section>
  );
}

/** Identifiant anonyme de l'appareil (un avis par appareil et par jour), conservé dans le navigateur. */
function identifiantAppareil(): string {
  const cle = "tracabenin.appareil";
  let id = localStorage.getItem(cle);
  if (!id) {
    id = crypto.randomUUID();
    localStorage.setItem(cle, id);
  }
  return id;
}

/** Blocs P4 de la page de scan publique : rappel, certifications, environnement, part du producteur, avis. */
export function ScanConformiteBlocs({ code, donnees }: { code: string; donnees: ScanConformite }) {
  const { t, i18n } = useTranslation();
  const [note, setNote] = useState(0);
  const [commentaire, setCommentaire] = useState("");
  const [avis, setAvis] = useState(donnees.avis);
  const [message, setMessage] = useState<string | null>(null);
  const env = donnees.environnement;
  return (
    <>
      {donnees.rappel && (
        <div role="alert" className="rounded-2xl bg-alerte p-4 text-white" data-testid="bandeau-rappel">
          <p className="text-xl font-extrabold">{t("scan.rappel")}</p>
          {donnees.rappel.motif && <p>{donnees.rappel.motif}</p>}
        </div>
      )}
      <Section titre={t("scan.certifications")} icone="bouclier" testid="certifications-publiques">
        {donnees.certifications.length === 0 && <p className="text-encre/70">{t("scan.aucune_certification")}</p>}
        <ul className="flex flex-col gap-2">
          {donnees.certifications.map((c) => (
            <li key={c.numero}>
              <Link to={c.verification} className="font-semibold text-foret underline">
                {c.nom}
              </Link>
              <span className="block text-sm text-encre/70">
                {c.titulaire} · {c.certificateur} · {t("scan.jusqu_au", { date: dateCourte(c.expire_le, i18n.language) })}
              </span>
            </li>
          ))}
        </ul>
      </Section>
      <Section titre={t("scan.environnement")} icone="feuille" testid="environnement-public">
        <p className="text-2xl font-bold" data-testid="carbone-public">
          {nombre(env.carbone_kg_co2e, 1)} kg CO₂e
        </p>
        {env.carbone_kg_co2e_par_kg !== null && <p className="text-sm">{t("conformite.par_kg", { n: nombre(env.carbone_kg_co2e_par_kg, 3) })}</p>}
        <p className="text-xs text-encre/60">{env.carbone_perimetre}</p>
        <p className="mt-2 flex flex-wrap items-center gap-2">
          {t("conformite.zero_deforestation")} :
          <Pastille teinte={env.zero_deforestation ? "vert" : "rouge"}>{env.zero_deforestation ? t("ia.ndvi.oui") : t("ia.ndvi.non")}</Pastille>
          {env.imagerie_simulee && <BadgeSimule texte={t("ia.simule")} />}
        </p>
        {env.arbres_par_ha_moyen !== null && <p className="mt-1">{t("scan.arbres", { n: nombre(env.arbres_par_ha_moyen, 0) })}</p>}
      </Section>
      <Section titre={t("scan.social")} icone="utilisateur" testid="social">
        <p>{t("scan.nb_producteurs", { n: donnees.social.nb_producteurs })}</p>
        {donnees.social.part_producteur !== null ? (
          <p className="mt-1 text-lg font-bold" data-testid="part-producteur">
            {t("scan.part_producteur", { n: nombre(donnees.social.part_producteur * 100, 0) })}
          </p>
        ) : (
          <p className="text-encre/70">{t("scan.part_inconnue")}</p>
        )}
      </Section>
      <Section titre={t("scan.avis")} icone="bulle" testid="avis">
        <p data-testid="note-moyenne">
          {avis.moyenne !== null ? t("scan.note_moyenne", { n: nombre(avis.moyenne, 1), total: avis.nombre }) : t("scan.aucun_avis")}
        </p>
        <ul className="mt-2 flex flex-col gap-1 text-sm">
          {avis.commentaires.map((c, i) => (
            <li key={i}>
              {"★".repeat(c.note)}
              {"☆".repeat(5 - c.note)} {c.commentaire}
            </li>
          ))}
        </ul>
        <form
          className="mt-3 flex flex-col gap-2"
          onSubmit={async (ev) => {
            ev.preventDefault();
            setMessage(null);
            try {
              const r = await api<{ avis: ScanConformite["avis"] }>("POST", `/scan/${encodeURIComponent(code)}/avis`, {
                note,
                commentaire: commentaire || null,
                langue: i18n.language,
                appareil: identifiantAppareil(),
              });
              setAvis(r.avis);
              setMessage(t("scan.merci"));
              setCommentaire("");
            } catch (x) {
              setMessage(messageErreur(x, t));
            }
          }}
        >
          <div role="radiogroup" aria-label={t("scan.votre_note")} className="flex gap-1">
            {[1, 2, 3, 4, 5].map((n) => (
              <button
                key={n}
                type="button"
                role="radio"
                aria-checked={note === n}
                aria-label={t("scan.etoiles", { n })}
                onClick={() => setNote(n)}
                className={`min-h-12 min-w-12 text-3xl ${n <= note ? "text-soleil" : "text-encre/30"}`}
              >
                ★
              </button>
            ))}
          </div>
          <Champ libelle={t("scan.commentaire")} value={commentaire} maxLength={500} onChange={(ev) => setCommentaire(ev.target.value)} />
          <Bouton type="submit" disabled={note === 0}>
            {t("scan.donner_avis")}
          </Bouton>
          {message && <p role="status">{message}</p>}
        </form>
      </Section>
      {donnees.commander && !donnees.rappel && (
        <Link
          to={donnees.commander.lien}
          className="flex min-h-14 items-center justify-center gap-2 rounded-2xl bg-soleil px-5 text-lg font-bold text-encre"
          data-testid="commander"
        >
          <Icone nom="colis" /> {donnees.commander.annonce_id ? t("scan.commander") : t("scan.soutenir")}
        </Link>
      )}
      <Link to={donnees.passeport} className="text-center font-semibold text-foret underline" data-testid="lien-passeport">
        {t("conformite.passeport")}
      </Link>
    </>
  );
}

interface Referentiel {
  standards: { code: string; nom: string; organisme: string; description: string; duree_validite_mois: number }[];
}

/** Console d'administration : les 7 normes modélisées et la vérification des expirations (rappels J-30). */
export function ReferentielAdmin({ estAdmin }: { estAdmin: boolean }) {
  const { t } = useTranslation();
  const ref = useDonnees<Referentiel>("/conformite/standards");
  const [resultat, setResultat] = useState<string | null>(null);
  return (
    <Section titre={t("conformite.referentiel")} icone="bouclier" testid="referentiel" action={<BadgeSimule texte="DÉMO" />}>
      <Etat chargement={ref.chargement && !ref.donnees} erreur={ref.erreur}>
        <ul className="flex flex-col gap-2 text-sm">
          {(Array.isArray(ref.donnees?.standards) ? ref.donnees.standards : []).map((s) => (
            <li key={s.code}>
              <b>{s.nom}</b> · {s.organisme}
              <span className="block text-encre/70">{s.description}</span>
            </li>
          ))}
        </ul>
      </Etat>
      {estAdmin && (
        <div className="mt-3">
          <Bouton
            variante="secondaire"
            icone="calendrier"
            onClick={async () => {
              const r = await api<{ expirees: string[]; rappels_j30: string[] }>("POST", "/certifications/verifier-expirations");
              setResultat(t("conformite.expirations_verifiees", { expirees: r.expirees.length, rappels: r.rappels_j30.length }));
            }}
          >
            {t("conformite.verifier_expirations")}
          </Bouton>
          {resultat && <p role="status" className="mt-2">{resultat}</p>}
        </div>
      )}
    </Section>
  );
}
