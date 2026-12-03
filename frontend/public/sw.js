// Service worker TraçaBénin.
// P6 : réception des notifications Web Push (le message arrive chiffré RFC 8291 ; le navigateur le déchiffre).
// P7 : mode hors ligne (SPEC A3.6, A18.1-A18.2).
//   - Pages et fichiers de l'application : « réseau d'abord, cache ensuite ». En ligne, on sert toujours la version
//     fraîche (et on la garde) ; sans réseau, la dernière version connue. Une navigation hors ligne vers n'importe
//     quelle adresse de l'application reçoit la page d'accueil en cache (l'application est une SPA).
//   - Lectures de l'API (GET /api/v1/…) : même stratégie, dans un cache séparé effacé à la déconnexion. Les écrans
//     du producteur (parcelles, lots, tableau de bord) restent consultables en mode avion.
//   - Écritures : jamais mises en cache ici. Elles passent par la file IndexedDB de l'application
//     (src/lib/horsLigne.ts), rejouée avec une clé d'idempotence à la reconnexion.
const VERSION = "refonte-1";
const CACHE_APPLI = `tracabenin-appli-${VERSION}`;
const CACHE_API = "tracabenin-api";
const COQUILLE = [
  "/",
  "/manifest.webmanifest",
  "/icone.svg",
  "/icone-192.png",
  "/icone-512.png",
  "/polices/atkinson-400.woff2",
  "/polices/atkinson-700.woff2",
  "/polices/fraunces-600.woff2",
];

// Précache : coquille + tous les écrans de l'application listés par le build (precache.json, sans la vitrine 3D).
// Les écrans étant chargés à la demande, c'est ce qui garantit qu'ils s'ouvrent en mode avion.
async function precacher() {
  const cache = await caches.open(CACHE_APPLI);
  await cache.addAll(COQUILLE).catch(() => undefined);
  try {
    const r = await fetch("/precache.json", { cache: "no-store" });
    if (r.ok) {
      const { fichiers } = await r.json();
      await cache.addAll(fichiers);
    }
  } catch {
    // Serveur de développement : pas de manifeste (les modules sont servis à la volée)
  }
}

self.addEventListener("install", (evenement) => {
  evenement.waitUntil(precacher().then(() => self.skipWaiting()));
});

self.addEventListener("activate", (evenement) => {
  evenement.waitUntil(
    caches
      .keys()
      .then((noms) =>
        Promise.all(noms.filter((n) => n.startsWith("tracabenin-appli-") && n !== CACHE_APPLI).map((n) => caches.delete(n))),
      )
      .then(() => self.clients.claim()),
  );
});

// Requêtes laissées au navigateur : authentification, et modules du serveur de développement Vite (des centaines de
// fichiers : les intercepter ralentirait fortement l'application en développement ; le hors ligne complet après
// rechargement est assuré avec le build, dont les fichiers sont sous /assets/).
function exclue(url) {
  return (
    url.pathname.startsWith("/api/v1/auth/") ||
    url.pathname.startsWith("/@") ||
    url.pathname.startsWith("/src/") ||
    url.pathname.startsWith("/node_modules/") ||
    url.pathname.includes("hot-update") ||
    /vitrine|scene3d|ogl/i.test(url.pathname) // vitrine 3D : jamais dans le cache hors ligne
  );
}

// Copie en cache marquée par un en-tête : l'application sait qu'elle affiche des données hors ligne
async function marquer(reponse) {
  const entetes = new Headers(reponse.headers);
  entetes.set("X-Tracabenin-Cache", "1");
  return new Response(await reponse.blob(), { status: reponse.status, statusText: reponse.statusText, headers: entetes });
}

async function reseauPuisCache(requete, nomCache, repliNavigation) {
  try {
    const reponse = await fetch(requete);
    if (reponse.ok && reponse.type === "basic") {
      const copie = reponse.clone();
      caches.open(nomCache).then((cache) => cache.put(requete, copie));
    }
    return reponse;
  } catch (erreur) {
    const enCache = await caches.match(requete);
    if (enCache) return marquer(enCache);
    if (repliNavigation) {
      const accueil = await caches.match("/");
      if (accueil) return accueil;
    }
    throw erreur;
  }
}

self.addEventListener("fetch", (evenement) => {
  const requete = evenement.request;
  if (requete.method !== "GET") return;
  const url = new URL(requete.url);
  if (url.origin !== self.location.origin || exclue(url)) return;
  if (url.pathname.startsWith("/api/")) {
    evenement.respondWith(reseauPuisCache(requete, CACHE_API, false));
    return;
  }
  evenement.respondWith(reseauPuisCache(requete, CACHE_APPLI, requete.mode === "navigate"));
});
self.addEventListener("push", (evenement) => {
  let donnees = { titre: "TraçaBénin", contenu: "", lien: "/notifications" };
  try {
    donnees = { ...donnees, ...evenement.data.json() };
  } catch {
    donnees.contenu = evenement.data ? evenement.data.text() : "";
  }
  evenement.waitUntil(
    self.registration.showNotification(donnees.titre, {
      body: donnees.contenu,
      icon: "/icone.svg",
      data: { lien: donnees.lien },
      tag: donnees.id,
    }),
  );
});

self.addEventListener("notificationclick", (evenement) => {
  evenement.notification.close();
  const lien = (evenement.notification.data && evenement.notification.data.lien) || "/notifications";
  evenement.waitUntil(self.clients.openWindow(lien));
});
