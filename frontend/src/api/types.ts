// Types des objets métier renvoyés par l'API (phase P1).

export type Position = [number, number]; // [lat, lon]

export interface Exploitation {
  id: string;
  organisation_id: string;
  nom: string;
  commune: string | null;
  superficie_ha: number | null;
  superficie_mesuree_ha: number;
  nb_parcelles: number;
  varietes: string[];
}

export interface GeoPolygone {
  type: "Polygon";
  coordinates: number[][][];
}

export interface Parcelle {
  id: string;
  exploitation_id: string;
  organisation_id: string;
  nom: string;
  filiere: string;
  varietes: string[];
  superficie_ha: number;
  commune: string | null;
  statut_foncier: string | null;
  mode: "conventionnel" | "conversion_bio" | "bio";
  date_conversion: string | null;
  methode_saisie: string;
  geojson: GeoPolygone | null;
}

export interface Intrant {
  id: string;
  nom: string;
  categorie: string;
  dose: number;
  unite: string;
  fournisseur: string | null;
  delai_avant_recolte_j: number | null;
  date: string | null;
  date_recolte_autorisee: string | null;
}

export interface Activite {
  id: string;
  type: string;
  date: string;
  details: Record<string, unknown>;
  canal: string;
  intrants: Intrant[];
  a_venir: boolean;
}

export interface Recolte {
  id: string;
  date: string;
  quantite_kg: number;
  rendement_estime: number | null;
  avertissements: string[];
}

export interface Lot {
  id: string;
  code: string;
  filiere: string;
  quantite_kg_initiale: number;
  quantite_kg_courante: number;
  statut: string;
  etape_courante: string | null;
  detenteur_org_id: string;
  proprietaire_org_id: string;
  detenteur_nom: string | null;
  proprietaire_nom: string | null;
  date_peremption: string | null;
  grade: string | null;
  hash_courant: string;
  url_scan: string;
  cree_le: string;
}

export interface Evenement {
  id: string;
  sequence: number;
  type: string;
  horodatage: string;
  acteur_nom: string | null;
  lieu: Position | null;
  point_controle: string | null;
  donnees: Record<string, unknown>;
  quantite_entree_kg: number | null;
  quantite_sortie_kg: number | null;
  hash_precedent: string;
  hash: string;
  signatures: Record<string, unknown>;
  ancre: boolean;
}

export interface Bilan {
  somme_entrees_kg: number;
  somme_sorties_kg: number;
  ecart: number;
  perte_normale_pf: number;
  seuil_tau: number;
  anomalie: boolean;
  sorties_superieures_aux_entrees: boolean;
  etapes: { sequence: number; type: string; entree_kg: number; sortie_kg: number; perte_kg: number }[];
  formule: string;
}

export interface Origine {
  parcelles: { parcelle_id: string; parcelle: string; commune: string | null; quantite_kg: number; via_lot: string }[];
  parents: { lot: string; type: string; quantite_kg: number }[];
  enfants: { lot: string; type: string; quantite_kg: number }[];
}

export interface Integrite {
  integre: boolean;
  nb_evenements: number;
  hash_courant: string;
  hash_recalcule: string;
}

export interface Transfert {
  id: string;
  lot_code: string;
  de_nom: string;
  vers_nom: string;
  de_org_id: string;
  vers_org_id: string;
  type: "propriete" | "garde";
  statut: string;
  signature_cedant: string | null;
  signature_cessionnaire: string | null;
  cree_le: string;
}

export interface Transport {
  id: string;
  lot_id: string;
  lot_code: string;
  vehicule: string;
  chauffeur: string;
  origine: string | null;
  destination: string | null;
  statut: string;
  depart_le: string | null;
  arrivee_le: string | null;
  itineraire: Position[];
  preuve_livraison: Record<string, unknown> | null;
}

export interface TransportDetail extends Transport {
  trace: { horodatage: string; position: Position; distance_km: number; simule: boolean }[];
  mesures: { type: string; valeur: number; horodatage: string; simule: boolean }[];
  alertes: { id: string; type: string; message: string; gravite: string }[];
}

export interface AlerteMetier {
  id: string;
  type: string;
  gravite: "faible" | "moyenne" | "haute";
  message: string;
  lot_id: string | null;
  statut: string;
  cree_le: string;
}

export interface Entrepot {
  id: string;
  nom: string;
  commune: string | null;
  capacite_kg: number | null;
  stock_kg: number;
}

export interface OrganisationAnnuaire {
  id: string;
  nom: string;
  type_acteur: string;
  commune: string | null;
}

export interface PointControle {
  id: string;
  nom: string;
  type: string;
  position: Position;
}

export interface FiliereConfig {
  code: string;
  nom_i18n: Record<string, string>;
  etapes: string[];
}

export interface KycDocument {
  id: string;
  organisation_id: string;
  organisation_nom: string | null;
  type: string;
  fichier_id: string;
  statut: string;
  motif: string | null;
  cree_le: string;
}

export interface Adhesion {
  id: string;
  producteur_nom: string;
  cooperative_nom: string;
  producteur_org_id: string;
  cooperative_id: string;
  date_debut: string;
  date_fin: string | null;
}
