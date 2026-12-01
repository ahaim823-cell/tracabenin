"""IA (§7) : analyse qualité par photo, maladies des feuilles, anomalies, scores, prévisions, météo, conseils,
NDVI, chatbot. Les modules sur données simulées sont signalés « demo » / « simule » dans chaque réponse."""

import uuid
from datetime import date
from typing import Literal

import jwt
from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.acteurs import enregistrer_fichier
from app.api.deps import Contexte, contexte_courant, exiger_roles, ip_client, porteur
from app.api.lots import lot_lisible
from app.core.erreurs import ErreurMetier, interdit, introuvable
from app.core.securite import lire_jeton_acces
from app.db import obtenir_session
from app.ia import anomalies as ia_anomalies
from app.ia import chatbot, conseils, meteo, previsions, scores, teledetection, vision
from app.ia.evaluation import evaluer
from app.modeles import (
    AnalyseQualite,
    Anomalie,
    Conversation,
    Filiere,
    Lot,
    Organisation,
    Parcelle,
    SessionUtilisateur,
    Utilisateur,
)
from app.services import lots as service_lots
from app.services.acces import exiger_visible, organisations_visibles
from app.services.alertes import valeur_parametre
from app.services.journal import journaliser

routeur = APIRouter(tags=["Intelligence artificielle"])

FILIERES = Literal["anacarde", "ananas", "soja", "karite"]
ROLES_ANALYSE = ("auditeur", "validateur")


def contexte_optionnel(
    identifiants: HTTPAuthorizationCredentials | None = Depends(porteur),
    session: Session = Depends(obtenir_session),
) -> Contexte | None:
    """Le chatbot est public ; un utilisateur connecté retrouve en plus l'historique de sa conversation."""
    if identifiants is None:
        return None
    try:
        charge = lire_jeton_acces(identifiants.credentials)
    except jwt.PyJWTError:
        return None
    s = session.get(SessionUtilisateur, uuid.UUID(charge["sid"]))
    u = session.get(Utilisateur, uuid.UUID(charge["sub"]))
    if s is None or s.revoquee or u is None or not u.actif:
        return None
    return Contexte(utilisateur=u, session_id=s.id)


# --- Vision -----------------------------------------------------------------------------------------------


@routeur.get("/ia/modeles", summary="Modèles de vision disponibles et leurs métriques sur le jeu de test")
def lister_modeles(ctx: Contexte = Depends(contexte_courant)):
    return {"modeles": vision.modeles_disponibles()}


@routeur.post("/ia/qualite", status_code=201, summary="Photo d'un échantillon → classe, défauts, grade A/B/C")
def analyse_qualite(
    request: Request,
    photo: UploadFile = File(...),
    filiere: FILIERES = Form(...),
    lot: str | None = Form(None, description="Code du lot analysé (facultatif) : son grade est mis à jour"),
    humidite: float | None = Form(None, ge=0, le=100, description="Humidité mesurée (%)"),
    calibre: float | None = Form(
        None, ge=0, description="Calibre : KOR (lbs/80 kg) pour l'anacarde, kg/fruit ananas"
    ),
    brix: float | None = Form(None, ge=0, le=40),
    matiere_grasse: float | None = Form(None, ge=0, le=100),
    defauts: float | None = Form(
        None, ge=0, le=100, description="Taux de défauts mesuré (%) : remplace l'estimation"
    ),
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    cible = lot_lisible(session, ctx, lot) if lot else None
    if cible is not None and cible.filiere != filiere:
        raise ErreurMetier(422, "filiere_differente", f"Le lot {cible.code} est un lot de {cible.filiere}")
    fichier = enregistrer_fichier(session, photo, ctx.utilisateur)
    if not fichier.type_mime.startswith("image/"):
        raise ErreurMetier(415, "type_fichier", "Envoyez une photo (JPEG, PNG ou WebP)")
    f = session.get(Filiere, filiere)
    mesures = {"humidite": humidite, "calibre": calibre, "brix": brix, "matiere_grasse": matiere_grasse,
               "defauts": defauts}  # fmt: skip
    try:
        r = vision.analyser_produit(filiere, fichier.contenu, f.seuils_grade or {}, mesures)
    except vision.ModeleIndisponible as e:
        raise ErreurMetier(503, "modele_indisponible", str(e)) from e
    except ValueError as e:
        raise ErreurMetier(422, "image_illisible", str(e)) from e
    analyse = AnalyseQualite(
        lot_id=cible.id if cible else None,
        photo_id=fichier.id,
        filiere=filiere,
        modele_version=r["modele"],
        classe=r["classe"],
        probabilites=r["probabilites"],
        grade=r["grade"],
        humidite_estimee=r["humidite_estimee"],
        defauts=r["defauts"],
        mesures=r["mesures"],
        demo=r["demo"],
        organisation_id=ctx.utilisateur.organisation_id,
    )
    session.add(analyse)
    session.flush()
    if cible is not None:
        # Le grade du lot est mis à jour et l'inspection entre dans l'historique chaîné du lot
        cible.grade = r["grade"]
        acteur = ctx.utilisateur.organisation or session.get(Organisation, cible.detenteur_org_id)
        service_lots.ajouter_evenement(
            session, cible, "inspection", acteur, ctx.utilisateur,
            donnees={"methode": "analyse_image", "resultat": f"grade {r['grade']}",
                     "defauts_pct": r["taux_defauts_pct"], "humidite_pct": r["mesures"].get("humidite")},
        )  # fmt: skip
        scores._enregistrer(session, "lot", cible.id, "qualite_lot", scores.VALEUR_GRADE[r["grade"]],
                            {"grade": r["grade"], "analyse_id": str(analyse.id)})  # fmt: skip
    journaliser(session, "ia.qualite", ctx.utilisateur, "analyse_qualite", analyse.id,
                {"grade": r["grade"], "lot": cible.code if cible else None}, ip_client(request))  # fmt: skip
    return {"id": str(analyse.id), "lot": cible.code if cible else None, "photo_id": str(fichier.id), **r}


@routeur.get("/ia/qualite", summary="Analyses qualité récentes (son organisation, ou toutes pour l'auditeur)")
def historique_qualite(
    lot: str | None = None,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    requete = select(AnalyseQualite).order_by(AnalyseQualite.cree_le.desc()).limit(50)
    if lot:
        requete = requete.where(AnalyseQualite.lot_id == lot_lisible(session, ctx, lot).id)
    else:
        visibles = organisations_visibles(session, ctx)
        if visibles is not None:
            requete = requete.where(AnalyseQualite.organisation_id.in_(visibles))
    return [
        {"id": str(a.id), "filiere": a.filiere, "classe": a.classe, "grade": a.grade, "demo": a.demo,
         "defauts": a.defauts, "humidite_estimee": a.humidite_estimee, "modele": a.modele_version,
         "date": a.cree_le.isoformat()}
        for a in session.scalars(requete)
    ]  # fmt: skip


@routeur.post("/ia/feuilles", summary="Photo d'une feuille d'anacardier → maladie probable (indicatif)")
def maladie_feuille(
    request: Request,
    photo: UploadFile = File(...),
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    fichier = enregistrer_fichier(session, photo, ctx.utilisateur)
    try:
        r = vision.analyser_feuille(fichier.contenu)
    except vision.ModeleIndisponible as e:
        raise ErreurMetier(503, "modele_indisponible", str(e)) from e
    except ValueError as e:
        raise ErreurMetier(422, "image_illisible", str(e)) from e
    journaliser(session, "ia.feuille", ctx.utilisateur, "fichier", fichier.id, {"classe": r["classe"]},
                ip_client(request))  # fmt: skip
    return {"photo_id": str(fichier.id), **r}


# --- Anomalies et risques -----------------------------------------------------------------------------------


def _anomalie_sortie(a: Anomalie) -> dict:
    return {
        "id": str(a.id),
        "type": a.type,
        "objet_type": a.objet_type,
        "objet_id": a.objet_id,
        "lot_id": str(a.lot_id) if a.lot_id else None,
        "organisation_id": str(a.organisation_id) if a.organisation_id else None,
        "score": a.score,
        "message": a.message,
        "details": a.details,
        "statut": a.statut,
        "detectee_le": a.detectee_le.isoformat(),
    }


@routeur.get("/ia/anomalies", summary="Anomalies détectées (filtres type et statut)")
def lister_anomalies(
    type: str | None = Query(None, description=", ".join(ia_anomalies.TYPES)),
    statut: Literal["ouverte", "confirmee", "rejetee"] | None = None,
    limite: int = Query(200, ge=1, le=1000),
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    requete = select(Anomalie)
    if type:
        requete = requete.where(Anomalie.type == type)
    if statut:
        requete = requete.where(Anomalie.statut == statut)
    visibles = organisations_visibles(session, ctx)
    if visibles is not None:
        requete = requete.where(Anomalie.organisation_id.in_(visibles))
    total = session.scalar(select(func.count()).select_from(requete.subquery()))
    par_type = dict(
        session.execute(
            select(Anomalie.type, func.count()).where(Anomalie.id.in_(requete.with_only_columns(Anomalie.id)))
            .group_by(Anomalie.type)
        ).all()
    )  # fmt: skip
    liste = session.scalars(requete.order_by(Anomalie.score.desc(), Anomalie.type).limit(limite)).all()
    return {"total": total, "par_type": par_type, "anomalies": [_anomalie_sortie(a) for a in liste]}


@routeur.post("/ia/anomalies/analyser", summary="Relancer la détection (règles + Isolation Forest + risques)")
def lancer_analyse(
    request: Request,
    ctx: Contexte = Depends(exiger_roles(*ROLES_ANALYSE)),
    session: Session = Depends(obtenir_session),
):
    resume = ia_anomalies.analyser(session)
    evaluation = evaluer(session) if valeur_parametre(session, "verite_terrain", None) else None
    journaliser(session, "ia.anomalies.analyse", ctx.utilisateur, details={"total": resume["total"]},
                ip=ip_client(request))  # fmt: skip
    return {"resume": resume, "evaluation": evaluation}


@routeur.get("/ia/anomalies/evaluation", summary="Rappel et faux positifs sur les fraudes injectées du seed")
def evaluation_detection(
    ctx: Contexte = Depends(exiger_roles(*ROLES_ANALYSE)),
    session: Session = Depends(obtenir_session),
):
    if not valeur_parametre(session, "verite_terrain", None):
        raise ErreurMetier(404, "sans_verite_terrain", "Aucune fraude injectée (seed sans vérité terrain)")
    return evaluer(session)


class StatutAnomalie(BaseModel):
    statut: Literal["ouverte", "confirmee", "rejetee"]
    commentaire: str | None = Field(None, max_length=500)


@routeur.post("/ia/anomalies/{anomalie_id}/statut", summary="Confirmer ou rejeter une anomalie (auditeur)")
def changer_statut(
    anomalie_id: uuid.UUID,
    donnees: StatutAnomalie,
    request: Request,
    ctx: Contexte = Depends(exiger_roles(*ROLES_ANALYSE)),
    session: Session = Depends(obtenir_session),
):
    a = session.get(Anomalie, anomalie_id)
    if a is None:
        raise introuvable("Anomalie")
    a.statut = donnees.statut
    a.traitee_par = ctx.utilisateur.id
    if donnees.commentaire:
        a.details = {**a.details, "commentaire": donnees.commentaire}
    session.flush()
    ia_anomalies.calculer_risques(session)
    journaliser(session, f"ia.anomalie.{donnees.statut}", ctx.utilisateur, "anomalie", a.id,
                {"type": a.type, "commentaire": donnees.commentaire}, ip_client(request))  # fmt: skip
    return _anomalie_sortie(a)


# --- Scores -------------------------------------------------------------------------------------------------


def _organisation(
    session: Session, ctx: Contexte, identifiant: str, portee_consentie: str | None = None
) -> Organisation:
    try:
        org = session.get(Organisation, uuid.UUID(identifiant))
    except ValueError:
        org = None
    if org is None:
        raise introuvable("Organisation")
    if portee_consentie:
        # Un financeur titulaire d'un consentement actif voit cette donnée sans être rattaché à l'organisation
        from app.economie.finance import acces_financeur

        if acces_financeur(session, ctx.utilisateur.organisation_id, org.id, portee_consentie):
            return org
    exiger_visible(session, ctx, org.id, "cette organisation")
    return org


@routeur.get(
    "/ia/scores/{type_score}/{identifiant}", summary="Score qualité, conformité, risque ou crédit, expliqué"
)
def score(
    type_score: Literal["qualite_lot", "conformite", "risque", "credit"],
    identifiant: str,
    request: Request,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    if type_score == "qualite_lot":
        return scores.qualite_lot(session, lot_lisible(session, ctx, identifiant))
    if type_score == "risque":
        lot = session.scalar(select(Lot).where(Lot.code == identifiant.upper()))
        if lot is None:
            try:
                lot = session.get(Lot, uuid.UUID(identifiant))
            except ValueError:
                lot = None
        if lot is not None:
            lot_lisible(session, ctx, str(lot.id))
            return {**ia_anomalies.risque(session, "lot", lot.id), "lot": lot.code}
        org = _organisation(session, ctx, identifiant)
        return {**ia_anomalies.risque(session, "organisation", org.id), "organisation": org.nom}
    org = _organisation(session, ctx, identifiant, "score_credit" if type_score == "credit" else None)
    if type_score == "conformite":
        return scores.conformite(session, org)
    # Crédit : donnée sensible, visible par le producteur lui-même, l'administrateur, et un financeur à qui le
    # producteur a donné un consentement actif « score_credit » (A11.2) ; un retrait révoque l'accès aussitôt.
    from app.economie.finance import acces_financeur

    if (
        "admin" not in ctx.roles
        and ctx.utilisateur.organisation_id != org.id
        and not acces_financeur(session, ctx.utilisateur.organisation_id, org.id, "score_credit")
    ):
        raise interdit(
            "Score de crédit visible par le producteur, ou par un financeur avec son consentement actif"
        )
    resultat = scores.credit(session, org)
    journaliser(session, "ia.score.credit", ctx.utilisateur, "organisation", org.id, ip=ip_client(request))
    return resultat


# --- Prévisions, météo, conseils ------------------------------------------------------------------------------


@routeur.get("/ia/previsions", summary="Prévision de prix (12 mois) ou de rendement (3 campagnes) [DÉMO]")
def lire_previsions(
    filiere: FILIERES,
    type: Literal["prix", "rendement"] = "prix",
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    return previsions.prevision(session, type, filiere)


@routeur.get(
    "/ia/meteo", summary="Météo d'une commune (30 j passés, 7 j prévus) et alertes climatiques [SIMULÉ]"
)
def lire_meteo(commune: str, ctx: Contexte = Depends(contexte_courant)):
    if commune not in meteo.COMMUNES:
        raise ErreurMetier(
            404, "commune_inconnue", f"Communes disponibles : {', '.join(sorted(meteo.COMMUNES))}"
        )
    return meteo.meteo_commune(commune)


@routeur.get(
    "/ia/conseils", summary="Conseils agronomiques par règles pour une parcelle (ou filière + commune)"
)
def lire_conseils(
    parcelle_id: uuid.UUID | None = None,
    filiere: FILIERES | None = None,
    commune: str | None = None,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    contexte: dict = {}
    if parcelle_id is not None:
        p = session.get(Parcelle, parcelle_id)
        if p is None:
            raise introuvable("Parcelle")
        exiger_visible(session, ctx, p.organisation_id, "cette parcelle")
        filiere, commune = p.filiere, p.commune
        ndvi = teledetection.analyser_parcelle(session, p)
        contexte.update(mode=p.mode, stress_hydrique=ndvi["stress_hydrique"], statut_eudr=ndvi["statut_eudr"])
    if filiere is None:
        raise ErreurMetier(422, "filiere_requise", "Indiquez une parcelle ou une filière")
    m = meteo.meteo_commune(commune) if commune in meteo.COMMUNES else None
    if m:
        contexte["alertes"] = [a["type"] for a in m["alertes"]]
    mois = date.today().month
    return {
        "filiere": filiere,
        "commune": commune,
        "mois": mois,
        "contexte": contexte,
        "meteo_simulee": m is not None,
        "conseils": conseils.conseils(filiere, mois, contexte),
        "avertissement": "Conseils généraux par règles, à adapter avec votre conseiller agricole.",
    }


@routeur.get(
    "/parcelles/{parcelle_id}/ndvi", summary="Série NDVI, statut EUDR et stress hydrique [SIMULÉ Sentinel]"
)
def ndvi_parcelle(
    parcelle_id: uuid.UUID,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    p = session.get(Parcelle, parcelle_id)
    if p is None:
        raise introuvable("Parcelle")
    exiger_visible(session, ctx, p.organisation_id, "cette parcelle")
    return teledetection.analyser_parcelle(session, p)


# --- Chatbot ---------------------------------------------------------------------------------------------------


class Question(BaseModel):
    question: str = Field(min_length=1, max_length=500)
    langue: Literal["fr", "en", "fon", "yo"] = "fr"
    conversation_id: uuid.UUID | None = None


@routeur.post("/ia/chat", summary="Chatbot (FAQ TF-IDF fr/en/fon/yo) et assistant acheteur (code de lot)")
def discuter(
    donnees: Question,
    ctx: Contexte | None = Depends(contexte_optionnel),
    session: Session = Depends(obtenir_session),
):
    r = chatbot.repondre(session, donnees.question, donnees.langue)
    conversation_id = None
    if ctx is not None:
        conv = session.get(Conversation, donnees.conversation_id) if donnees.conversation_id else None
        if conv is None or conv.utilisateur_id != ctx.utilisateur.id:
            conv = Conversation(utilisateur_id=ctx.utilisateur.id, langue=donnees.langue, messages=[])
            session.add(conv)
        conv.messages = [*conv.messages, {"role": "utilisateur", "texte": donnees.question},
                         {"role": "assistant", "texte": r["reponse"], "type": r["type"]}][-100:]  # fmt: skip
        session.flush()
        conversation_id = str(conv.id)
    return {**r, "conversation_id": conversation_id}
