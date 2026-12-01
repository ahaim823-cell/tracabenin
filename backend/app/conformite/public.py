"""Enrichissement de la page de scan publique (P4) : certifications, carbone, environnement, part du producteur,
avis des consommateurs, rappel éventuel. Uniquement des données publiques (aucune donnée personnelle)."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.conformite import carbone as service_carbone
from app.conformite.certifications import certifications_valides
from app.conformite.environnement import classe_agroforesterie
from app.conformite.referentiel import STANDARDS
from app.conformite.regles import part_producteur
from app.ia import teledetection
from app.modeles import Annonce, AvisProduit, Evenement, Lot, Organisation, Parcelle, Rappel
from app.services import lots as service_lots


def _prix(session: Session, lot: Lot, cle: str) -> float | None:
    lots_ids = [lot.id] + [a.id for a in service_lots.ascendants(session, lot)]
    for e in session.scalars(
        select(Evenement).where(Evenement.lot_id.in_(lots_ids)).order_by(Evenement.horodatage)
    ).all():
        v = (e.donnees or {}).get(cle)
        if v is not None:
            return float(v)
    return None


def resume_avis(session: Session, lot: Lot) -> dict:
    moyenne, nombre = session.execute(
        select(func.avg(AvisProduit.note), func.count()).where(AvisProduit.lot_id == lot.id)
    ).one()
    derniers = session.scalars(
        select(AvisProduit)
        .where(AvisProduit.lot_id == lot.id, AvisProduit.commentaire.is_not(None))
        .order_by(AvisProduit.cree_le.desc())
        .limit(5)
    ).all()
    return {
        "moyenne": round(float(moyenne), 2) if moyenne is not None else None,
        "nombre": nombre,
        "commentaires": [
            {"note": a.note, "commentaire": a.commentaire, "jour": a.jour.isoformat()} for a in derniers
        ],
    }


def enrichissement(session: Session, lot: Lot) -> dict:
    ids = {uuid.UUID(o["parcelle_id"]) for o in service_lots.origine_parcellaire(session, lot)}
    parcelles = session.scalars(select(Parcelle).where(Parcelle.id.in_(ids))).all() if ids else []
    statuts = [teledetection.analyser_parcelle(session, p, alerter=False)["statut_eudr"] for p in parcelles]
    arbres = [p.arbres_par_ha for p in parcelles if p.arbres_par_ha is not None]
    carbone = service_carbone.calculer(session, lot)
    prix_producteur = _prix(session, lot, "prix_producteur_fcfa_kg")
    prix_export = _prix(session, lot, "prix_fob_fcfa_kg")
    part = part_producteur(prix_producteur, prix_export)
    producteurs = {p.organisation_id for p in parcelles}
    annonce = session.scalar(
        select(Annonce)
        .where(Annonce.lot_id == lot.id, Annonce.type == "offre", Annonce.statut == "ouverte")
        .limit(1)
    )
    rappel = None
    if lot.statut == "rappele":
        r = session.scalar(
            select(Rappel).where(Rappel.lots_concernes.any(lot.id)).order_by(Rappel.cree_le.desc()).limit(1)
        )
        rappel = (
            {"motif": r.motif, "date": r.cree_le.date().isoformat()} if r else {"motif": None, "date": None}
        )
    return {
        "certifications": [
            {
                "standard": c.standard,
                "nom": STANDARDS[c.standard]["nom"],
                "numero": c.numero,
                "titulaire": session.get(Organisation, c.organisation_id).nom
                if c.organisation_id
                else lot.code,
                "certificateur": session.get(Organisation, c.certificateur_org_id).nom,
                "expire_le": c.expire_le.isoformat(),
                "verification": f"/certificat/{c.id}",
            }
            for c in certifications_valides(session, lot)
        ],
        "environnement": {
            "carbone_kg_co2e": carbone["e_total"],
            "carbone_kg_co2e_par_kg": carbone["kg_co2e_par_kg"],
            "carbone_par_etape": carbone["par_etape"],
            "carbone_perimetre": carbone["perimetre"],
            "zero_deforestation": bool(statuts) and all(s == "conforme" for s in statuts),
            "imagerie_simulee": True,
            "arbres_par_ha_moyen": round(sum(arbres) / len(arbres), 1) if arbres else None,
            "agroforesterie": sorted(
                {
                    classe_agroforesterie(p.filiere, p.arbres_par_ha)
                    for p in parcelles
                    if p.arbres_par_ha is not None
                }
            ),
            "modes": sorted({p.mode for p in parcelles}),
        },
        "social": {
            "nb_producteurs": len(producteurs),
            # Seule la part est publiée : les montants restent des données commerciales privées
            "part_producteur": round(part, 4) if part is not None else None,
            "formule_part": "part = montant payé au producteur / valeur à l'export (FOB), par kg",
        },
        "avis": resume_avis(session, lot),
        "rappel": rappel,
        "passeport": f"/passeport/{lot.code}",
        # A9.8 : commander le lot (annonce ouverte) ou, à défaut, voir les offres de la filière
        "commander": {
            "annonce_id": str(annonce.id) if annonce else None,
            "lien": f"/marche/annonces/{annonce.id}" if annonce else f"/marche?filiere={lot.filiere}",
        },
    }
