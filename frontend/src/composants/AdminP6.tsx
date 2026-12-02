import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import { useDonnees } from "../api/useDonnees";
import { Alerte, BadgeSimule } from "./Alerte";
import { Bouton } from "./Bouton";
import { messageErreur } from "./messageErreur";
import { Etat, Pastille, Section, dateHeure } from "./Ui";

const ROLES = ["producteur", "agent_terrain", "gestionnaire_org", "validateur", "auditeur", "financeur", "acheteur", "admin"];

function useAction() {
  const { t } = useTranslation();
  const [message, setMessage] = useState<string | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);
  const agir = async (f: () => Promise<string>) => {
    setErreur(null);
    setMessage(null);
    try {
      setMessage(await f());
    } catch (x) {
      setErreur(messageErreur(x, t));
    }
  };
  const retour = (
    <>
      {erreur && <Alerte ton="erreur">{erreur}</Alerte>}
      {message && (
        <p role="status" className="rounded-xl bg-foret/10 p-3">
          {message}
        </p>
      )}
    </>
  );
  return { agir, retour };
}

/** Vue d'ensemble et raccourcis de la console (A16.1). */
export function ConsoleAdmin({ estAdmin }: { estAdmin: boolean }) {
  const { t } = useTranslation();
  const stats = useDonnees<Record<string, number>>("/admin/statistiques");
  const { agir, retour } = useAction();
  return (
    <Section titre={t("console.titre")} icone="liste" testid="console">
      <Etat chargement={stats.chargement && !stats.donnees} erreur={stats.erreur}>
        <dl className="grid grid-cols-2 gap-2 text-sm">
          {Object.entries(stats.donnees ?? {}).map(([k, v]) => (
            <div key={k} className="rounded-xl bg-foret/5 p-2">
              <dt>{t(`console.stats.${k}`, { defaultValue: k })}</dt>
              <dd className="text-xl font-bold">{v}</dd>
            </div>
          ))}
        </dl>
      </Etat>
      <div className="mt-2 flex flex-wrap gap-4">
        <Link className="font-semibold text-foret underline" to="/gouvernance">
          {t("console.gouvernance")}
        </Link>
        <Link className="font-semibold text-foret underline" to="/litiges">
          {t("console.litiges")}
        </Link>
        <Link className="font-semibold text-foret underline" to="/pilotage?tableau=institution">
          {t("console.pilotage")}
        </Link>
      </div>
      {estAdmin && (
        <>
          <h3 className="mt-3 flex items-center gap-2 font-bold">
            {t("console.taches")} <BadgeSimule texte="SIMULÉ" />
          </h3>
          <p className="text-sm text-encre/70">{t("console.taches_explication")}</p>
          {retour}
          <div className="grid gap-2 sm:grid-cols-2">
            <Bouton
              variante="secondaire"
              icone="cloche"
              onClick={() =>
                agir(async () => {
                  const r = await api<Record<string, number>>("POST", "/notifications/verifier-regles");
                  return t("console.regles_ok", r);
                })
              }
            >
              {t("console.verifier_regles")}
            </Bouton>
            <Bouton
              variante="secondaire"
              icone="calendrier"
              onClick={() =>
                agir(async () => {
                  const r = await api<{ envoyes: unknown[] }>("POST", "/rapports/planifies/executer?forcer=true");
                  return t("console.rapports_ok", { n: r.envoyes.length });
                })
              }
            >
              {t("console.envoyer_rapports")}
            </Bouton>
          </div>
        </>
      )}
    </Section>
  );
}

interface UtilisateurAdmin {
  id: string;
  nom: string;
  actif: boolean;
  roles: string[];
  organisation: { nom: string } | null;
}

export function UtilisateursAdmin() {
  const { t } = useTranslation();
  const liste = useDonnees<UtilisateurAdmin[]>("/admin/utilisateurs");
  const [filtre, setFiltre] = useState("");
  const { agir, retour } = useAction();
  const utilisateurs = (Array.isArray(liste.donnees) ? liste.donnees : []).filter(
    (u) => !filtre || `${u.nom} ${u.organisation?.nom ?? ""}`.toLowerCase().includes(filtre.toLowerCase()),
  );
  const modifierRoles = (u: UtilisateurAdmin, role: string) =>
    agir(async () => {
      const roles = u.roles.includes(role) ? u.roles.filter((r) => r !== role) : [...u.roles, role];
      await api("PUT", `/admin/utilisateurs/${u.id}/roles`, { roles });
      liste.recharger();
      return t("console.roles_ok", { nom: u.nom });
    });
  return (
    <Section titre={t("console.utilisateurs")} icone="utilisateur" testid="utilisateurs">
      <label className="flex flex-col gap-1">
        <span className="font-semibold">{t("console.filtrer")}</span>
        <input className="min-h-12 rounded-xl border-2 border-encre/30 px-3" value={filtre} onChange={(e) => setFiltre(e.target.value)} />
      </label>
      {retour}
      <Etat chargement={liste.chargement && !liste.donnees} erreur={liste.erreur}>
        <ul className="mt-2 flex max-h-96 flex-col gap-2 overflow-y-auto">
          {utilisateurs.slice(0, 40).map((u) => (
            <li key={u.id} className="rounded-xl border-2 border-encre/10 p-2" data-utilisateur={u.nom}>
              <p className="flex flex-wrap items-center gap-2 font-bold">
                {u.nom} <span className="font-normal text-encre/70">{u.organisation?.nom}</span>
                <Pastille teinte={u.actif ? "vert" : "rouge"}>{u.actif ? t("console.actif") : t("console.inactif")}</Pastille>
              </p>
              <div className="flex flex-wrap gap-1">
                {ROLES.map((r) => (
                  <button
                    key={r}
                    type="button"
                    aria-pressed={u.roles.includes(r)}
                    onClick={() => modifierRoles(u, r)}
                    className={`min-h-10 rounded-full px-2 text-sm ${u.roles.includes(r) ? "bg-foret text-white" : "bg-encre/5"}`}
                  >
                    {t(`role.${r}`)}
                  </button>
                ))}
                <button
                  type="button"
                  className="min-h-10 px-2 text-sm text-alerte underline"
                  onClick={() =>
                    agir(async () => {
                      await api("PUT", `/admin/utilisateurs/${u.id}/actif?actif=${!u.actif}`);
                      liste.recharger();
                      return t("console.compte_ok", { nom: u.nom });
                    })
                  }
                >
                  {u.actif ? t("console.desactiver") : t("console.activer")}
                </button>
              </div>
            </li>
          ))}
        </ul>
      </Etat>
    </Section>
  );
}

interface FiliereConfig {
  code: string;
  nom_i18n: Record<string, string>;
  etapes: string[];
  perte_normale_pf: number;
  seuil_tau: number;
  duree_conservation_jours: number;
  actif: boolean;
}

/** Paramétrage par filière (A16.7) : une nouvelle filière (ex. cacao) s'ajoute par configuration, sans code. */
export function FilieresAdmin({ estAdmin }: { estAdmin: boolean }) {
  const { t } = useTranslation();
  const filieres = useDonnees<FiliereConfig[]>("/filieres");
  const [json, setJson] = useState(
    JSON.stringify(
      {
        code: "cacao",
        nom_i18n: { fr: "Cacao", en: "Cocoa" },
        perte_normale_pf: 0.05,
        seuil_tau: 0.05,
        etapes: ["recolte", "fermentation", "sechage", "stockage", "transport", "export"],
        champs_specifiques: { fermentation_jours: "int" },
        seuils_grade: {},
        duree_conservation_jours: 365,
        delais_etapes_h: { transport: 48 },
      },
      null,
      2,
    ),
  );
  const { agir, retour } = useAction();
  return (
    <Section titre={t("console.filieres")} icone="feuille" testid="filieres-admin">
      <ul className="flex flex-col gap-1 text-sm">
        {(Array.isArray(filieres.donnees) ? filieres.donnees : []).map((f) => (
          <li key={f.code} className="rounded-lg bg-encre/5 p-2" data-filiere={f.code}>
            <strong>{f.nom_i18n?.fr ?? f.code}</strong> · {f.etapes.join(" → ")} · p_f = {f.perte_normale_pf} · τ = {f.seuil_tau}
          </li>
        ))}
      </ul>
      {estAdmin && (
        <>
          <label htmlFor="config-filiere" className="mt-2 block font-semibold">
            {t("console.config_filiere")}
          </label>
          <textarea id="config-filiere" className="min-h-48 w-full rounded-xl border-2 border-encre/30 p-2 font-mono text-sm" value={json} onChange={(e) => setJson(e.target.value)} />
          {retour}
          <Bouton
            variante="secondaire"
            icone="ajouter"
            onClick={() =>
              agir(async () => {
                const config = JSON.parse(json) as { code: string };
                await api("PUT", `/admin/filieres/${config.code}`, config);
                filieres.recharger();
                return t("console.filiere_ok", { code: config.code });
              })
            }
          >
            {t("console.enregistrer_filiere")}
          </Bouton>
        </>
      )}
    </Section>
  );
}

export function ParametresAdmin() {
  const { t } = useTranslation();
  const params = useDonnees<{ cle: string; valeur: unknown; description: string }[]>("/admin/parametres");
  const { agir, retour } = useAction();
  const [edition, setEdition] = useState<Record<string, string>>({});
  return (
    <Section titre={t("console.parametres")} icone="cle" testid="parametres">
      {retour}
      <Etat chargement={params.chargement && !params.donnees} erreur={params.erreur}>
        <ul className="flex flex-col gap-2 text-sm">
          {(Array.isArray(params.donnees) ? params.donnees : [])
            .filter((p) => p.cle !== "vapid")
            .map((p) => (
              <li key={p.cle} className="rounded-lg bg-encre/5 p-2">
                <p className="font-mono font-bold">{p.cle}</p>
                <p className="text-encre/70">{p.description}</p>
                <div className="flex gap-2">
                  <input
                    aria-label={p.cle}
                    className="min-h-10 flex-1 rounded-lg border-2 border-encre/20 px-2 font-mono"
                    value={edition[p.cle] ?? JSON.stringify(p.valeur)}
                    onChange={(e) => setEdition({ ...edition, [p.cle]: e.target.value })}
                  />
                  <button
                    type="button"
                    className="min-h-10 rounded-lg bg-foret px-3 text-white"
                    onClick={() =>
                      agir(async () => {
                        await api("PUT", `/admin/parametres/${p.cle}`, {
                          cle: p.cle,
                          valeur: JSON.parse(edition[p.cle] ?? JSON.stringify(p.valeur)),
                          description: p.description,
                        });
                        params.recharger();
                        return t("console.parametre_ok", { cle: p.cle });
                      })
                    }
                  >
                    {t("console.enregistrer")}
                  </button>
                </div>
              </li>
            ))}
        </ul>
      </Etat>
    </Section>
  );
}

interface ConsentementAdmin {
  id: string;
  producteur: string;
  beneficiaire: string;
  portee: string;
  accorde_le: string;
  actif: boolean;
}

/** Consentements : vue d'ensemble et retrait à la demande du producteur (A16.6). */
export function ConsentementsAdmin({ estAdmin }: { estAdmin: boolean }) {
  const { t, i18n } = useTranslation();
  const d = useDonnees<{ actifs: number; retires: number; consentements: ConsentementAdmin[] }>("/admin/consentements");
  const { agir, retour } = useAction();
  return (
    <Section titre={t("console.consentements")} icone="bouclier" testid="consentements-admin">
      {retour}
      <Etat chargement={d.chargement && !d.donnees} erreur={d.erreur}>
        <p>{t("console.consentements_resume", { actifs: d.donnees?.actifs ?? 0, retires: d.donnees?.retires ?? 0 })}</p>
        <ul className="mt-2 flex flex-col gap-1 text-sm">
          {(d.donnees?.consentements ?? []).map((c) => (
            <li key={c.id} className="flex flex-wrap items-center gap-2 rounded-lg bg-encre/5 p-2">
              <span>
                {c.producteur} → {c.beneficiaire} · {c.portee} · {dateHeure(c.accorde_le, i18n.language)}
              </span>
              <Pastille teinte={c.actif ? "vert" : "gris"}>{c.actif ? t("console.actif") : t("console.retire")}</Pastille>
              {estAdmin && c.actif && (
                <button
                  type="button"
                  className="min-h-10 text-alerte underline"
                  onClick={() =>
                    agir(async () => {
                      await api("POST", `/admin/consentements/${c.id}/retirer`);
                      d.recharger();
                      return t("console.consentement_retire");
                    })
                  }
                >
                  {t("console.retirer")}
                </button>
              )}
            </li>
          ))}
        </ul>
      </Etat>
    </Section>
  );
}

/** Journal d'envoi de toutes les notifications (A14.1) : push réel, SMS / e-mail / WhatsApp SIMULÉS. */
export function EnvoisAdmin() {
  const { t, i18n } = useTranslation();
  const d = useDonnees<{
    statistiques: Record<string, number>;
    envois: { canal: string; statut: string; destinataire: string | null; detail: string | null; le: string }[];
  }>("/admin/envois?limite=30");
  return (
    <Section titre={t("console.envois")} icone="cloche" testid="envois-admin">
      <Etat chargement={d.chargement && !d.donnees} erreur={d.erreur}>
        <p className="flex flex-wrap gap-2 text-sm">
          {Object.entries(d.donnees?.statistiques ?? {}).map(([k, v]) => (
            <Pastille key={k}>
              {k} : {v}
            </Pastille>
          ))}
        </p>
        <ul className="mt-2 flex flex-col gap-1 text-sm">
          {(d.donnees?.envois ?? []).map((e, i) => (
            <li key={i} className="rounded-lg bg-encre/5 p-2">
              <strong>{e.canal}</strong> · {e.statut} {e.statut === "simule" && <BadgeSimule texte="SIMULÉ" />} · {e.destinataire ?? "—"} ·{" "}
              {dateHeure(e.le, i18n.language)} {e.detail && <span className="text-encre/70">· {e.detail}</span>}
            </li>
          ))}
        </ul>
      </Etat>
    </Section>
  );
}
