import type { Position } from "../api/types";

// Contour STYLISÉ du Bénin [lat, lon] : tracé simplifié (≈ 40 sommets) pour un fond de carte lisible hors ligne et
// pour la vitrine. Ce n'est pas une frontière officielle (ni cadastrale) : précision de l'ordre de 5 à 15 km.
export const CONTOUR_BENIN: Position[] = [
  [6.23, 1.63], [6.27, 1.85], [6.31, 2.1], [6.35, 2.43], [6.37, 2.71], [6.7, 2.73], [7.1, 2.74], [7.5, 2.76],
  [7.9, 2.72], [8.3, 2.73], [8.75, 2.75], [9.05, 2.8], [9.1, 3.1], [9.4, 3.15], [9.8, 3.33], [10.1, 3.58],
  [10.4, 3.63], [10.7, 3.72], [11.0, 3.6], [11.35, 3.66], [11.7, 3.62], [11.86, 3.42], [12.15, 3.15],
  [12.38, 2.85], [12.25, 2.42], [11.9, 2.39], [11.65, 2.12], [11.42, 1.98], [11.47, 1.43], [11.25, 1.3],
  [11.1, 1.07], [10.98, 0.92], [10.7, 0.78], [10.4, 0.85], [10.2, 1.08], [9.83, 1.36], [9.45, 1.37],
  [9.05, 1.55], [8.4, 1.62], [7.6, 1.65], [7.0, 1.62], [6.6, 1.6],
];

export interface LieuCle {
  nom: string;
  position: Position;
  filiere: "anacarde" | "ananas" | "soja" | "karite" | "port";
}

// Zones de production de la démonstration (communes imposées par le cahier des charges) et port de sortie
export const LIEUX_CLES: LieuCle[] = [
  { nom: "Savalou", position: [7.93, 1.98], filiere: "anacarde" },
  { nom: "Parakou", position: [9.34, 2.63], filiere: "anacarde" },
  { nom: "Allada", position: [6.67, 2.15], filiere: "ananas" },
  { nom: "Kandi", position: [11.13, 2.94], filiere: "soja" },
  { nom: "Natitingou", position: [10.3, 1.38], filiere: "karite" },
  { nom: "Cotonou", position: [6.37, 2.43], filiere: "port" },
];
