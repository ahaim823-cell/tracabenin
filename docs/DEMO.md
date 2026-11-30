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
