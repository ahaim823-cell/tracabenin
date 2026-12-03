"""Tableaux de bord, KPI, carte thermique, comparaisons, rapports PDF/Excel et planifiés, badges et label (P6)."""

import uuid
from datetime import UTC, date, datetime
from typing import Literal

from fastapi import APIRouter, Depends
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import Contexte, contexte_courant, exiger_roles
from app.blockchain import service as bc
from app.blockchain.client import client_partage
from app.core.erreurs import ErreurMetier, interdit, introuvable
from app.db import obtenir_session
from app.modeles import Organisation, RapportPlanifie, Utilisateur
from app.pilotage import rapports, tableaux
from app.pilotage.canaux import notifier_utilisateurs
from app.services import lots as service_lots
from app.services.acces import organisations_rattachees
from app.services.journal import journaliser

routeur = APIRouter(tags=["Pilotage"])

Tableau = Literal["producteur", "cooperative", "exportateur", "institution"]
LECTURE_GLOBALE = ("admin", "auditeur")


def _organisation_cible(session: Session, ctx: Contexte, organisation_id: uuid.UUID | None) -> Organisation:
    if organisation_id is None:
        if ctx.utilisateur.organisation_id is None:
            raise ErreurMetier(422, "organisation_requise", "Précisez une organisation")
        return ctx.utilisateur.organisation
    org = session.get(Organisation, organisation_id)
    if org is None:
        raise introuvable("Organisation")
    if ctx.roles.intersection(LECTURE_GLOBALE) or org.id == ctx.utilisateur.organisation_id:
        return org
    # Agent de terrain ou gestionnaire de coopérative : tableau d'un producteur adhérent
    if ctx.utilisateur.organisation_id and org.id in organisations_rattachees(
        session, ctx.utilisateur.organisation_id
    ):
        return org
    raise interdit("Vous n'avez pas accès au tableau de bord de cette organisation")


def tableaux_disponibles(ctx: Contexte) -> list[str]:
    roles, type_org = (
        ctx.roles,
        ctx.utilisateur.organisation.type_acteur if ctx.utilisateur.organisation else None,
    )
    dispo = []
    if roles.intersection(("producteur", "agent_terrain")) or type_org == "producteur":
        dispo.append("producteur")
    if type_org == "cooperative" or roles.intersection(LECTURE_GLOBALE):
        dispo.append("cooperative")
    if type_org == "exportateur" or roles.intersection(LECTURE_GLOBALE):
        dispo.append("exportateur")
    if roles.intersection(LECTURE_GLOBALE):
        dispo.append("institution")
    if "financeur" in roles or roles.intersection(LECTURE_GLOBALE):
        dispo.append("financeur")
    if "admin" in roles and "producteur" not in dispo:
        dispo.insert(0, "producteur")
    # Correction P7 : le premier tableau est celui affiché par défaut ; une institution (auditeur sans organisation
    # coopérative / exportatrice / productrice) doit arriver sur le sien, et non sur celui des coopératives.
    if (
        "institution" in dispo
        and "admin" not in roles
        and type_org not in ("cooperative", "exportateur", "producteur")
    ):
        dispo.remove("institution")
        dispo.insert(0, "institution")
    return dispo


def calculer(
    session: Session, ctx: Contexte, tableau: str, organisation_id: uuid.UUID | None, marche="UE"
) -> dict:
    if tableau == "institution":
        if not ctx.roles.intersection(LECTURE_GLOBALE):
            raise interdit("Tableau réservé aux institutions (auditeurs) et à l'administration")
        return tableaux.institution(session)
    org = _organisation_cible(session, ctx, organisation_id)
    attendu = {"producteur": "producteur", "cooperative": "cooperative", "exportateur": "exportateur"}[
        tableau
    ]
    if org.type_acteur != attendu and not (tableau == "producteur" and org.type_acteur == "producteur"):
        raise ErreurMetier(
            422, "type_organisation", f"Le tableau {tableau} concerne une organisation de type {attendu}"
        )
    if tableau == "producteur":
        return tableaux.producteur(session, org)
    if tableau == "cooperative":
        return tableaux.cooperative(session, org)
    return tableaux.exportateur(session, org, marche)


@routeur.get("/tableaux", summary="Tableaux de bord accessibles à l'utilisateur")
def disponibles(ctx: Contexte = Depends(contexte_courant)):
    return {"tableaux": tableaux_disponibles(ctx)}


@routeur.get("/tableaux/carte-thermique", summary="Production par commune (carte thermique, A12.5)")
def carte(
    filiere: str | None = None,
    _: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    return {"communes": tableaux.carte_thermique(session, filiere), "unite": "kg récoltés (Σ des récoltes)"}


@routeur.get(
    "/tableaux/comparaisons", summary="Comparaison inter-saisons, inter-régions ou inter-filières (A12.8)"
)
def comparer(
    dimension: Literal["saison", "region", "filiere"] = "filiere",
    filiere: str | None = None,
    _: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    return {
        "dimension": dimension,
        "filiere": filiere,
        "lignes": tableaux.comparaison(session, dimension, filiere),
    }


@routeur.get(
    "/tableaux/{tableau}",
    summary="Tableau de bord d'un rôle (producteur, coopérative, exportateur, institution)",
)
def tableau_de_bord(
    tableau: Tableau,
    organisation_id: uuid.UUID | None = None,
    marche: Literal["UE", "USA", "ASIE"] = "UE",
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    return calculer(session, ctx, tableau, organisation_id, marche)


@routeur.get("/kpi", summary="Les 4 KPI de mon périmètre (global pour l'institution)")
def indicateurs(ctx: Contexte = Depends(contexte_courant), session: Session = Depends(obtenir_session)):
    if ctx.roles.intersection(LECTURE_GLOBALE):
        orgs = None
    elif ctx.utilisateur.organisation_id is None:
        orgs = set()
    else:
        orgs = organisations_rattachees(session, ctx.utilisateur.organisation_id)
    return {
        "perimetre": "global" if orgs is None else f"{len(orgs)} organisation(s)",
        **tableaux.kpis(session, orgs),
        "definitions": {
            "taux_conformite": "lots conformes / lots évalués (analyses de laboratoire, non-conformités graves)",
            "taux_rejet": "transferts refusés / transferts conclus",
            "temps_moyen_transit_h": "moyenne (arrivée − départ) des transports livrés",
            "part_valeur_producteur": "Σ q·prix producteur / Σ q·prix FOB",
        },
    }


# --- Rapports (A12.7) ------------------------------------------------------------------------------------


def _titre(tableau: str, donnees: dict) -> str:
    return f"TraçaBénin — tableau de bord {tableau}" + (
        f" — {donnees['organisation']}" if donnees.get("organisation") else ""
    )


@routeur.get("/rapports/{tableau}.pdf", summary="Rapport PDF d'un tableau de bord")
def rapport_pdf(
    tableau: Tableau,
    organisation_id: uuid.UUID | None = None,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    d = calculer(session, ctx, tableau, organisation_id)
    return Response(
        rapports.pdf(d, _titre(tableau, d)),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="rapport-{tableau}-{date.today()}.pdf"'},
    )


@routeur.get(
    "/rapports/{tableau}.xlsx", summary="Rapport Excel d'un tableau de bord (une feuille par section)"
)
def rapport_xlsx(
    tableau: Tableau,
    organisation_id: uuid.UUID | None = None,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    d = calculer(session, ctx, tableau, organisation_id)
    return Response(
        rapports.xlsx(rapports.sections(d)),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="rapport-{tableau}-{date.today()}.xlsx"'},
    )


class PlanificationEntree(BaseModel):
    tableau: Tableau
    format: Literal["pdf", "xlsx"] = "pdf"


def _sortie_planif(r: RapportPlanifie) -> dict:
    return {
        "id": str(r.id),
        "tableau": r.tableau,
        "format": r.format,
        "frequence": "hebdomadaire",
        "prochain_envoi": r.prochain_envoi,
        "dernier_envoi": r.dernier_envoi,
        "actif": r.actif,
    }


@routeur.post(
    "/rapports/planifies", status_code=201, summary="Recevoir chaque semaine un rapport en notification"
)
def planifier(
    donnees: PlanificationEntree,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    if donnees.tableau not in tableaux_disponibles(ctx):
        raise interdit("Ce tableau de bord ne vous est pas accessible")
    r = RapportPlanifie(
        utilisateur_id=ctx.utilisateur.id,
        tableau=donnees.tableau,
        format=donnees.format,
        prochain_envoi=rapports.prochain_lundi(date.today()),
    )
    session.add(r)
    try:
        session.flush()
    except IntegrityError as e:
        raise ErreurMetier(409, "deja_planifie", "Ce rapport est déjà planifié") from e
    journaliser(session, "rapport_planifie", ctx.utilisateur, "rapport_planifie", r.id, donnees.model_dump())
    return _sortie_planif(r)


@routeur.get("/rapports/planifies", summary="Mes rapports planifiés")
def mes_planifications(
    ctx: Contexte = Depends(contexte_courant), session: Session = Depends(obtenir_session)
):
    return [
        _sortie_planif(r)
        for r in session.scalars(
            select(RapportPlanifie).where(RapportPlanifie.utilisateur_id == ctx.utilisateur.id)
        ).all()
    ]


@routeur.delete("/rapports/planifies/{rapport_id}", status_code=204, summary="Arrêter un rapport planifié")
def arreter(
    rapport_id: uuid.UUID,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    r = session.get(RapportPlanifie, rapport_id)
    if r is None or r.utilisateur_id != ctx.utilisateur.id:
        raise introuvable("Rapport planifié")
    session.delete(r)


def executer_planifies(session: Session, aujourd_hui: date, forcer: bool = False) -> list[dict]:
    """Tâche hebdomadaire SIMULÉE : pour chaque rapport échu, le génère (vérifie qu'il se construit) et notifie."""
    envoyes = []
    q = select(RapportPlanifie).where(RapportPlanifie.actif.is_(True))
    if not forcer:
        q = q.where(RapportPlanifie.prochain_envoi <= aujourd_hui)
    for r in session.scalars(q).all():
        u = session.get(Utilisateur, r.utilisateur_id)
        ctx = Contexte(utilisateur=u, session_id=uuid.uuid4())
        d = calculer(session, ctx, r.tableau, None)
        contenu = (
            rapports.pdf(d, _titre(r.tableau, d))
            if r.format == "pdf"
            else rapports.xlsx(rapports.sections(d))
        )
        notifier_utilisateurs(
            session,
            [u],
            type_="rapport",
            titre=f"Rapport hebdomadaire {r.tableau} ({r.format.upper()})",
            contenu=f"Votre rapport de la semaine est prêt ({len(contenu) // 1024 + 1} Ko). "
            "Téléchargez-le depuis le pilotage.",
            lien=f"/pilotage?tableau={r.tableau}",
            objet_id=str(r.id),
        )
        r.dernier_envoi = datetime.now(UTC)
        r.prochain_envoi = rapports.prochain_lundi(aujourd_hui)
        envoyes.append({"id": str(r.id), "tableau": r.tableau, "format": r.format, "octets": len(contenu)})
    session.flush()
    return envoyes


@routeur.post(
    "/rapports/planifies/executer",
    summary="SIMULÉ : déclencher la tâche hebdomadaire des rapports planifiés (admin)",
)
def executer(
    forcer: bool = False,
    ctx: Contexte = Depends(exiger_roles("admin")),
    session: Session = Depends(obtenir_session),
):
    envoyes = executer_planifies(session, date.today(), forcer)
    journaliser(session, "rapports_planifies_executes", ctx.utilisateur, details={"nombre": len(envoyes)})
    return {"envoyes": envoyes, "simule": True}


# --- Badges et label --------------------------------------------------------------------------------------


@routeur.get("/badges", summary="Badges, points et niveau de réputation d'un producteur (A19.5)")
def mes_badges(
    organisation_id: uuid.UUID | None = None,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    org = _organisation_cible(session, ctx, organisation_id)
    return tableaux.badges(session, org)


@routeur.get("/public/label/{code}", summary="Label « Made in Bénin certifié » d'un lot (public, A19.6)")
def label(code: str, session: Session = Depends(obtenir_session)):
    lot = service_lots.lot_par_code_ou_id(session, code)
    verification = bc.verifier_lot(session, lot, client_partage())
    chaine = verification.get("statut") == "verifie"
    return {
        "lot": lot.code,
        **tableaux.label_lot(session, lot, chaine),
        "verification": verification.get("statut"),
    }
