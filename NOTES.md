# NOTES — arbitrages de la refonte visuelle

Règle : si un choix visuel s'oppose à la performance ou au hors ligne, **la performance et le hors ligne gagnent**.
Voici les cas rencontrés et ce qui a été décidé.

## Deux couches
- **Application** (tout sauf la vitrine) : aucune dépendance 3D. Premier chargement mesuré dans PERF.md (< 300 Ko
  compressés). Les écrans sont chargés à la demande (`React.lazy`) pour tenir le budget ; pour ne pas perdre le hors
  ligne, le build produit `precache.json` (tous les morceaux de l'application) que le service worker met en cache à
  l'installation. Un écran jamais ouvert reste donc disponible en mode avion.
- **Vitrine** (page d'accueil) : son contenu est du HTML complet. La scène 3D (OGL + scène procédurale, 18,6 Ko
  compressés) est un morceau séparé, importé après le premier affichage (`requestIdleCallback`), **exclu de
  `precache.json` et refusé par le service worker** : jamais dans le cache critique hors ligne. Hors ligne, la
  vitrine affiche la version 2D (SVG + CSS), qui fait partie de l'application.

## Choix tranchés en faveur de la performance
- **Pas de post-traitement WebGL** (profondeur de champ réelle, bloom) : coûteux sur un téléphone d'entrée de gamme.
  La « profondeur de champ légère » est simulée dans le shader des points (taille et opacité selon la distance) et
  le grain est un bruit SVG en CSS au-dessus du canvas, pas une passe de rendu.
- **Points plutôt que maillages** pour la carte et le fil : un seul appel de dessin par couche, densité réglable.
  Qualité adaptative : sous 40 images/s pendant 2 s, densité divisée par ≈ 2,5 et pixel ratio ramené à 1.
- **Pixel ratio plafonné à 1,5**, rendu en pause quand l'onglet est caché, contexte WebGL libéré à la sortie de page.
- **Polices** : 3 fichiers woff2 latin (53 Ko) ; seule la police de texte normale est préchargée ; affichage
  immédiat en police système (`font-display: swap`). Pas de police d'icônes : SVG inline.
- **Traductions** : les 4 langues restent dans le morceau principal (anglais ≈ 17 Ko compressés) : charger une langue
  à la demande casserait le changement de langue hors ligne. Coût accepté, budget tenu.
- **Carte** : fond stylisé du Bénin dessiné en local (polygone simplifié) sous les tuiles OpenStreetMap : sans réseau,
  la carte reste lisible au lieu d'un rectangle gris. Le contour est **stylisé** (précision 5-15 km), pas une
  frontière officielle.
- **Vue 3D inclinable de la carte des parcelles** (option du cahier des charges) : non faite. Elle aurait ajouté une
  seconde scène lourde à un écran métier ; le jumeau numérique 2D (Leaflet) suffit à l'usage.
- **Inclinaison du téléphone** : écoutée seulement là où le navigateur la fournit sans demande d'autorisation
  (Android). Sur iOS, la demande d'autorisation exigerait une fenêtre supplémentaire : la souris / le toucher suffisent.

## Accessibilité
- `prefers-reduced-motion` : pas de 3D, version 2D figée (fil entièrement dessiné), aucune animation CSS.
- La scène est `aria-hidden` : tout le récit existe en HTML (titres, textes, étapes, chiffres).
- Bouton « Désactiver les animations 3D » fixe, toujours visible quand l'appareil peut afficher la 3D ; le choix est
  mémorisé.

## Honnêteté
- Les chiffres de la vitrine viennent de `GET /api/v1/public/statistiques` (comptes en base) ; la mention
  « Données de démonstration » s'affiche quand la base contient le seed.
- Texte de la blockchain : « garantit que l'historique n'a pas été modifié depuis son enregistrement ; ne garantit
  pas, à elle seule, que chaque saisie était exacte » (page de scan et vitrine).
- La vitrine explique la règle du score (0-100, label à 80) et la légende des grades sans afficher de valeur inventée.
