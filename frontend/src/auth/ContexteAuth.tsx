import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { api, ecrireJetons, ErreurApi, lireJetons, type Jetons, type Utilisateur } from "../api/client";
import { viderCacheApi } from "../lib/horsLigne";

// Dernier profil connu : hors ligne (P7), l'application reste ouverte avec ce profil au lieu de déconnecter
// l'utilisateur ; les jetons ne sont effacés que si le serveur les refuse réellement.
const CLE_PROFIL = "tracabenin.profil";

function profilMemorise(): Utilisateur | null {
  const brut = localStorage.getItem(CLE_PROFIL);
  return brut ? (JSON.parse(brut) as Utilisateur) : null;
}

function memoriserProfil(u: Utilisateur | null) {
  if (u) localStorage.setItem(CLE_PROFIL, JSON.stringify(u));
  else localStorage.removeItem(CLE_PROFIL);
}

/** Profil courant : celui de l'API, ou le profil mémorisé si le réseau est coupé. */
async function lireProfil(): Promise<Utilisateur> {
  try {
    const u = await api<Utilisateur>("GET", "/moi");
    memoriserProfil(u);
    return u;
  } catch (e) {
    const memorise = profilMemorise();
    if (e instanceof ErreurApi && e.statut === 0 && memorise && lireJetons()) return memorise;
    throw e;
  }
}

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
      setUtilisateur(await lireProfil());
    } catch {
      ecrireJetons(null);
      memoriserProfil(null);
      setUtilisateur(null);
    } finally {
      setChargement(false);
    }
  }, []);

  // Au démarrage, si des jetons existent, on recharge le profil (l'état n'est modifié qu'au retour de l'API)
  useEffect(() => {
    if (!lireJetons()) return;
    let actif = true;
    lireProfil()
      .then((u) => actif && setUtilisateur(u))
      .catch(() => {
        ecrireJetons(null);
        memoriserProfil(null);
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
          memoriserProfil(null);
          await viderCacheApi().catch(() => undefined);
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

/** Variante tolérante (gabarits de page rendus hors du fournisseur, ex. tests de composants) : null sans contexte. */
export function useAuthOptionnel(): ValeurAuth | null {
  return useContext(ContexteAuth);
}
