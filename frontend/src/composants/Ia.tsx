// Blocs IA réutilisés dans les fiches : NDVI d'une parcelle, scores d'une organisation, risque et qualité d'un lot.
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { api } from "../api/client";
import type { Ndvi, ScoreConformite, ScoreCredit, ScoreRisque } from "../api/typesIa";
import { useDonnees } from "../api/useDonnees";
import { Bouton } from "./Bouton";
import { Courbe } from "./Courbe";
import { Etat, Pastille, Section, nombre } from "./Ui";
import { messageErreur } from "./messageErreur";

const TEINTE_EUDR = { conforme: "vert", a_verifier: "jaune", non_conforme: "rouge" } as const;

/** Badge honnête pour les modules sur données simulées. */
export function BadgeDemo({ libelle }: { libelle?: string }) {
  const { t } = useTranslation();
  return (
    <span className="inline-block rounded-full border-2 border-soleil bg-soleil/20 px-2 text-xs font-bold tracking-wide" data-testid="badge-demo">
      {libelle ?? t("ia.demo")}
    </span>
  );
}

/** Jauge horizontale 0-1 avec pourcentage. */
export function Jauge({ valeur, couleur = "bg-foret" }: { valeur: number; couleur?: string }) {
  return (
    <div className="h-3 w-full overflow-hidden rounded-full bg-encre/10">
      <div className={`h-full ${couleur}`} style={{ width: `${Math.round(Math.max(0, Math.min(1, valeur)) * 100)}%` }} />
    </div>
  );
}

export function NdviParcelle({ parcelleId }: { parcelleId: string }) {
  const { t } = useTranslation();
  const ndvi = useDonnees<Ndvi>(`/parcelles/${parcelleId}/ndvi`);
  const d = ndvi.donnees;
  return (
    <Section titre={t("ia.ndvi.titre")} icone="graphique" testid="ndvi" action={<BadgeDemo libelle={t("ia.simule")} />}>
      <Etat chargement={ndvi.chargement && !d} erreur={ndvi.erreur}>
        {d && (
          <div className="flex flex-col gap-2">
            <p className="flex flex-wrap items-center gap-2">
              <span className="font-semibold">{t("ia.ndvi.eudr")} :</span>
              <span data-testid="statut-eudr" data-statut={d.statut_eudr}>
                <Pastille teinte={TEINTE_EUDR[d.statut_eudr]}>{t(`ia.ndvi.statut.${d.statut_eudr}`)}</Pastille>
              </span>
            </p>
            <p>
              {t("ia.ndvi.ndvi_2020")} : <b>{nombre(d.ndvi_2020, 2)}</b> · {t("ia.ndvi.ndvi_actuel")} : <b>{nombre(d.ndvi_actuel, 2)}</b>
            </p>
            <p data-testid="stress" data-stress={d.stress_hydrique}>
              {t("ia.ndvi.stress")} : <b>{d.stress_hydrique ? t("ia.ndvi.oui") : t("ia.ndvi.non")}</b> ({t("ia.ndvi.baisse")} :{" "}
              {nombre(-d.baisse_30j * 100, 0)} %)
            </p>
            <Courbe
              etiquettes={d.serie.map((m) => m.date.slice(2, 7))}
              series={[{ nom: "NDVI", valeurs: d.serie.map((m) => m.ndvi), couleur: "#1f6b3a" }]}
              hauteur={140}
            />
            <p className="text-sm text-encre/60">
              {d.formule} · {t("ia.ndvi.simule")}
            </p>
          </div>
        )}
      </Etat>
    </Section>
  );
}

/** Score de conformité (termes s_i) et, pour le producteur lui-même, score de crédit [DÉMO]. */
export function ScoresOrganisation({ organisationId, credit }: { organisationId: string; credit: boolean }) {
  const { t } = useTranslation();
  const conf = useDonnees<ScoreConformite>(`/ia/scores/conformite/${organisationId}`);
  const [scoreCredit, setScoreCredit] = useState<ScoreCredit | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);
  return (
    <>
      <Section titre={t("ia.scores.conformite")} icone="bouclier" testid="score-conformite">
        <Etat chargement={conf.chargement && !conf.donnees} erreur={conf.erreur}>
          {conf.donnees && (
            <div className="flex flex-col gap-2">
              <p className="text-3xl font-bold" data-testid="valeur-conformite">
                {nombre(conf.donnees.valeur, 2)}
              </p>
              <ul className="flex flex-col gap-2">
                {conf.donnees.termes.map((x) => (
                  <li key={x.nom}>
                    <div className="flex justify-between text-sm">
                      <span>
                        {t(`ia.scores.termes.${x.nom}`)} (×{nombre(x.poids, 2)})
                      </span>
                      <span>s = {nombre(x.s, 2)}</span>
                    </div>
                    <Jauge valeur={x.s} />
                    <p className="text-xs text-encre/60">{x.note}</p>
                  </li>
                ))}
              </ul>
              <p className="text-sm text-encre/60">{conf.donnees.formule}</p>
            </div>
          )}
        </Etat>
      </Section>
      {credit && (
        <Section titre={t("ia.scores.credit")} icone="balance" testid="score-credit" action={<BadgeDemo />}>
          {!scoreCredit && (
            <Bouton
              variante="secondaire"
              onClick={async () => {
                setErreur(null);
                try {
                  setScoreCredit(await api<ScoreCredit>("GET", `/ia/scores/credit/${organisationId}`));
                } catch (e) {
                  setErreur(messageErreur(e, t));
                }
              }}
            >
              {t("ia.scores.calculer")}
            </Bouton>
          )}
          {erreur && <p className="text-alerte">{erreur}</p>}
          {scoreCredit && (
            <div className="flex flex-col gap-2">
              <p className="text-3xl font-bold" data-testid="valeur-credit">
                {nombre(scoreCredit.valeur * 100, 0)} %
              </p>
              <p className="font-semibold">{t("ia.scores.variables")}</p>
              <ul className="flex flex-col gap-1 text-sm">
                {scoreCredit.variables_influentes.map((v) => (
                  <li key={v.variable} className="flex justify-between gap-2">
                    <span>
                      {v.libelle} : {nombre(v.valeur, 2)}
                    </span>
                    <span className={v.contribution >= 0 ? "text-foret" : "text-alerte"}>
                      {v.contribution >= 0 ? "+" : ""}
                      {nombre(v.contribution, 2)} ({t(v.contribution >= 0 ? "ia.scores.favorable" : "ia.scores.defavorable")})
                    </span>
                  </li>
                ))}
              </ul>
              <p className="text-xs text-encre/60">
                {scoreCredit.formule} · AUC {nombre(scoreCredit.metriques_test.auc, 2)}
              </p>
            </div>
          )}
        </Section>
      )}
    </>
  );
}

/** Score de risque d'un lot (anomalies qui le composent). */
export function RisqueLot({ code }: { code: string }) {
  const { t } = useTranslation();
  const risque = useDonnees<ScoreRisque>(`/ia/scores/risque/${code}`);
  // Réponse inattendue (ancienne API, mandataire…) : le bloc reste vide plutôt que de casser la fiche du lot
  const r = risque.donnees && typeof risque.donnees.valeur === "number" ? risque.donnees : null;
  return (
    <Section titre={t("ia.scores.risque")} icone="alerte" testid="risque-lot">
      <Etat chargement={risque.chargement && !r} erreur={risque.erreur}>
        {r && (
          <div className="flex flex-col gap-2">
            <p className="text-2xl font-bold" data-testid="valeur-risque">
              {nombre(r.valeur, 2)}
            </p>
            <Jauge valeur={r.valeur} couleur={r.valeur >= 0.5 ? "bg-alerte" : "bg-soleil"} />
            {(r.anomalies ?? []).length === 0 ? (
              <p className="text-encre/70">{t("ia.scores.aucune_anomalie")}</p>
            ) : (
              <ul className="flex flex-col gap-1 text-sm">
                {(r.anomalies ?? []).map((a) => (
                  <li key={a.id}>
                    <b>{t(`ia.anomalies.types.${a.type}`, { defaultValue: a.type })}</b> ({nombre(a.score, 2)}) : {a.message}
                  </li>
                ))}
              </ul>
            )}
            <p className="text-xs text-encre/60">{r.formule}</p>
          </div>
        )}
      </Etat>
    </Section>
  );
}

interface ModeleVision {
  nom: string;
  disponible: boolean;
  titre?: string;
  version?: string;
  demo?: boolean;
  source_donnees?: string;
  exactitude_test?: number;
  f1_macro?: number;
}

/** Console d'administration : modèles de vision, source des données et métriques (honnêteté DÉMO / réel). */
export function ModelesIaAdmin() {
  const { t } = useTranslation();
  const modeles = useDonnees<{ modeles: ModeleVision[] }>("/ia/modeles");
  return (
    <Section titre={t("ia.admin.modeles")} icone="etincelle" testid="modeles-ia">
      <Etat chargement={modeles.chargement && !modeles.donnees} erreur={modeles.erreur}>
        <ul className="flex flex-col gap-3">
          {modeles.donnees?.modeles?.map((m) => (
            <li key={m.nom} className="text-sm">
              <p className="flex flex-wrap items-center gap-2 font-bold">
                {m.titre ?? m.nom} {m.demo && <BadgeDemo />}
                {!m.disponible && <Pastille teinte="rouge">{t("ia.admin.absent")}</Pastille>}
              </p>
              {m.disponible && (
                <p>
                  {t("ia.admin.exactitude")} {nombre((m.exactitude_test ?? 0) * 100, 1)} % · F1 {nombre(m.f1_macro ?? 0, 2)}
                </p>
              )}
              <p className="text-encre/60">{m.source_donnees}</p>
            </li>
          ))}
        </ul>
      </Etat>
    </Section>
  );
}
