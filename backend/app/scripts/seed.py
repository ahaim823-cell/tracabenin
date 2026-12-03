"""Données de démonstration (première version, P1) : idempotent et déterministe (graine fixe).

Usage : python -m app.scripts.seed

Contenu :
- 12 coopératives (une par commune productrice imposée) et 200 producteurs adhérents ;
- 400 parcelles réparties dans les communes imposées (anacarde : Savalou, Parakou, Djougou, Bassila ;
  ananas : Allada, Zè, Tori-Bossito ; soja : Banikoara, Kandi ; karité : Natitingou, Tanguiéta, Kouandé) ;
- historique de cultures, activités (semis, entretien, traitements, pratiques durables), récoltes ;
- un lot par parcelle, avec collecte par la coopérative pour une partie d'entre eux ;
- des comptes de démonstration pour chaque type d'acteur (numéros fictifs, voir docs/DEMO.md) ;
- le lot vedette : parcours complet d'un lot d'anacarde de Savalou jusqu'à l'export au Port de Cotonou.

Toutes les données sont FICTIVES. Des fraudes connues sont injectées (P3, app/scripts/fraudes.py) avec leur
vérité terrain, pour mesurer la détection d'anomalies. Le seed final (P7) portera le volume à 1000 lots.
"""

import hashlib
import io
import random
from datetime import UTC, date, datetime, timedelta

from PIL import Image
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.blockchain.service import mettre_en_file_fichier
from app.db import FabriqueSession
from app.modeles import (
    ActiviteCulturale,
    Adhesion,
    Certification,
    CultureHistorique,
    EcheanceCredit,
    Entrepot,
    Exploitation,
    Fichier,
    Intrant,
    KycDocument,
    Lot,
    Noeud,
    NonConformite,
    Organisation,
    Parametre,
    Parcelle,
    PointControle,
    Recolte,
)
from app.scripts.initialiser import initialiser
from app.services import chaine, lots
from app.services.auth import creer_utilisateur, trouver_par_telephone
from app.services.geo import lat_lon, wkt_point
from app.services.identite_numerique import creer_did
from app.simulateurs.trajet import SAVALOU_COTONOU, simuler_mesures, simuler_trajet

GRAINE = 2026
MARQUEUR = "Coopérative des producteurs d'anacarde de Savalou"

# Communes imposées (PROMPT_MAITRE) : centre approximatif, département, filière
COMMUNES = [
    ("Savalou", "Collines", "anacarde", 7.928, 1.976),
    ("Parakou", "Borgou", "anacarde", 9.337, 2.630),
    ("Djougou", "Donga", "anacarde", 9.708, 1.666),
    ("Bassila", "Donga", "anacarde", 9.008, 1.665),
    ("Allada", "Atlantique", "ananas", 6.665, 2.151),
    ("Zè", "Atlantique", "ananas", 6.783, 2.300),
    ("Tori-Bossito", "Atlantique", "ananas", 6.503, 2.145),
    ("Banikoara", "Alibori", "soja", 11.298, 2.438),
    ("Kandi", "Alibori", "soja", 11.134, 2.938),
    ("Natitingou", "Atacora", "karite", 10.304, 1.380),
    ("Tanguiéta", "Atacora", "karite", 10.621, 1.264),
    ("Kouandé", "Atacora", "karite", 10.332, 1.691),
]

# Rendements typiques (t/ha) : fourchettes indicatives pour des données réalistes
RENDEMENTS = {"anacarde": (0.35, 0.65), "ananas": (35.0, 60.0), "soja": (0.8, 1.5), "karite": (0.25, 0.6)}
VARIETES = {
    "anacarde": ["Locale", "Jumbo", "Brésilienne"],
    "ananas": ["Pain de sucre", "Cayenne lisse"],
    "soja": ["TGX 1910-14F", "TGX 1835-10E", "Jupiter"],
    "karite": ["Vitellaria paradoxa (spontané)"],
}
PRENOMS = [
    "Koffi", "Afi", "Codjo", "Ablawa", "Sènan", "Gbèmisola", "Bio", "Chabi", "Yarou", "Bake", "Adjoa", "Kossi",
    "Mariam", "Issa", "Sika", "Dossou", "Akouavi", "Sabi", "Orou", "Nafissatou", "Comlan", "Houéfa", "Zinsou", "Rissikatou",
]  # fmt: skip
NOMS = [
    "Agbo", "Hounkpatin", "Dossa", "Kiki", "Ahouansou", "Sanni", "Gado", "Bio Tchané", "Zannou", "Tossou", "Akpo",
    "Gbaguidi", "Yessoufou", "Adéyèmi", "Sossa", "Kora", "Assogba", "Bouraïma", "Sagbo", "Djossou",
]  # fmt: skip

# Comptes de démonstration (numéros fictifs) : voir docs/DEMO.md
COMPTES_DEMO = [
    ("+22997000001", "producteur", "Koffi Agbo", "Exploitation Koffi Agbo", "Savalou", "Collines", "producteur"),
    ("+22997000002", "cooperative", "Afi Dossa", MARQUEUR, "Savalou", "Collines", "gestionnaire_org"),
    ("+22997000004", "transporteur", "Comlan Zinsou", "Transports Zinsou & Fils", "Bohicon", "Zou", "gestionnaire_org"),
    ("+22997000005", "exportateur", "Mariam Sanni", "Bénin Noix Export SA", "Cotonou", "Littoral", "gestionnaire_org"),
    ("+22997000006", "certificateur", "Orou Kora", "Bureau Certif Bénin", "Cotonou", "Littoral", "validateur"),
    ("+22997000007", "acheteur", "Claire Martin", "Noix d'Europe SARL", "Cotonou", "Littoral", "acheteur"),
    ("+22997000008", "banque", "Issa Yarou", "Banque Agricole Démo", "Cotonou", "Littoral", "financeur"),
    ("+22997000009", "institution", "Rissikatou Gado", "Ministère de l'Agriculture (démo)", "Cotonou", "Littoral", "auditeur"),
    ("+22997000010", "laboratoire", "Sabi Bake", "Laboratoire Qualité Démo", "Cotonou", "Littoral", "validateur"),
    ("+22997000011", "transformateur", "Houéfa Akpo", "Karité Transformation Natitingou", "Natitingou", "Atacora", "gestionnaire_org"),
]  # fmt: skip


def _png(couleur: tuple[int, int, int]) -> bytes:
    tampon = io.BytesIO()
    Image.new("RGB", (64, 48), couleur).save(tampon, format="PNG")
    return tampon.getvalue()


def _fichier(session: Session, nom: str, couleur=(40, 120, 60)) -> Fichier:
    contenu = _png(couleur)
    f = Fichier(
        nom=nom,
        type_mime="image/png",
        taille=len(contenu),
        sha256=hashlib.sha256(contenu).hexdigest(),
        contenu=contenu,
    )
    session.add(f)
    session.flush()
    mettre_en_file_fichier(session, f)
    return f


def _organisation(
    session: Session, type_acteur: str, nom: str, commune: str, departement: str
) -> Organisation:
    org = Organisation(
        type_acteur=type_acteur,
        nom=nom,
        commune=commune,
        departement=departement,
        profil_public={},
        kyc_statut="verifie",
    )
    session.add(org)
    session.flush()
    creer_did(session, org)
    # Pièce d'identité de démonstration validée (fichier image neutre, aucune donnée réelle)
    session.add(
        KycDocument(
            organisation_id=org.id,
            type="piece_identite",
            fichier_id=_fichier(session, f"kyc-{type_acteur}.png", (200, 200, 200)).id,
            statut="verifie",
            verifie_le=datetime.now(UTC),
        )
    )
    return org


def _carre(lat: float, lon: float, cote: float) -> str:
    pts = [(lat, lon), (lat, lon + cote), (lat + cote, lon + cote), (lat + cote, lon), (lat, lon)]
    return "SRID=4326;POLYGON((" + ", ".join(f"{x} {y}" for y, x in pts) + "))"


def _comptes_demo(session: Session) -> dict[str, Organisation]:
    orgs = {}
    for tel, type_acteur, nom, nom_org, commune, dep, role in COMPTES_DEMO:
        u = trouver_par_telephone(session, tel)
        if u is None:
            org = _organisation(session, type_acteur, nom_org, commune, dep)
            if type_acteur == "producteur":
                org.profil_public = {
                    "histoire": "Producteur d'anacarde à Savalou depuis 1998, sur des terres familiales.",
                    "pratiques": ["compost", "zero_brulis", "agroforesterie"],
                }
            creer_utilisateur(session, tel, nom, "fr", org, [role])
            u = trouver_par_telephone(session, tel)
        orgs[type_acteur] = u.organisation
    # Agent de terrain de la coopérative de Savalou
    if trouver_par_telephone(session, "+22997000003") is None:
        creer_utilisateur(
            session, "+22997000003", "Codjo Hounkpatin", "fon", orgs["cooperative"], ["agent_terrain"]
        )
    session.flush()
    return orgs


def _activites(session: Session, aleas: random.Random, parcelle: Parcelle, annee: int) -> None:
    semis = date(annee - 1, 6, aleas.randint(1, 28))
    session.add(
        ActiviteCulturale(
            parcelle_id=parcelle.id,
            type="semis" if parcelle.filiere in ("soja", "ananas") else "entretien",
            date=semis,
            details={},
        )
    )
    session.add(
        ActiviteCulturale(
            parcelle_id=parcelle.id,
            type="entretien",
            date=semis + timedelta(days=60),
            details={"operation": "désherbage"},
        )
    )
    if aleas.random() < 0.45:
        pratique = aleas.choice(
            ["compost", "agroforesterie", "rotation", "paillage", "zero_brulis", "haie_vive"]
        )
        session.add(
            ActiviteCulturale(
                parcelle_id=parcelle.id,
                type="pratique_durable",
                date=semis + timedelta(days=30),
                details={"pratique": pratique},
            )
        )
    if aleas.random() < 0.35:
        traitement = ActiviteCulturale(
            parcelle_id=parcelle.id, type="traitement", date=semis + timedelta(days=120), details={}
        )
        session.add(traitement)
        session.flush()
        session.add(
            Intrant(
                activite_id=traitement.id,
                nom="Lambda-cyhalothrine",
                categorie="pesticide",
                dose=0.5,
                unite="L/ha",
                fournisseur="Agro-Intrants Bénin (fictif)",
                delai_avant_recolte_j=14,
            )
        )
    if parcelle.filiere == "ananas":
        session.add(
            ActiviteCulturale(
                parcelle_id=parcelle.id,
                type="irrigation",
                date=semis + timedelta(days=90),
                details={"volume_m3": round(aleas.uniform(20, 60), 1), "methode": "aspersion"},
            )
        )
    for i, campagne in enumerate(("2022-2023", "2023-2024", "2024-2025")):
        bas, haut = RENDEMENTS[parcelle.filiere]
        session.add(
            CultureHistorique(
                parcelle_id=parcelle.id,
                campagne=campagne,
                filiere=parcelle.filiere,
                rendement_t_ha=round(aleas.uniform(bas, haut) * (0.95 + 0.03 * i), 3),
            )
        )


def _volume(session: Session, orgs_demo: dict[str, Organisation], nb_producteurs: int = 200) -> None:
    aleas = random.Random(GRAINE)
    annee = 2026
    cooperatives = {}
    entrepots = {}
    for commune, dep, filiere, lat, lon in COMMUNES:
        if commune == "Savalou":
            coop = orgs_demo["cooperative"]
        else:
            coop = _organisation(session, "cooperative", f"Coopérative {filiere} de {commune}", commune, dep)
            creer_utilisateur(
                session,
                f"+2299600{len(cooperatives):04d}",
                f"Gestionnaire {commune}",
                "fr",
                coop,
                ["gestionnaire_org"],
            )
        cooperatives[commune] = coop
        e = Entrepot(
            organisation_id=coop.id,
            nom=f"Magasin de {commune}",
            commune=commune,
            geom=wkt_point(lat - 0.01, lon - 0.01),
            capacite_kg=500_000 if filiere != "ananas" else 80_000,
        )
        session.add(e)
        entrepots[commune] = e
    session.flush()

    # 200 producteurs (le producteur de démonstration en fait partie), 2 parcelles chacun = 400 parcelles
    producteurs = [(orgs_demo["producteur"], "Savalou")]
    numero = 0
    while len(producteurs) < nb_producteurs:
        commune, dep, *_ = COMMUNES[len(producteurs) % len(COMMUNES)]
        nom = f"{aleas.choice(PRENOMS)} {aleas.choice(NOMS)}"
        org = _organisation(session, "producteur", f"Exploitation {nom}", commune, dep)
        creer_utilisateur(
            session,
            f"+2299610{numero:04d}",
            nom,
            aleas.choice(["fr", "fr", "fon", "yo"]),
            org,
            ["producteur"],
        )
        numero += 1
        producteurs.append((org, commune))
    for org, commune in producteurs:
        session.add(
            Adhesion(
                producteur_org_id=org.id,
                cooperative_id=cooperatives[commune].id,
                date_debut=date(2020 + aleas.randint(0, 4), aleas.randint(1, 12), 1),
            )
        )
    session.flush()

    # Grille par commune : pas de 0,004° (≈ 440 m), parcelles de 0,0012 à 0,0022° de côté → aucun chevauchement
    rang_commune: dict[str, int] = {}
    parcelles: list[tuple[Parcelle, Organisation, str]] = []
    for org, commune in producteurs:
        if org.id == orgs_demo["producteur"].id:
            continue  # ses 2 parcelles sont celles du lot vedette : 199 × 2 + 2 = 400 parcelles
        _, dep, filiere, lat0, lon0 = next(c for c in COMMUNES if c[0] == commune)
        exploitation = Exploitation(
            organisation_id=org.id,
            nom=org.nom,
            commune=commune,
            superficie_ha=None,
            cultures=[filiere],
            historique={"installation": 1990 + aleas.randint(0, 30)},
        )
        session.add(exploitation)
        session.flush()
        for k in range(2):
            rang = rang_commune.get(commune, 0)
            rang_commune[commune] = rang + 1
            lat = lat0 + (rang // 8) * 0.004
            lon = lon0 + (rang % 8) * 0.004
            cote = aleas.uniform(0.0012, 0.0022)
            p = Parcelle(
                exploitation_id=exploitation.id,
                organisation_id=org.id,
                nom=f"{commune} {rang + 1:03d}",
                filiere=filiere,
                varietes=[aleas.choice(VARIETES[filiere])],
                geom=_carre(lat, lon, cote),
                superficie_ha=0,
                commune=commune,
                departement=dep,
                mode=aleas.choices(["conventionnel", "conversion_bio", "bio"], [0.75, 0.15, 0.10])[0],
                date_conversion=date(2024, 3, 1) if k == 0 and aleas.random() < 0.2 else None,
                statut_foncier=aleas.choice([None, "coutumier", "titre_foncier", "certificat_foncier_rural"]),
            )
            if p.mode != "conventionnel" and p.date_conversion is None:
                p.date_conversion = date(2023 + aleas.randint(0, 2), aleas.randint(1, 12), 1)
            session.add(p)
            parcelles.append((p, org, commune))
    session.flush()
    # Superficie calculée par PostGIS sur l'ellipsoïde, en une requête
    session.execute(
        text("UPDATE parcelle SET superficie_ha = ST_Area(geom::geography) / 10000 WHERE superficie_ha = 0")
    )
    for exploitation in session.scalars(select(Exploitation).where(Exploitation.superficie_ha.is_(None))):
        exploitation.superficie_ha = round(
            sum(p.superficie_ha for p, *_ in parcelles if p.exploitation_id == exploitation.id) * 1.1, 2
        )
    session.flush()

    # Récoltes et lots : un lot par parcelle (les parcelles vedettes sont traitées à part)
    for p, org, commune in parcelles:
        session.refresh(p)
        _activites(session, aleas, p, annee)
        bas, haut = RENDEMENTS[p.filiere]
        quantite = round(p.superficie_ha * aleas.uniform(bas, haut) * 1000, 1)
        jour = date(
            annee, {"anacarde": 3, "ananas": 5, "soja": 10, "karite": 7}[p.filiere], aleas.randint(1, 28)
        )
        a = ActiviteCulturale(parcelle_id=p.id, type="recolte", date=jour, details={"quantite_kg": quantite})
        session.add(a)
        session.flush()
        session.add(
            Recolte(
                parcelle_id=p.id,
                activite_id=a.id,
                date=jour,
                quantite_kg=quantite,
                rendement_estime=round(quantite / 1000 / p.superficie_ha, 4),
            )
        )
        session.flush()
        if jour > date.today():
            continue
        h0 = datetime(jour.year, jour.month, jour.day, 9, tzinfo=UTC)
        lot = lots.creer_lot(
            session, org, None, p.filiere, [(p.id, round(quantite * 0.98, 1))], horodatage=h0
        )
        # Environ 60 % des lots sont collectés par la coopérative de la commune (transfert à double signature)
        if aleas.random() < 0.6:
            coop = cooperatives[commune]
            # Délais réalistes : l'ananas, produit frais, est collecté et stocké dans la journée
            frais = p.filiere == "ananas"
            for i, type_ in enumerate(("propriete", "garde")):
                t = chaine.creer_transfert(session, lot, org, coop, type_)
                chaine.signer_transfert(session, t, coop, None, horodatage=h0 + timedelta(hours=4 + i))
            q = lot.quantite_kg_courante
            lots.ajouter_evenement(
                session,
                lot,
                "collecte",
                coop,
                None,
                horodatage=h0 + timedelta(hours=8 if frais else 30),
                quantite_entree_kg=q,
                quantite_sortie_kg=round(q * aleas.uniform(0.985, 0.998), 1),
            )
            if not frais:
                q = lot.quantite_kg_courante
                lots.ajouter_evenement(
                    session,
                    lot,
                    "sechage",
                    coop,
                    None,
                    horodatage=h0 + timedelta(hours=60),
                    quantite_entree_kg=q,
                    quantite_sortie_kg=round(q * aleas.uniform(0.96, 0.99), 1),
                )
            lots.ajouter_evenement(
                session,
                lot,
                "stockage",
                coop,
                None,
                horodatage=h0 + timedelta(hours=20 if frais else 72),
                donnees={"entrepot": entrepots[commune].nom},
            )
    session.flush()


def _lot_vedette(session: Session, orgs: dict[str, Organisation]) -> Lot:
    """Parcours complet : parcelle de Savalou → coopérative → exportateur → Port de Cotonou → export."""
    prod, coop, transp, expo = (
        orgs["producteur"],
        orgs["cooperative"],
        orgs["transporteur"],
        orgs["exportateur"],
    )
    exploitation = Exploitation(
        organisation_id=prod.id,
        nom="Exploitation Koffi Agbo",
        commune="Savalou",
        superficie_ha=6.5,
        cultures=["anacarde"],
        historique={"installation": 1998},
    )
    session.add(exploitation)
    session.flush()
    parcelles = []
    for i, (lat, lon) in enumerate(((7.9105, 1.9505), (7.9135, 1.9505))):
        p = Parcelle(
            exploitation_id=exploitation.id,
            organisation_id=prod.id,
            nom=f"Colline de Savalou {i + 1}",
            filiere="anacarde",
            varietes=["Jumbo"],
            geom=_carre(lat, lon, 0.0016),  # ≈ 3,1 ha : 1 300 kg donnent 0,42 t/ha (rendement courant)
            superficie_ha=0,
            commune="Savalou",
            departement="Collines",
            mode="conversion_bio",
            date_conversion=date(2024, 3, 1),
            statut_foncier="certificat_foncier_rural",
            arbres_par_ha=100,
            especes_arbres=["anacardier", "néré"],
        )
        session.add(p)
        parcelles.append(p)
    session.flush()
    session.execute(
        text("UPDATE parcelle SET superficie_ha = ST_Area(geom::geography) / 10000 WHERE superficie_ha = 0")
    )
    aleas = random.Random(GRAINE + 1)
    for p in parcelles:
        session.refresh(p)
        _activites(session, aleas, p, 2026)
        session.add(
            ActiviteCulturale(
                parcelle_id=p.id,
                type="pratique_durable",
                date=date(2025, 8, 10),
                details={"pratique": "compost"},
            )
        )
        a = ActiviteCulturale(
            parcelle_id=p.id, type="recolte", date=date(2026, 3, 12), details={"quantite_kg": 1300}
        )
        session.add(a)
        session.flush()
        session.add(
            Recolte(
                parcelle_id=p.id,
                activite_id=a.id,
                date=date(2026, 3, 12),
                quantite_kg=1300,
                rendement_estime=round(1.3 / p.superficie_ha, 4),
            )
        )
    session.flush()

    t0 = datetime(2026, 3, 12, 8, 30, tzinfo=UTC)
    lot = lots.creer_lot(
        session,
        prod,
        None,
        "anacarde",
        [(parcelles[0].id, 1200), (parcelles[1].id, 1200)],
        horodatage=t0,
        lieu=(7.9115, 1.9515),
        donnees={"sacs": 30, "conditionnement": "sacs de jute de 80 kg"},
    )
    for i, type_ in enumerate(("propriete", "garde")):
        t = chaine.creer_transfert(session, lot, prod, coop, type_)
        chaine.signer_transfert(session, t, coop, None, horodatage=t0 + timedelta(hours=24, minutes=5 * i))
    lots.ajouter_evenement(
        session,
        lot,
        "collecte",
        coop,
        None,
        horodatage=t0 + timedelta(hours=26),
        lieu=(7.928, 1.976),
        quantite_entree_kg=2400,
        quantite_sortie_kg=2392,
        # Prix FICTIF payé au producteur (part de revenu affichée sur la page de scan, A9.5)
        donnees={"centre": "Centre de collecte de Savalou", "prix_producteur_fcfa_kg": 400},
    )
    lots.ajouter_evenement(
        session,
        lot,
        "sechage",
        coop,
        None,
        horodatage=t0 + timedelta(hours=50),
        lieu=(7.928, 1.976),
        quantite_entree_kg=2392,
        quantite_sortie_kg=2330,
        donnees={"methode": "séchage solaire sur bâches", "duree_jours": 4, "humidite_finale_pct": 7.5},
    )
    lots.ajouter_evenement(
        session,
        lot,
        "inspection",
        coop,
        None,
        horodatage=t0 + timedelta(days=6),
        lieu=(7.928, 1.976),
        donnees={
            "kor_lbs": 49,
            "humidite_pct": 7.5,
            "defauts_pct": 3,
            "grainage_noix_kg": 178,
            "inspecteur": "Laboratoire Qualité Démo",
        },
    )
    lot.grade = "A"
    lots.ajouter_evenement(
        session,
        lot,
        "stockage",
        coop,
        None,
        horodatage=t0 + timedelta(days=6, hours=4),
        lieu=(7.918, 1.966),
        donnees={"entrepot": "Magasin de Savalou"},
    )
    lots.ajouter_evenement(
        session,
        lot,
        "conditionnement",
        coop,
        None,
        horodatage=t0 + timedelta(days=19),
        lieu=(7.918, 1.966),
        quantite_entree_kg=2330,
        quantite_sortie_kg=2325,
        donnees={"sacs": 29, "emballage": "sacs de jute neufs de 80 kg, plombés"},
    )
    for i, type_ in enumerate(("propriete", "garde")):
        t = chaine.creer_transfert(session, lot, coop, expo, type_)
        chaine.signer_transfert(
            session, t, expo, None, horodatage=t0 + timedelta(days=19, hours=6, minutes=5 * i)
        )
    depart = t0 + timedelta(days=20)
    transport = chaine.creer_transport(
        session,
        lot,
        expo,
        None,
        transporteur=transp,
        vehicule="BJ 4521 RB",
        chauffeur="Comlan Zinsou",
        itineraire=SAVALOU_COTONOU,
        origine="Magasin de Savalou",
        destination="Port autonome de Cotonou",
        depart_le=depart,
    )
    points = simuler_trajet(SAVALOU_COTONOU, depart, nb_points=40, vitesse_kmh=45)
    chaine.enregistrer_points_gps(session, transport, points, simule=True)
    chaine.enregistrer_mesures(
        session,
        transport=transport,
        entrepot_id=None,
        mesures=simuler_mesures(depart, points[-1][2], pas_min=30),
    )
    port = session.scalar(select(PointControle).where(PointControle.type == "port"))
    position_port = lat_lon(session, port.geom)
    chaine.livrer(
        session,
        transport,
        expo,
        None,
        code_scanne=lot.code,
        signature_nom="Mariam Sanni",
        signature_image=None,
        photo_fichier_id=_fichier(session, "livraison-port.png", (90, 110, 160)).id,
        position=position_port,
        horodatage=points[-1][2] + timedelta(minutes=20),
    )
    lots.ajouter_evenement(
        session,
        lot,
        "douane",
        expo,
        None,
        horodatage=points[-1][2] + timedelta(hours=20),
        point_controle_id=port.id,
        donnees={
            "declaration": "DEMO-2026-000417 (fictive)",
            "statut": "dédouané",
            "conteneur": "MSKU 123456-7 (fictif)",
        },
    )
    lots.ajouter_evenement(
        session,
        lot,
        "export",
        expo,
        None,
        horodatage=points[-1][2] + timedelta(days=3),
        point_controle_id=port.id,
        quantite_entree_kg=2325,
        quantite_sortie_kg=2318,
        donnees={
            "navire": "MV Démo Atlantique (fictif)",
            "destination": "Rotterdam, Pays-Bas",
            "pays_destination": "NL",
            "prix_fob_fcfa_kg": 750,  # prix FICTIF
        },
    )
    # Le code du lot vedette est publié dans les paramètres : l'accueil et le script de démo le retrouvent
    session.merge(
        Parametre(
            cle="lot_vedette", valeur=lot.code, description="Code du lot de démonstration Savalou → Cotonou"
        )
    )
    session.flush()
    return lot


# Densité d'arbres par filière (arbres/ha) et espèces associées : valeurs de démonstration plausibles
ARBRES = {
    "anacarde": ((70, 140), ["anacardier"]),
    "karite": ((15, 45), ["karité", "néré"]),
    "ananas": ((0, 12), ["palmier à huile", "manguier"]),
    "soja": ((0, 15), ["karité", "néré"]),
}


def _environnement_demo(session: Session) -> None:
    """Arbres par hectare (agroforesterie) et engrais minéraux (empreinte carbone) sur les parcelles du volume.

    Générateur aléatoire séparé : les tirages du reste du seed (et donc la détection des fraudes) ne changent pas."""
    aleas = random.Random(GRAINE + 7)
    parcelles = session.scalars(
        select(Parcelle).where(Parcelle.arbres_par_ha.is_(None)).order_by(Parcelle.commune, Parcelle.nom)
    ).all()
    for p in parcelles:
        (bas, haut), especes = ARBRES[p.filiere]
        p.arbres_par_ha = round(aleas.uniform(bas, haut))
        p.especes_arbres = especes if p.arbres_par_ha else []
        if p.filiere not in ("soja", "ananas") or p.mode == "bio" or aleas.random() > 0.5:
            continue
        recolte = session.scalar(select(func.min(Recolte.date)).where(Recolte.parcelle_id == p.id))
        if recolte is None:
            continue
        a = ActiviteCulturale(
            parcelle_id=p.id,
            type="entretien",
            date=recolte - timedelta(days=75),
            details={"operation": "fertilisation"},
        )
        session.add(a)
        session.flush()
        engrais = [("NPK 15-15-15", round(aleas.uniform(100, 200)))]
        if p.filiere == "ananas" and aleas.random() < 0.5:
            engrais.append(("Urée 46 %", 50))
        for nom, dose in engrais:
            session.add(
                Intrant(
                    activite_id=a.id,
                    nom=nom,
                    categorie="engrais",
                    dose=dose,
                    unite="kg/ha",
                    fournisseur="Agro-Intrants Bénin (fictif)",
                )
            )
    session.flush()


def _conformite_demo(session: Session, orgs: dict[str, Organisation], vedette: Lot) -> None:
    """Certificats, analyses de laboratoire [SIMULÉ] et non-conformité de démonstration (données FICTIVES)."""
    from app.conformite import labo
    from app.conformite.regles import date_expiration

    aujourd_hui = date.today()
    certificateur = orgs["certificateur"]

    def certificat(standard: str, org: Organisation, emise: date, duree_mois: int, numero: str) -> None:
        session.add(
            Certification(
                standard=standard,
                organisation_id=org.id,
                statut="emise",
                certificateur_org_id=certificateur.id,
                numero=numero,
                emise_le=emise,
                expire_le=date_expiration(emise, duree_mois),
            )
        )

    # Coopérative de Savalou : Fairtrade valide ; exportateur : HACCP qui expire dans 20 jours (rappel J-30)
    certificat("fairtrade", orgs["cooperative"], date(2025, 6, 1), 36, "TB-CERT-FAIRTRADE-2025-DEMO01")
    haccp = aujourd_hui + timedelta(days=20)
    certificat("haccp", orgs["exportateur"], date(haccp.year - 1, haccp.month, 1), 12, "TB-CERT-HACCP-DEMO02")
    session.flush()
    hacc = session.scalar(select(Certification).where(Certification.numero == "TB-CERT-HACCP-DEMO02"))
    hacc.expire_le = haccp
    # Karité : certificat bio expiré (passera au statut « expiree » à la prochaine vérification)
    certificat("bio", orgs["transformateur"], date(2024, 1, 15), 12, "TB-CERT-BIO-2024-DEMO03")
    # Analyses du lot vedette par le laboratoire de démonstration [SIMULÉ], toutes conformes
    for type_, valeur in (("aflatoxines", 1.2), ("residus_pesticides", 0.004), ("humidite", 7.6)):
        labo.enregistrer_analyse(
            session,
            vedette,
            orgs["laboratoire"],
            type_,
            valeur,
            utilisateur=None,
            simule=True,
            preleve_le=date(2026, 3, 19),
        )
    # Non-conformité mineure en cours de traitement
    session.add(
        NonConformite(
            objet_type="organisation",
            objet_id=str(orgs["transformateur"].id),
            organisation_id=orgs["transformateur"].id,
            description="Registre des températures de l'unité de transformation incomplet (audit interne).",
            gravite="mineure",
            action_corrective="Relevé quotidien affiché et signé par le chef d'équipe.",
            statut="en_cours",
            echeance=aujourd_hui + timedelta(days=45),
            origine="audit",
        )
    )


def _economie_demo(session: Session, orgs: dict[str, Organisation]) -> None:
    """Place de marché et financement de démonstration (données FICTIVES, paiements SIMULÉS)."""
    from app.economie import contrats, finance, marche, paiements
    from app.economie.regles import echeancier

    aujourd_hui = date.today()
    marche.assurer_prix_reference(session)
    coop, expo, acheteur, banque, prod = (
        orgs["cooperative"],
        orgs["exportateur"],
        orgs["acheteur"],
        orgs["banque"],
        orgs["producteur"],
    )
    # Offres : lots disponibles détenus et possédés par des coopératives (un par filière, le premier aux enchères)
    vus = set()
    for x in session.scalars(
        select(Lot)
        .join(Organisation, Organisation.id == Lot.proprietaire_org_id)
        .where(Organisation.type_acteur == "cooperative", Lot.statut.in_(("cree", "stocke")))
        .order_by(Lot.code)
    ).all():
        if x.filiere in vus or x.detenteur_org_id != x.proprietaire_org_id:
            continue
        vus.add(x.filiere)
        prix = {"anacarde": 420, "ananas": 180, "soja": 290, "karite": 210}[x.filiere]
        enchere = x.filiere == "anacarde"
        marche.creer_annonce(
            session,
            session.get(Organisation, x.proprietaire_org_id),
            {
                "type": "offre",
                "filiere": x.filiere,
                "quantite_kg": round(x.quantite_kg_courante, 1),
                "prix_fcfa_kg": prix,
                "enchere": enchere,
                "date_fin": datetime.now(UTC) + timedelta(days=2) if enchere else None,
                "prix_reserve": prix + 20 if enchere else None,
                "description": "Lot tracé de la parcelle au magasin (démonstration)",
            },
            x,
        )
    # Demandes d'achat
    for auteur, filiere, q, prix in (
        (acheteur, "anacarde", 2000, 440),
        (expo, "soja", 5000, 300),
        (acheteur, "karite", 1500, 230),
    ):
        marche.creer_annonce(
            session,
            auteur,
            {"type": "demande", "filiere": filiere, "quantite_kg": q, "prix_fcfa_kg": prix, "grade_min": "B"},
            None,
        )
    # Contrats passés payés (prix observés sur la plateforme) : sans lot, signés il y a 1 à 3 mois
    for k, (q, prix) in enumerate(((3000, 395), (2500, 405), (4000, 412))):
        c = contrats.proposer(
            session, expo, vendeur=coop, acheteur=expo, filiere="anacarde", quantite_kg=q, prix_fcfa_kg=prix,
            conditions={"mode_paiement": "mobile_money", "historique": True},
        )  # fmt: skip
        contrats.signer_contrat(session, c, coop)
        c.signe_le = datetime.now(UTC) - timedelta(days=30 * (3 - k))
        f = contrats.facture_de(session, c)
        p = paiements.creer(
            session, objet_type="facture", objet_id=f.id, canal="mtn", montant_fcfa=f.montant_fcfa,
            payeur_org_id=expo.id, beneficiaire_org_id=coop.id, telephone="+22997000005",
        )  # fmt: skip
        paiements.simuler_operateur(session, p.reference, "succes")
    # Financement du producteur de démonstration : consentement, crédit en cours, demande en attente
    finance.accorder(session, prod, banque, "score_credit")
    credit = finance.demander_credit(
        session, prod, banque, type_="microcredit", montant=300_000, duree_mois=6, objet="Achat de sacs et bâches de séchage",
        contrat=None,
    )  # fmt: skip
    credit.statut, credit.taux_annuel, credit.decide_le = (
        "accorde",
        0.12,
        datetime.now(UTC) - timedelta(days=95),
    )
    debut = aujourd_hui - timedelta(days=95)
    for ligne in echeancier(300_000, 0.12, 6, debut):
        payee = ligne["date"] < aujourd_hui
        session.add(
            EcheanceCredit(
                credit_id=credit.id,
                numero=ligne["numero"],
                date=ligne["date"],
                montant_fcfa=ligne["montant"],
                capital_fcfa=ligne["capital"],
                interets_fcfa=ligne["interets"],
                paye_fcfa=ligne["montant"] if payee else 0,
                payee=payee,
            )  # fmt: skip
        )
    finance.demander_credit(
        session, prod, banque, type_="prefinancement", montant=450_000, duree_mois=8,
        objet="Préfinancement de la campagne 2027", contrat=None,
    )  # fmt: skip
    # Assurance indicielle : période de juillet passée ; seuil de démonstration fixé au-dessus de la pluie simulée
    # pour que « Évaluer les polices » montre un déclenchement (hypothèse de démo affichée comme telle)
    juillet = (date(aujourd_hui.year, 7, 1), date(aujourd_hui.year, 7, 31))
    cumul = finance.pluie_cumulee("Savalou", *juillet)
    finance.souscrire(
        session, prod, filiere="anacarde", commune="Savalou", debut=juillet[0], fin=juillet[1],
        seuil_mm=round(cumul + 25), indemnite=150_000,
    )  # fmt: skip
    finance.candidater(session, prod, "BIO-DEMO")
    # Nœud validateur du consortium : le Bureau Certif Bénin valide les livraisons (libération des séquestres).
    # Inscrit sur la chaîne au déploiement des contrats, ou à sa première validation.
    from eth_account import Account

    from app.core.securite import chiffrer

    if session.scalar(select(Noeud).where(Noeud.organisation_id == orgs["certificateur"].id)) is None:
        compte = Account.create()
        session.add(
            Noeud(
                organisation_id=orgs["certificateur"].id,
                adresse=compte.address,
                cle_chiffree=chiffrer(compte.key.hex()),
            )
        )
    session.flush()


def _pilotage_demo(session: Session, orgs: dict[str, Organisation]) -> None:
    """P6 : 2ᵉ nœud (coopérative) pour la démonstration des votes, diffusions, événement, forum, messages,
    attestation, litige en instruction, rapport planifié. Contenus FICTIFS."""
    from eth_account import Account

    from app.api.communication import DiffusionEntree, destinataires
    from app.conformite.notifications import notifier_organisations
    from app.core.securite import chiffrer
    from app.modeles import (
        Contrat,
        Diffusion,
        Litige,
        Message,
        RapportPlanifie,
        ReponseForum,
        ResultatQuiz,
        SujetForum,
        Utilisateur,
    )
    from app.pilotage.rapports import prochain_lundi

    telephones = {
        "producteur": "+22997000001",
        "cooperative": "+22997000002",
        "exportateur": "+22997000005",
        "acheteur": "+22997000007",
        "institution": "+22997000009",
        "transformateur": "+22997000011",
    }

    def utilisateur(cle: str) -> Utilisateur:
        # Par téléphone : dans une même transaction, les dates de création sont identiques
        return trouver_par_telephone(session, telephones[cle])

    coop, koffi, acheteur = orgs["cooperative"], utilisateur("producteur"), utilisateur("acheteur")
    afi, ministere = utilisateur("cooperative"), utilisateur("institution")
    if session.scalar(select(Noeud).where(Noeud.organisation_id == coop.id)) is None:
        compte = Account.create()
        session.add(
            Noeud(organisation_id=coop.id, adresse=compte.address, cle_chiffree=chiffrer(compte.key.hex()))
        )
    koffi.preferences_notification = {"canaux": ["app", "push", "sms"]}
    aujourd_hui = date.today()
    for emetteur, auteur, entree in (
        (coop, afi, DiffusionEntree(type="avis", titre="Collecte des noix samedi",
                                    contenu="Apportez vos noix séchées (≤ 10 % d'humidité) au magasin de Savalou.",
                                    filiere="anacarde")),
        (coop, afi, DiffusionEntree(type="formation", titre="Atelier séchage et stockage",
                                    contenu="Démonstration pratique au centre de collecte, suivie du quiz.",
                                    date_evenement=aujourd_hui + timedelta(days=9), lieu="Savalou")),
        (orgs["institution"], ministere, DiffusionEntree(type="campagne", titre="Campagne de commercialisation",
                                                         contenu="Ouverture de la campagne : prix plancher affiché "
                                                         "dans les marchés (DÉMO).")),
    ):  # fmt: skip
        cibles = destinataires(session, emetteur, entree)
        d = Diffusion(organisation_id=emetteur.id, auteur_id=auteur.id, type=entree.type, titre=entree.titre,
                      contenu=entree.contenu, cible={"filiere": entree.filiere, "organisations": [str(o) for o in cibles]},
                      date_evenement=entree.date_evenement, lieu=entree.lieu)  # fmt: skip
        session.add(d)
        session.flush()
        # Notifications réservées aux comptes de démonstration (pas de notification pour les 200 producteurs)
        d.nb_destinataires = len(
            notifier_organisations(
                session,
                [o for o in cibles if o == orgs["producteur"].id],
                type_=f"diffusion_{entree.type}",
                titre=f"{emetteur.nom} : {entree.titre}",
                contenu=entree.contenu,
                lien=f"/diffusions/{d.id}",
                objet_id=str(d.id),
            )  # fmt: skip
        )
    sujet = SujetForum(auteur_id=koffi.id, filiere="anacarde", titre="Comment savoir si mes noix sont sèches ?",
                       contenu="Mes noix sèchent depuis 2 jours. Comment vérifier sans humidimètre ?")  # fmt: skip
    session.add(sujet)
    session.flush()
    session.add(ReponseForum(sujet_id=sujet.id, auteur_id=afi.id,
                             contenu="Secouez une poignée : une noix sèche « sonne ». Sinon, le magasin a un "
                             "humidimètre."))  # fmt: skip
    session.add(SujetForum(auteur_id=utilisateur("transformateur").id, filiere="karite",
                           titre="Achat d'amandes de karité grade A", contenu="Nous cherchons 5 t d'amandes bien "
                           "séchées pour janvier. Contactez-nous par la messagerie."))  # fmt: skip
    session.add_all([
        Message(expediteur_id=acheteur.id, destinataire_id=koffi.id,
                contenu="Bonjour, votre prochain lot d'anacarde sera-t-il disponible en mars ?"),
        Message(expediteur_id=koffi.id, destinataire_id=acheteur.id, lu=True,
                contenu="Oui, environ 2 tonnes, séchées et tracées."),
    ])  # fmt: skip
    session.add(ResultatQuiz(utilisateur_id=koffi.id, module="anacarde-sechage", score=1.0, reussi=True,
                             numero_attestation="ATT-2026-DEMO01"))  # fmt: skip
    contrat = session.scalar(
        select(Contrat)
        .where(Contrat.acheteur_org_id == orgs["exportateur"].id)
        .order_by(Contrat.cree_le)
        .limit(1)
    )
    if contrat is not None:
        session.add(
            Litige(
                numero="LIT-2026-DEMO01",
                type="litige",
                plaignant_org_id=orgs["exportateur"].id,
                defendeur_org_id=contrat.vendeur_org_id,
                contrat_id=contrat.id,
                lot_id=contrat.lot_id,
                motif="quantite",
                statut="en_instruction",
                cree_par=utilisateur("exportateur").id,
                arbitre_id=ministere.id,
                description="Écart de 40 kg entre le poids facturé et le poids pesé à la réception.",
                echanges=[
                    {
                        "auteur": "Afi Dossa",
                        "organisation": coop.nom,
                        "arbitre": False,
                        "texte": "La pesée de départ est enregistrée dans la chaîne du lot.",
                        "le": datetime.now(UTC).isoformat(),
                    }
                ],
            )  # fmt: skip
        )
    session.add(RapportPlanifie(utilisateur_id=afi.id, tableau="cooperative", format="pdf",
                                prochain_envoi=prochain_lundi(aujourd_hui)))  # fmt: skip
    session.flush()


def seeder(
    session: Session,
    nb_producteurs: int = 200,
    fraudes: bool = True,
    campagne_precedente: bool = True,
    maintenant: datetime | None = None,
) -> dict:
    initialiser(session)
    if session.scalar(select(Organisation).where(Organisation.nom == MARQUEUR)) is not None:
        return {"deja_fait": True}
    orgs = _comptes_demo(session)
    vedette = _lot_vedette(session, orgs)
    _volume(session, orgs, nb_producteurs)
    session.flush()
    _environnement_demo(session)
    _conformite_demo(session, orgs, vedette)
    _economie_demo(session, orgs)
    _pilotage_demo(session, orgs)
    session.flush()
    injection = {"fraudes": 0, "ndvi": 0}
    if fraudes:
        from app.scripts.fraudes import injecter

        injection = injecter(session, orgs, vedette)
    # Seed final (P7) : campagne 2025 (≈ 600 lots de plus → ≈ 1 000) et transports en cours (jumeau numérique).
    # Après les fraudes, pour ne pas modifier leur tirage ni leur vérité terrain.
    transports_en_route = 0
    if campagne_precedente:
        from app.scripts.seed_final import campagne_2025, transports_en_cours

        campagne_2025(session, orgs)
        transports_en_route = transports_en_cours(session, orgs, maintenant)
    return {
        "deja_fait": False,
        "lot_vedette": vedette.code,
        "organisations": session.scalar(text("SELECT count(*) FROM organisation")),
        "parcelles": session.scalar(text("SELECT count(*) FROM parcelle")),
        "lots": session.scalar(text("SELECT count(*) FROM lot")),
        "evenements": session.scalar(text("SELECT count(*) FROM evenement")),
        "fraudes_injectees": injection["fraudes"],
        "transports_en_cours": transports_en_route,
    }


def main() -> None:
    with FabriqueSession() as session:
        resultat = seeder(session)
        session.commit()
    if resultat["deja_fait"]:
        print("Seed déjà présent : rien à faire")
    else:
        print(
            f"Seed terminé : {resultat['organisations']} organisations, {resultat['parcelles']} parcelles, "
            f"{resultat['lots']} lots, {resultat['evenements']} événements, {resultat['fraudes_injectees']} fraudes "
            f"injectées. Lot vedette : {resultat['lot_vedette']}"
        )


if __name__ == "__main__":
    main()
