import { useTranslation } from "react-i18next";
import { api } from "../api/client";
import type { AlerteMetier } from "../api/types";
import { useDonnees } from "../api/useDonnees";
import { Bouton } from "../composants/Bouton";
import { Page } from "../composants/Page";
import { Etat, Pastille, dateHeure } from "../composants/Ui";

const TEINTE = { faible: "gris", moyenne: "jaune", haute: "rouge" } as const;

/** Alertes ouvertes du périmètre de l'utilisateur (déviation, froid, délais, péremption, bilan…). */
export function Alertes() {
  const { t, i18n } = useTranslation();
  const alertes = useDonnees<AlerteMetier[]>("/alertes?taille=100");
  return (
    <Page titre={t("alertes.titre")} retour="/tableau">
      <Etat chargement={alertes.chargement && !alertes.donnees} erreur={alertes.erreur}>
        {alertes.donnees?.length === 0 && <p>{t("alertes.aucune")}</p>}
        <ul className="flex flex-col gap-3" data-testid="liste-alertes">
          {alertes.donnees?.map((a) => (
            <li key={a.id} className="rounded-2xl bg-white p-4 shadow-sm">
              <div className="flex flex-wrap items-center gap-2">
                <Pastille teinte={TEINTE[a.gravite]}>{t(`alertes.gravite.${a.gravite}`)}</Pastille>
                <span className="font-bold">{t(`alertes.types.${a.type}`, { defaultValue: a.type })}</span>
              </div>
              <p className="mt-2">{a.message}</p>
              <p className="text-sm text-encre/60">{dateHeure(a.cree_le, i18n.language)}</p>
              <Bouton
                variante="discret"
                icone="coche"
                onClick={async () => {
                  await api("POST", `/alertes/${a.id}/traiter`);
                  alertes.recharger();
                }}
              >
                {t("alertes.traiter")}
              </Bouton>
            </li>
          ))}
        </ul>
      </Etat>
    </Page>
  );
}
