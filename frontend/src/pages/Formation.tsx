import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { api, apiBinaire } from "../api/client";
import { useDonnees } from "../api/useDonnees";
import { Alerte, BadgeSimule } from "../composants/Alerte";
import { Bouton } from "../composants/Bouton";
import { Champ } from "../composants/Champ";
import { messageErreur } from "../composants/messageErreur";
import { Page } from "../composants/Page";
import { Etat, LigneLien, Pastille, Section, dateCourte, dateHeure, ouvrirBlob } from "../composants/Ui";

interface Audio {
  url: string;
  simule: boolean;
  note: string;
}

interface ModuleResume {
  code: string;
  filiere: string | null;
  theme: string;
  duree_min: number;
  titre: string;
  resume: string;
  langue_locale: string;
  attestation: boolean;
  illustration: string;
  audio: Record<string, Audio>;
}

interface ModuleDetail {
  code: string;
  titre: Record<string, string>;
  resume: string;
  resume_local: { langue: string; texte: string };
  sections: { titre: string; texte: string }[];
  references: string[];
  quiz: { question: string; choix: string[] }[];
  seuil_reussite: number;
  illustration: string;
  audio: Record<string, Audio>;
}

interface Attestation {
  numero: string;
  titre: string;
  titulaire: string;
  score: number;
  date: string;
  saisi_par_agent: boolean;
}

interface Ressource {
  code: string;
  titre: string;
  type: string;
  lien: string;
}

function LecteurAudio({ langue, audio }: { langue: string; audio: Audio }) {
  const { t } = useTranslation();
  return (
    <div className="flex flex-col gap-1" data-langue={langue}>
      <p className="flex items-center gap-2 font-semibold">
        {t(`langue.${langue}`)} {audio.simule && <BadgeSimule texte="SIMULÉ" />}
      </p>
      <audio controls preload="none" src={audio.url} className="w-full" aria-label={t("formation.ecouter", { langue: t(`langue.${langue}`) })} />
      {audio.simule && <p className="text-xs text-encre/70">{audio.note}</p>}
    </div>
  );
}

/** Formation : modules courts illustrés avec audio, attestations, bibliothèque, forum (A15.1-A15.5). */
export function Formation() {
  const { t, i18n } = useTranslation();
  const modules = useDonnees<ModuleResume[]>(`/formation/modules?langue=${i18n.language}`);
  const attestations = useDonnees<Attestation[]>("/formation/attestations");
  const ressources = useDonnees<Ressource[]>("/formation/ressources");
  const [erreur, setErreur] = useState<string | null>(null);
  const liste = Array.isArray(modules.donnees) ? modules.donnees : [];
  return (
    <Page titre={t("formation.titre")} retour="/tableau" ecran="formation">
      <div className="flex flex-wrap gap-4">
        <Link to="/forum" className="font-semibold text-foret underline">
          {t("formation.forum")}
        </Link>
        <Link to="/evenements" className="font-semibold text-foret underline">
          {t("diffusions.agenda")}
        </Link>
      </div>
      <Section titre={t("formation.modules")} icone="feuille" testid="modules">
        <Etat chargement={modules.chargement && !modules.donnees} erreur={modules.erreur}>
          <ul className="grid gap-3 sm:grid-cols-2">
            {liste.map((m) => (
              <li key={m.code} className="overflow-hidden rounded-2xl border-2 border-encre/10" data-module={m.code}>
                <img src={m.illustration} alt="" className="w-full" />
                <div className="p-3">
                  <Link to={`/formation/${m.code}`} className="text-lg font-bold text-foret underline">
                    {m.titre}
                  </Link>
                  <p className="text-sm text-encre/70">
                    {m.filiere ? t(`filiere.${m.filiere}`) : t("formation.toutes_filieres")} · {t("formation.duree", { n: m.duree_min })} ·{" "}
                    {t(`formation.themes.${m.theme}`)}
                  </p>
                  {m.attestation && <Pastille teinte="vert">{t("formation.attestation_obtenue")}</Pastille>}
                </div>
              </li>
            ))}
          </ul>
        </Etat>
      </Section>
      <Section titre={t("formation.mes_attestations")} icone="bouclier" testid="attestations">
        {erreur && <Alerte ton="erreur">{erreur}</Alerte>}
        <Etat chargement={attestations.chargement && !attestations.donnees} erreur={attestations.erreur}>
          {(attestations.donnees ?? []).length === 0 && <p className="text-encre/70">{t("formation.aucune_attestation")}</p>}
          <ul className="flex flex-col gap-2">
            {(Array.isArray(attestations.donnees) ? attestations.donnees : []).map((a) => (
              <li key={a.numero} className="rounded-xl bg-foret/5 p-3">
                <p className="font-bold">{a.titre}</p>
                <p className="text-sm">
                  {a.numero} · {Math.round(a.score * 100)} % · {dateCourte(a.date, i18n.language)}
                  {a.saisi_par_agent && ` · ${t("formation.avec_agent")}`}
                </p>
                <Bouton
                  variante="discret"
                  icone="document"
                  pleineLargeur={false}
                  onClick={async () => {
                    try {
                      ouvrirBlob(await apiBinaire(`/formation/attestations/${a.numero}.pdf`), `${a.numero}.pdf`);
                    } catch (x) {
                      setErreur(messageErreur(x, t));
                    }
                  }}
                >
                  {t("formation.telecharger")}
                </Bouton>
              </li>
            ))}
          </ul>
        </Etat>
      </Section>
      <Section titre={t("formation.bibliotheque")} icone="document" testid="bibliotheque">
        <Etat chargement={ressources.chargement && !ressources.donnees} erreur={ressources.erreur}>
          <ul className="flex flex-col gap-2">
            {(Array.isArray(ressources.donnees) ? ressources.donnees : []).map((r) => (
              <li key={r.code}>
                {r.lien.startsWith("http") ? (
                  <a href={r.lien} target="_blank" rel="noopener noreferrer" className="font-semibold text-foret underline">
                    {r.titre}
                  </a>
                ) : (
                  <button
                    type="button"
                    className="min-h-12 text-left font-semibold text-foret underline"
                    onClick={async () => ouvrirBlob(await apiBinaire(r.lien.replace("/api/v1", "")), `${r.code}.pdf`)}
                  >
                    {r.titre}
                  </button>
                )}{" "}
                <Pastille>{t(`formation.types.${r.type}`)}</Pastille>
              </li>
            ))}
          </ul>
        </Etat>
      </Section>
    </Page>
  );
}

/** Un module : illustration, audio fr + langue locale, sections, quiz → attestation (≥ 70 %). */
export function ModuleFormation() {
  const { code } = useParams();
  const [params] = useSearchParams();
  const pour = params.get("pour"); // mode agent de terrain : organisation du producteur accompagné
  const { t, i18n } = useTranslation();
  const m = useDonnees<ModuleDetail>(`/formation/modules/${code}`);
  const [reponses, setReponses] = useState<Record<number, number>>({});
  const [resultat, setResultat] = useState<{ score: number; reussi: boolean; corrections: boolean[]; attestation: string | null; beneficiaire: string } | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);
  const d = m.donnees && Array.isArray(m.donnees.quiz) ? m.donnees : undefined;
  const langue = (i18n.language in (d?.titre ?? {}) ? i18n.language : "fr") as string;
  return (
    <Page titre={d?.titre[langue] ?? t("formation.titre")} retour={pour ? "/agent" : "/formation"}>
      <Etat chargement={m.chargement && !d} erreur={m.erreur}>
        {d && (
          <>
            {pour && <Alerte ton="info">{t("formation.mode_agent")}</Alerte>}
            <img src={d.illustration} alt={d.titre.fr} className="w-full rounded-2xl" />
            <Section titre={t("formation.ecouter_module")} icone="haut_parleur" testid="audio">
              {Object.entries(d.audio).map(([l, a]) => (
                <LecteurAudio key={l} langue={l} audio={a} />
              ))}
            </Section>
            <Section titre={t("formation.resume")} icone="feuille">
              <p className="text-lg">{d.resume}</p>
              <p className="mt-2 italic" lang={d.resume_local.langue}>
                {d.resume_local.texte}
              </p>
              <p className="text-xs text-encre/70">{t("commun.a_valider")}</p>
            </Section>
            {d.sections.map((s) => (
              <Section key={s.titre} titre={s.titre}>
                <p>{s.texte}</p>
              </Section>
            ))}
            <Section titre={t("formation.references")} icone="document">
              <ul className="list-disc pl-6 text-sm">
                {d.references.map((r) => (
                  <li key={r}>{r.startsWith("http") ? <a className="underline" href={r} target="_blank" rel="noopener noreferrer">{r}</a> : r}</li>
                ))}
              </ul>
            </Section>
            <Section titre={t("formation.quiz", { seuil: Math.round(d.seuil_reussite * 100) })} icone="coche" testid="quiz">
              <ol className="flex flex-col gap-4">
                {d.quiz.map((q, i) => (
                  <li key={i}>
                    <fieldset>
                      <legend className="font-semibold">
                        {i + 1}. {q.question}
                        {resultat && (resultat.corrections[i] ? " ✓" : " ✗")}
                      </legend>
                      {q.choix.map((c, j) => (
                        <label key={j} className="flex min-h-12 items-center gap-3">
                          <input type="radio" className="size-6" name={`q${i}`} checked={reponses[i] === j} onChange={() => setReponses({ ...reponses, [i]: j })} />
                          {c}
                        </label>
                      ))}
                    </fieldset>
                  </li>
                ))}
              </ol>
              {erreur && <Alerte ton="erreur">{erreur}</Alerte>}
              {resultat && (
                <p role="status" className={`rounded-xl p-3 ${resultat.reussi ? "bg-foret/10" : "bg-alerte/10"}`} data-testid="resultat-quiz">
                  {resultat.reussi
                    ? t("formation.reussi", { score: Math.round(resultat.score * 100), numero: resultat.attestation ?? "—", nom: resultat.beneficiaire })
                    : t("formation.echoue", { score: Math.round(resultat.score * 100) })}
                </p>
              )}
              <Bouton
                icone="coche"
                disabled={Object.keys(reponses).length !== d.quiz.length}
                onClick={async () => {
                  setErreur(null);
                  try {
                    setResultat(
                      await api("POST", `/formation/modules/${code}/quiz`, {
                        reponses: d.quiz.map((_, i) => reponses[i]),
                        pour_organisation_id: pour,
                      }),
                    );
                  } catch (x) {
                    setErreur(messageErreur(x, t));
                  }
                }}
              >
                {t("formation.valider_quiz")}
              </Bouton>
            </Section>
          </>
        )}
      </Etat>
    </Page>
  );
}

interface ProducteurAccompagne {
  organisation_id: string;
  nom: string;
  commune: string | null;
  parcelles: number;
  lots: number;
  a_un_compte: boolean;
}

/** Mode agent de terrain (A15.6) : producteurs accompagnés, saisies en leur nom (tracées), quiz passés avec eux. */
export function AgentTerrain() {
  const { t, i18n } = useTranslation();
  const [q, setQ] = useState("");
  const [choisi, setChoisi] = useState<ProducteurAccompagne | null>(null);
  const producteurs = useDonnees<ProducteurAccompagne[]>(`/agent/producteurs${q ? `?q=${encodeURIComponent(q)}` : ""}`);
  const modules = useDonnees<ModuleResume[]>(choisi ? `/formation/modules?langue=${i18n.language}` : null);
  const saisies = useDonnees<{ le: string; producteur: string; operation: string | null }[]>("/agent/saisies");
  const liste = Array.isArray(producteurs.donnees) ? producteurs.donnees : [];
  return (
    <Page titre={t("agent.titre")} retour="/tableau">
      <p>{t("agent.explication")}</p>
      <Section titre={t("agent.producteurs")} icone="utilisateur" testid="producteurs-accompagnes">
        <Champ libelle={t("agent.rechercher")} value={q} onChange={(e) => setQ(e.target.value)} />
        <Etat chargement={producteurs.chargement && !producteurs.donnees} erreur={producteurs.erreur}>
          <ul className="mt-2 flex flex-col gap-2">
            {liste.map((p) => (
              <li key={p.organisation_id}>
                <button
                  type="button"
                  aria-pressed={choisi?.organisation_id === p.organisation_id}
                  onClick={() => setChoisi(p)}
                  className={`min-h-14 w-full rounded-xl border-2 p-3 text-left ${choisi?.organisation_id === p.organisation_id ? "border-foret bg-foret/5" : "border-encre/10"}`}
                >
                  <strong>{p.nom}</strong> · {p.commune ?? "—"}
                  <span className="block text-sm text-encre/70">{t("agent.resume", { parcelles: p.parcelles, lots: p.lots })}</span>
                </button>
              </li>
            ))}
          </ul>
        </Etat>
      </Section>
      {choisi && (
        <Section titre={t("agent.pour", { nom: choisi.nom })} icone="feuille" testid="actions-agent">
          <div className="flex flex-col gap-2">
            <LigneLien vers="/parcelles/nouvelle">{t("agent.nouvelle_parcelle")}</LigneLien>
            <LigneLien vers="/lots/nouveau">{t("agent.nouveau_lot")}</LigneLien>
            <LigneLien vers={`/pilotage?tableau=producteur&organisation_id=${choisi.organisation_id}`}>{t("agent.tableau")}</LigneLien>
          </div>
          <h3 className="mt-3 font-bold">{t("agent.former")}</h3>
          {!choisi.a_un_compte && <Alerte ton="info">{t("agent.sans_compte")}</Alerte>}
          <ul className="flex flex-col gap-1">
            {(Array.isArray(modules.donnees) ? modules.donnees : []).map((m) => (
              <li key={m.code}>
                <Link className="font-semibold text-foret underline" to={`/formation/${m.code}?pour=${choisi.organisation_id}`}>
                  {m.titre}
                </Link>
              </li>
            ))}
          </ul>
        </Section>
      )}
      <Section titre={t("agent.mes_saisies")} icone="liste" testid="saisies-agent">
        <Etat chargement={saisies.chargement && !saisies.donnees} erreur={saisies.erreur}>
          {(saisies.donnees ?? []).length === 0 && <p className="text-encre/70">{t("agent.aucune_saisie")}</p>}
          <ul className="flex flex-col gap-1 text-sm">
            {(Array.isArray(saisies.donnees) ? saisies.donnees : []).map((s, i) => (
              <li key={i} className="rounded-lg bg-white p-2">
                {dateHeure(s.le, i18n.language)} — {s.producteur} — {s.operation ?? "—"}
              </li>
            ))}
          </ul>
        </Etat>
      </Section>
    </Page>
  );
}
