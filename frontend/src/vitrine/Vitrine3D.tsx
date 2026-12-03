import { useEffect, useRef } from "react";
import { Scene3D } from "./Scene3D";

/**
 * Fond 3D de la vitrine (chargé dynamiquement après le premier affichage). Le récit suit le défilement de la page
 * (0 → 1). En cas d'échec WebGL (création impossible, contexte perdu), `surEchec` bascule vers la 2D.
 * Les images/s sont exposées dans `window.__tracabeninIps` (mesures de PERF.md).
 */
export default function Vitrine3D({
  surEchec,
  surImagesParSeconde,
}: {
  surEchec: () => void;
  surImagesParSeconde?: (ips: number) => void;
}) {
  const conteneur = useRef<HTMLDivElement>(null);
  const scene = useRef<Scene3D | null>(null);
  const rappels = useRef({ surEchec, surImagesParSeconde });

  useEffect(() => {
    rappels.current = { surEchec, surImagesParSeconde };
  }, [surEchec, surImagesParSeconde]);

  useEffect(() => {
    if (!conteneur.current) return;
    try {
      scene.current = new Scene3D(conteneur.current, {
        surEchec: () => rappels.current.surEchec(),
        surImagesParSeconde: (ips) => {
          (window as Window & { __tracabeninIps?: number[] }).__tracabeninIps = [
            ...((window as Window & { __tracabeninIps?: number[] }).__tracabeninIps ?? []),
            ips,
          ].slice(-30);
          rappels.current.surImagesParSeconde?.(ips);
        },
      });
      // Crochet de mesure / capture (scripts/captures.mjs, PERF.md) : pause et reprise du rendu
      (window as Window & { __tracabeninScene?: Scene3D }).__tracabeninScene = scene.current;
    } catch {
      rappels.current.surEchec();
    }
    const surDefilement = () => {
      const max = document.documentElement.scrollHeight - innerHeight;
      scene.current?.definirDefilement(max > 0 ? scrollY / max : 0);
    };
    surDefilement();
    addEventListener("scroll", surDefilement, { passive: true });
    return () => {
      removeEventListener("scroll", surDefilement);
      scene.current?.detruire();
      scene.current = null;
    };
  }, []);

  return <div ref={conteneur} className="h-full w-full" data-testid="scene-3d" />;
}
