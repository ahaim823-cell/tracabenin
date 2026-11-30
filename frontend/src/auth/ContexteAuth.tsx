import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { api, ecrireJetons, lireJetons, type Jetons, type Utilisateur } from "../api/client";

interface ValeurAuth {
  utilisateur: Utilisateur | null;
  chargement: boolean;
  ouvrirSession: (jetons: Jetons) => Promise<void>;
  fermerSession: () => Promise<void>;
  /** Relit le profil (après une validation KYC, un changement de rôle…). */
  recharger: () => Promise<void>;
}

const ContexteAuth = createContext<ValeurAuth | null>(null);

export function FournisseurAuth({ children }: { children: ReactNode }) {
  const [utilisateur, setUtilisateur] = useState<Utilisateur | null>(null);
  const [chargement, setChargement] = useState(() => lireJetons() !== null);

  const chargerMoi = useCallback(async () => {
    try {
      setUtilisateur(await api<Utilisateur>("GET", "/moi"));
    } catch {
      ecrireJetons(null);
      setUtilisateur(null);
    } finally {
      setChargement(false);
    }
  }, []);

  // Au démarrage, si des jetons existent, on recharge le profil (l'état n'est modifié qu'au retour de l'API)
  useEffect(() => {
    if (!lireJetons()) return;
    let actif = true;
    api<Utilisateur>("GET", "/moi")
      .then((u) => actif && setUtilisateur(u))
      .catch(() => {
        ecrireJetons(null);
        if (actif) setUtilisateur(null);
      })
      .finally(() => actif && setChargement(false));
    return () => {
      actif = false;
    };
  }, []);

  const valeur = useMemo<ValeurAuth>(
    () => ({
      utilisateur,
      chargement,
      ouvrirSession: async (jetons) => {
        ecrireJetons(jetons);
        setChargement(true);
        await chargerMoi();
      },
      recharger: chargerMoi,
      fermerSession: async () => {
        try {
          await api("POST", "/auth/logout");
        } finally {
          ecrireJetons(null);
          setUtilisateur(null);
        }
      },
    }),
    [utilisateur, chargement, chargerMoi],
  );

  return <ContexteAuth.Provider value={valeur}>{children}</ContexteAuth.Provider>;
}

export function useAuth(): ValeurAuth {
  const valeur = useContext(ContexteAuth);
  if (!valeur) throw new Error("useAuth doit être utilisé dans FournisseurAuth");
  return valeur;
}
