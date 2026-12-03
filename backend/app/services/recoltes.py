"""Déclaration d'une récolte, commune à tous les canaux : web, hors ligne (rejoué), USSD, voix, import CSV."""

from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modeles import ActiviteCulturale, Intrant, Parcelle, Recolte, Utilisateur
from app.services import regles
from app.services.alertes import creer_alerte


def enregistrer_recolte(
    session: Session,
    p: Parcelle,
    utilisateur: Utilisateur | None,
    jour: date,
    quantite_kg: float,
    canal: str = "web",
    details: dict | None = None,
) -> tuple[Recolte, list[str]]:
    """Crée l'activité « recolte » et la récolte ; renvoie aussi les avertissements (délai pesticide)."""
    a = ActiviteCulturale(
        parcelle_id=p.id,
        type="recolte",
        date=jour,
        details={"quantite_kg": quantite_kg, **(details or {})},
        canal=canal,
        saisi_par=utilisateur.id if utilisateur else None,
    )
    session.add(a)
    session.flush()
    # Rendement estimé (t/ha) = quantité (kg) / 1000 / superficie (ha)
    rendement = round(quantite_kg / 1000 / p.superficie_ha, 4) if p.superficie_ha > 0 else None
    r = Recolte(
        parcelle_id=p.id, activite_id=a.id, date=jour, quantite_kg=quantite_kg, rendement_estime=rendement
    )
    session.add(r)
    session.flush()
    # Récolte avant la fin du délai d'un pesticide : acceptée mais signalée (sécurité sanitaire)
    avertissements = []
    traitements = session.execute(
        select(Intrant, ActiviteCulturale)
        .join(ActiviteCulturale, Intrant.activite_id == ActiviteCulturale.id)
        .where(
            ActiviteCulturale.parcelle_id == p.id,
            Intrant.categorie == "pesticide",
            Intrant.delai_avant_recolte_j.is_not(None),
            ActiviteCulturale.date <= jour,
        )
    ).all()
    for i, act in traitements:
        autorisee = regles.date_recolte_autorisee(act.date, i.delai_avant_recolte_j)
        if jour < autorisee:
            message = f"Récolte le {jour:%d/%m/%Y} avant la fin du délai de {i.nom} ({autorisee:%d/%m/%Y})"
            avertissements.append(message)
            creer_alerte(
                session,
                "recolte_avant_delai",
                f"Parcelle {p.nom} : {message}",
                organisation_id=p.organisation_id,
                objet_type="recolte",
                objet_id=r.id,
                gravite="haute",
                cle=f"recolte_avant_delai:{r.id}:{i.id}",
            )
    return r, avertissements
