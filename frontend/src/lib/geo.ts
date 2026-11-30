// Géométrie côté navigateur : aperçu de la superficie avant envoi (la valeur de référence est calculée par PostGIS).
import type { Position } from "../api/types";

/** Ferme l'anneau d'une « marche » GPS : retire les doublons consécutifs et répète le premier point. */
export function fermerPolygone(points: Position[]): Position[] {
  const distincts: Position[] = [];
  for (const p of points) {
    const dernier = distincts[distincts.length - 1];
    if (!dernier || dernier[0] !== p[0] || dernier[1] !== p[1]) distincts.push(p);
  }
  if (distincts.length > 1) {
    const premier = distincts[0];
    const fin = distincts[distincts.length - 1];
    if (premier[0] === fin[0] && premier[1] === fin[1]) distincts.pop();
  }
  if (distincts.length < 3) throw new Error("Il faut au moins 3 points distincts");
  return [...distincts, distincts[0]];
}

/**
 * Superficie (ha) : projection équivalente locale x = R·λ·cos(φ_moyen), y = R·φ, puis formule du lacet.
 * Même méthode que backend/app/services/regles.py (superficie_ha_approx).
 */
export function superficieHa(points: Position[]): number {
  const anneau = fermerPolygone(points);
  const R = 6_371_000;
  const rad = Math.PI / 180;
  const phiMoy = (anneau.slice(0, -1).reduce((s, p) => s + p[0], 0) / (anneau.length - 1)) * rad;
  const xy = anneau.map(([lat, lon]) => [R * lon * rad * Math.cos(phiMoy), R * lat * rad]);
  let double = 0;
  for (let i = 0; i < xy.length - 1; i++) double += xy[i][0] * xy[i + 1][1] - xy[i + 1][0] * xy[i][1];
  return Math.abs(double) / 2 / 10_000;
}

/** Distance haversine (km) entre deux positions (formule 2 de docs/FORMULES.md). */
export function distanceKm(a: Position, b: Position): number {
  const rad = Math.PI / 180;
  const dPhi = (b[0] - a[0]) * rad;
  const dLambda = (b[1] - a[1]) * rad;
  const h = Math.sin(dPhi / 2) ** 2 + Math.cos(a[0] * rad) * Math.cos(b[0] * rad) * Math.sin(dLambda / 2) ** 2;
  return 2 * 6371 * Math.asin(Math.min(1, Math.sqrt(h)));
}

/** Contour (lat, lon) d'une géométrie GeoJSON Polygon. */
export function anneauGeojson(g: { coordinates: number[][][] }): Position[] {
  return g.coordinates[0].map(([lon, lat]) => [lat, lon] as Position);
}

/** Couleur d'affichage d'une filière (mêmes teintes que le design system). */
export const COULEUR_FILIERE: Record<string, string> = {
  anacarde: "#c8621b",
  ananas: "#d9a400",
  soja: "#5a8f29",
  karite: "#7a5230",
};
