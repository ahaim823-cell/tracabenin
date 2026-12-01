// Types des réponses de l'API de la place de marché et du financement (P5).

export interface Annonce {
  id: string;
  type: "offre" | "demande";
  filiere: string;
  lot: string | null;
  grade: string | null;
  quantite_kg: number;
  prix_fcfa_kg: number;
  grade_min: string | null;
  certifications: string[];
  commune: string | null;
  departement: string | null;
  description: string | null;
  auteur: string;
  auteur_org_id: string;
  statut: "ouverte" | "attribuee" | "close";
  enchere: boolean;
  date_fin: string | null;
  prix_reserve_atteint: boolean | null;
  meilleure_offre_fcfa_kg: number | null;
  cree_le: string;
  lot_detail?: { code: string; statut: string; quantite_kg: number; grade: string | null; communes: string[]; chaine_integre: boolean };
  offres_enchere?: { auteur: string; montant_fcfa_kg: number; cree_le: string }[];
  correspondances?: (Annonce & { score: number; criteres: Record<string, number> })[];
}

export interface EntreeAnnuaire {
  organisation_id: string;
  nom: string;
  type_acteur: string;
  commune: string | null;
  departement: string | null;
  kyc_verifie: boolean;
  filieres: string[];
  volume_disponible_kg: number;
  nb_lots: number;
  grades: string[];
  certifications: string[];
}

export interface Paiement {
  id: string;
  reference: string;
  objet_type: string;
  objet_id: string;
  canal: string;
  canal_libelle: string;
  montant_fcfa: number;
  telephone: string | null;
  statut: "en_attente" | "succes" | "echec";
  motif_echec: string | null;
  payeur: string | null;
  beneficiaire: string | null;
  simule: boolean;
  cree_le: string;
}

export interface Contrat {
  id: string;
  numero: string;
  vendeur: string;
  vendeur_org_id: string;
  acheteur: string;
  acheteur_org_id: string;
  lot: string | null;
  filiere: string;
  quantite_kg: number;
  prix_fcfa_kg: number;
  montant_fcfa: number;
  conditions: { mode_paiement?: string; incoterm?: string; date_livraison?: string | null; lieu_livraison?: string | null };
  statut: "propose" | "signe" | "en_sequestre" | "livre" | "paye" | "annule";
  signe_vendeur: boolean;
  signe_acheteur: boolean;
  escrow_etat: string | null;
  escrow_tx: string | null;
  liberation_tx: string | null;
  signe_le: string | null;
  cree_le: string;
  signatures_valides?: boolean;
  commande?: { statut: string } | null;
  facture?: { id: string; numero: string; montant_fcfa: number; echeance: string; statut: string; pdf: string } | null;
  paiements?: Paiement[];
  livraison_en_attente?: boolean;
  sequestre?: { etat: string; montant_fcfa: number; livraison_confirmee: boolean; contrat: string } | null;
}

export interface Prix {
  filiere: string;
  reference: { mois: string; prix_fcfa_kg: number }[];
  source_reference: string;
  demo: boolean;
  plateforme: { mois: string; prix_fcfa_kg: number; contrats: number }[];
  dernier_prix: number | null;
  variation_12_mois_pct: number | null;
}

export interface Consentement {
  id: string;
  producteur: string;
  beneficiaire: string;
  beneficiaire_org_id: string;
  portee: "score_credit" | "donnees_production";
  accorde_le: string;
  retire_le: string | null;
  actif: boolean;
}

export interface Echeance {
  numero: number;
  date: string;
  montant_fcfa: number;
  capital_fcfa: number;
  interets_fcfa: number;
  paye_fcfa: number;
  payee: boolean;
  en_retard: boolean;
}

export interface Credit {
  id: string;
  type: string;
  demandeur: string;
  demandeur_org_id: string;
  financeur: string;
  financeur_org_id: string;
  montant_fcfa: number;
  duree_mois: number;
  taux_annuel: number | null;
  objet: string;
  statut: "demande" | "accorde" | "refuse" | "rembourse";
  motif: string | null;
  restant_du_fcfa: number;
  en_retard: boolean;
  echeances: Echeance[];
}

export interface ProfilFinancier {
  organisation_id: string;
  nom: string;
  commune: string | null;
  kyc_verifie: boolean;
  anciennete_cooperative_ans: number | null;
  superficie_ha: number;
  nb_parcelles: number;
  filieres: string[];
  campagnes_historisees: number;
  recolte_12_mois_kg: number;
  lots_crees: number;
  contrats_de_vente: number;
  revenus_payes_fcfa: number;
  conformite: number;
  credits: { nombre: number; encours_fcfa: number; echeances_echues: number; echeances_payees_a_temps: number; en_retard: number };
  score_credit?: { valeur: number; demo: boolean; variables_influentes: { variable: string; libelle: string; contribution: number }[] };
  portees?: string[];
}

export interface Police {
  id: string;
  producteur: string;
  filiere: string;
  commune: string;
  periode_debut: string;
  periode_fin: string;
  seuil_mm: number;
  indemnite_fcfa: number;
  prime_fcfa: number;
  statut: "active" | "declenchee" | "expiree";
  pluie_cumulee_mm: number;
  declenchement: { date: string; valeur_indice: number; montant_fcfa: number } | null;
}

export interface Programme {
  code: string;
  nom: string;
  montant_fcfa: number;
  eligibilite: { criteres: Record<string, boolean>; eligible: boolean } | null;
}

export interface Subvention {
  id: string;
  programme: string;
  programme_nom: string;
  beneficiaire: string;
  montant_fcfa: number;
  statut: "demandee" | "accordee" | "versee" | "refusee";
  criteres: { criteres: Record<string, boolean>; eligible: boolean };
}

export interface TableauFinanceur {
  financeur: string;
  producteurs_consentants: ProfilFinancier[];
  credits: Credit[];
  indicateurs: {
    demandes_en_attente: number;
    credits_actifs: number;
    encours_fcfa: number;
    credits_en_retard: number;
    rembourse_fcfa: number;
    montant_accorde_fcfa: number;
  };
}

export interface SimulationValeur {
  revenu_sans: number;
  revenu_avec: number;
  gain: number;
  gain_pct: number | null;
  prix_effectif_sans: number;
  prix_effectif_avec: number;
  hypotheses: Record<string, number | string>;
  formule: string;
  avertissement: string;
}
