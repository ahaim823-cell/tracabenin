// Saisie vocale (SPEC A3.7) : la reconnaissance vocale du navigateur rend en général les nombres en chiffres
// (« 250 kilos »), mais parfois en toutes lettres (« deux cent cinquante kilos »). On extrait le nombre dans les deux
// cas. Règles du français : cent et mille multiplient, « quatre-vingt », « soixante-dix », virgule décimale.

const UNITES: Record<string, number> = {
  zero: 0, zéro: 0, un: 1, une: 1, deux: 2, trois: 3, quatre: 4, cinq: 5, six: 6, sept: 7, huit: 8, neuf: 9,
  dix: 10, onze: 11, douze: 12, treize: 13, quatorze: 14, quinze: 15, seize: 16,
  vingt: 20, vingts: 20, trente: 30, quarante: 40, cinquante: 50, soixante: 60,
}; // prettier-ignore

/** Nombre écrit en lettres → valeur (null si un mot n'est pas un nombre). */
export function lettresEnNombre(texte: string): number | null {
  const mots = texte
    .toLowerCase()
    .replace(/-/g, " ")
    .replace(/\bet\b/g, " ")
    .split(/\s+/)
    .filter(Boolean);
  if (mots.length === 0) return null;
  let total = 0;
  let courant = 0;
  for (let i = 0; i < mots.length; i++) {
    const m = mots[i];
    if (m === "cent" || m === "cents") {
      courant = (courant || 1) * 100;
    } else if (m === "mille") {
      total += (courant || 1) * 1000;
      courant = 0;
    } else if (m === "quatre" && (mots[i + 1] === "vingt" || mots[i + 1] === "vingts")) {
      courant += 80;
      i++;
    } else if (m in UNITES) {
      courant += UNITES[m];
    } else {
      return null;
    }
  }
  return total + courant;
}

/** Extrait une quantité d'une phrase dictée : « 250 kilos », « 1 250,5 kg », « deux cent cinquante kilos ». */
export function quantiteDictee(phrase: string): number | null {
  const propre = phrase.toLowerCase().replace(/[\u202f\u00a0]/g, " ");
  // Chiffres (espaces des milliers et virgule décimale à la française)
  const chiffres = propre.match(/\d[\d ]*(?:[.,]\d+)?/);
  if (chiffres) {
    const valeur = Number(chiffres[0].replace(/ /g, "").replace(",", "."));
    return Number.isFinite(valeur) ? valeur : null;
  }
  // Lettres : on retire les unités et mots de liaison courants
  const sansUnite = propre
    .replace(/\b(kilos?|kilogrammes?|kg|tonnes?|de|d'|environ|à peu près)\b/g, " ")
    .replace(/[.,!?]/g, " ")
    .trim();
  let valeur = lettresEnNombre(sansUnite);
  if (valeur !== null && /\btonnes?\b/.test(propre)) valeur *= 1000;
  return valeur;
}
