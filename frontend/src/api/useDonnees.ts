import { useCallback, useEffect, useState } from "react";
import { api } from "./client";

interface Etat<T> {
  chemin: string | null;
  version: number;
  donnees?: T;
  erreur?: unknown;
}

/**
 * Charge une ressource de l'API. L'état n'est modifié qu'au retour de la requête (pas de setState synchrone
 * dans l'effet). `recharger()` relance la requête en gardant l'affichage précédent pendant le chargement.
 */
export function useDonnees<T>(chemin: string | null) {
  const [version, setVersion] = useState(0);
  const [etat, setEtat] = useState<Etat<T>>({ chemin: null, version: -1 });

  useEffect(() => {
    if (!chemin) return;
    let actif = true;
    api<T>("GET", chemin)
      .then((donnees) => actif && setEtat({ chemin, version, donnees }))
      .catch((erreur: unknown) => actif && setEtat({ chemin, version, erreur }));
    return () => {
      actif = false;
    };
  }, [chemin, version]);

  const recharger = useCallback(() => setVersion((v) => v + 1), []);
  const memeChemin = etat.chemin === chemin;
  return {
    donnees: memeChemin ? etat.donnees : undefined,
    erreur: memeChemin ? etat.erreur : undefined,
    chargement: chemin !== null && (!memeChemin || etat.version !== version),
    recharger,
  };
}
