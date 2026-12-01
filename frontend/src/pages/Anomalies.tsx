import { useState } from "react";
import { useTranslation } from "react-i18next";
import { api } from "../api/client";
import type { Evaluation, ListeAnomalies } from "../api/typesIa";
import { useDonnees } from "../api/useDonnees";
import { useAuth } from "../auth/ContexteAuth";
import { Bouton } from "../composants/Bouton";
import { Liste } from "../composants/Champ";
import { Jauge } from "../composants/Ia";
import { Page } from "../composants/Page";
import { Etat, Pastille, Section, nombre } from "../composants/Ui";
import { messageErreur } from "../composants/messageErreur";

const TYPES = ["rendement", "bilan_matiere", "itineraire", "delai", "doublon_lot", "doublon_producteur", "qr_duplique", "chaine_froid"];
const TEINTE_STATUT = { ouverte: "jaune", confirmee: "rouge", rejetee: "gris" } as const;

/** Anomalies détectées (règles + Isolation Forest) ; l'auditeur relance la détection et confirme / rejette (A7.c). */
export function Anomalies() {
  const { t } = useTranslation();
  const { utilisateur } = useAuth();
  const [type, setType] = useState("");
  const [evaluation, setEvaluation] = useState<Evaluation | null>(null);
  const [envoi, setEnvoi] = useState(false);
  const [erreur, setErreur] = useState<string | null>(null);
  const liste = useDonnees<ListeAnomalies>(`/ia/anomalies?limite=300${type ? `&type=${type}` : ""}`);
  const auditeur = !!utilisateur?.roles.some((r) => ["admin", "auditeur", "validateur"].includes(r));

  const analyser = async () => {
    setEnvoi(true);
    setErreur(null);
    try {
      const r = await api<{ evaluation: Evaluation | null }>("POST", "/ia/anomalies/analyser");
      setEvaluation(r.evaluation);
      liste.recharger();
    } catch (e) {
      setErreur(messageErreur(e, t));
    } finally {
      setEnvoi(false);
    }
  };

  const statuer = async (id: string, statut: "confirmee" | "rejetee") => {
    await api("POST", `/ia/anomalies/${id}/statut`, { statut });
    liste.recharger();
  };

  return (
    <Page titre={t("ia.anomalies.titre")} retour="/tableau">
      {auditeur && (
        <Bouton icone="etincelle" onClick={analyser} disabled={envoi}>
          {envoi ? t("commun.chargement") : t("ia.anomalies.analyser")}
        </Bouton>
      )}
      {erreur && <p className="text-alerte">{erreur}</p>}
      {evaluation && (
        <Section titre={t("ia.anomalies.evaluation")} icone="graphique" testid="evaluation">
          <p className="text-2xl font-bold" data-testid="rappel">
            {t("ia.anomalies.rappel")} : {nombre((evaluation.rappel ?? 0) * 100, 1)} %
          </p>
          <p>
            {evaluation.fraudes_detectees}/{evaluation.fraudes_injectees} · {t("ia.anomalies.faux_positifs")} :{" "}
            <b data-testid="faux-positifs">{evaluation.faux_positifs}</b>
          </p>
          <ul className="mt-2 text-sm">
            {Object.entries(evaluation.par_type).map(([k, v]) => (
              <li key={k}>
                {t(`ia.anomalies.types.${k}`, { defaultValue: k })} : {v.detectees}/{v.injectees} ({t("ia.anomalies.faux_positifs")} {v.faux_positifs})
              </li>
            ))}
          </ul>
        </Section>
      )}
      <Liste libelle={t("commun.filtrer", { defaultValue: "Type" })} value={type} onChange={(e) => setType(e.target.value)}>
        <option value="">{t("ia.anomalies.tous")}</option>
        {TYPES.map((x) => (
          <option key={x} value={x}>
            {t(`ia.anomalies.types.${x}`)}
          </option>
        ))}
      </Liste>
      <Etat chargement={liste.chargement && !liste.donnees} erreur={liste.erreur}>
        {liste.donnees && (
          <>
            <p data-testid="total-anomalies">{t("ia.anomalies.total", { n: liste.donnees.total })}</p>
            <div className="flex flex-wrap gap-2">
              {Object.entries(liste.donnees.par_type).map(([k, n]) => (
                <Pastille key={k}>
                  {t(`ia.anomalies.types.${k}`, { defaultValue: k })} : {n}
                </Pastille>
              ))}
            </div>
            {liste.donnees.anomalies.length === 0 && <p>{t("ia.anomalies.aucune")}</p>}
            <ul className="flex flex-col gap-3" data-testid="liste-anomalies">
              {liste.donnees.anomalies.map((a) => (
                <li key={a.id} className="rounded-2xl bg-white p-4 shadow-sm">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-bold">{t(`ia.anomalies.types.${a.type}`, { defaultValue: a.type })}</span>
                    <Pastille teinte={TEINTE_STATUT[a.statut]}>{t(`ia.anomalies.statut.${a.statut}`)}</Pastille>
                  </div>
                  <p className="mt-1">{a.message}</p>
                  <div className="mt-2 flex items-center gap-2 text-sm">
                    <span>
                      {t("ia.anomalies.score")} {nombre(a.score, 2)}
                    </span>
                    <Jauge valeur={a.score} couleur={a.score >= 0.75 ? "bg-alerte" : "bg-soleil"} />
                  </div>
                  {auditeur && a.statut === "ouverte" && (
                    <div className="mt-2 grid grid-cols-2 gap-2">
                      <Bouton variante="danger" onClick={() => statuer(a.id, "confirmee")}>
                        {t("ia.anomalies.confirmer")}
                      </Bouton>
                      <Bouton variante="secondaire" onClick={() => statuer(a.id, "rejetee")}>
                        {t("ia.anomalies.rejeter")}
                      </Bouton>
                    </div>
                  )}
                </li>
              ))}
            </ul>
          </>
        )}
      </Etat>
    </Page>
  );
}
