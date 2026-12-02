// Service worker TraçaBénin (P6) : réception des notifications Web Push.
// Le message arrive chiffré (RFC 8291) ; le navigateur le déchiffre avant de le remettre ici.
// P7 complétera ce fichier pour le mode hors ligne (cache, file de synchronisation).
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
