# Démonstration : comptes et scénarios

Document vivant. Le script final de 5 minutes sera rédigé en P7.

Toutes les données sont **FICTIVES** (noms, numéros, organisations, documents). Les numéros commençant par `+229970000` sont des comptes de démonstration créés par le seed (`python -m app.scripts.seed`, ou automatiquement au démarrage Docker si `SEED_ON_START=true`).

Connexion : saisir le numéro, puis le code affiché à l'écran (SMS **SIMULÉ**).

| Numéro | Rôle | Organisation |
|---|---|---|
| +22990000000 | Administrateur | Administration TraçaBénin |
| +22997000001 | Producteur | Exploitation Koffi Agbo (Savalou) : propriétaire des parcelles du lot vedette |
| +22997000002 | Gestionnaire | Coopérative des producteurs d'anacarde de Savalou |
| +22997000003 | Agent de terrain | Coopérative de Savalou |
| +22997000004 | Gestionnaire | Transports Zinsou & Fils |
| +22997000005 | Gestionnaire | Bénin Noix Export SA (détient le lot vedette exporté) |
| +22997000006 | Validateur | Bureau Certif Bénin |
| +22997000007 | Acheteur | Noix d'Europe SARL |
| +22997000008 | Financeur | Banque Agricole Démo |
| +22997000009 | Auditeur | Ministère de l'Agriculture (démo) |
| +22997000010 | Validateur | Laboratoire Qualité Démo |
| +22997000011 | Gestionnaire | Karité Transformation Natitingou |

Volume : 200 producteurs, 12 coopératives (une par commune imposée), 400 parcelles, ≈ 400 lots, ≈ 1 600 événements chaînés.

## Scénarios P1

1. **Carte des 400 parcelles** : se connecter en admin → « Carte des parcelles ». Les couleurs distinguent les filières ; le temps de chargement est affiché.
2. **Lot vedette** : se connecter en exportateur (+22997000005) → Lots → le lot dont le code est dans le paramètre `lot_vedette`. Historique complet de Savalou au Port de Cotonou, chaîne intègre, bilan matière normal, QR et étiquette PDF.
3. **Créer un lot** : se connecter en producteur → Mes parcelles → une parcelle → déclarer une récolte → Lots → Créer un lot → QR et « Imprimer l'étiquette ».
4. **Trajet simulé avec déviation** : sur la fiche du lot → « Organiser le transport » → itinéraire Savalou → Port de Cotonou → « Simuler le trajet » avec une déviation de 10 km : l'alerte de déviation apparaît (trajet réel en orange, itinéraire prévu en pointillés).
5. **Rupture de froid** : même chose avec un lot d'ananas et la case « Simuler une rupture de froid ».
6. **Transfert à double signature** : le producteur transfère la propriété à sa coopérative ; le transfert n'a aucun effet tant que la coopérative n'a pas signé (Lots → « Transferts reçus à signer »).

## Scénarios P2

7. **Scanner le QR du lot vedette** : depuis l'accueil, « Voir un exemple » (ou scanner le QR de l'étiquette) → page publique sans compte : bandeau vert « Origine vérifiée », histoire du producteur, parcours, carte, transactions et horodatage des blocs.
8. **Falsifier la base en direct** :
   ```bash
   cd backend
   python -m app.scripts.demo_alteration <code du lot vedette>      # gonfle la récolte de 500 kg en base
   ```
   Recharger la page de scan : bandeau rouge « Non conforme ». Remettre en ordre :
   ```bash
   python -m app.scripts.demo_alteration <code> --restaurer
   ```
9. **Vérification express** : accueil → « Vérifier un produit » → saisir ou scanner un code → feu vert / rouge en quelques secondes.
10. **Console blockchain** (admin) : Administration → contrats déployés, file d'ancrage, nœuds validateurs (ajouter une coopérative), export CSV du journal et des ancrages.

## Scénarios P3 (IA)

Lot vedette du seed actuel : **TB-ACJ-2026-J5354Z** (le code change si la base est recréée ; il est toujours dans le paramètre `lot_vedette`).
Le seed contient **34 fraudes injectées** connues (FICTIVES) pour mesurer la détection.

11. **Grade par photo** : se connecter en agent de terrain (+22997000003) → « Analyse qualité » → filière anacarde → photo d'une amande (ex. `backend/tests/donnees/amande_240.png`) → saisir l'humidité (ou la laisser estimer, [DÉMO]) → grade A/B/C, défauts, probabilités. Choisir un lot : son grade est mis à jour et un événement « inspection » est chaîné.
12. **Anomalies** : se connecter en auditeur (+22997000009) → « Anomalies » → « Relancer la détection » : rappel 100 % sur les 34 fraudes injectées, 0 faux positif ; confirmer ou rejeter une anomalie.
13. **Déforestation et stress (SIMULÉS)** : admin → carte des parcelles → une parcelle des scénarios NDVI (paramètre `scenarios_ndvi`) → courbe NDVI, statut EUDR « Non conforme » ou alerte de stress hydrique.
14. **Prévisions et conseils** : « Prévisions et conseils » → filière → prix prévus 12 mois [DÉMO], mois de vente conseillé, rendement, météo SIMULÉE de la commune et conseils agronomiques.
15. **Assistant sans compte** : accueil → « Poser une question » → en fon ou en yoruba (« Comment s'inscrire ? »), ou « D'où vient TB-ACJ-2026-J5354Z ? » → réponse construite à partir des données publiques du lot, avec lien vers sa fiche. Micro disponible si le navigateur gère la reconnaissance vocale.
16. **Scores** : producteur (+22997000001) → « Mon dossier » → score de conformité (termes détaillés) et score de crédit [DÉMO] avec variables influentes.
17. **Honnêteté** : admin → Administration → « Modèles d'IA (vision) » (source des données, métriques, badge DÉMO) et « Modules simulés ».

## Scénarios P4 (conformité et environnement)

Données FICTIVES du seed : certificat Fairtrade de la coopérative de Savalou, certificat HACCP de l'exportateur qui
expire dans 20 jours (rappel J-30), certificat bio expiré d'un transformateur de karité, analyses du laboratoire de
démonstration [SIMULÉ] sur le lot vedette, prix payé au producteur (400 FCFA/kg) et prix FOB (750 FCFA/kg).

18. **Certificat d'origine du lot vedette** : se connecter en exportateur (+22997000005) → Lots → lot vedette →
    bloc « Conformité à l'export » (marché UE : exigences sanitaires, Fairtrade et HACCP valides) → « Générer :
    Certificat d'origine » → PDF « NON OFFICIEL » avec QR → « Vérifier » : page publique, empreinte ancrée ; déposer le
    PDF reçu pour le comparer (un PDF modifié est signalé « DIFFÉRENT »). Même chose pour les 3 autres documents.
19. **Passeport numérique** : depuis la page de scan ou la fiche du lot → « Passeport numérique du produit » (JSON-LD
    téléchargeable : origine, carbone, preuve zéro déforestation, certifications, documents).
20. **Workflow de certification** : producteur (+22997000001) → Certifications → demander « Agriculture biologique »
    au Bureau Certif Bénin (joindre un PDF) ; certificateur (+22997000006) → Certifications → Commencer l'inspection
    → Valider → Émettre (certificat PDF non officiel, QR vers la page publique de validité).
21. **Analyse hors limite** : sur un lot, « Demander une analyse (laboratoire SIMULÉ) » ; ou en laboratoire
    (+22997000010) → tuile « Laboratoire » → code du lot → « Enregistrer le résultat » (aflatoxines 9 µg/kg) → non-conformité critique ouverte
    automatiquement, notification et alerte ; suivi dans « Non-conformités » (action corrective puis clôture par
    l'auditeur +22997000009).
22. **Rappel** : administrateur ou auditeur → « Rappels de produits » → code d'un lot → « Voir les lots concernés »
    (généalogie et même parcelle, durée de sélection affichée) → motif → rappeler. Les détenteurs et propriétaires
    reçoivent la notification (tuile « Notifications ») et un SMS SIMULÉ (console d'administration). Scanner un lot
    rappelé : bandeau « PRODUIT RAPPELÉ ».
23. **Page de scan enrichie** : certifications valides, empreinte carbone, zéro déforestation (imagerie SIMULÉE),
    arbres par hectare, part du producteur (53 % pour le lot vedette), avis 1 à 5 étoiles (un par appareil et par jour).
24. **Expirations** : administrateur → Administration → « Vérifier les expirations de certificats » : le certificat bio
    expiré passe au statut « expirée », le HACCP de l'exportateur déclenche le rappel J-30 (notification + SMS SIMULÉ).

## Scénarios P5 (valeur économique)

Données FICTIVES du seed : offres des coopératives (l'offre d'anacarde est aux enchères), demandes d'achat de Noix
d'Europe et de l'exportateur, 3 contrats passés payés (prix observés), consentement du producteur de démonstration
à la Banque Agricole Démo, microcrédit en cours, demande de préfinancement en attente, police d'assurance de juillet,
candidature au programme fictif BIO-DEMO. Le Bureau Certif Bénin (+22997000006) est nœud validateur du consortium.
Paiements : **SIMULÉS** (aucun argent ne circule ; séquestre en monnaie de test, 1 FCFA = 1 gwei).

25. **Achat avec séquestre** : acheteur (+22997000007) → Place de marché → une offre → « Proposer un contrat »
    (mode séquestre) ; vendeur → Contrats → « Signer » ; acheteur → « Déposer les fonds en séquestre » ; vendeur →
    « Déclarer la livraison » ; acheteur → « Confirmer la réception » ; Bureau Certif → « Livraisons à valider » →
    « Valider la livraison » : les fonds sont versés au vendeur par le contrat Sequestre, facture payée.
26. **Paiement mobile money** : contrat en mode mobile money → acheteur → « Payer » (MTN, Moov ou Celtiis) → boutons
    de l'opérateur SIMULÉ (confirmer / refuser) : statuts en attente → réussi ou échoué ; facture PDF.
27. **Enchère** : l'offre d'anacarde du seed → deux acheteurs enchérissent (pas de 5 FCFA/kg) → le vendeur clôture
    après l'échéance : contrat proposé au mieux-disant si le prix de réserve est atteint.
28. **Annuaire et correspondances** : Place de marché → Annuaire (filtres filière, certification, région, volume) ;
    une demande d'achat affiche les offres correspondantes avec leur score.
29. **Prix** : « Prix de référence » → courbe bord-champ [DÉMO] et prix des contrats signés sur la plateforme.
30. **Financement** : producteur (+22997000001) → Financement : profil financier, partage du score avec la banque
    (retirer → la banque perd l'accès immédiatement), demande de crédit, échéancier, remboursement SIMULÉ ;
    banque (+22997000008) → Espace financeur : indicateurs, accorder la demande en attente, portefeuille consenti,
    « Évaluer les polices échues » → l'assurance de juillet est indemnisée (pluie SIMULÉE sous le seuil).
31. **Subventions** : auditeur (+22997000009) → Espace financeur → accorder la candidature BIO-DEMO → versement SIMULÉ.
32. **Simulateur de valeur captée** (sans compte) : accueil → « Combien gagne le producteur ? » → hypothèses
    modifiables, revenu avec et sans traçabilité.
33. **Commander depuis le QR** : page de scan d'un lot en vente → « Commander ce produit » → annonce de la place de marché.

## Scénarios P6 (pilotage)

Données FICTIVES du seed : avis « Collecte des noix samedi » et atelier de formation diffusés par la coopérative,
campagne du ministère, deux sujets de forum, messages entre l'acheteur et le producteur, attestation de formation du
producteur, litige LIT-2026-DEMO01 en instruction (exportateur contre coopérative), rapport hebdomadaire planifié par
la coopérative, 2ᵉ nœud validateur (la coopérative) pour les votes de gouvernance.
SMS, e-mail et WhatsApp : **SIMULÉS** (journal d'envoi) ; Web Push : réel (navigateur avec accès Internet requis).

34. **Tableaux de bord** : chaque compte → « Pilotage » : producteur (lots, revenus, conformité, alertes, badges),
    coopérative (+22997000002 : membres, volumes, qualité, paiements, stocks), exportateur (+22997000005 : lots prêts,
    documents manquants, délais, risques), institution (+22997000009 : volumes par filière et commune, conformité,
    fraude) ; 4 KPI ; carte thermique ; comparaisons par filière / région / saison ; rapports PDF et Excel.
35. **Diffusion ciblée** : coopérative → « Avis et annonces » → titre, message, filière anacarde → « Diffuser » ;
    producteur (+22997000001) → Notifications : l'avis est reçu, « Ouvrir ». Annoncer un atelier : type « Formation »
    + date → il apparaît dans l'agenda de tous.
36. **Canaux de notification** : Notifications → cocher SMS / e-mail / WhatsApp (SIMULÉS) → « M'envoyer un test » :
    journal d'envoi ; « Activer les notifications du navigateur » → Web Push réel.
37. **Alertes métier** : admin (+22990000000) → Administration → « Vérifier les 5 règles d'alerte » (météo, prix,
    non-conformité, retard, certificat) → notifications des acteurs concernés.
38. **Messagerie** : producteur → Messagerie → conversation avec Claire Martin (non lue) → répondre.
39. **Formation** : producteur → Formation → un module : illustration, audio français, audio fon/yoruba (SIMULÉ),
    quiz → attestation PDF (vérifiable publiquement) → badge « Producteur formé » dans le pilotage ; bibliothèque ;
    forum d'entraide.
40. **Agent de terrain** : agent (+22997000003) → « Agent de terrain » → choisir un producteur → relever une parcelle,
    passer un quiz avec lui → « Mes saisies tracées ».
41. **Litige** : exportateur → Litiges → LIT-2026-DEMO01 ; ministère (arbitre) → « Rendre la décision » motivée →
    les deux parties sont notifiées. Depuis un contrat : « Signaler un litige » ; séquestre non livré après
    l'échéance : « Demander le remboursement du séquestre ».
42. **Gouvernance** : Bureau Certif (+22997000006) → Gouvernance → proposer l'entrée du Laboratoire Qualité Démo ;
    coopérative → voter → le contrat exécute l'ajout au quorum (2) ; admin → retirer un nœud, modifier le quorum.
43. **Console d'administration** : utilisateurs et rôles, filières (ajouter le cacao par configuration JSON),
    paramètres, consentements (retrait), journal d'envoi, modules simulés, journal d'activité.
44. **Label** : scan du lot vedette → label « Made in Bénin certifié » si les producteurs d'origine ont C ≥ 0,8 et
    que la chaîne est vérifiée (sinon la raison est indiquée).
