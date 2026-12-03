// État du réseau déduit des requêtes réelles (P7). `navigator.onLine` n'est pas fiable : il vaut `false` quand
// l'appareil n'a pas d'accès Internet alors que le serveur reste joignable (réseau local d'une coopérative), et
// certains navigateurs ne le mettent jamais à jour. On considère donc l'application hors ligne quand une requête
// échoue faute de réseau, ou quand le service worker répond avec une copie en cache ; en ligne dès qu'une requête
// aboutit auprès du serveur.

type Ecouteur = (enLigne: boolean) => void;
const ecouteurs = new Set<Ecouteur>();
let enLigne = true;

export function estEnLigne(): boolean {
  return enLigne;
}

export function signalerReseau(ok: boolean): void {
  if (ok === enLigne) return;
  enLigne = ok;
  ecouteurs.forEach((e) => e(ok));
}

export function ecouterReseau(e: Ecouteur): () => void {
  ecouteurs.add(e);
  return () => ecouteurs.delete(e);
}

/** En-tête ajouté par le service worker quand la réponse vient du cache (réseau indisponible). */
export const ENTETE_CACHE = "X-Tracabenin-Cache";
