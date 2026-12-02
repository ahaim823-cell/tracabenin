"""Tableaux de bord par rôle (A12.1-A12.5, A12.8) et extraction des KPI (A12.6).

Le périmètre est un ensemble d'organisations (None = toutes, pour l'institution). Les indicateurs sont calculés par
des requêtes agrégées (la base de démonstration compte ~1 000 lots), puis passés aux formules pures de
app/formules/kpi.py.
"""

import uuid

from sqlalchemy import Float, case, cast, extract, func, or_, select
from sqlalchemy.orm import Session

from app.conformite.checklist import checklist
from app.conformite.public import _prix
from app.formules import gamification, kpi
from app.modeles import (
    Adhesion,
    Alerte,
    AnalyseLabo,
    Anomalie,
    Certification,
    Contrat,
    Entrepot,
    Evenement,
    Lot,
    MouvementStock,
    NonConformite,
    Organisation,
    Paiement,
    Parcelle,
    Recolte,
    ResultatQuiz,
    Transfert,
    Transport,
    Utilisateur,
)

STATUTS_ACTIFS = ("cree", "en_transit", "stocke", "transforme")


def _filtre_lots(orgs: set[uuid.UUID] | None):
    if orgs is None:
        return True
    return or_(Lot.proprietaire_org_id.in_(orgs), Lot.detenteur_org_id.in_(orgs))


def _arrondi(x: float | None, n: int = 4) -> float | None:
    return round(x, n) if x is not None else None


# --- KPI (A12.6) -----------------------------------------------------------------------------------------


def donnees_kpi(session: Session, orgs: set[uuid.UUID] | None) -> dict:
    """Extrait les listes d'entrée des 4 KPI sur le périmètre."""
    filtre = _filtre_lots(orgs)
    # Conformité : analyses par lot (toutes conformes ?) et lots avec non-conformité majeure ou critique
    analyses = dict(
        session.execute(
            select(AnalyseLabo.lot_id, func.bool_and(AnalyseLabo.conforme))
            .join(Lot, Lot.id == AnalyseLabo.lot_id)
            .where(filtre)
            .group_by(AnalyseLabo.lot_id)
        ).all()
    )
    nc_graves = set(
        session.scalars(
            select(NonConformite.lot_id)
            .join(Lot, Lot.id == NonConformite.lot_id)
            .where(filtre, NonConformite.gravite.in_(("majeure", "critique")))
        ).all()
    )
    evalues = set(analyses) | nc_graves
    conformites = [bool(analyses.get(lot_id, True)) and lot_id not in nc_graves for lot_id in evalues]

    q_transferts = select(Transfert.statut)
    if orgs is not None:
        q_transferts = q_transferts.where(or_(Transfert.de_org_id.in_(orgs), Transfert.vers_org_id.in_(orgs)))
    transferts = list(session.scalars(q_transferts).all())

    q_transports = (
        select(Transport.depart_le, Transport.arrivee_le)
        .join(Lot, Lot.id == Transport.lot_id)
        .where(Transport.statut == "livre")
    )
    if orgs is not None:
        q_transports = q_transports.where(or_(filtre, Transport.transporteur_org_id.in_(orgs)))
    trajets = [tuple(t) for t in session.execute(q_transports).all()]

    # Part de valeur : lots du périmètre dont la chaîne porte un prix producteur et un prix FOB (prix privés :
    # seule la part agrégée sort de cette fonction)
    ventes = []
    lots_fob = session.scalars(
        select(Lot)
        .join(Evenement, Evenement.lot_id == Lot.id)
        .where(filtre, Evenement.donnees.has_key("prix_fob_fcfa_kg"))
        .distinct()
    ).all()
    for lot in lots_fob:
        p, f = _prix(session, lot, "prix_producteur_fcfa_kg"), _prix(session, lot, "prix_fob_fcfa_kg")
        if p is not None and f:
            ventes.append((lot.quantite_kg_initiale, p, f))
    return {"conformites": conformites, "transferts": transferts, "trajets": trajets, "ventes": ventes}


def kpis(session: Session, orgs: set[uuid.UUID] | None) -> dict:
    d = donnees_kpi(session, orgs)
    return {
        "taux_conformite": _arrondi(kpi.taux_conformite(d["conformites"])),
        "lots_evalues": len(d["conformites"]),
        "taux_rejet": _arrondi(kpi.taux_rejet(d["transferts"])),
        "transferts_conclus": sum(1 for s in d["transferts"] if s in ("effectif", "refuse")),
        "temps_moyen_transit_h": _arrondi(kpi.temps_moyen_transit_h(d["trajets"]), 1),
        "transports_livres": len(d["trajets"]),
        "part_valeur_producteur": _arrondi(kpi.part_valeur_producteur(d["ventes"])),
        "lots_avec_prix": len(d["ventes"]),
    }


# --- Badges et label (A19.5, A19.6) ----------------------------------------------------------------------


def statistiques_badges(session: Session, org: Organisation, score_c: float | None) -> dict:
    lots = select(Lot).where(Lot.proprietaire_org_id == org.id)
    nb_lots = session.scalar(select(func.count()).select_from(lots.subquery())) or 0
    nb_ancres = (
        session.scalar(
            select(func.count()).where(Lot.proprietaire_org_id == org.id, Lot.dernier_ancrage_tx.is_not(None))
        )
        or 0
    )
    nb_a = (
        session.scalar(select(func.count()).where(Lot.proprietaire_org_id == org.id, Lot.grade == "A")) or 0
    )
    attestations = (
        session.scalar(
            select(func.count(func.distinct(ResultatQuiz.module)))
            .join(Utilisateur, Utilisateur.id == ResultatQuiz.utilisateur_id)
            .where(Utilisateur.organisation_id == org.id, ResultatQuiz.reussi.is_(True))
        )
        or 0
    )
    parcelles = session.scalars(select(Parcelle).where(Parcelle.organisation_id == org.id)).all()
    from app.ia import teledetection

    conformes = bool(parcelles) and all(
        teledetection.analyser_parcelle(session, p, alerter=False)["statut_eudr"] == "conforme"
        for p in parcelles
    )
    payes = (
        session.scalar(select(func.count()).where(Contrat.vendeur_org_id == org.id, Contrat.statut == "paye"))
        or 0
    )
    return {
        "nb_lots": nb_lots,
        "nb_lots_ancres": nb_ancres,
        "nb_attestations": attestations,
        "nb_parcelles": len(parcelles),
        "parcelles_conformes": conformes,
        "nb_lots_grade_a": nb_a,
        "score_c": score_c,
        "nb_contrats_payes": payes,
    }


def badges(session: Session, org: Organisation) -> dict:
    from app.ia import scores

    c = scores.conformite(session, org)["valeur"]
    stats = statistiques_badges(session, org, c)
    obtenus = gamification.badges_obtenus(stats)
    total = gamification.points(obtenus)
    suivant = gamification.prochain_niveau(total)
    return {
        "organisation": org.nom,
        "score_conformite": c,
        "statistiques": stats,
        "badges": [
            {
                "code": b,
                "obtenu": b in obtenus,
                "points": v["points"],
                "libelle": v["libelle"],
                "condition": v["condition"],
            }
            for b, v in gamification.BADGES.items()
        ],
        "points": total,
        "niveau": gamification.niveau(total),
        "prochain_niveau": {"niveau": suivant[0], "points_manquants": suivant[1]} if suivant else None,
    }


def label_lot(session: Session, lot: Lot, chaine_verifiee: bool) -> dict:
    """Label « Made in Bénin certifié » d'un lot : C du (des) producteur(s) d'origine ≥ 0,8 et chaîne vérifiée.

    Avec plusieurs producteurs (lot fusionné), on retient le plus petit C : le label vaut pour tout le lot."""
    from app.ia import scores
    from app.services import lots as service_lots

    orgs = {
        uuid.UUID(o["organisation_id"])
        for o in service_lots.origine_parcellaire(session, lot)
        if o.get("organisation_id")
    } or {lot.proprietaire_org_id}
    valeurs = [scores.conformite(session, session.get(Organisation, o))["valeur"] for o in orgs]
    c = min(valeurs) if valeurs else None
    return {
        "label": gamification.label_made_in_benin(c, chaine_verifiee),
        "score_conformite_min": c,
        "chaine_verifiee": chaine_verifiee,
        "regle": "C ≥ 0,8 pour chaque producteur d'origine ET chaîne de traçabilité vérifiée",
    }


# --- Tableaux par rôle -----------------------------------------------------------------------------------


def _lots_par_statut(session: Session, orgs: set[uuid.UUID] | None) -> dict:
    lignes = session.execute(
        select(Lot.statut, func.count(), func.sum(Lot.quantite_kg_courante))
        .where(_filtre_lots(orgs))
        .group_by(Lot.statut)
    ).all()
    return {s: {"nombre": n, "kg": round(float(kg or 0), 1)} for s, n, kg in lignes}


def _alertes_ouvertes(session: Session, orgs: set[uuid.UUID] | None, limite: int = 5) -> dict:
    q = select(Alerte).where(Alerte.statut == "ouverte")
    if orgs is not None:
        q = q.where(Alerte.organisation_id.in_(orgs))
    total = session.scalar(select(func.count()).select_from(q.subquery())) or 0
    dernieres = session.scalars(q.order_by(Alerte.cree_le.desc()).limit(limite)).all()
    return {
        "total": total,
        "dernieres": [
            {"type": a.type, "message": a.message, "gravite": a.gravite, "le": a.cree_le} for a in dernieres
        ],
    }


def producteur(session: Session, org: Organisation) -> dict:
    orgs = {org.id}
    revenus = session.execute(
        select(func.coalesce(func.sum(Contrat.montant_fcfa), 0), func.count()).where(
            Contrat.vendeur_org_id == org.id, Contrat.statut == "paye"
        )
    ).one()
    recus = session.scalar(
        select(func.coalesce(func.sum(Paiement.montant_fcfa), 0)).where(
            Paiement.beneficiaire_org_id == org.id, Paiement.statut == "succes"
        )
    )
    b = badges(session, org)
    return {
        "role": "producteur",
        "organisation": org.nom,
        "indicateurs": {
            "mes_lots": _lots_par_statut(session, orgs),
            "mes_revenus": {
                "ventes_payees_fcfa": round(float(revenus[0]), 0),
                "contrats_payes": revenus[1],
                "paiements_recus_fcfa": round(float(recus or 0), 0),
                "simule": True,
            },
            "ma_conformite": {"score": b["score_conformite"], "seuil_label": gamification.SEUIL_LABEL},
            "mes_alertes": _alertes_ouvertes(session, orgs),
        },
        "kpi": kpis(session, orgs),
        "gamification": {k: b[k] for k in ("points", "niveau", "prochain_niveau")}
        | {"badges_obtenus": [x for x in b["badges"] if x["obtenu"]]},
    }


def _membres(session: Session, coop_id: uuid.UUID) -> list[uuid.UUID]:
    return list(
        session.scalars(
            select(Adhesion.producteur_org_id).where(
                Adhesion.cooperative_id == coop_id, Adhesion.date_fin.is_(None)
            )
        ).all()
    )


def cooperative(session: Session, org: Organisation) -> dict:
    membres = _membres(session, org.id)
    orgs = {org.id, *membres}
    parcelles = session.execute(
        select(func.count(), func.coalesce(func.sum(Parcelle.superficie_ha), 0)).where(
            Parcelle.organisation_id.in_(orgs)
        )
    ).one()
    volumes = session.execute(
        select(Lot.filiere, func.count(), func.sum(Lot.quantite_kg_initiale))
        .where(_filtre_lots(orgs))
        .group_by(Lot.filiere)
    ).all()
    grades = dict(
        session.execute(
            select(func.coalesce(Lot.grade, "non_note"), func.count())
            .where(_filtre_lots(orgs))
            .group_by(Lot.grade)
        ).all()
    )
    paiements = session.execute(
        select(func.coalesce(func.sum(Paiement.montant_fcfa), 0), func.count()).where(
            Paiement.statut == "succes",
            or_(Paiement.beneficiaire_org_id.in_(orgs), Paiement.payeur_org_id.in_(orgs)),
        )
    ).one()
    signe = case(
        (MouvementStock.sens == "entree", MouvementStock.quantite_kg), else_=-MouvementStock.quantite_kg
    )
    stocks = session.execute(
        select(Entrepot.nom, Entrepot.capacite_kg, func.coalesce(func.sum(signe), 0))
        .join(MouvementStock, MouvementStock.entrepot_id == Entrepot.id, isouter=True)
        .where(Entrepot.organisation_id == org.id)
        .group_by(Entrepot.id)
    ).all()
    note = sum(v for k, v in grades.items() if k != "non_note")
    return {
        "role": "cooperative",
        "organisation": org.nom,
        "indicateurs": {
            "membres": {
                "producteurs_adherents": len(membres),
                "parcelles": parcelles[0],
                "superficie_ha": round(float(parcelles[1]), 1),
            },
            "volumes_collectes": [
                {"filiere": f, "lots": n, "kg": round(float(kg or 0), 1)} for f, n, kg in sorted(volumes)
            ],
            "qualite": {
                "grades": grades,
                "part_grade_a": _arrondi(grades.get("A", 0) / note if note else None),
            },
            "paiements": {
                "montant_fcfa": round(float(paiements[0]), 0),
                "nombre": paiements[1],
                "simule": True,
            },
            "stocks": [
                {
                    "entrepot": nom,
                    "stock_kg": round(float(q), 1),
                    "taux_remplissage": _arrondi(float(q) / cap if cap else None),
                }
                for nom, cap, q in stocks
            ],
        },
        "kpi": kpis(session, orgs),
    }


def exportateur(session: Session, org: Organisation, marche: str = "UE", limite: int = 30) -> dict:
    orgs = {org.id}
    lots = session.scalars(
        select(Lot)
        .where(Lot.detenteur_org_id == org.id, Lot.statut.in_(STATUTS_ACTIFS))
        .order_by(Lot.modifie_le.desc())
        .limit(limite)
    ).all()
    prets, a_completer = [], []
    for lot in lots:
        c = checklist(session, lot, marche)
        ligne = {"code": lot.code, "filiere": lot.filiere, "kg": lot.quantite_kg_courante}
        if c["conforme"]:
            prets.append(ligne)
        else:
            a_completer.append(ligne | {"manquantes": c["manquantes_obligatoires"][:5]})
    trajets = session.execute(
        select(Transport.depart_le, Transport.arrivee_le)
        .join(Lot, Lot.id == Transport.lot_id)
        .where(_filtre_lots(orgs), Transport.statut == "livre")
    ).all()
    en_cours = session.scalar(
        select(func.count())
        .select_from(Transport)
        .join(Lot, Lot.id == Transport.lot_id)
        .where(_filtre_lots(orgs), Transport.statut == "en_cours")
    )
    risques = session.execute(
        select(Anomalie.type, func.count())
        .join(Lot, Lot.id == Anomalie.lot_id)
        .where(_filtre_lots(orgs), Anomalie.statut != "rejetee")
        .group_by(Anomalie.type)
    ).all()
    return {
        "role": "exportateur",
        "organisation": org.nom,
        "marche": marche,
        "indicateurs": {
            "lots_prets_export": prets,
            "documents_manquants": a_completer,
            "delais": {
                "temps_moyen_transit_h": _arrondi(kpi.temps_moyen_transit_h([tuple(t) for t in trajets]), 1),
                "transports_en_cours": en_cours,
            },
            "risques": [{"type": t, "nombre": n} for t, n in sorted(risques)],
        },
        "kpi": kpis(session, orgs),
        "note": f"Check-list {marche} calculée sur les {limite} lots détenus les plus récents.",
    }


def carte_thermique(session: Session, filiere: str | None = None) -> list[dict]:
    """Production (Σ récoltes, kg) par commune, positionnée au centre moyen des parcelles de la commune (A12.5)."""
    centre = func.ST_Centroid(Parcelle.geom)
    q = (
        select(
            Parcelle.commune,
            func.sum(Recolte.quantite_kg),
            func.avg(func.ST_Y(centre)),
            func.avg(func.ST_X(centre)),
            func.count(func.distinct(Parcelle.id)),
        )
        .join(Recolte, Recolte.parcelle_id == Parcelle.id)
        .where(Parcelle.commune.is_not(None))
        .group_by(Parcelle.commune)
    )
    if filiere:
        q = q.where(Parcelle.filiere == filiere)
    lignes = session.execute(q).all()
    maximum = max((float(kg) for _, kg, *_ in lignes), default=0)
    return [
        {
            "commune": commune,
            "kg": round(float(kg), 1),
            "position": [round(float(lat), 5), round(float(lon), 5)],
            "parcelles": n,
            "intensite": round(float(kg) / maximum, 4) if maximum else 0,
        }
        for commune, kg, lat, lon, n in sorted(lignes, key=lambda x: -float(x[1]))
    ]


def institution(session: Session) -> dict:
    par_filiere = session.execute(
        select(Parcelle.filiere, func.sum(Recolte.quantite_kg))
        .join(Recolte, Recolte.parcelle_id == Parcelle.id)
        .group_by(Parcelle.filiere)
    ).all()
    carte = carte_thermique(session)
    nc = dict(
        session.execute(select(NonConformite.statut, func.count()).group_by(NonConformite.statut)).all()
    )
    certifs = session.scalar(select(func.count()).where(Certification.statut == "emise")) or 0
    fraudes = session.execute(
        select(Anomalie.type, Anomalie.statut, func.count()).group_by(Anomalie.type, Anomalie.statut)
    ).all()
    par_type: dict[str, dict] = {}
    for t, s, n in fraudes:
        par_type.setdefault(t, {})[s] = n
    stats = {
        "producteurs": session.scalar(select(func.count()).where(Organisation.type_acteur == "producteur"))
        or 0,
        "parcelles": session.scalar(select(func.count()).select_from(Parcelle)) or 0,
        "superficie_ha": round(float(session.scalar(select(func.sum(Parcelle.superficie_ha))) or 0), 1),
        "lots": session.scalar(select(func.count()).select_from(Lot)) or 0,
        "lots_exportes": session.scalar(select(func.count()).where(Lot.statut == "exporte")) or 0,
    }
    return {
        "role": "institution",
        "indicateurs": {
            "volumes_par_filiere": [
                {"filiere": f, "kg": round(float(kg or 0), 1)} for f, kg in sorted(par_filiere)
            ],
            "volumes_par_commune": [{"commune": c["commune"], "kg": c["kg"]} for c in carte[:15]],
            "carte_production": carte,
            "conformite": {
                "non_conformites": nc,
                "certifications_valides": certifs,
            },
            "fraude": [{"type": t, **v} for t, v in sorted(par_type.items())],
            "statistiques": stats,
        },
        "kpi": kpis(session, None),
    }


# --- Comparaisons (A12.8) --------------------------------------------------------------------------------

DIMENSIONS = ("saison", "region", "filiere")


def comparaison(session: Session, dimension: str, filiere: str | None = None) -> list[dict]:
    """Volume récolté, superficie récoltée, rendement (kg/ha) et nombre de lots par saison, région ou filière.

    Saison = année de la récolte (une campagne par an pour les quatre filières) ; région = département."""
    if dimension not in DIMENSIONS:
        raise ValueError(dimension)
    cle = {
        "saison": cast(extract("year", Recolte.date), Float),
        "region": Parcelle.departement,
        "filiere": Parcelle.filiere,
    }[dimension]
    q = (
        select(
            cle,
            func.sum(Recolte.quantite_kg),
            func.count(func.distinct(Parcelle.id)),
        )
        .join(Recolte, Recolte.parcelle_id == Parcelle.id)
        .group_by(cle)
    )
    if filiere:
        q = q.where(Parcelle.filiere == filiere)
    lignes = session.execute(q).all()
    # Superficie : chaque parcelle récoltée compte une fois par groupe (sous-requête distincte)
    sous = (
        select(cle.label("g"), Parcelle.id.label("pid"), Parcelle.superficie_ha.label("ha"))
        .join(Recolte, Recolte.parcelle_id == Parcelle.id)
        .distinct()
    )
    if filiere:
        sous = sous.where(Parcelle.filiere == filiere)
    sous = sous.subquery()
    surfaces = dict(session.execute(select(sous.c.g, func.sum(sous.c.ha)).group_by(sous.c.g)).all())
    resultat = []
    for g, kg, nb in sorted(lignes, key=lambda x: (x[0] is None, x[0])):
        ha = float(surfaces.get(g) or 0)
        resultat.append(
            {
                "groupe": str(int(g)) if dimension == "saison" and g is not None else g,
                "volume_kg": round(float(kg or 0), 1),
                "parcelles": nb,
                "superficie_ha": round(ha, 2),
                "rendement_kg_ha": round(float(kg) / ha, 1) if ha else None,
            }
        )
    # Variation d'une saison à l'autre (inter-saisons)
    if dimension == "saison":
        for precedent, actuel in zip(resultat, resultat[1:], strict=False):
            actuel["variation_volume"] = _arrondi(kpi.variation(actuel["volume_kg"], precedent["volume_kg"]))
    return resultat
