// Client HTTP minimal pour l'API TraçaBénin : jetons en localStorage, renouvellement automatique.

const PREFIXE = "/api/v1";
const CLE_JETONS = "tracabenin.jetons";

export interface Jetons {
  jeton_acces: string;
  jeton_refresh: string;
  expire_dans_s: number;
}

export interface Organisation {
  id: string;
  type_acteur: string;
  nom: string;
  commune: string | null;
  departement: string | null;
  kyc_statut: string;
  did: string | null;
}

export interface Utilisateur {
  id: string;
  nom: string;
  telephone: string;
  langue: string;
  roles: string[];
  organisation: Organisation | null;
  actif: boolean;
}

/** Erreur renvoyée par l'API au format {code, message, details}. */
export class ErreurApi extends Error {
  statut: number;
  code: string;
  details: Record<string, unknown>;
  constructor(statut: number, code: string, message: string, details: Record<string, unknown> = {}) {
    super(message);
    this.statut = statut;
    this.code = code;
    this.details = details;
  }
}

export function lireJetons(): Jetons | null {
  const brut = localStorage.getItem(CLE_JETONS);
  return brut ? (JSON.parse(brut) as Jetons) : null;
}

export function ecrireJetons(jetons: Jetons | null) {
  if (jetons) localStorage.setItem(CLE_JETONS, JSON.stringify(jetons));
  else localStorage.removeItem(CLE_JETONS);
}

async function envoyer(methode: string, chemin: string, corps?: unknown, jeton?: string): Promise<Response> {
  const entetes: Record<string, string> = { "Content-Type": "application/json" };
  if (jeton) entetes.Authorization = `Bearer ${jeton}`;
  try {
    return await fetch(PREFIXE + chemin, {
      method: methode,
      headers: entetes,
      body: corps === undefined ? undefined : JSON.stringify(corps),
    });
  } catch {
    throw new ErreurApi(0, "reseau", "Pas de connexion au serveur");
  }
}

async function lireReponse<T>(r: Response): Promise<T> {
  if (r.status === 204) return undefined as T;
  const donnees = await r.json().catch(() => ({}));
  if (!r.ok) {
    throw new ErreurApi(r.status, donnees.code ?? `http_${r.status}`, donnees.message ?? r.statusText, donnees.details);
  }
  return donnees as T;
}

let renouvellement: Promise<boolean> | null = null;

/** Échange le refresh contre de nouveaux jetons ; un seul appel à la fois. */
async function renouveler(): Promise<boolean> {
  const jetons = lireJetons();
  if (!jetons) return false;
  renouvellement ??= (async () => {
    const r = await envoyer("POST", "/auth/refresh", { jeton_refresh: jetons.jeton_refresh });
    if (!r.ok) {
      ecrireJetons(null);
      return false;
    }
    ecrireJetons(await r.json());
    return true;
  })().finally(() => {
    renouvellement = null;
  });
  return renouvellement;
}

export async function api<T>(methode: string, chemin: string, corps?: unknown): Promise<T> {
  let r = await envoyer(methode, chemin, corps, lireJetons()?.jeton_acces);
  if (r.status === 401 && lireJetons() && (await renouveler())) {
    r = await envoyer(methode, chemin, corps, lireJetons()?.jeton_acces);
  }
  return lireReponse<T>(r);
}

/** Requête qui renvoie un fichier (QR, PDF, photo) : le jeton est envoyé, le résultat est un Blob. */
export async function apiBinaire(chemin: string): Promise<Blob> {
  const appeler = () => {
    const jeton = lireJetons()?.jeton_acces;
    return fetch(PREFIXE + chemin, { headers: jeton ? { Authorization: `Bearer ${jeton}` } : {} }).catch(() => {
      throw new ErreurApi(0, "reseau", "Pas de connexion au serveur");
    });
  };
  let r = await appeler();
  if (r.status === 401 && lireJetons() && (await renouveler())) r = await appeler();
  if (!r.ok) await lireReponse(r);
  return r.blob();
}

/** Envoi multipart (fichiers : pièces KYC, photos). */
export async function apiFormulaire<T>(chemin: string, formulaire: FormData): Promise<T> {
  const appeler = () => {
    const jeton = lireJetons()?.jeton_acces;
    return fetch(PREFIXE + chemin, {
      method: "POST",
      headers: jeton ? { Authorization: `Bearer ${jeton}` } : {},
      body: formulaire,
    }).catch(() => {
      throw new ErreurApi(0, "reseau", "Pas de connexion au serveur");
    });
  };
  let r = await appeler();
  if (r.status === 401 && lireJetons() && (await renouveler())) r = await appeler();
  return lireReponse<T>(r);
}
