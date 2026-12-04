# PERF — mesures de la refonte (04/12/2026)

Conditions : build de production servi par `vite preview` (comme nginx en Docker), API locale, machine de
développement **lente et partagée** (Intel UHD 620 ; indice de performance Lighthouse `benchmarkIndex` ≈ 90-135,
quand un poste courant dépasse 1 000 ; processeur souvent à 100 % à cause d'autres programmes). Scripts :
`frontend/scripts/mesures.mjs` (poids, images/s), Lighthouse 12 en local (`npx lighthouse`, mobile).

## 1. Poids du premier chargement (application) — objectif < 300 Ko compressés

Octets réellement transférés (compressés), service worker désactivé, réponses JSON de l'API exclues :

| Page | JS | CSS | Polices | HTML | **Total** |
|---|---|---|---|---|---|
| `/` (accueil, avant le chargement différé de la 3D) | 151,5 Ko | 10,6 Ko | 17,1 Ko | 0,9 Ko | **180 Ko** |
| `/connexion` | 151,5 Ko | 10,6 Ko | 52,5 Ko | 0,9 Ko | **216 Ko** |

Avant la refonte, le JavaScript seul pesait 243 Ko compressés (un seul fichier). Les écrans sont désormais chargés
à la demande (49 morceaux, tous précachés par le service worker pour le hors ligne). Le morceau principal est
surtout React DOM et React Router (socle de l'application).

## 2. Vitrine différée — objectif < 250 Ko compressés

| Élément | Poids |
|---|---|
| `Vitrine3D-*.js` (OGL + scène procédurale, aucun modèle ni texture) | **18,7 Ko** compressés |

Chargée après le premier affichage (`requestIdleCallback`), seulement si l'appareil le permet ; jamais dans
`precache.json` ni dans le cache du service worker (vérifié par le test `refonte-vitrine.spec.ts` hors ligne).

## 3. Images par seconde de la scène 3D

Défilement continu de 10 s, 1440 × 900, Chromium sans interface, 3 premières secondes (échauffement) ignorées :

| Rendu | Processeur graphique | Images/s moyennes | Minimum | Qualité finale |
|---|---|---|---|---|
| GPU (ANGLE Direct3D 11) | Intel UHD Graphics 620 (portable, intégré) | **56,9** | 55 | haute |
| Logiciel (SwiftShader, sans GPU) | — | 6,4 | 3 | basse (bascule automatique) |

- Une première version atteignait 38 i/s (minimum 19) : le flou d'arrière-plan (`backdrop-filter`) des cartes posées
  sur le canvas était recalculé à chaque image. Supprimé sur la vitrine (fonds pleins) → 54,7 puis 56,9 i/s. Le
  rendu est plafonné par la synchronisation verticale (60 Hz).
- La qualité adaptative est vérifiée : sous 40 i/s pendant 2 s, la densité de points baisse et le pixel ratio passe
  à 1 (cas du rendu logiciel). Le premier passage la déclenchait à tort pendant la compilation des shaders : 3 s
  d'échauffement ont été ajoutées.
- **Non mesuré** : un vrai téléphone Android d'entrée de gamme (aucun appareil disponible). Sur ces appareils, la
  3D n'est chargée qu'avec ≥ 4 cœurs, sans économie de données ni connexion 2G/3G ; sinon, version 2D.

## 4. Lighthouse mobile (simulation Moto G, réseau 4G lent, processeur ralenti ×4)

| Page | Performance | Accessibilité | Bonnes pratiques | FCP / LCP | TBT | CLS |
|---|---|---|---|---|---|---|
| `/` (vitrine, 3D active) | 60 | **100** | **100** | 0,8 s / 0,8 s | 21 330 ms | 0 |
| `/connexion` (application) | 60-65 | **100** | **100** | 0,8-1,5 s | 3 930-4 180 ms | 0 |
| `/verifier` (application) | 62-67 | **100** | **100** | 0,8 s | 3 940-6 800 ms | 0,012 |

- **Accessibilité ≥ 95 : atteint (100 partout).**
- **Performance ≥ 90 pour l'application : NON atteint (60-67).** Le premier affichage est rapide (LCP 0,8 s), mais
  le « temps de blocage total » (TBT) est élevé : c'est l'exécution de React multipliée par le ralentissement ×4 de
  Lighthouse **sur une machine dont l'indice est ≈ 100** (Lighthouse prévient que ses scores ne sont pas fiables
  sous ≈ 300). Mesure directe sans ralentissement dans Chromium : premier affichage à **1,1-1,6 s** (`/connexion`,
  `/`). À refaire sur un poste normal avant de conclure ; si le TBT reste élevé, pistes : Preact à la place de React
  DOM (≈ −35 Ko), traductions anglaises chargées à la demande.
- Sur la vitrine, le TBT élevé vient de la boucle de rendu 3D pendant la mesure (la 3D est chargée car Chromium de
  test a WebGL) ; le contenu est affiché avant (LCP 0,8 s).

## 5. Hors ligne

- Application : tous les écrans précachés (`precache.json`, 49 fichiers) ; saisie hors ligne et synchronisation
  inchangées (parcours `p7-hors-ligne-ussd.spec.ts`).
- Vitrine : hors ligne, l'accueil se recharge depuis le cache et retombe en 2D sans erreur (la scène n'est pas en
  cache, son import échoue proprement) — parcours `refonte-vitrine.spec.ts`.
