// Types des réponses des API d'intelligence artificielle (phase P3).

export interface AnalyseProduit {
  id: string;
  lot: string | null;
  filiere: string;
  modele: string;
  modele_titre: string;
  demo: boolean;
  modele_demo: boolean;
  classe: string;
  classe_libelle: string;
  probabilites: Record<string, number>;
  defauts: Record<string, number>;
  taux_defauts_pct: number;
  humidite_estimee: number | null;
  mesures: Record<string, number>;
  estimations: Record<string, string>;
  criteres_manquants: string[];
  grade: "A" | "B" | "C";
}

export interface AnalyseFeuille {
  modele: string;
  modele_titre: string;
  demo: boolean;
  classe: string;
  libelle: string;
  conseil: string;
  confiance: number;
  probabilites: Record<string, number>;
  avertissement: string;
}

export interface Anomalie {
  id: string;
  type: string;
  objet_type: string;
  objet_id: string;
  lot_id: string | null;
  organisation_id: string | null;
  score: number;
  message: string;
  details: Record<string, unknown>;
  statut: "ouverte" | "confirmee" | "rejetee";
  detectee_le: string;
}

export interface ListeAnomalies {
  total: number;
  par_type: Record<string, number>;
  anomalies: Anomalie[];
}

export interface Evaluation {
  fraudes_injectees: number;
  fraudes_detectees: number;
  rappel: number | null;
  faux_positifs: number;
  precision: number | null;
  par_type: Record<string, { injectees: number; detectees: number; faux_positifs: number; rappel: number | null }>;
}

export interface PrevisionPrix {
  type: "prix";
  filiere: string;
  unite: string;
  modele: string;
  demo: boolean;
  historique: { mois: string[]; valeurs: number[] };
  test: { mois: string[]; reel: number[]; prevu: number[]; mae: number; mape_pct: number };
  prevision: { mois: string[]; valeurs: number[]; intervalle_80: [number, number][] };
  recommandation_vente: { mois: string; libelle: string; prix_prevu: number };
}

export interface PrevisionRendement {
  type: "rendement";
  filiere: string;
  unite: string;
  modele: string;
  demo: boolean;
  historique: { annees: number[]; valeurs: number[] };
  test: { annees: number[]; reel: number[]; prevu: number[]; mae: number; mape_pct: number };
  prevision: { annees: number[]; valeurs: number[] };
}

export interface JourMeteo {
  date: string;
  pluie_mm: number;
  t_max_c: number;
  t_min_c: number;
  humidite_pct: number;
}

export interface Meteo {
  commune: string;
  simule: boolean;
  cumul_pluie_30j_mm: number;
  historique_30j: JourMeteo[];
  previsions_7j: JourMeteo[];
  alertes: { type: string; date: string; message: string }[];
}

export interface Conseils {
  filiere: string;
  commune: string | null;
  conseils: { regle: string; titre: string; conseil: string; condition: string | null }[];
  avertissement: string;
}

export interface Ndvi {
  parcelle_id: string;
  simule: boolean;
  formule: string;
  serie: { date: string; ndvi: number; nir: number; rouge: number }[];
  ndvi_2020: number;
  ndvi_actuel: number;
  statut_eudr: "conforme" | "a_verifier" | "non_conforme";
  baisse_30j: number;
  stress_hydrique: boolean;
}

export interface ScoreConformite {
  valeur: number;
  formule: string;
  termes: { nom: string; s: number; poids: number; contribution: number; note: string }[];
}

export interface ScoreCredit {
  valeur: number;
  formule: string;
  demo: boolean;
  variables_influentes: { variable: string; libelle: string; valeur: number; contribution: number; effet: string }[];
  metriques_test: { auc: number; exactitude: number };
}

export interface ScoreRisque {
  valeur: number;
  formule: string;
  anomalies: { id: string; type: string; score: number; message: string; statut: string }[];
}

export interface ReponseChat {
  type: "faq" | "inconnu" | "lot" | "lot_inconnu";
  reponse: string;
  langue: string;
  traduction_indisponible?: boolean;
  traduction_a_valider?: boolean;
  suggestions?: string[];
  code?: string;
  lien?: string;
  verification?: string;
  conversation_id: string | null;
}
