import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import type { Notification } from "../api/typesConformite";
import { useDonnees } from "../api/useDonnees";
import { Bouton } from "../composants/Bouton";
import { Page } from "../composants/Page";
import { Etat, Pastille, Section, dateHeure } from "../composants/Ui";

/** Notifications de l'utilisateur (dans l'application ; les SMS sont SIMULÉS, voir la console d'administration). */
export function Notifications() {
  const { t, i18n } = useTranslation();
  const notifs = useDonnees<{ non_lues: number; notifications: Notification[] }>("/notifications?limite=100");
  const d = Array.isArray(notifs.donnees?.notifications) ? notifs.donnees : undefined;
  return (
    <Page titre={t("notifications.titre")} retour="/tableau">
      <Section titre={t("notifications.non_lues", { n: d?.non_lues ?? 0 })} icone="cloche" testid="notifications">
        {d && d.non_lues > 0 && (
          <Bouton variante="secondaire" onClick={() => api("POST", "/notifications/tout-lu").then(notifs.recharger)}>
            {t("notifications.tout_lu")}
          </Bouton>
        )}
        <Etat chargement={notifs.chargement && !d} erreur={notifs.erreur}>
          {d?.notifications.length === 0 && <p className="text-encre/70">{t("notifications.aucune")}</p>}
          <ul className="mt-2 flex flex-col gap-2">
            {d?.notifications.map((n) => (
              <li key={n.id} className={`rounded-xl border-2 p-3 ${n.lu ? "border-encre/10" : "border-foret"}`} data-type={n.type} data-lu={n.lu}>
                <p className="flex flex-wrap items-center gap-2 font-bold">
                  {n.titre} {!n.lu && <Pastille teinte="vert">{t("notifications.nouveau")}</Pastille>}
                </p>
                <p>{n.contenu}</p>
                <p className="text-sm text-encre/70">{dateHeure(n.envoye_le, i18n.language)}</p>
                <div className="flex flex-wrap gap-3">
                  {n.lien && (
                    <Link to={n.lien} className="min-h-12 py-3 font-semibold text-foret underline">
                      {t("notifications.ouvrir")}
                    </Link>
                  )}
                  {!n.lu && (
                    <button
                      type="button"
                      className="min-h-12 font-semibold text-foret"
                      onClick={() => api("POST", `/notifications/${n.id}/lu`).then(notifs.recharger)}
                    >
                      {t("notifications.marquer_lu")}
                    </button>
                  )}
                </div>
              </li>
            ))}
          </ul>
        </Etat>
      </Section>
    </Page>
  );
}
