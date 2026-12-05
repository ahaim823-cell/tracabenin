import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { api } from "../api/client";
import { useAuth } from "../auth/ContexteAuth";
import { Alerte, BadgeSimule } from "../composants/Alerte";
import { ConsentementsAdmin, ConsoleAdmin, EnvoisAdmin, FilieresAdmin, ParametresAdmin, UtilisateursAdmin } from "../composants/AdminP6";
import { BlockchainAdmin } from "../composants/BlockchainAdmin";
import { FalsificationDemo } from "../composants/FalsificationDemo";
import { ClesApiAdmin } from "../composants/ClesApi";
import { ModelesIaAdmin } from "../composants/Ia";
import { ReferentielAdmin } from "../composants/Conformite";
import { messageErreur } from "../composants/messageErreur";
import { Page } from "../composants/Page";

interface ModuleSimule {
  module: string;
  statut: string;
  phase: string;
  disponible: boolean;
  description: string;
}

interface EntreeJournal {
  id: number;
  horodatage: string;
  action: string;
  objet_type: string | null;
}

interface Sms {
  telephone: string;
  contenu: string;
  cree_le: string;
}

/** Console d'administration (P0 + P6) : utilisateurs, rôles, filières, paramètres, consentements, envois,
 * blockchain, modèles IA, référentiel, modules simulés, journal d'activité, SMS simulés. */
export function Administration() {
  const { t } = useTranslation();
  const { utilisateur } = useAuth();
  const [modules, setModules] = useState<ModuleSimule[]>([]);
  const [journal, setJournal] = useState<EntreeJournal[]>([]);
  const [sms, setSms] = useState<Sms[]>([]);
  const [erreur, setErreur] = useState<string | null>(null);
  const estAdmin = utilisateur?.roles.includes("admin") ?? false;

  useEffect(() => {
    // Chaque liste est chargée indépendamment : la liste des modules simulés (honnêteté) s'affiche
    // sans attendre le journal, plus lent sur une grosse base.
    const surErreur = (e: unknown) => setErreur(messageErreur(e, t));
    api<ModuleSimule[]>("GET", "/admin/simulations").then(setModules).catch(surErreur);
    api<EntreeJournal[]>("GET", "/admin/journal?limite=30").then(setJournal).catch(surErreur);
    if (estAdmin) api<Sms[]>("GET", "/admin/sms-simules").then(setSms).catch(surErreur);
  }, [estAdmin, t]);

  return (
    <Page titre={t("admin.titre")} retour="/tableau">
      {erreur && <Alerte ton="erreur">{erreur}</Alerte>}
      <ConsoleAdmin estAdmin={estAdmin} />
      {estAdmin && <UtilisateursAdmin />}
      <FilieresAdmin estAdmin={estAdmin} />
      {estAdmin && <ParametresAdmin />}
      <ConsentementsAdmin estAdmin={estAdmin} />
      {estAdmin && <ClesApiAdmin />}
      <EnvoisAdmin />
      <BlockchainAdmin estAdmin={estAdmin} />
      {estAdmin && <FalsificationDemo />}
      <ModelesIaAdmin />
      <ReferentielAdmin estAdmin={estAdmin} />
      <section aria-labelledby="titre-simulations">
        <h2 id="titre-simulations" className="text-xl font-bold">
          {t("admin.simulations")}
        </h2>
        <p className="mb-2 text-encre/70">{t("admin.explication")}</p>
        <ul className="flex flex-col gap-2" data-testid="modules-simules">
          {modules.map((m) => (
            <li key={m.module} className="rounded-xl bg-white p-3 shadow-sm">
              <div className="flex items-center justify-between gap-2">
                <strong>{m.module}</strong>
                <BadgeSimule texte={m.statut} />
              </div>
              <p className="text-sm">{m.description}</p>
              <p className="text-sm font-semibold text-foret">
                {m.disponible ? t("admin.disponible") : t("admin.prevu", { phase: m.phase })}
              </p>
            </li>
          ))}
        </ul>
      </section>
      {estAdmin && (
        <section aria-labelledby="titre-sms">
          <h2 id="titre-sms" className="text-xl font-bold">
            {t("admin.sms")}
          </h2>
          <ul className="flex flex-col gap-1 text-sm">
            {sms.slice(0, 10).map((s, i) => (
              <li key={i} className="rounded-lg bg-white p-2">
                <span className="font-mono">{s.telephone}</span> — {s.contenu}
              </li>
            ))}
          </ul>
        </section>
      )}
      <section aria-labelledby="titre-journal">
        <h2 id="titre-journal" className="text-xl font-bold">
          {t("admin.journal")}
        </h2>
        <ul className="flex flex-col gap-1 text-sm">
          {journal.map((e) => (
            <li key={e.id} className="flex justify-between rounded-lg bg-white p-2">
              <span>{e.action}</span>
              <time dateTime={e.horodatage}>{new Date(e.horodatage).toLocaleString()}</time>
            </li>
          ))}
        </ul>
      </section>
    </Page>
  );
}
