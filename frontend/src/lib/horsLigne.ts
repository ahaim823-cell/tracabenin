// Mode hors ligne (SPEC A3.6, A18.2) : les saisies faites sans réseau sont rangées dans une file IndexedDB, puis
// rejouées dans l'ordre à la reconnexion. Chaque saisie reçoit une clé d'idempotence au moment où elle est faite :
// si une requête est rejouée deux fois (réponse perdue, deux onglets, double clic sur « Synchroniser »), le serveur
// renvoie la réponse mémorisée au lieu de recréer la récolte ou le lot. Aucun doublon possible.

import { api, ErreurApi } from "../api/client";

const BASE = "tracabenin";
const MAGASIN = "file_synchro";

export interface SaisieEnAttente {
  cle: string; // clé d'idempotence (UUID), aussi clé primaire de la file
  methode: string;
  chemin: string;
  corps: unknown;
  libelle: string; // texte lisible : « Récolte de 250 kg (Parcelle A) »
  creee_le: string;
  erreur?: string; // refus définitif du serveur (ex. quantité supérieure à la récolte) : à revoir par l'utilisateur
}

export interface ResultatSynchro {
  envoyees: number;
  rejetees: number;
  restantes: number;
}

type Ecouteur = (file: SaisieEnAttente[]) => void;
const ecouteurs = new Set<Ecouteur>();

function ouvrir(): Promise<IDBDatabase> {
  return new Promise((resoudre, rejeter) => {
    const requete = indexedDB.open(BASE, 1);
    requete.onupgradeneeded = () => {
      if (!requete.result.objectStoreNames.contains(MAGASIN)) {
        requete.result.createObjectStore(MAGASIN, { keyPath: "cle" });
      }
    };
    requete.onsuccess = () => resoudre(requete.result);
    requete.onerror = () => rejeter(requete.error);
  });
}

async function transaction<T>(mode: IDBTransactionMode, action: (m: IDBObjectStore) => IDBRequest<T>): Promise<T> {
  const base = await ouvrir();
  return new Promise<T>((resoudre, rejeter) => {
    const tx = base.transaction(MAGASIN, mode);
    const requete = action(tx.objectStore(MAGASIN));
    tx.oncomplete = () => {
      base.close();
      resoudre(requete.result);
    };
    tx.onerror = () => {
      base.close();
      rejeter(tx.error);
    };
  });
}

/** File complète, dans l'ordre de saisie. */
export async function lireFile(): Promise<SaisieEnAttente[]> {
  const tout = await transaction<SaisieEnAttente[]>("readonly", (m) => m.getAll() as IDBRequest<SaisieEnAttente[]>);
  return tout.sort((a, b) => a.creee_le.localeCompare(b.creee_le));
}

async function prevenir() {
  const file = await lireFile();
  ecouteurs.forEach((e) => e(file));
}

export function ecouterFile(e: Ecouteur): () => void {
  ecouteurs.add(e);
  void lireFile().then(e);
  return () => ecouteurs.delete(e);
}

export async function ajouterALaFile(saisie: Omit<SaisieEnAttente, "creee_le">): Promise<void> {
  await transaction("readwrite", (m) => m.put({ ...saisie, creee_le: new Date().toISOString() }));
  await prevenir();
}

export async function retirerDeLaFile(cle: string): Promise<void> {
  await transaction("readwrite", (m) => m.delete(cle));
  await prevenir();
}

export function nouvelleCle(): string {
  return crypto.randomUUID ? crypto.randomUUID() : `${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

/**
 * Écriture « à tout prix » : envoyée tout de suite si le réseau répond, sinon mise en file.
 * Renvoie la réponse du serveur, ou `null` si la saisie attend la reconnexion.
 */
export async function ecrireOuMettreEnFile<T>(
  methode: string,
  chemin: string,
  corps: unknown,
  libelle: string,
): Promise<T | null> {
  // On essaie toujours le réseau (navigator.onLine n'est pas fiable, voir etatReseau.ts)
  const cle = nouvelleCle();
  try {
    return await api<T>(methode, chemin, corps, { idempotence: cle });
  } catch (e) {
    // Statut 0 : pas de réseau (ou serveur injoignable). La même clé servira au rejeu : si la requête était
    // en fait arrivée, le serveur renverra simplement sa réponse mémorisée.
    if (e instanceof ErreurApi && e.statut === 0) {
      await ajouterALaFile({ cle, methode, chemin, corps, libelle });
      return null;
    }
    throw e;
  }
}

let enCours: Promise<ResultatSynchro> | null = null;

/** Rejoue la file dans l'ordre ; s'arrête au premier échec réseau (on réessaiera plus tard). */
export function synchroniser(): Promise<ResultatSynchro> {
  enCours ??= (async () => {
    let envoyees = 0;
    let rejetees = 0;
    for (const saisie of await lireFile()) {
      if (saisie.erreur) continue;
      try {
        await api(saisie.methode, saisie.chemin, saisie.corps, { idempotence: saisie.cle });
        await retirerDeLaFile(saisie.cle);
        envoyees++;
      } catch (e) {
        if (e instanceof ErreurApi && e.statut === 0) break;
        if (e instanceof ErreurApi && e.statut === 401) break; // session expirée : reconnexion d'abord
        // Refus métier définitif : la saisie reste visible avec le motif, l'utilisateur décide
        await transaction("readwrite", (m) => m.put({ ...saisie, erreur: (e as Error).message }));
        rejetees++;
      }
    }
    await prevenir();
    const restantes = (await lireFile()).length;
    return { envoyees, rejetees, restantes };
  })().finally(() => {
    enCours = null;
  });
  return enCours;
}

/**
 * Synchronisation automatique : au démarrage, à l'événement « online » du navigateur, puis toutes les 20 s tant que
 * la file n'est pas vide (l'événement « online » n'arrive pas toujours : voir etatReseau.ts). Une tentative sans
 * réseau échoue sans effet et la saisie reste en file.
 */
export function demarrerSynchroAutomatique(
  surResultat?: (r: ResultatSynchro) => void,
  intervalleMs = 20_000,
): () => void {
  // Le résultat n'est remonté que s'il s'est passé quelque chose (saisies envoyées ou refusées)
  const tenter = () =>
    void lireFile()
      .then((file) => (file.some((s) => !s.erreur) ? synchroniser() : undefined))
      .then((r) => r && (r.envoyees > 0 || r.rejetees > 0) && surResultat?.(r))
      .catch(() => undefined);
  window.addEventListener("online", tenter);
  const minuterie = window.setInterval(tenter, intervalleMs);
  tenter();
  return () => {
    window.removeEventListener("online", tenter);
    window.clearInterval(minuterie);
  };
}

/** À la déconnexion : les réponses d'API mises en cache par le service worker sont effacées (appareil partagé). */
export async function viderCacheApi(): Promise<void> {
  if (typeof caches !== "undefined") await caches.delete("tracabenin-api");
}
