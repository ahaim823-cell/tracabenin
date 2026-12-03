import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../auth/ContexteAuth";
import { Bouton } from "../composants/Bouton";
import { Icone } from "../composants/Icone";
import { Page } from "../composants/Page";
import { Tuile } from "../composants/Ui";
import { useDonnees } from "../api/useDonnees";

const SAISIE = ["producteur", "agent_terrain", "gestionnaire_org", "admin"];

/** Tableau de bord : identité, organisation, rôles et accès aux modules selon les rôles. */
export function TableauDeBord() {
  const { t } = useTranslation();
  const { utilisateur, fermerSession } = useAuth();
  const naviguer = useNavigate();
  // Compteur de notifications non lues (rappels, expirations, non-conformités)
  const notifs = useDonnees<{ non_lues: number }>(utilisateur ? "/notifications?limite=1" : null);
  if (!utilisateur) return null;
  const estAdmin = utilisateur.roles.includes("admin") || utilisateur.roles.includes("auditeur");
  const a = (...roles: string[]) => utilisateur.roles.some((r) => roles.includes(r));
  const saisie = a(...SAISIE);

  return (
    <Page titre={t("tableau.bonjour", { nom: utilisateur.nom })} ecran="tableau">
      <section className="rounded-2xl bg-white p-4 shadow-sm">
        <h2 className="flex items-center gap-2 text-lg font-bold">
          <Icone nom="utilisateur" /> {t("tableau.mon_organisation")}
        </h2>
        <p className="mt-1 text-xl" data-testid="organisation">
          {utilisateur.organisation?.nom}
        </p>
        <p className="text-encre/70">
          {utilisateur.organisation && t(`acteur.${utilisateur.organisation.type_acteur}`)}
          {utilisateur.organisation?.commune ? ` · ${utilisateur.organisation.commune}` : ""}
        </p>
      </section>
      <section className="rounded-2xl bg-white p-4 shadow-sm">
        <h2 className="flex items-center gap-2 text-lg font-bold">
          <Icone nom="bouclier" /> {t("tableau.mes_roles")}
        </h2>
        <ul className="mt-2 flex flex-wrap gap-2" data-testid="roles">
          {utilisateur.roles.map((r) => (
            <li key={r} className="rounded-full bg-foret/10 px-3 py-1 font-semibold text-foret">
              {t(`role.${r}`)}
            </li>
          ))}
        </ul>
      </section>
      <nav aria-label={t("tableau.modules")} className="grid grid-cols-2 gap-3" data-testid="menu">
        {saisie && <Tuile vers="/parcelles" icone="feuille" libelle={t("menu.parcelles")} />}
        <Tuile vers="/lots" icone="colis" libelle={t("menu.lots")} />
        {saisie && <Tuile vers="/transports" icone="camion" libelle={t("menu.transports")} />}
        {a("gestionnaire_org", "producteur", "admin") && <Tuile vers="/stocks" icone="entrepot" libelle={t("menu.stocks")} />}
        <Tuile vers="/alertes" icone="cloche" libelle={t("menu.alertes")} />
        {a(...SAISIE, "auditeur") && <Tuile vers="/carte" icone="carte" libelle={t("menu.carte")} />}
        {a("validateur", "admin") && <Tuile vers="/validation" icone="coche" libelle={t("menu.validation_kyc")} />}
        {utilisateur.organisation && <Tuile vers="/dossier" icone="document" libelle={t("menu.dossier")} />}
        <Tuile vers="/ia/qualite" icone="appareil_photo" libelle={t("menu.qualite")} />
        <Tuile vers="/ia/previsions" icone="graphique" libelle={t("menu.previsions")} />
        {a("auditeur", "validateur", "gestionnaire_org", "admin") && <Tuile vers="/ia/anomalies" icone="alerte" libelle={t("menu.anomalies")} />}
        <Tuile vers="/assistant" icone="bulle" libelle={t("menu.assistant")} />
        <Tuile vers="/notifications" icone="cloche" libelle={t("menu.notifications")} badge={notifs.donnees?.non_lues} />
        <Tuile vers="/certifications" icone="bouclier" libelle={t("menu.certifications")} />
        <Tuile vers="/non-conformites" icone="alerte" libelle={t("menu.non_conformites")} />
        <Tuile vers="/rappels" icone="liste" libelle={t("menu.rappels")} />
        <Tuile vers="/marche" icone="colis" libelle={t("menu.marche")} />
        <Tuile vers="/contrats" icone="signature" libelle={t("menu.contrats")} />
        <Tuile vers="/prix" icone="graphique" libelle={t("menu.prix")} />
        {a("producteur", "gestionnaire_org") && <Tuile vers="/financement" icone="balance" libelle={t("menu.financement")} />}
        {a("financeur", "auditeur") && <Tuile vers="/financeur" icone="balance" libelle={t("menu.financeur")} />}
        {a("validateur", "gestionnaire_org", "auditeur") && <Tuile vers="/validation-livraisons" icone="chaine" libelle={t("menu.validation_livraisons")} />}
        {utilisateur.organisation?.type_acteur === "laboratoire" && <Tuile vers="/laboratoire" icone="balance" libelle={t("menu.laboratoire")} />}
        <Tuile vers="/pilotage" icone="graphique" libelle={t("menu.pilotage")} />
        <Tuile vers="/messagerie" icone="bulle" libelle={t("menu.messagerie")} />
        <Tuile vers="/diffusions" icone="cloche" libelle={t("menu.diffusions")} />
        <Tuile vers="/formation" icone="feuille" libelle={t("menu.formation")} />
        {a("agent_terrain", "gestionnaire_org") && <Tuile vers="/agent" icone="utilisateur" libelle={t("menu.agent")} />}
        <Tuile vers="/litiges" icone="balance" libelle={t("menu.litiges")} />
        {a("validateur", "gestionnaire_org", "auditeur") && <Tuile vers="/gouvernance" icone="bouclier" libelle={t("menu.gouvernance")} />}
        {saisie && <Tuile vers="/telephone" icone="telephone" libelle={t("menu.telephone")} />}
        <Tuile vers="/jumeau" icone="camion" libelle={t("menu.jumeau")} />
        <Tuile vers="/import-export" icone="telecharger" libelle={t("menu.import_export")} />
      </nav>
      <div className="mt-auto flex flex-col gap-3">
        {estAdmin && (
          <Bouton icone="liste" variante="secondaire" onClick={() => naviguer("/admin")}>
            {t("tableau.administration")}
          </Bouton>
        )}
        <Bouton
          icone="sortir"
          variante="discret"
          onClick={async () => {
            // On quitte d'abord la page protégée, sinon la garde de route redirige vers /connexion
            naviguer("/");
            await fermerSession();
          }}
        >
          {t("tableau.deconnexion")}
        </Bouton>
      </div>
    </Page>
  );
}
