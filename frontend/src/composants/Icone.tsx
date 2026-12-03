// Pictogrammes SVG en ligne (aucune dépendance, utilisables hors ligne).
// Chaque icône accompagne toujours un texte : elles aident les utilisateurs peu lettrés à repérer les actions.

const CHEMINS: Record<string, string> = {
  telephone: "M7 2h10a2 2 0 0 1 2 2v16a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2zm5 17h.01",
  cle: "M15 7a4 4 0 1 1-3.9 5H3v3h3v3h3v-3h2.1A4 4 0 0 1 15 7z",
  entrer: "M10 17l5-5-5-5M15 12H3M14 3h5a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-5",
  sortir: "M14 17l5-5-5-5M19 12H7M10 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5",
  ajouter: "M12 5v14M5 12h14",
  haut_parleur: "M11 5L6 9H2v6h4l5 4V5zM15.5 8.5a5 5 0 0 1 0 7M19 5a10 10 0 0 1 0 14",
  retour: "M15 18l-6-6 6-6",
  feuille: "M5 21c0-9 6-15 15-16-1 9-7 15-15 16zM5 21l8-8",
  bouclier: "M12 2l8 4v6c0 5-3.5 9-8 10-4.5-1-8-5-8-10V6l8-4z",
  liste: "M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01",
  utilisateur: "M20 21a8 8 0 0 0-16 0M12 13a5 5 0 1 0 0-10 5 5 0 0 0 0 10z",
  globe: "M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20zM2 12h20M12 2a15 15 0 0 1 0 20M12 2a15 15 0 0 0 0 20",
  carte: "M9 4L3 6v14l6-2 6 2 6-2V4l-6 2-6-2zM9 4v14M15 6v14",
  colis: "M21 8l-9-5-9 5v8l9 5 9-5V8zM3 8l9 5 9-5M12 13v8",
  camion: "M1 5h13v11H1zM14 9h4l3 3v4h-7M5.5 19a1.5 1.5 0 1 0 0-3 1.5 1.5 0 0 0 0 3zM17.5 19a1.5 1.5 0 1 0 0-3 1.5 1.5 0 0 0 0 3z",
  cloche: "M18 8a6 6 0 0 0-12 0c0 7-3 9-3 9h18s-3-2-3-9M13.7 21a2 2 0 0 1-3.4 0",
  entrepot: "M3 21V8l9-5 9 5v13M7 21v-8h10v8M7 17h10",
  qr: "M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h3v3h-3zM18 18h3v3h-3zM14 20h2M20 14v2",
  imprimante: "M6 9V3h12v6M6 18H4a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2M6 14h12v7H6z",
  signature: "M3 17c3-3 5-9 7-9s-1 9 2 9 3-4 5-4 2 3 4 3M3 21h18",
  appareil_photo: "M23 19a2 2 0 0 1-2 2H3a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h4l2-3h6l2 3h4a2 2 0 0 1 2 2zM12 17a4 4 0 1 0 0-8 4 4 0 0 0 0 8z",
  position: "M12 22s7-6.5 7-12a7 7 0 1 0-14 0c0 5.5 7 12 7 12zM12 12.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5z",
  chaine: "M10 13a5 5 0 0 0 7.5.5l3-3a5 5 0 0 0-7-7l-1.7 1.7M14 11a5 5 0 0 0-7.5-.5l-3 3a5 5 0 0 0 7 7l1.7-1.7",
  balance: "M12 3v18M5 21h14M5 7h14M5 7l-3 7a4 4 0 0 0 6 0L5 7zM19 7l-3 7a4 4 0 0 0 6 0l-3-7z",
  calendrier: "M3 5h18v16H3zM16 3v4M8 3v4M3 10h18",
  fusion: "M6 3v6a6 6 0 0 0 6 6h0a6 6 0 0 0 6-6V3M12 15v6",
  document: "M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8zM14 2v6h6M8 13h8M8 17h8",
  coche: "M20 6L9 17l-5-5",
  croix: "M18 6L6 18M6 6l12 12",
  etincelle: "M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9zM19 16l.8 2.2L22 19l-2.2.8L19 22l-.8-2.2L16 19l2.2-.8z",
  bulle: "M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2zM8 9h8M8 13h5",
  graphique: "M3 3v18h18M7 15l4-4 3 3 6-6",
  micro: "M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3zM19 10v2a7 7 0 0 1-14 0v-2M12 19v3",
  alerte: "M10.3 3.9L1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0zM12 9v4M12 17h.01",
  // P7
  synchro: "M21 12a9 9 0 0 1-15.5 6.2M3 12a9 9 0 0 1 15.5-6.2M21 3v6h-6M3 21v-6h6",
  hors_ligne: "M1 1l22 22M16.7 11.1A10.9 10.9 0 0 1 19 12.6M5 12.6a11 11 0 0 1 5.2-2.5M10.7 5a16 16 0 0 1 12.3 3.8M1 8.8a16 16 0 0 1 4.7-2.9M8.5 16.1a5 5 0 0 1 7 0M12 20h.01",
  telecharger: "M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4M7 10l5 5 5-5M12 15V3",
  televerser: "M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4M17 8l-5-5-5 5M12 3v12",
  // Refonte : icônes métier (trait 1,75 px, grille 24 px)
  graine: "M12 21c-4-1.5-6-5-6-9 3 0 6 2 6 6M12 21c4-1.5 6-5 6-9-3 0-6 2-6 6M12 21V9M12 9c-2.5 0-4-2-4-5 2.5 0 4 2 4 5zM12 9c2.5 0 4-2 4-5-2.5 0-4 2-4 5z",
  bateau: "M3 17l2 4h14l2-4H3zM5 17V11h14v6M8 11V7h5v4M12 3v4M2 21c2 0 2 1 4 1s2-1 4-1 2 1 4 1 2-1 4-1 2 1 4 1",
  laboratoire: "M9 3h6M10 3v6L4.5 18.5A2 2 0 0 0 6.2 21.5h11.6a2 2 0 0 0 1.7-3L14 9V3M7.5 15h9",
  certificat: "M4 4h16v12H4zM8 8h8M8 11h5M15 16l-1.5 5 2.5-1.5 2.5 1.5L17 16M16 14.5a2 2 0 1 0 0-.01",
  cadenas: "M5 11h14v10H5zM8 11V7a4 4 0 0 1 8 0v4M12 15v2",
  empreinte: "M12 3a7 7 0 0 0-7 7v2M19 10a7 7 0 0 0-3.5-6M12 7a3 3 0 0 0-3 3v3c0 3 1 6 3 8M12 10v3c0 2.5.8 5 2.5 7M15 11v2c0 1.8.4 3.6 1.2 5.2M8.5 17c.4 1.3 1 2.5 1.8 3.5",
  sceau: "M12 2l2.4 2 3.1-.4.9 3 2.6 1.8-1.2 2.9 1.2 2.9-2.6 1.8-.9 3-3.1-.4L12 20.6 9.6 18.6l-3.1.4-.9-3L3 14.2l1.2-2.9L3 8.4l2.6-1.8.9-3 3.1.4zM8.5 11.5l2.5 2.5 4.5-5",
  menu: "M4 6h16M4 12h16M4 18h16",
  maison: "M3 11l9-8 9 8M5 9.5V21h14V9.5M10 21v-6h4v6",
  soleil_theme: "M12 17a5 5 0 1 0 0-10 5 5 0 0 0 0 10zM12 1v2M12 21v2M4.2 4.2l1.4 1.4M18.4 18.4l1.4 1.4M1 12h2M21 12h2M4.2 19.8l1.4-1.4M18.4 5.6l1.4-1.4",
  lune: "M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z",
  scanner: "M3 7V5a2 2 0 0 1 2-2h2M17 3h2a2 2 0 0 1 2 2v2M21 17v2a2 2 0 0 1-2 2h-2M7 21H5a2 2 0 0 1-2-2v-2M7 12h10",
  fleche: "M5 12h14M13 6l6 6-6 6",
  verifie: "M12 2l8 3.5v6c0 5-3.4 9.3-8 10.5-4.6-1.2-8-5.5-8-10.5v-6L12 2zM8.5 12l2.5 2.5 4.5-5",
  parcelle: "M3 7l6-3 6 3 6-3v13l-6 3-6-3-6 3zM9 4v13M15 7v13M3 12l6-2 6 2 6-2",
};

export type NomIcone = keyof typeof CHEMINS;

export function Icone({ nom, taille = 24, className = "" }: { nom: NomIcone; taille?: number; className?: string }) {
  return (
    <svg
      aria-hidden="true"
      width={taille}
      height={taille}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.75}
      strokeLinecap="round"
      strokeLinejoin="round"
      className={className}
    >
      <path d={CHEMINS[nom]} />
    </svg>
  );
}
