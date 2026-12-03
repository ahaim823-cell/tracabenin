import { useEffect, useState } from "react";

// Largeur d'écran lue en JavaScript (matchMedia) : la navigation latérale (bureau) et la barre d'onglets (mobile)
// ne sont rendues que sur la largeur qui les montre. Sans matchMedia (tests jsdom), aucune des deux n'est rendue.
export function useMedia(requete: string): boolean {
  const [ok, setOk] = useState(() => typeof window !== "undefined" && !!window.matchMedia?.(requete).matches);
  useEffect(() => {
    const m = window.matchMedia?.(requete);
    if (!m) return;
    const maj = () => setOk(m.matches);
    m.addEventListener?.("change", maj);
    return () => m.removeEventListener?.("change", maj);
  }, [requete]);
  return ok;
}

export const BUREAU = "(min-width: 1024px)";
export const MOBILE = "(max-width: 1023.98px)";

/** Thème clair / sombre : choix mémorisé (sinon préférence du système, appliquée par index.html). */
export function basculerTheme(): "clair" | "sombre" {
  const sombre = document.documentElement.dataset.theme !== "sombre";
  if (sombre) document.documentElement.dataset.theme = "sombre";
  else delete document.documentElement.dataset.theme;
  try {
    localStorage.setItem("tracabenin.theme", sombre ? "sombre" : "clair");
  } catch {
    // stockage indisponible : le choix vaut pour la session
  }
  return sombre ? "sombre" : "clair";
}
