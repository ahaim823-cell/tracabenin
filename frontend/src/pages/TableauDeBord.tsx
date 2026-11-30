import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../auth/ContexteAuth";
import { Bouton } from "../composants/Bouton";
import { Icone } from "../composants/Icone";
import { Page } from "../composants/Page";

/** Socle du tableau de bord (P0) : identité, organisation, rôles. Les modules métier arrivent en P1+. */
export function TableauDeBord() {
  const { t } = useTranslation();
  const { utilisateur, fermerSession } = useAuth();
  const naviguer = useNavigate();
  if (!utilisateur) return null;
  const estAdmin = utilisateur.roles.includes("admin") || utilisateur.roles.includes("auditeur");

  return (
    <Page titre={t("tableau.bonjour", { nom: utilisateur.nom })}>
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
