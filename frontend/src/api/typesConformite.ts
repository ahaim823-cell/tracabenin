// Types des réponses de l'API de conformité et d'environnement (P4).

export type Marche = "UE" | "USA" | "ASIE";

export interface ExigenceEvaluee {
  code: string;
  libelle: string;
  statut: "rempli" | "manquant";
  detail: string;
}

export interface Checklist {
  lot: string;
  filiere: string;
  marche: Marche;
  marche_libelle: string;
  conforme: boolean;
  manquantes_obligatoires: string[];
  normes: { code: string; nom: string; organisme: string; obligatoire: boolean; statut: "conforme" | "non_conforme"; exigences: ExigenceEvaluee[] }[];
  hors_champ: { code: string; nom: string; raison: string }[];
  documents: { type: string; libelle: string; genere: boolean; document_id: string | null }[];
  avertissement: string;
}

export interface DocumentExport {
  id: string;
  type: string;
  libelle: string;
  numero: string;
  sha256: string;
  pdf: string;
  verification: string;
  cree_le: string;
}

export interface AnalyseLabo {
  id: string;
  lot: string;
  laboratoire: string;
  type: "residus_pesticides" | "aflatoxines" | "humidite";
  resultat: number;
  limite: number;
  unite: string;
  conforme: boolean;
  reference_limite: string;
  simule: boolean;
  preleve_le: string | null;
  cree_le: string;
}

export interface Certification {
  id: string;
  standard: string;
  standard_nom: string;
  statut: string;
  numero: string | null;
  titulaire: string | null;
  organisation_id: string | null;
  lot: string | null;
  certificateur: string;
  certificateur_org_id: string;
  emise_le: string | null;
  expire_le: string | null;
  etat_validite: string;
  fichier_id: string | null;
  certificat_pdf: string | null;
  jeton_id: string | null;
  actions_possibles: string[];
  cree_le: string;
  audits?: { etape: string; de: string; vers: string; rapport: Record<string, unknown>; date: string }[];
}

export interface NonConformite {
  id: string;
  objet_type: string;
  objet_id: string;
  lot: string | null;
  organisation: string;
  organisation_id: string;
  description: string;
  gravite: "mineure" | "majeure" | "critique";
  action_corrective: string | null;
  statut: "ouverte" | "en_cours" | "cloturee";
  echeance: string;
  en_retard: boolean;
  origine: string;
  cree_le: string;
}

export interface ApercuRappel {
  lot: string;
  duree_ms: number;
  nombre: number;
  lots: { code: string; raison: string; statut: string; quantite_kg: number }[];
}

export interface Rappel {
  id: string;
  motif: string;
  lot_origine: string;
  nombre_lots: number;
  statut: "lance" | "clos";
  notifie_le: string | null;
  cree_le: string;
  duree_selection_ms: number | null;
  organisations_notifiees: number | null;
  lots?: { code: string; raison: string }[];
}

export interface Notification {
  id: string;
  type: string;
  canal: string;
  titre: string;
  contenu: string;
  lien: string | null;
  lu: boolean;
  envoye_le: string;
}

export interface Carbone {
  lot: string;
  formule: string;
  perimetre: string;
  e_intrants: number;
  e_transport: number;
  e_transformation: number;
  e_total: number;
  kg_co2e_par_kg: number | null;
  par_etape: Record<string, number>;
  postes: {
    etape: string;
    poste: string;
    quantite: number;
    unite: string;
    kg_co2e: number;
    facteur?: number;
    facteur_unite?: string;
    source?: string;
  }[];
  notes: string[];
}

export interface EnvironnementParcelle {
  parcelle_id: string;
  superficie_ha: number;
  eau: { irrigation_m3: number; irrigation_m3_par_ha: number };
  intrants_chimiques: { traitements_pesticides: number; pesticides_kg_par_ha: number; engrais_kg_par_ha: number; produits: string[] };
  biodiversite: { arbres_par_ha: number | null; especes_arbres: string[]; pratiques_favorables: string[] };
  agroforesterie: { densite_arbres_ha: number | null; classe: string };
  pratiques_durables: string[];
  mode: string;
}

export interface PreuveDeforestation {
  reference_reglementaire: string;
  methode: string;
  imagerie: string;
  simule: boolean;
  ndvi_2020: number;
  ndvi_actuel: number;
  statut: "conforme" | "a_verifier" | "non_conforme";
  zero_deforestation: boolean;
  date_analyse: string;
}

/** Enrichissement P4 de la page de scan publique. */
export interface ScanConformite {
  certifications: { standard: string; nom: string; numero: string; titulaire: string; certificateur: string; expire_le: string; verification: string }[];
  environnement: {
    carbone_kg_co2e: number;
    carbone_kg_co2e_par_kg: number | null;
    carbone_par_etape: Record<string, number>;
    carbone_perimetre: string;
    zero_deforestation: boolean;
    imagerie_simulee: boolean;
    arbres_par_ha_moyen: number | null;
    agroforesterie: string[];
    modes: string[];
  };
  social: { nb_producteurs: number; part_producteur: number | null };
  avis: { moyenne: number | null; nombre: number; commentaires: { note: number; commentaire: string; jour: string }[] };
  rappel: { motif: string | null; date: string | null } | null;
  passeport: string;
  commander?: { annonce_id: string | null; lien: string };
}
