import { useTranslation } from "react-i18next";
import { Link, useNavigate } from "react-router-dom";
import { useDonnees } from "../api/useDonnees";
import { useAuth } from "../auth/ContexteAuth";
import { Bouton } from "../composants/Bouton";
import { Indicateur, MentionDemo } from "../composants/Design";
import { Icone, type NomIcone } from "../composants/Icone";
import { Page } from "../composants/Page";
import { Tuile } from "../composants/Ui";
import { modulesVisibles, SECTIONS } from "../lib/modules";

const SAISIE = ["producteur", "agent_terrain", "gestionnaire_org", "admin"];

/** Tableau de bord : bienvenue, chiffres clés, actions rapides, puis tous les modules par section (selon les rôles). */
export function TableauDeBord() {
  const { t } = useTranslation();
  const { utilisateur, fermerSession } = useAuth();
  const naviguer = useNavigate();
  // Compteur de notifications non lues (rappels, expirations, non-conformités) et nombre de lots visibles
  const notifs = useDonnees<{ non_lues: number }>(utilisateur ? "/notifications?limite=1" : null);
  if (!utilisateur) return null;
  const estAdmin = utilisateur.roles.includes("admin") || utilisateur.roles.includes("auditeur");
  const saisie = utilisateur.roles.some((r) => SAISIE.includes(r));
  const modules = modulesVisibles(utilisateur.roles, utilisateur.organisation?.type_acteur, !!utilisateur.organisation);

  // Raccourcis : uniquement des destinations absentes des tuiles (un libellé de lien n'apparaît qu'une fois)
  const rapides: { vers: string; icone: NomIcone; libelle: string }[] = [
    ...(saisie ? [{ vers: "/lots/nouveau", icone: "ajouter" as NomIcone, libelle: t("lots.nouveau") }] : []),
    { vers: "/verifier", icone: "scanner", libelle: t("accueil.verifier") },
  ];

  return (
    <Page titre={t("tableau.bonjour", { nom: utilisateur.nom })} ecran="tableau" large>
      <section className="surface relative overflow-hidden p-5 sm:p-6">
        <div aria-hidden="true" className="motif-textile pointer-events-none absolute inset-y-0 right-0 w-1/2 opacity-60 [mask-image:linear-gradient(to_left,black,transparent)]" />
        <div className="relative flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <p className="text-sm font-bold tracking-wide text-ocre uppercase">{t("tableau.mon_organisation")}</p>
            <p className="titre mt-1 text-2xl text-encre" data-testid="organisation">
              {utilisateur.organisation?.nom}
            </p>
            <p className="text-encre-doux">
              {utilisateur.organisation && t(`acteur.${utilisateur.organisation.type_acteur}`)}
              {utilisateur.organisation?.commune ? ` · ${utilisateur.organisation.commune}` : ""}
            </p>
          </div>
          <div>
            <p className="sr-only">{t("tableau.mes_roles")}</p>
            <ul className="flex flex-wrap gap-2" data-testid="roles" aria-label={t("tableau.mes_roles")}>
              {utilisateur.roles.map((r) => (
                <li key={r} className="rounded-full bg-foret/10 px-3 py-1 text-sm font-bold text-foret ring-1 ring-foret/20">
                  {t(`role.${r}`)}
                </li>
              ))}
            </ul>
          </div>
        </div>
      </section>

      <section aria-label={t("refonte.en_un_coup_oeil")} className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
        <Indicateur icone="cloche" valeur={notifs.donnees?.non_lues ?? "—"} libelle={t("refonte.notifs_non_lues")} />
        {rapides.slice(0, 2).map((r) => (
          <Link key={r.vers} to={r.vers} className="surface inclinable flex items-center gap-3 p-4 font-bold text-encre hover:text-foret">
            <span className="inline-flex h-11 w-11 items-center justify-center rounded-2xl bg-foret text-white">
              <Icone nom={r.icone} taille={22} />
            </span>
            {r.libelle}
            <Icone nom="fleche" taille={20} className="ml-auto text-encre-doux" />
          </Link>
        ))}
      </section>

      <nav aria-label={t("tableau.modules")} data-testid="menu" className="flex flex-col gap-5">
        {SECTIONS.map((s) => {
          const liste = modules.filter((m) => m.section === s);
          if (!liste.length) return null;
          return (
            <div key={s} className="flex flex-col gap-2.5">
              <h2 className="flex items-center gap-3 text-lg text-encre">
                {t(`refonte.section.${s}`)}
                <span aria-hidden="true" className="separateur-textile flex-1" />
              </h2>
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5">
                {liste.map((m) => (
                  <Tuile
                    key={m.vers}
                    vers={m.vers}
                    icone={m.icone}
                    libelle={t(`menu.${m.cle}`)}
                    badge={m.vers === "/notifications" ? notifs.donnees?.non_lues : undefined}
                  />
                ))}
              </div>
            </div>
          );
        })}
      </nav>

      <div className="mt-2 flex flex-col items-start gap-3 sm:flex-row sm:items-center">
        <MentionDemo />
        <div className="flex w-full flex-col gap-3 sm:ml-auto sm:w-auto sm:flex-row">
          {estAdmin && (
            <Bouton icone="liste" variante="secondaire" pleineLargeur={false} onClick={() => naviguer("/admin")}>
              {t("tableau.administration")}
            </Bouton>
          )}
          <Bouton
            icone="sortir"
            variante="fantome"
            pleineLargeur={false}
            onClick={async () => {
              // On quitte d'abord la page protégée, sinon la garde de route redirige vers /connexion
              naviguer("/");
              await fermerSession();
            }}
          >
            {t("tableau.deconnexion")}
          </Bouton>
        </div>
      </div>
    </Page>
  );
}
