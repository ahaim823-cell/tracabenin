// Amélioration progressive de la vitrine (DESIGN.md, §8) : la scène 3D n'est chargée que si l'appareil en est
// capable et que l'utilisateur ne l'a pas désactivée. Sinon, la version 2D (SVG + CSS), aussi soignée, est affichée.

export const CLE_VITRINE = "tracabenin.vitrine3d"; // "non" : désactivée par l'utilisateur

export type RaisonRepli =
  | "desactivee"
  | "mouvement_reduit"
  | "economie_donnees"
  | "connexion_lente"
  | "processeur"
  | "webgl"
  | null;

interface Connexion {
  saveData?: boolean;
  effectiveType?: string;
}

/** Raison de ne PAS charger la 3D, ou null si l'appareil peut l'afficher. */
export function raisonRepli2D(): RaisonRepli {
  if (typeof window === "undefined") return "webgl";
  try {
    if (localStorage.getItem(CLE_VITRINE) === "non") return "desactivee";
  } catch {
    // stockage indisponible : on continue les autres vérifications
  }
  if (window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) return "mouvement_reduit";
  const connexion = (navigator as Navigator & { connection?: Connexion }).connection;
  if (connexion?.saveData) return "economie_donnees";
  if (connexion?.effectiveType && /(^|-)(2g|3g)$/.test(connexion.effectiveType)) return "connexion_lente";
  if ((navigator.hardwareConcurrency ?? 0) < 4) return "processeur";
  if (!webglDisponible()) return "webgl";
  return null;
}

export function webglDisponible(): boolean {
  try {
    const c = document.createElement("canvas");
    const gl = c.getContext("webgl2") ?? c.getContext("webgl");
    const ok = !!gl;
    (gl as WebGLRenderingContext | null)?.getExtension("WEBGL_lose_context")?.loseContext();
    return ok;
  } catch {
    return false;
  }
}

export function choisirVitrine3D(active: boolean): void {
  try {
    if (active) localStorage.removeItem(CLE_VITRINE);
    else localStorage.setItem(CLE_VITRINE, "non");
  } catch {
    // stockage indisponible : le choix vaut pour la page
  }
}
