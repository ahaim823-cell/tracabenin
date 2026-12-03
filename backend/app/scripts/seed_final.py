"""Seed final (P7) : campagne 2025 et transports en cours, pour atteindre ≈ 1 000 lots (SPEC §7).

Ajouté APRÈS l'injection des fraudes : la vérité terrain de P3 (34 fraudes) n'est pas modifiée, et le tirage
des fraudes reste celui de P3 (il suppose une récolte par parcelle).

- Campagne 2025 : une récolte par parcelle ordinaire, livrée en 1 ou 2 lots (≈ 60 / 40 %), collectés par la
  coopérative, séchés et stockés. Les deux lots d'une même récolte n'ont ni la même quantité ni la même date
  (≥ 5 jours d'écart) : ils ne ressemblent pas à un lot déclaré deux fois (règle doublon_lot : ± 1 %, < 48 h).
- Transports en cours (jumeau numérique, A19.8) : 8 lots stockés partent des magasins de commune vers le
  port de Cotonou ; trace GPS SIMULÉE jusqu'à une position intermédiaire, sans déviation.
"""

import random
from datetime import UTC, date, datetime, timedelta
from itertools import zip_longest

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modeles import (
    ActiviteCulturale,
    Adhesion,
    Entrepot,
    Evenement,
    Filiere,
    Lot,
    LotParcelle,
    Organisation,
    Parcelle,
    Recolte,
    Transport,
)
from app.services import chaine, lots

GRAINE = 2025
RENDEMENTS = {"anacarde": (0.35, 0.65), "ananas": (40, 60), "soja": (0.9, 1.4), "karite": (0.3, 0.6)}
MOIS_RECOLTE = {"anacarde": 3, "ananas": 5, "soja": 10, "karite": 7}
COTONOU_PORT = (6.348, 2.430)
NB_TRANSPORTS_EN_COURS = 8


def campagne_2025(session: Session, orgs_demo: dict[str, Organisation]) -> int:
    aleas = random.Random(GRAINE)
    # Coopérative en cours de chaque producteur, et son magasin
    coop_de = dict(session.execute(select(Adhesion.producteur_org_id, Adhesion.cooperative_id)).all())
    magasin_de = {e.organisation_id: e for e in session.scalars(select(Entrepot).order_by(Entrepot.nom))}
    exclues = {orgs_demo["producteur"].id}
    parcelles = session.scalars(
        select(Parcelle)
        .join(Organisation, Organisation.id == Parcelle.organisation_id)
        .where(Organisation.type_acteur == "producteur", Parcelle.organisation_id.not_in(exclues))
        .where(~Parcelle.nom.like("% bis"))  # parcelles des doublons injectés : pas d'historique
        .order_by(Parcelle.nom)
    ).all()
    crees = 0
    for p in parcelles:
        org = session.get(Organisation, p.organisation_id)
        if p.filiere not in RENDEMENTS:
            continue
        bas, haut = RENDEMENTS[p.filiere]
        quantite = round(p.superficie_ha * aleas.uniform(bas, haut) * 1000, 1)
        jour = date(2025, MOIS_RECOLTE[p.filiere], aleas.randint(1, 28))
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
        livre = quantite * 0.98
        parts = [livre] if aleas.random() < 0.5 else [round(livre * 0.6, 1), round(livre * 0.38, 1)]
        h = datetime(jour.year, jour.month, jour.day, 9, tzinfo=UTC)
        for k, q in enumerate(parts):
            h0 = h + timedelta(days=k * aleas.randint(5, 15))
            lot = lots.creer_lot(session, org, None, p.filiere, [(p.id, round(q, 1))], horodatage=h0)
            lot.cree_le = h0  # date réelle de la campagne 2025 (tri chronologique, règle doublon_lot)
            crees += 1
            coop = session.get(Organisation, coop_de.get(org.id)) if org.id in coop_de else None
            if coop is None:
                continue
            frais = p.filiere == "ananas"
            for i, type_ in enumerate(("propriete", "garde")):
                t = chaine.creer_transfert(session, lot, org, coop, type_)
                chaine.signer_transfert(session, t, coop, None, horodatage=h0 + timedelta(hours=4 + i))
            q0 = lot.quantite_kg_courante
            lots.ajouter_evenement(
                session, lot, "collecte", coop, None,
                horodatage=h0 + timedelta(hours=8 if frais else 30),
                quantite_entree_kg=q0, quantite_sortie_kg=round(q0 * aleas.uniform(0.985, 0.998), 1),
            )  # fmt: skip
            if not frais:
                q0 = lot.quantite_kg_courante
                lots.ajouter_evenement(
                    session, lot, "sechage", coop, None,
                    horodatage=h0 + timedelta(hours=60),
                    quantite_entree_kg=q0, quantite_sortie_kg=round(q0 * aleas.uniform(0.96, 0.99), 1),
                )  # fmt: skip
            magasin = magasin_de.get(coop.id)
            lots.ajouter_evenement(
                session, lot, "stockage", coop, None,
                horodatage=h0 + timedelta(hours=20 if frais else 72),
                donnees={"entrepot": magasin.nom if magasin else None},
            )  # fmt: skip
    session.flush()
    return crees


def transports_en_cours(
    session: Session, orgs_demo: dict[str, Organisation], maintenant: datetime | None = None
) -> int:
    """Transports partis il y a quelques heures, encore sur la route (trace GPS SIMULÉE partielle).
    `maintenant` : instant de référence (les tests le fixent ; le seed utilise l'heure courante)."""
    from app.simulateurs.trajet import simuler_trajet

    aleas = random.Random(GRAINE + 1)
    deja = set(session.scalars(select(Transport.lot_id)))
    requete = (
        select(Lot, Parcelle)
        .join(LotParcelle, LotParcelle.lot_id == Lot.id)
        .join(Parcelle, Parcelle.id == LotParcelle.parcelle_id)
        .where(Lot.statut == "stocke", Lot.cree_le >= datetime(2026, 1, 1, tzinfo=UTC))
        .order_by(Parcelle.commune, Parcelle.nom)
    )
    maintenant = (maintenant or datetime.now(UTC)).replace(minute=0, second=0, microsecond=0)
    # Seuls partent des lots dont le stockage est encore dans le délai maximal de la filière (paramétrage
    # delais_etapes_h) : un lot stocké depuis des mois qui partirait aujourd'hui déclencherait, à juste titre,
    # une alerte de délai — ce serait une fausse anomalie dans les données de démonstration.
    # Correction P7 : la première version prenait un lot par commune sans ce contrôle (6 fausses anomalies).
    delais = {f.code: (f.delais_etapes_h or {}).get("stockage") for f in session.scalars(select(Filiere))}
    derniers = dict(
        session.execute(
            select(Evenement.lot_id, func.max(Evenement.horodatage)).group_by(Evenement.lot_id)
        ).all()
    )
    choisis: list[tuple[Lot, Parcelle]] = []
    vus: set = set()
    for lot, p in session.execute(requete):
        if lot.id in deja or lot.id in vus or p.commune == "Savalou":
            continue
        delai = delais.get(lot.filiere)
        attente_h = (maintenant - derniers[lot.id]).total_seconds() / 3600
        # Marge de 50 % : la démo peut tourner plusieurs semaines après le seed sans dépasser le délai
        if delai is not None and attente_h > 0.5 * delai:
            continue
        vus.add(lot.id)
        choisis.append((lot, p))
    # Communes variées d'abord : on alterne les communes dans l'ordre
    par_commune: dict[str, list[tuple[Lot, Parcelle]]] = {}
    for c in choisis:
        par_commune.setdefault(c[1].commune, []).append(c)
    alternes = [x for groupe in zip_longest(*par_commune.values()) for x in groupe if x is not None]
    choisis = alternes[:NB_TRANSPORTS_EN_COURS]
    for i, (lot, p) in enumerate(choisis):
        coop = session.get(Organisation, lot.detenteur_org_id)
        lat, lon = session.execute(
            select(
                func.ST_Y(func.ST_Centroid(Parcelle.geom)), func.ST_X(func.ST_Centroid(Parcelle.geom))
            ).where(Parcelle.id == p.id)
        ).one()
        itineraire = [(float(lat), float(lon)), COTONOU_PORT]
        depart = maintenant - timedelta(hours=aleas.randint(1, 5))
        t = chaine.creer_transport(
            session, lot, coop, None, transporteur=orgs_demo["transporteur"],
            vehicule=f"BJ {4200 + i} RB", chauffeur="Chauffeur de démonstration",
            itineraire=itineraire, origine=f"Magasin de {p.commune}", destination="Port autonome de Cotonou",
            depart_le=depart,
        )  # fmt: skip
        points = simuler_trajet(itineraire, depart, nb_points=20, deviation_km=0, graine=500 + i)
        # Le camion est encore en route : seuls les points déjà « passés » sont enregistrés
        passes = [pt for pt in points if pt[2] <= maintenant][: aleas.randint(4, 15)]
        if len(passes) < 2:
            passes = points[:2]
        chaine.enregistrer_points_gps(session, t, passes, simule=True)
    session.flush()
    return len(choisis)
