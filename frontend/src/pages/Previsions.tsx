import { useState } from "react";
import { useTranslation } from "react-i18next";
import type { Conseils, Meteo, PrevisionPrix, PrevisionRendement } from "../api/typesIa";
import { useDonnees } from "../api/useDonnees";
import { useAuth } from "../auth/ContexteAuth";
import { Liste } from "../composants/Champ";
import { Courbe } from "../composants/Courbe";
import { BadgeDemo } from "../composants/Ia";
import { Page } from "../composants/Page";
import { Etat, Pastille, Section, nombre } from "../composants/Ui";

const FILIERES = ["anacarde", "ananas", "soja", "karite"] as const;
const COMMUNES = ["Savalou", "Parakou", "Djougou", "Bassila", "Allada", "Zè", "Tori-Bossito", "Banikoara", "Kandi", "Natitingou", "Tanguiéta", "Kouandé", "Cotonou", "Bohicon"];

/** Prévisions de prix et de rendement [DÉMO], mois de vente conseillé, météo [SIMULÉ] et conseils (A7.d). */
export function Previsions() {
  const { t } = useTranslation();
  const { utilisateur } = useAuth();
  const [filiere, setFiliere] = useState<(typeof FILIERES)[number]>("anacarde");
  const communeInitiale = COMMUNES.includes(utilisateur?.organisation?.commune ?? "") ? utilisateur!.organisation!.commune! : "Savalou";
  const [commune, setCommune] = useState(communeInitiale);
  const prix = useDonnees<PrevisionPrix>(`/ia/previsions?type=prix&filiere=${filiere}`);
  const rendement = useDonnees<PrevisionRendement>(`/ia/previsions?type=rendement&filiere=${filiere}`);
  const meteo = useDonnees<Meteo>(`/ia/meteo?commune=${encodeURIComponent(commune)}`);
  const conseils = useDonnees<Conseils>(`/ia/conseils?filiere=${filiere}&commune=${encodeURIComponent(commune)}`);
  const p = prix.donnees;
  const r = rendement.donnees;

  return (
    <Page titre={t("ia.previsions.titre")} retour="/tableau">
      <Liste libelle={t("ia.qualite.filiere")} value={filiere} onChange={(e) => setFiliere(e.target.value as typeof filiere)}>
        {FILIERES.map((f) => (
          <option key={f} value={f}>
            {t(`filiere.${f}`)}
          </option>
        ))}
      </Liste>
      <Section titre={t("ia.previsions.prix")} icone="graphique" testid="prevision-prix" action={<BadgeDemo />}>
        {prix.chargement && !p && <p className="text-encre/70">{t("ia.previsions.chargement_long")}</p>}
        <Etat chargement={false} erreur={prix.erreur}>
          {p && (
            <div className="flex flex-col gap-2">
              <p className="rounded-xl bg-foret/10 p-3 text-lg" data-testid="mois-vente">
                {t("ia.previsions.vendre")} : <b>{p.recommandation_vente.libelle}</b> (≈ {nombre(p.recommandation_vente.prix_prevu, 0)} {p.unite})
              </p>
              <Courbe
                etiquettes={[...p.historique.mois, ...p.prevision.mois].map((m) => m.slice(2))}
                series={[
                  { nom: t("ia.previsions.historique"), valeurs: [...p.historique.valeurs, ...p.prevision.valeurs.map(() => null)], couleur: "#1f6b3a" },
                  { nom: t("ia.previsions.prevision"), valeurs: [...p.historique.valeurs.map(() => null), ...p.prevision.valeurs], couleur: "#c2410c", pointilles: true },
                ]}
                bande={[...p.historique.valeurs.map(() => null), ...p.prevision.intervalle_80]}
                unite={p.unite}
              />
              <p className="text-sm">
                {t("ia.previsions.mae")} : {nombre(p.test.mae, 1)} · {t("ia.previsions.mape")} : {nombre(p.test.mape_pct, 1)} %
              </p>
              <p className="text-xs text-encre/60">
                {p.modele} · {t("ia.previsions.demo_series")}
              </p>
            </div>
          )}
        </Etat>
      </Section>
      <Section titre={t("ia.previsions.rendement")} icone="feuille" testid="prevision-rendement" action={<BadgeDemo />}>
        <Etat chargement={rendement.chargement && !r} erreur={rendement.erreur}>
          {r && (
            <div className="flex flex-col gap-2">
              <Courbe
                etiquettes={[...r.historique.annees, ...r.prevision.annees].map(String)}
                series={[
                  { nom: t("ia.previsions.historique"), valeurs: [...r.historique.valeurs, ...r.prevision.valeurs.map(() => null)], couleur: "#1f6b3a" },
                  { nom: t("ia.previsions.prevision"), valeurs: [...r.historique.valeurs.map(() => null), ...r.prevision.valeurs], couleur: "#c2410c", pointilles: true },
                ]}
                unite={r.unite}
              />
              <p className="text-sm">
                {t("ia.previsions.mape")} : {nombre(r.test.mape_pct, 1)} % · {r.modele}
              </p>
            </div>
          )}
        </Etat>
      </Section>
      <Liste libelle={t("ia.previsions.commune")} value={commune} onChange={(e) => setCommune(e.target.value)}>
        {COMMUNES.map((c) => (
          <option key={c}>{c}</option>
        ))}
      </Liste>
      <Section titre={t("ia.previsions.meteo")} icone="globe" testid="meteo" action={<BadgeDemo libelle={t("ia.simule")} />}>
        <Etat chargement={meteo.chargement && !meteo.donnees} erreur={meteo.erreur}>
          {meteo.donnees && (
            <div className="flex flex-col gap-2">
              <div className="grid grid-cols-7 gap-1 text-center text-xs">
                {meteo.donnees.previsions_7j.map((j) => (
                  <div key={j.date} className="rounded-lg bg-foret/5 p-1">
                    <div>{j.date.slice(8)}/{j.date.slice(5, 7)}</div>
                    <div className="font-bold">{nombre(j.t_max_c, 0)}°</div>
                    <div>{nombre(j.pluie_mm, 0)} mm</div>
                  </div>
                ))}
              </div>
              <p className="text-sm">
                {t("ia.previsions.pluie_30j")} : {nombre(meteo.donnees.cumul_pluie_30j_mm, 0)} mm
              </p>
              <p className="font-semibold">{t("ia.previsions.alertes_meteo")}</p>
              {meteo.donnees.alertes.length === 0 ? (
                <p className="text-sm">{t("ia.previsions.aucune_alerte")}</p>
              ) : (
                <ul className="flex flex-col gap-1">
                  {meteo.donnees.alertes.map((a) => (
                    <li key={a.type + a.date}>
                      <Pastille teinte="rouge">{a.message}</Pastille>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}
        </Etat>
      </Section>
      <Section titre={t("ia.previsions.conseils")} icone="feuille" testid="conseils">
        <Etat chargement={conseils.chargement && !conseils.donnees} erreur={conseils.erreur}>
          <ul className="flex flex-col gap-3">
            {conseils.donnees?.conseils.map((c) => (
              <li key={c.regle}>
                <p className="font-bold">{c.titre}</p>
                <p>{c.conseil}</p>
                <p className="text-xs text-encre/50">{c.regle}</p>
              </li>
            ))}
          </ul>
          <p className="mt-2 text-sm text-encre/60">{conseils.donnees?.avertissement}</p>
        </Etat>
      </Section>
    </Page>
  );
}
