"""Collecte de production : calendrier cultural, intrants, irrigation, récoltes, pratiques durables (§3)."""

import uuid
from datetime import date, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import Contexte, contexte_courant, ip_client
from app.core.erreurs import ErreurMetier, introuvable
from app.db import obtenir_session
from app.modeles import ActiviteCulturale, Intrant, Parcelle, Recolte
from app.services import regles
from app.services.acces import exiger_saisie_pour, exiger_visible, organisations_visibles
from app.services.alertes import creer_alerte, verifier_rappels_pesticides
from app.services.journal import journaliser

routeur = APIRouter(tags=["Production"])

# Alias : certains schémas ont un champ nommé « date » qui masquerait le type dans le corps de la classe
Jour = date
TypeActivite = Literal["semis", "entretien", "traitement", "irrigation", "recolte", "pratique_durable"]
Canal = Literal["web", "hors_ligne", "ussd", "voix"]


class IntrantEcriture(BaseModel):
    nom: str = Field(min_length=1, max_length=200)
    categorie: Literal["engrais", "pesticide", "semence"]
    dose: float = Field(gt=0)
    unite: str = Field(min_length=1, max_length=20)
    fournisseur: str | None = None
    delai_avant_recolte_j: int | None = Field(default=None, ge=0, le=365)


class IntrantSortie(IntrantEcriture):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    activite_id: uuid.UUID
    date: Jour | None = None
    date_recolte_autorisee: Jour | None = None


class ActiviteEcriture(BaseModel):
    type: TypeActivite
    date: date
    details: dict = Field(
        default_factory=dict,
        description="Irrigation : {volume_m3, methode} ; pratique durable : {pratique} ; semis : {variete}…",
    )
    canal: Canal = "web"
    intrants: list[IntrantEcriture] = []


class ActiviteSortie(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    parcelle_id: uuid.UUID
    type: str
    date: date
    details: dict
    canal: str
    intrants: list[IntrantSortie] = []
    a_venir: bool = False


def _parcelle(session: Session, ctx: Contexte, parcelle_id: uuid.UUID) -> Parcelle:
    p = session.get(Parcelle, parcelle_id)
    if p is None:
        raise introuvable("Parcelle")
    exiger_visible(session, ctx, p.organisation_id, "cette parcelle")
    return p


def _intrant_sortie(i: Intrant, a: ActiviteCulturale) -> IntrantSortie:
    autorisee = (
        regles.date_recolte_autorisee(a.date, i.delai_avant_recolte_j)
        if i.categorie == "pesticide" and i.delai_avant_recolte_j is not None
        else None
    )
    return IntrantSortie.model_validate(i).model_copy(
        update={"date": a.date, "date_recolte_autorisee": autorisee}
    )


def _activite_sortie(session: Session, a: ActiviteCulturale) -> ActiviteSortie:
    intrants = session.scalars(select(Intrant).where(Intrant.activite_id == a.id)).all()
    return ActiviteSortie.model_validate(a).model_copy(
        update={"intrants": [_intrant_sortie(i, a) for i in intrants], "a_venir": a.date > date.today()}
    )


def _valider_details(donnees: ActiviteEcriture) -> None:
    d = donnees.details
    if donnees.type == "irrigation":
        volume = d.get("volume_m3")
        if not isinstance(volume, int | float) or volume <= 0:
            raise ErreurMetier(422, "volume_requis", "Irrigation : indiquez le volume d'eau en m³")
    if donnees.type == "pratique_durable" and d.get("pratique") not in regles.PRATIQUES_DURABLES:
        raise ErreurMetier(
            422,
            "pratique_inconnue",
            "Pratique durable attendue",
            {"valeurs": list(regles.PRATIQUES_DURABLES)},
        )
    if donnees.type == "traitement" and not donnees.intrants:
        raise ErreurMetier(422, "intrant_requis", "Un traitement précise le produit utilisé")


@routeur.post(
    "/parcelles/{parcelle_id}/activites",
    response_model=ActiviteSortie,
    status_code=201,
    summary="Ajouter une activité au calendrier cultural (date future = activité planifiée)",
)
def ajouter_activite(
    parcelle_id: uuid.UUID,
    donnees: ActiviteEcriture,
    request: Request,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    p = _parcelle(session, ctx, parcelle_id)
    exiger_saisie_pour(session, ctx, p.organisation_id)
    _valider_details(donnees)
    a = ActiviteCulturale(
        parcelle_id=p.id,
        type=donnees.type,
        date=donnees.date,
        details=donnees.details,
        canal=donnees.canal,
        saisi_par=ctx.utilisateur.id,
    )
    session.add(a)
    session.flush()
    for i in donnees.intrants:
        session.add(Intrant(activite_id=a.id, **i.model_dump()))
    session.flush()
    journaliser(
        session, "activite_ajoutee", ctx.utilisateur, "parcelle", p.id, {"type": a.type}, ip_client(request)
    )
    return _activite_sortie(session, a)


@routeur.get(
    "/parcelles/{parcelle_id}/activites",
    response_model=list[ActiviteSortie],
    summary="Calendrier cultural de la parcelle, par ordre chronologique",
)
def lister_activites(
    parcelle_id: uuid.UUID,
    type: TypeActivite | None = None,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    _parcelle(session, ctx, parcelle_id)
    requete = select(ActiviteCulturale).where(ActiviteCulturale.parcelle_id == parcelle_id)
    if type:
        requete = requete.where(ActiviteCulturale.type == type)
    activites = session.scalars(requete.order_by(ActiviteCulturale.date, ActiviteCulturale.cree_le)).all()
    return [_activite_sortie(session, a) for a in activites]


@routeur.get(
    "/parcelles/{parcelle_id}/intrants", response_model=list[IntrantSortie], summary="Journal des intrants"
)
def lister_intrants(
    parcelle_id: uuid.UUID,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    _parcelle(session, ctx, parcelle_id)
    lignes = session.execute(
        select(Intrant, ActiviteCulturale)
        .join(ActiviteCulturale, Intrant.activite_id == ActiviteCulturale.id)
        .where(ActiviteCulturale.parcelle_id == parcelle_id)
        .order_by(ActiviteCulturale.date)
    ).all()
    return [_intrant_sortie(i, a) for i, a in lignes]


class RecolteEcriture(BaseModel):
    date: date
    quantite_kg: float = Field(gt=0)
    canal: Canal = "web"


class RecolteSortie(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    parcelle_id: uuid.UUID
    date: date
    quantite_kg: float
    rendement_estime: float | None
    avertissements: list[str] = []


@routeur.post(
    "/parcelles/{parcelle_id}/recoltes",
    response_model=RecolteSortie,
    status_code=201,
    summary="Déclarer une récolte (quantité et rendement estimé en t/ha)",
)
def declarer_recolte(
    parcelle_id: uuid.UUID,
    donnees: RecolteEcriture,
    request: Request,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    p = _parcelle(session, ctx, parcelle_id)
    exiger_saisie_pour(session, ctx, p.organisation_id)
    a = ActiviteCulturale(
        parcelle_id=p.id,
        type="recolte",
        date=donnees.date,
        details={"quantite_kg": donnees.quantite_kg},
        canal=donnees.canal,
        saisi_par=ctx.utilisateur.id,
    )
    session.add(a)
    session.flush()
    # Rendement estimé (t/ha) = quantité (kg) / 1000 / superficie (ha)
    rendement = round(donnees.quantite_kg / 1000 / p.superficie_ha, 4) if p.superficie_ha > 0 else None
    r = Recolte(
        parcelle_id=p.id,
        activite_id=a.id,
        date=donnees.date,
        quantite_kg=donnees.quantite_kg,
        rendement_estime=rendement,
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
            ActiviteCulturale.date <= donnees.date,
        )
    ).all()
    for i, act in traitements:
        autorisee = regles.date_recolte_autorisee(act.date, i.delai_avant_recolte_j)
        if donnees.date < autorisee:
            message = (
                f"Récolte le {donnees.date:%d/%m/%Y} avant la fin du délai de {i.nom} ({autorisee:%d/%m/%Y})"
            )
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
    journaliser(
        session,
        "recolte_declaree",
        ctx.utilisateur,
        "parcelle",
        p.id,
        {"quantite_kg": r.quantite_kg},
        ip_client(request),
    )
    return RecolteSortie.model_validate(r).model_copy(update={"avertissements": avertissements})


@routeur.get("/parcelles/{parcelle_id}/recoltes", response_model=list[RecolteSortie], summary="Récoltes")
def lister_recoltes(
    parcelle_id: uuid.UUID,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    _parcelle(session, ctx, parcelle_id)
    return session.scalars(
        select(Recolte).where(Recolte.parcelle_id == parcelle_id).order_by(Recolte.date)
    ).all()


@routeur.get(
    "/calendrier",
    summary="Calendrier de toutes les parcelles visibles : activités et dates de récolte autorisée",
)
def calendrier(
    depuis: date | None = None,
    jusqu_a: date | None = None,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    debut = depuis or date.today() - timedelta(days=60)
    fin = jusqu_a or date.today() + timedelta(days=90)
    requete = (
        select(ActiviteCulturale, Parcelle)
        .join(Parcelle, ActiviteCulturale.parcelle_id == Parcelle.id)
        .where(ActiviteCulturale.date.between(debut, fin))
    )
    visibles = organisations_visibles(session, ctx)
    if visibles is not None:
        requete = requete.where(Parcelle.organisation_id.in_(visibles))
    elements = []
    for a, p in session.execute(requete.order_by(ActiviteCulturale.date).limit(1000)).all():
        elements.append(
            {
                "date": a.date,
                "type": a.type,
                "parcelle_id": p.id,
                "parcelle": p.nom,
                "details": a.details,
                "activite_id": a.id,
            }
        )
        for i in session.scalars(select(Intrant).where(Intrant.activite_id == a.id)).all():
            if i.categorie == "pesticide" and i.delai_avant_recolte_j is not None:
                autorisee = regles.date_recolte_autorisee(a.date, i.delai_avant_recolte_j)
                elements.append(
                    {
                        "date": autorisee,
                        "type": "recolte_autorisee",
                        "parcelle_id": p.id,
                        "parcelle": p.nom,
                        "details": {"intrant": i.nom, "rappel_le": autorisee - timedelta(days=1)},
                        "activite_id": a.id,
                    }
                )
    return sorted(elements, key=lambda e: e["date"])


@routeur.post("/rappels/verifier", summary="Générer les rappels pesticides J-1 du jour (tâche quotidienne)")
def generer_rappels(
    jour: date | None = None,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    alertes = verifier_rappels_pesticides(session, jour or date.today())
    visibles = organisations_visibles(session, ctx)
    return {"crees": len([a for a in alertes if visibles is None or a.organisation_id in visibles])}
