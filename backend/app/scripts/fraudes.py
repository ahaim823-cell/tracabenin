"""Fraudes injectées dans les données de démonstration, avec leur vérité terrain (SPEC §7, A7.c1-c4).

Toutes les fraudes sont FICTIVES et volontaires : elles servent à mesurer la détection (rappel, faux positifs).
La vérité terrain est enregistrée dans le paramètre « verite_terrain » et exportable :
    python -m app.scripts.evaluer_detection           # analyse + rapport rappel / faux positifs

Fraudes (graine fixe) :
- 10 récoltes au rendement multiplié par 5 ;
- 8 lots au bilan matière négatif (pesée gonflée de 12 % : marchandise d'origine inconnue ajoutée) ;
- 6 transports déviés de 15 km de l'itinéraire prévu (et 6 transports normaux comme témoins) ;
- 5 producteurs inscrits en double (nom réécrit, même téléphone, parcelle superposée) ;
- 5 lots déclarés deux fois (récolte et lot dupliqués).
Imagerie SIMULÉE : 4 parcelles déboisées après 2020 et 4 parcelles en stress hydrique.
"""

import random
from datetime import timedelta

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.securite import chiffrer, dechiffrer
from app.modeles import (
    ActiviteCulturale,
    Evenement,
    Exploitation,
    Lot,
    LotParcelle,
    Organisation,
    Parametre,
    Parcelle,
    Recolte,
    Utilisateur,
)
from app.services import chaine, lots

GRAINE = 7777
NB = {"rendement": 10, "bilan_matiere": 8, "itineraire": 6, "doublon_producteur": 5, "doublon_lot": 5}
NB_TEMOINS_TRANSPORT = 6
NB_NDVI = {"deforestation": 4, "stress": 4}
COTONOU_PORT = (6.348, 2.430)


def _variante_nom(nom: str, k: int) -> str:
    """Nom réécrit comme le ferait un fraudeur (ou une saisie négligente) : ordre, casse, lettre doublée."""
    mots = nom.split()
    if k % 3 == 0:
        return " ".join(reversed(mots))
    if k % 3 == 1:
        return nom.upper()
    dernier = mots[-1]
    return " ".join(mots[:-1] + [dernier[:2] + dernier[1] + dernier[2:]])


def _dernier_horodatage(session: Session, lot: Lot):
    return session.scalar(select(func.max(Evenement.horodatage)).where(Evenement.lot_id == lot.id))


def injecter(session: Session, orgs_demo: dict[str, Organisation], vedette: Lot) -> dict:
    aleas = random.Random(GRAINE)
    verite: list[dict] = []
    deja: set = {vedette.id}

    # Lots ordinaires (un par parcelle), triés pour un tirage reproductible. Correction P6 : le tri se faisait par
    # code de lot, or ces codes sont tirés au hasard (secrets) : les fraudes changeaient à chaque seed. Le couple
    # (nom de l'organisation, nom de la parcelle) est déterministe et unique dans le seed.
    lignes = session.execute(
        select(Lot, LotParcelle.parcelle_id)
        .join(LotParcelle, LotParcelle.lot_id == Lot.id)
        .join(Parcelle, Parcelle.id == LotParcelle.parcelle_id)
        .join(Organisation, Organisation.id == Parcelle.organisation_id)
        .where(Lot.id != vedette.id)
        .order_by(Organisation.nom, Parcelle.nom)
    ).all()
    collectes = [(lot, p) for lot, p in lignes if lot.statut == "stocke"]
    tous = list(lignes)
    aleas.shuffle(collectes)
    aleas.shuffle(tous)

    def tirer(pool, n):
        choisis = []
        for lot, parcelle_id in pool:
            if len(choisis) == n:
                break
            if lot.id in deja or parcelle_id in deja:
                continue
            deja.update({lot.id, parcelle_id})
            choisis.append((lot, parcelle_id))
        return choisis

    # 1. Rendements × 5 (la récolte déclarée est gonflée)
    for _lot, parcelle_id in tirer(tous, NB["rendement"]):
        r = session.scalar(select(Recolte).where(Recolte.parcelle_id == parcelle_id))
        r.quantite_kg = round(r.quantite_kg * 5, 1)
        r.rendement_estime = round((r.rendement_estime or 0) * 5, 4)
        verite.append({"type": "rendement", "objet_type": "recolte", "objet_id": str(r.id),
                       "description": "Récolte déclarée × 5"})  # fmt: skip

    # 2. Bilans matière négatifs : pesée gonflée de 12 %
    for lot, _ in tirer(collectes, NB["bilan_matiere"]):
        coop = session.get(Organisation, lot.detenteur_org_id)
        q = lot.quantite_kg_courante
        lots.ajouter_evenement(
            session, lot, "pesee", coop, None,
            horodatage=_dernier_horodatage(session, lot) + timedelta(days=1),
            quantite_entree_kg=q, quantite_sortie_kg=round(q * 1.12, 1),
            donnees={"balance": "pont-bascule du magasin"},
        )  # fmt: skip
        verite.append({"type": "bilan_matiere", "objet_type": "lot", "objet_id": str(lot.id),
                       "description": "Pesée gonflée de 12 % (sorties > entrées)"})  # fmt: skip

    # 3. Transports : 6 déviés de 15 km, 6 témoins sans déviation
    from app.simulateurs.trajet import simuler_trajet

    transports = tirer(collectes, NB["itineraire"] + NB_TEMOINS_TRANSPORT)
    for i, (lot, parcelle_id) in enumerate(transports):
        coop = session.get(Organisation, lot.detenteur_org_id)
        p = session.get(Parcelle, parcelle_id)
        lat, lon = session.execute(
            select(
                func.ST_Y(func.ST_Centroid(Parcelle.geom)), func.ST_X(func.ST_Centroid(Parcelle.geom))
            ).where(Parcelle.id == p.id)
        ).one()
        depart_pos = (float(lat), float(lon))
        itineraire = [depart_pos, COTONOU_PORT]
        depart = _dernier_horodatage(session, lot) + timedelta(days=2)
        devie = i < NB["itineraire"]
        t = chaine.creer_transport(
            session, lot, coop, None, transporteur=orgs_demo["transporteur"],
            vehicule=f"BJ {3100 + i} RB", chauffeur="Chauffeur de démonstration",
            itineraire=itineraire, origine=f"Magasin de {p.commune}", destination="Port autonome de Cotonou",
            depart_le=depart,
        )  # fmt: skip
        points = simuler_trajet(
            itineraire, depart, nb_points=20, deviation_km=15 if devie else 0, graine=100 + i
        )
        chaine.enregistrer_points_gps(session, t, points, simule=True)
        if devie:
            verite.append({"type": "itineraire", "objet_type": "transport", "objet_id": str(t.id),
                           "description": "Détour de 15 km"})  # fmt: skip

    # 4. Producteurs en double : nom réécrit, même téléphone, parcelle superposée (décalée de ≈ 20 m)
    from app.scripts.seed import _organisation

    producteurs = session.scalars(
        select(Organisation)
        .where(Organisation.type_acteur == "producteur", Organisation.id != orgs_demo["producteur"].id)
        .order_by(Organisation.nom, Organisation.id)
    ).all()
    candidats = [o for o in producteurs if o.id not in deja]
    aleas.shuffle(candidats)
    for k, original in enumerate(candidats[: NB["doublon_producteur"]]):
        deja.add(original.id)
        utilisateur = session.scalar(select(Utilisateur).where(Utilisateur.organisation_id == original.id))
        doublon = _organisation(
            session, "producteur", "Exploitation " + _variante_nom(utilisateur.nom, k), original.commune,
            original.departement,
        )  # fmt: skip
        doublon.telephone_chiffre = chiffrer(dechiffrer(utilisateur.telephone_chiffre))
        source = session.scalar(
            select(Parcelle).where(Parcelle.organisation_id == original.id).order_by(Parcelle.nom)
        )
        exploitation = Exploitation(
            organisation_id=doublon.id, nom=doublon.nom, commune=original.commune, cultures=[source.filiere]
        )
        session.add(exploitation)
        session.flush()
        copie = Parcelle(
            exploitation_id=exploitation.id, organisation_id=doublon.id, nom=f"{source.nom} bis",
            filiere=source.filiere, varietes=source.varietes,
            geom=session.scalar(select(func.ST_Translate(Parcelle.geom, 0.0002, 0.0001)).where(Parcelle.id == source.id)),
            superficie_ha=source.superficie_ha, commune=source.commune, departement=source.departement,
        )  # fmt: skip
        session.add(copie)
        verite.append({"type": "doublon_producteur", "objet_type": "organisation", "objet_id": str(doublon.id),
                       "description": f"Double inscription de « {original.nom} »"})  # fmt: skip
    session.flush()

    # 5. Lots déclarés deux fois : récolte dupliquée puis second lot identique
    for lot, parcelle_id in tirer(tous, NB["doublon_lot"]):
        r = session.scalar(select(Recolte).where(Recolte.parcelle_id == parcelle_id))
        a = ActiviteCulturale(
            parcelle_id=parcelle_id, type="recolte", date=r.date, details={"quantite_kg": r.quantite_kg}
        )
        session.add(a)
        session.flush()
        session.add(
            Recolte(parcelle_id=parcelle_id, activite_id=a.id, date=r.date, quantite_kg=r.quantite_kg,
                    rendement_estime=r.rendement_estime)
        )  # fmt: skip
        session.flush()
        proprietaire = session.get(Organisation, session.get(Parcelle, parcelle_id).organisation_id)
        h0 = session.scalar(
            select(func.min(Evenement.horodatage)).where(Evenement.lot_id == lot.id)
        ) + timedelta(hours=3)
        copie = lots.creer_lot(
            session, proprietaire, None, lot.filiere, [(parcelle_id, lot.quantite_kg_initiale)], horodatage=h0
        )
        verite.append({"type": "doublon_lot", "objet_type": "lot", "objet_id": str(copie.id),
                       "description": f"Second lot pour la même récolte que {lot.code}"})  # fmt: skip

    # Imagerie SIMULÉE : parcelles déboisées après 2020 et parcelles en stress hydrique
    parcelles = session.scalars(
        select(Parcelle.id)
        .where(Parcelle.organisation_id != orgs_demo["producteur"].id)
        .order_by(Parcelle.nom)
    ).all()
    libres = [p for p in parcelles if p not in deja]
    aleas.shuffle(libres)
    scenarios = {}
    for scenario, n in NB_NDVI.items():
        for p in libres[:n]:
            scenarios[str(p)] = scenario
        libres = libres[n:]

    session.merge(
        Parametre(cle="scenarios_ndvi", valeur=scenarios, description="Scénarios NDVI SIMULÉS (seed)")
    )
    session.merge(
        Parametre(
            cle="verite_terrain",
            valeur={"fraudes": verite, "ndvi": scenarios},
            description="Fraudes injectées dans le seed (vérité terrain pour mesurer la détection)",
        )
    )
    # Superficie de la parcelle superposée recalculée par PostGIS
    session.execute(
        text("UPDATE parcelle SET superficie_ha = ST_Area(geom::geography) / 10000 WHERE nom LIKE '% bis'")
    )
    session.flush()
    return {"fraudes": len(verite), "ndvi": len(scenarios)}
