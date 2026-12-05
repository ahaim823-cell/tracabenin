"""Console d'administration (socle P0) : utilisateurs, rôles, filières, paramètres, journal, simulations."""

import uuid

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.auth import utilisateur_sortie
from app.api.deps import Contexte, contexte_courant, exiger_roles, ip_client
from app.core.erreurs import ErreurMetier, introuvable
from app.db import obtenir_session
from app.modeles import Filiere, JournalActivite, Parametre, RoleUtilisateur, SmsSimule, Utilisateur
from app.schemas.identite import EntreeJournal, RolesModification, UtilisateurSortie
from app.scripts import demo_alteration
from app.services.journal import journaliser
from app.simulateurs.registre import MODULES

routeur = APIRouter(tags=["Administration"])


class FiliereSchema(BaseModel):
    code: str
    nom_i18n: dict
    perte_normale_pf: float
    seuil_tau: float
    etapes: list
    champs_specifiques: dict = {}
    seuils_grade: dict = {}
    duree_conservation_jours: int
    actif: bool = True
    # Abréviation des codes de lot (3 lettres) ; déduite du code si absente
    code_court: str | None = Field(default=None, pattern=r"^[A-Za-z]{3}$")
    delais_etapes_h: dict = {}

    model_config = {"from_attributes": True}


class ParametreSchema(BaseModel):
    cle: str
    valeur: dict | list | float | int | str
    description: str = ""

    model_config = {"from_attributes": True}


@routeur.get("/admin/utilisateurs", response_model=list[UtilisateurSortie], summary="Lister les utilisateurs")
def utilisateurs(_: Contexte = Depends(exiger_roles("admin")), session: Session = Depends(obtenir_session)):
    return [utilisateur_sortie(u) for u in session.scalars(select(Utilisateur).order_by(Utilisateur.nom))]


@routeur.put(
    "/admin/utilisateurs/{utilisateur_id}/roles",
    response_model=UtilisateurSortie,
    summary="Remplacer les rôles d'un utilisateur",
)
def roles(
    utilisateur_id: uuid.UUID,
    donnees: RolesModification,
    request: Request,
    ctx: Contexte = Depends(exiger_roles("admin")),
    session: Session = Depends(obtenir_session),
):
    u = session.get(Utilisateur, utilisateur_id)
    if u is None:
        raise introuvable("Utilisateur")
    avant = u.noms_roles
    u.roles.clear()
    session.flush()
    for r in sorted(set(donnees.roles)):
        u.roles.append(RoleUtilisateur(role=r, organisation_id=u.organisation_id))
    journaliser(
        session,
        "roles_modifies",
        ctx.utilisateur,
        "utilisateur",
        u.id,
        {"avant": avant, "apres": sorted(set(donnees.roles))},
        ip_client(request),
    )
    session.flush()
    return utilisateur_sortie(u)


@routeur.put(
    "/admin/utilisateurs/{utilisateur_id}/actif",
    response_model=UtilisateurSortie,
    summary="Activer ou désactiver un compte",
)
def activer(
    utilisateur_id: uuid.UUID,
    actif: bool,
    ctx: Contexte = Depends(exiger_roles("admin")),
    session: Session = Depends(obtenir_session),
):
    u = session.get(Utilisateur, utilisateur_id)
    if u is None:
        raise introuvable("Utilisateur")
    u.actif = actif
    journaliser(
        session, "compte_active" if actif else "compte_desactive", ctx.utilisateur, "utilisateur", u.id
    )
    return utilisateur_sortie(u)


@routeur.get("/filieres", response_model=list[FiliereSchema], summary="Filières et leur paramétrage")
def filieres(_: Contexte = Depends(contexte_courant), session: Session = Depends(obtenir_session)):
    return session.scalars(select(Filiere).order_by(Filiere.code)).all()


@routeur.put(
    "/admin/filieres/{code}",
    response_model=FiliereSchema,
    summary="Créer ou modifier une filière par configuration (sans code)",
)
def ecrire_filiere(
    code: str,
    donnees: FiliereSchema,
    ctx: Contexte = Depends(exiger_roles("admin")),
    session: Session = Depends(obtenir_session),
):
    f = session.get(Filiere, code) or Filiere(code=code)
    for champ, valeur in donnees.model_dump(exclude={"code", "code_court"}).items():
        setattr(f, champ, valeur)
    code_court = (donnees.code_court or f.code_court or code[:3]).upper()
    autre = session.scalar(select(Filiere).where(Filiere.code_court == code_court, Filiere.code != code))
    if autre is not None:
        raise ErreurMetier(409, "code_court_existant", f"L'abréviation {code_court} est déjà utilisée")
    f.code_court = code_court
    session.add(f)
    journaliser(session, "filiere_ecrite", ctx.utilisateur, "filiere", code)
    session.flush()
    return f


@routeur.get("/admin/parametres", response_model=list[ParametreSchema], summary="Paramètres globaux")
def lire_parametres(
    _: Contexte = Depends(exiger_roles("admin")), session: Session = Depends(obtenir_session)
):
    return session.scalars(select(Parametre).order_by(Parametre.cle)).all()


@routeur.put("/admin/parametres/{cle}", response_model=ParametreSchema, summary="Modifier un paramètre")
def ecrire_parametre(
    cle: str,
    donnees: ParametreSchema,
    ctx: Contexte = Depends(exiger_roles("admin")),
    session: Session = Depends(obtenir_session),
):
    p = session.get(Parametre, cle) or Parametre(cle=cle)
    p.valeur, p.description = donnees.valeur, donnees.description
    session.add(p)
    journaliser(session, "parametre_ecrit", ctx.utilisateur, "parametre", cle, {"valeur": donnees.valeur})
    session.flush()
    return p


@routeur.get("/admin/journal", response_model=list[EntreeJournal], summary="Journal d'activité complet")
def journal(
    action: str | None = None,
    limite: int = Query(100, le=1000),
    _: Contexte = Depends(exiger_roles("admin", "auditeur")),
    session: Session = Depends(obtenir_session),
):
    requete = select(JournalActivite).order_by(JournalActivite.id.desc()).limit(limite)
    if action:
        requete = requete.where(JournalActivite.action == action)
    return session.scalars(requete).all()


@routeur.get("/moi/journal", response_model=list[EntreeJournal], summary="Mon propre journal d'activité")
def mon_journal(ctx: Contexte = Depends(contexte_courant), session: Session = Depends(obtenir_session)):
    return session.scalars(
        select(JournalActivite)
        .where(JournalActivite.utilisateur_id == ctx.utilisateur.id)
        .order_by(JournalActivite.id.desc())
        .limit(200)
    ).all()


@routeur.get("/admin/sms-simules", summary="SIMULÉ : boîte d'envoi des SMS (dont OTP)")
def sms_simules(_: Contexte = Depends(exiger_roles("admin")), session: Session = Depends(obtenir_session)):
    return [
        {"telephone": s.telephone_masque, "contenu": s.contenu, "cree_le": s.cree_le}
        for s in session.scalars(select(SmsSimule).order_by(SmsSimule.cree_le.desc()).limit(100))
    ]


@routeur.get("/admin/simulations", summary="Liste honnête des modules SIMULÉS et DÉMO")
def simulations(_: Contexte = Depends(exiger_roles("admin", "auditeur"))):
    return MODULES


# --- DÉMO : falsification d'un lot en direct (version en ligne, sans accès à la base) -------------------------


class FalsificationDemande(BaseModel):
    code: str = Field(min_length=3, max_length=40)


@routeur.get("/admin/demo/falsification", summary="DÉMO : altération en cours (lot concerné), ou aucune")
def falsification_etat(
    _: Contexte = Depends(exiger_roles("admin")), session: Session = Depends(obtenir_session)
):
    e = demo_alteration.etat(session.connection())
    return {"en_cours": e is not None, "code": e.get("code") if e else None}


@routeur.post(
    "/admin/demo/falsification",
    summary="DÉMO : falsifier un lot directement en base (récolte + 500 kg) ; la vérification passe au rouge",
)
def falsifier(
    donnees: FalsificationDemande,
    ctx: Contexte = Depends(exiger_roles("admin")),
    session: Session = Depends(obtenir_session),
):
    fait, message = demo_alteration.alterer_dans(session.connection(), donnees.code)
    if not fait:
        raise ErreurMetier(409, "demo_falsification", message)
    journaliser(session, "demo_falsification", ctx.utilisateur, "lot", donnees.code.upper(), {"simule": True})
    session.commit()  # libère tout de suite le verrou pris sur la table des événements
    return {"en_cours": True, "code": donnees.code.upper(), "message": message}


@routeur.post(
    "/admin/demo/falsification/restaurer", summary="DÉMO : remettre la valeur d'origine du lot falsifié"
)
def restaurer_falsification(
    ctx: Contexte = Depends(exiger_roles("admin")), session: Session = Depends(obtenir_session)
):
    fait, message = demo_alteration.restaurer_dans(session.connection())
    if not fait:
        raise ErreurMetier(409, "demo_falsification", message)
    journaliser(session, "demo_restauration", ctx.utilisateur, "lot", None, {"simule": True})
    session.commit()
    return {"en_cours": False, "code": None, "message": message}
