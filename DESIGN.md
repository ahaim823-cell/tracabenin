# DESIGN — TraçaBénin

Document de référence de la refonte visuelle. Toute nouvelle page s'y conforme. Les captures de référence sont dans
`captures/avant/` (état de P7) et `captures/apres/` (après refonte), prises par `frontend/scripts/captures.mjs`
(360 × 800 et 1440 × 900, Chromium, WebGL logiciel SwiftShader).

## 1. Critique de l'existant (captures/avant, 03/12/2026)

Franchement : l'application *marche*, mais elle a l'air d'un prototype d'atelier, pas d'un produit.

**Accueil** (`01-accueil-*`)
- Aucune proposition de valeur : on lit « TraçaBénin » et un slogan, mais rien ne dit quel problème est résolu ni pour qui.
- Six boutons empilés de même poids : rien ne guide le regard. Trois sont des liens soulignés en vert qui ressemblent à du texte.
- Les quatre filières sont de gros pavés de couleurs saturées (orange, jaune, vert, brun) sans signification ni lien.
- Sur ordinateur : une colonne de téléphone de 480 px au milieu d'un écran de 1440 px, 70 % de vide.
- Aucun chiffre, aucune preuve, aucune image du concept (le « fil de confiance »).

**Gabarit général** (`10-tableau-*`, `20-*` à `31-*`)
- En-tête vert plein, identique partout, avec un gros bouton haut-parleur vert olive : lourd, et la couleur olive jure avec le vert forêt.
- Aucune navigation : pour passer d'un module à l'autre, retour systématique au tableau de bord.
- Pas de mise en page de bureau : toutes les pages sont la colonne mobile centrée.
- Police système (Segoe UI) : correcte mais sans caractère ; titres en graisse 800 qui « crient ».

**Tableau de bord** (`10-tableau-producteur-bureau`)
- 30 tuiles identiques (icône + libellé) sans hiérarchie : « Mes parcelles » (usage quotidien) pèse autant que « Litiges ».
- Les cartes « Mon organisation » et « Mes rôles » occupent le haut de l'écran pour une information de faible valeur.
- Aucun indicateur sur l'accueil du tableau de bord (lots en cours, alertes, score) : il faut aller dans « Pilotage ».

**Page de scan** (`03-scan-lot-*`, la plus importante de la démo)
- Le bandeau vert « Origine vérifiée » est bon, mais tout le reste est une longue colonne de 4 800 px : produit,
  producteur, carte, 15 étapes en texte, certifications, environnement, avis, puis 8 blocs d'empreintes hexadécimales.
- Ni score de conformité visible, ni grade mis en valeur (petite puce « Grade A »), ni empreinte raccourcie avec bouton « Vérifier ».
- La carte est un rectangle gris : les tuiles OpenStreetMap ne chargent pas sans Internet (cas fréquent en brousse).
- Le texte « l'historique correspond à l'empreinte ancrée » est juste — à conserver : la blockchain prouve l'absence de modification, pas la véracité.

**Pilotage** (`27-pilotage-institution-bureau`)
- États de chargement en texte brut « Chargement… » répétés, pas de squelette ; le tableau institution est lent (> 3 s).
- Sélecteurs géants (60 px) pour des filtres secondaires.

**Formulaires** (`22-nouveau-lot-mobile`)
- Champs de 60 px de haut empilés sans regroupement ni progression ; bouton désactivé délavé (contraste faible).

**Carte** (`30-carte-bureau`) : fond gris sans tuiles, parcelles minuscules, aucun contour du pays : illisible.

**Ce qui est bien et doit rester** : gros boutons, icônes + texte, couleurs par filière, aide vocale, quatre langues,
marquages SIMULÉ / DÉMO, bandeau hors ligne, contraste général correct.

## 2. Principes

1. **Le producteur d'abord** : gros boutons (≥ 48 px), icône + mot, phrases courtes, aide vocale. La beauté ne retire jamais de lisibilité.
2. **La preuve visible** : chaque écran montre d'où vient la confiance (scellé, empreinte, certificat), avec la nuance juste : *la blockchain garantit qu'une donnée n'a pas été modifiée, pas qu'elle est vraie*.
3. **Deux couches** : l'application est légère (< 300 Ko au premier chargement, hors ligne) ; la vitrine 3D est un bonus chargé après, jamais nécessaire.
4. **Honnêteté** : « Données de démonstration », « SIMULÉ », « DÉMO » restent visibles ; aucun chiffre inventé.
5. **Sobriété chaleureuse** : vert profond, ocre, crème, matières mates ; pas de néon, pas de « tech bleue », pas de « blockchain violette ».

## 3. Tokens (`frontend/src/index.css`, `@theme`)

| Rôle | Clair | Sombre | Usage |
|---|---|---|---|
| `foret` (primaire) | `#0E4D33` | `#4FB386` | actions principales, titres de marque |
| `foret-fonce` | `#08331F` | `#7CCBA6` | survol |
| `ocre` (accent) | `#B8612A` | `#E0915C` | accent, liens forts, fil de confiance |
| `ocre-clair` | `#F2D9B8` | `#5A3A22` | fonds d'accent |
| `creme` (fond) | `#F7F1E6` | `#14120F` | fond de page |
| `carte` (surface) | `#FFFDF8` | `#1E1B17` | cartes |
| `encre` (texte) | `#1F1B16` | `#EFE8DC` | texte |
| `encre-doux` | `#5B5247` | `#B8AD9E` | texte secondaire (AA sur crème) |
| `trait` | `#E4DACB` | `#3A342C` | bordures |
| `succes` (certifié) | `#2F8F5B` | `#5CC48A` | lots certifiés, vérifié |
| `attente` | `#C58A12` | `#E3B14A` | en attente |
| `alerte` | `#B3261E` | `#F2867E` | non conforme, erreurs |
| filières | anacarde `#B5541C`, ananas `#C99A06`, soja `#5E8C2A`, karité `#7A5230`, cacao `#5B3A29` | éclaircies en sombre | puces, cartes, 3D |

Rayons : 10 / 16 / 24 px. Ombres à 3 couches (`--ombre-1`, `--ombre-2`, `--ombre-3`), teintées brun.
Mouvement : 150 ms (retours), 220 ms (survols, onglets), 300 ms (pages) ; courbe `cubic-bezier(.2,.8,.2,1)`.
Le mode sombre suit `prefers-color-scheme` et peut être forcé (`data-theme="sombre"` sur `<html>`, mémorisé).

## 4. Typographie

- Titres : **Fraunces** 600 (serif chaleureuse, avec du caractère), woff2 latin 18 Ko.
- Texte : **Atkinson Hyperlegible** 400 / 700 (conçue pour les lecteurs malvoyants : lettres très distinctes), 2 × 17 Ko.
- Auto-hébergées (`public/polices/`), `font-display: swap`, police système de repli aux métriques proches ; seule la 400 est préchargée.
- Échelle (racine 17 px mobile / 18 px bureau) : 0,85 · 1 · 1,15 · 1,35 · 1,7 · 2,2 · 3 rem.

## 5. Identité

- **Logo** : une feuille dont la nervure se prolonge en maillon de chaîne (symbole) + « TraçaBénin » en Fraunces ; le « ç » est l'accent ocre. SVG inline (`composants/Logo.tsx`), favicon et icônes PWA régénérés.
- **Motifs** : géométries inspirées des tissages d'Afrique de l'Ouest (losanges, chevrons, damiers) en SVG très léger, à 4-8 % d'opacité, pour fonds de bandeaux et séparateurs. Jamais en plein texte.
- **Icônes** : trait 1,75 px, angles arrondis, grille 24 px ; ajouts : graine, bateau, laboratoire, certificat, cadenas, empreinte, sceau.

## 6. Composants (`frontend/src/composants/`)

| Composant | Variantes / états |
|---|---|
| `Bouton` | primaire, secondaire, fantôme, danger ; tailles normale (48 px) et grande (56 px) ; désactivé lisible (motif + contraste AA), chargement (spinner + texte) |
| `Champ`, `Liste` | libellé toujours visible, aide, erreur ; 52 px |
| `Puce` (filtre) | inactive / active, avec compteur |
| `Onglets` | soulignement animé |
| `Progression` | étapes d'un formulaire |
| `AnneauScore` | score de conformité 0-1 en anneau (SVG), couleur selon seuil 0,8 |
| `BadgeGrade` | A / B / C |
| `BadgeStatut` | certifié / en attente / non conforme |
| `Frise` | parcours d'un lot (étapes clés scellées, détail repliable) |
| `EtatVide` | illustration SVG + phrase + action |
| `Squelette` | blocs de chargement animés (désactivés si reduced-motion) |
| `Alerte` | info, succès, erreur, simulé |
| `BandeauHorsLigne` | hors ligne, n saisies en attente, synchronisation |
| `Carte` (surface) | ombre douce, inclinaison 3D légère au survol (pointeur fin uniquement) |

## 7. Mise en page

- Mobile (< 768 px) : colonne, en-tête compact, barre d'onglets basse (5 entrées max).
- Tablette / ordinateur (≥ 1024 px) : barre latérale fixe (navigation par sections selon le rôle), contenu en grille de 12 colonnes, fiches en deux colonnes, largeur de lecture limitée.
- Aucun défilement horizontal ; zones tactiles ≥ 44 px.

## 8. Vitrine 3D (page d'accueil)

- **Chargement** : la page d'accueil est du HTML complet (titre, problème, solution, chiffres, appels à l'action) ; la scène est importée dynamiquement **après** le premier affichage, et seulement si : WebGL disponible, ≥ 4 cœurs, pas de Save-Data, connexion non 2G/3G, pas de `prefers-reduced-motion`, pas de désactivation par l'utilisateur. Sinon : illustration SVG animée en CSS (même récit). Bouton « Désactiver les animations 3D » toujours visible.
- **Moteur** : OGL (modules importés un par un), géométrie procédurale, aucun modèle ; budget < 250 Ko compressés.
- **Scène** : contour stylisé du Bénin en points chauds sur un sol mat, relief léger ; lieux de production (anacarde Savalou / Parakou, ananas Allada, soja Kandi, karité Natitingou) et port de Cotonou ; le **fil de confiance** (courbe lumineuse ocre) part d'une parcelle, traverse 4 blocs (récolte, collecte, transport, export) qui se scellent un à un (motif textile gravé), atteint Cotonou puis file vers le large.
- **Récit au défilement** (4 temps) : (1) points épars, aucune preuve ; (2) le fil relie et scelle ; (3) les filières s'allument, un QR révèle l'histoire, grade et score ; (4) appel à l'action.
- **Lumière et matière** : éclairage doux, couleurs mates (vert profond, ocre, crème), grain subtil, brume de profondeur ; ni néon ni bleu.
- **Performance** : pixel ratio ≤ 1,5 ; pause hors écran / onglet caché ; qualité adaptative (densité de points et effets réduits sous 40 i/s) ; perte de contexte WebGL → bascule 2D.

## 9. Accessibilité

Contraste AA (vérifié sur les paires de tokens), focus visible (anneau ocre 3 px), libellés ARIA, `prefers-reduced-motion` respecté partout, texte agrandissable (unités rem), la 3D est décorative (`aria-hidden`) : tout le contenu existe en HTML.
