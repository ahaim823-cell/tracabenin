import type { NomIcone } from "../composants/Icone";

// Modules de l'application, regroupés par section : tuiles du tableau de bord et navigation latérale (bureau).
// `visible` reçoit les rôles et le type d'organisation : l'accès fin reste contrôlé par l'API.

export type Section = "production" | "qualite" | "commerce" | "pilotage" | "communaute";

export interface ModuleApp {
  vers: string;
  icone: NomIcone;
  cle: string; // clé i18n « menu.<cle> »
  section: Section;
  visible: (a: (...roles: string[]) => boolean, typeOrg: string | undefined, aOrganisation: boolean) => boolean;
}

const SAISIE = ["producteur", "agent_terrain", "gestionnaire_org", "admin"];
const tous = () => true;

export const SECTIONS: Section[] = ["production", "qualite", "commerce", "pilotage", "communaute"];

export const MODULES: ModuleApp[] = [
  { vers: "/parcelles", icone: "parcelle", cle: "parcelles", section: "production", visible: (a) => a(...SAISIE) },
  { vers: "/lots", icone: "colis", cle: "lots", section: "production", visible: tous },
  { vers: "/transports", icone: "camion", cle: "transports", section: "production", visible: (a) => a(...SAISIE) },
  { vers: "/stocks", icone: "entrepot", cle: "stocks", section: "production", visible: (a) => a("gestionnaire_org", "producteur", "admin") },
  { vers: "/alertes", icone: "cloche", cle: "alertes", section: "production", visible: tous },
  { vers: "/carte", icone: "carte", cle: "carte", section: "production", visible: (a) => a(...SAISIE, "auditeur") },
  { vers: "/telephone", icone: "telephone", cle: "telephone", section: "production", visible: (a) => a(...SAISIE) },
  { vers: "/validation", icone: "coche", cle: "validation_kyc", section: "qualite", visible: (a) => a("validateur", "admin") },
  { vers: "/dossier", icone: "document", cle: "dossier", section: "communaute", visible: (_a, _t, org) => org },
  { vers: "/ia/qualite", icone: "appareil_photo", cle: "qualite", section: "qualite", visible: tous },
  { vers: "/ia/previsions", icone: "graphique", cle: "previsions", section: "pilotage", visible: tous },
  { vers: "/ia/anomalies", icone: "alerte", cle: "anomalies", section: "qualite", visible: (a) => a("auditeur", "validateur", "gestionnaire_org", "admin") },
  { vers: "/assistant", icone: "bulle", cle: "assistant", section: "communaute", visible: tous },
  { vers: "/notifications", icone: "cloche", cle: "notifications", section: "communaute", visible: tous },
  { vers: "/certifications", icone: "certificat", cle: "certifications", section: "qualite", visible: tous },
  { vers: "/non-conformites", icone: "alerte", cle: "non_conformites", section: "qualite", visible: tous },
  { vers: "/rappels", icone: "liste", cle: "rappels", section: "qualite", visible: tous },
  { vers: "/marche", icone: "colis", cle: "marche", section: "commerce", visible: tous },
  { vers: "/contrats", icone: "signature", cle: "contrats", section: "commerce", visible: tous },
  { vers: "/prix", icone: "graphique", cle: "prix", section: "commerce", visible: tous },
  { vers: "/financement", icone: "balance", cle: "financement", section: "commerce", visible: (a) => a("producteur", "gestionnaire_org") },
  { vers: "/financeur", icone: "balance", cle: "financeur", section: "commerce", visible: (a) => a("financeur", "auditeur") },
  { vers: "/validation-livraisons", icone: "chaine", cle: "validation_livraisons", section: "qualite", visible: (a) => a("validateur", "gestionnaire_org", "auditeur") },
  { vers: "/laboratoire", icone: "laboratoire", cle: "laboratoire", section: "qualite", visible: (_a, type) => type === "laboratoire" },
  { vers: "/pilotage", icone: "graphique", cle: "pilotage", section: "pilotage", visible: tous },
  { vers: "/jumeau", icone: "camion", cle: "jumeau", section: "pilotage", visible: tous },
  { vers: "/import-export", icone: "telecharger", cle: "import_export", section: "pilotage", visible: tous },
  { vers: "/messagerie", icone: "bulle", cle: "messagerie", section: "communaute", visible: tous },
  { vers: "/diffusions", icone: "cloche", cle: "diffusions", section: "communaute", visible: tous },
  { vers: "/formation", icone: "feuille", cle: "formation", section: "communaute", visible: tous },
  { vers: "/agent", icone: "utilisateur", cle: "agent", section: "communaute", visible: (a) => a("agent_terrain", "gestionnaire_org") },
  { vers: "/litiges", icone: "balance", cle: "litiges", section: "commerce", visible: tous },
  { vers: "/gouvernance", icone: "bouclier", cle: "gouvernance", section: "pilotage", visible: (a) => a("validateur", "gestionnaire_org", "auditeur") },
];

/** Modules visibles pour un utilisateur (rôles + type d'organisation). */
export function modulesVisibles(roles: string[], typeOrg: string | undefined, aOrganisation: boolean): ModuleApp[] {
  const a = (...r: string[]) => roles.some((x) => r.includes(x));
  return MODULES.filter((m) => m.visible(a, typeOrg, aOrganisation));
}
