"""Formation (A15.1-A15.4), attestations et mode agent de terrain (A15.6)."""

import io
import secrets
import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import Contexte, contexte_courant
from app.core.erreurs import ErreurMetier, interdit, introuvable
from app.db import obtenir_session
from app.modeles import Adhesion, JournalActivite, Lot, Organisation, Parcelle, ResultatQuiz, Utilisateur
from app.pilotage import formation_contenu as contenu
from app.services.acces import exiger_saisie_pour
from app.services.journal import journaliser

routeur = APIRouter(tags=["Formation"])

AUDIO_SIMULE = "Lecture par une voix de synthèse française en attendant l'enregistrement d'un locuteur natif"


def _medias(m: dict) -> dict:
    langue = m["resume_local"]["langue"]
    return {
        "illustration": f"/formation/{m['code']}.svg",
        "audio": {
            "fr": {
                "url": f"/formation/audio/{m['code']}-fr.wav",
                "simule": False,
                "note": "Synthèse vocale du texte",
            },
            langue: {
                "url": f"/formation/audio/{m['code']}-{langue}.wav",
                "simule": True,
                "note": AUDIO_SIMULE,
            },
        },
    }


def _attestations(session: Session, utilisateur_ids: list[uuid.UUID]) -> list[ResultatQuiz]:
    if not utilisateur_ids:
        return []
    return list(
        session.scalars(
            select(ResultatQuiz)
            .where(ResultatQuiz.utilisateur_id.in_(utilisateur_ids), ResultatQuiz.reussi.is_(True))
            .order_by(ResultatQuiz.cree_le.desc())
        ).all()
    )


@routeur.get(
    "/formation/modules", summary="Modules de formation courts (audio fr + fon ou yoruba, illustrés)"
)
def modules(
    langue: str = "fr", ctx: Contexte = Depends(contexte_courant), session: Session = Depends(obtenir_session)
):
    obtenus = {a.module for a in _attestations(session, [ctx.utilisateur.id])}
    return [
        {
            "code": m["code"],
            "filiere": m["filiere"],
            "theme": m["theme"],
            "duree_min": m["duree_min"],
            "titre": m["titre"].get(langue) or m["titre"]["fr"],
            "resume": m["resume"],
            "langue_locale": m["resume_local"]["langue"],
            "attestation": m["code"] in obtenus,
            **_medias(m),
        }
        for m in contenu.MODULES
    ]


@routeur.get(
    "/formation/modules/{code}", summary="Contenu d'un module et questions du quiz (sans les réponses)"
)
def module(code: str, _: Contexte = Depends(contexte_courant)):
    m = contenu.module(code)
    if m is None:
        raise introuvable("Module")
    return {
        "code": m["code"],
        "filiere": m["filiere"],
        "theme": m["theme"],
        "duree_min": m["duree_min"],
        "titre": m["titre"],
        "resume": m["resume"],
        "resume_local": m["resume_local"] | {"a_valider": True},
        "sections": m["sections"],
        "references": m["references"],
        "quiz": [{"question": q["question"], "choix": q["choix"]} for q in m["quiz"]],
        "seuil_reussite": contenu.SEUIL_REUSSITE,
        **_medias(m),
    }


class QuizEntree(BaseModel):
    reponses: list[int] = Field(max_length=50)
    # Mode agent de terrain : le quiz est passé avec un producteur adhérent, l'attestation va à ce producteur
    pour_organisation_id: uuid.UUID | None = None


def _beneficiaire(session: Session, ctx: Contexte, organisation_id: uuid.UUID | None) -> Utilisateur:
    if organisation_id is None or organisation_id == ctx.utilisateur.organisation_id:
        return ctx.utilisateur
    exiger_saisie_pour(session, ctx, organisation_id, operation="quiz_formation")
    u = session.scalar(
        select(Utilisateur)
        .where(Utilisateur.organisation_id == organisation_id, Utilisateur.actif.is_(True))
        .order_by(Utilisateur.cree_le)
        .limit(1)
    )
    if u is None:
        raise ErreurMetier(409, "sans_compte", "Ce producteur n'a pas de compte utilisateur")
    return u


@routeur.post("/formation/modules/{code}/quiz", summary="Répondre au quiz : attestation si score ≥ 70 %")
def quiz(
    code: str,
    donnees: QuizEntree,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    m = contenu.module(code)
    if m is None:
        raise introuvable("Module")
    if len(donnees.reponses) != len(m["quiz"]):
        raise ErreurMetier(422, "reponses_incompletes", f"{len(m['quiz'])} réponses attendues")
    beneficiaire = _beneficiaire(session, ctx, donnees.pour_organisation_id)
    score, justes = contenu.corriger(m, donnees.reponses)
    reussi = contenu.reussi(score)
    deja = session.scalar(
        select(ResultatQuiz).where(
            ResultatQuiz.utilisateur_id == beneficiaire.id,
            ResultatQuiz.module == code,
            ResultatQuiz.reussi.is_(True),
        )
    )
    r = ResultatQuiz(
        utilisateur_id=beneficiaire.id,
        module=code,
        score=score,
        reussi=reussi,
        numero_attestation=(
            f"ATT-{datetime.now(UTC):%Y}-{secrets.token_hex(3).upper()}" if reussi and deja is None else None
        ),
        saisi_par=ctx.utilisateur.id if beneficiaire.id != ctx.utilisateur.id else None,
    )
    session.add(r)
    session.flush()
    journaliser(
        session,
        "quiz",
        ctx.utilisateur,
        "resultat_quiz",
        r.id,
        {"module": code, "score": score, "pour": str(beneficiaire.id)},
    )
    return {
        "module": code,
        "score": round(score, 4),
        "reussi": reussi,
        "corrections": justes,
        "attestation": r.numero_attestation or (deja.numero_attestation if deja and reussi else None),
        "beneficiaire": beneficiaire.nom,
        "saisi_par_agent": r.saisi_par is not None,
    }


def _sortie_attestation(session: Session, a: ResultatQuiz) -> dict:
    m = contenu.module(a.module)
    u = session.get(Utilisateur, a.utilisateur_id)
    return {
        "numero": a.numero_attestation,
        "module": a.module,
        "titre": m["titre"]["fr"] if m else a.module,
        "titulaire": u.nom if u else None,
        "score": round(a.score, 4),
        "date": a.cree_le,
        "saisi_par_agent": a.saisi_par is not None,
        "verification": f"/api/v1/public/attestations/{a.numero_attestation}",
    }


@routeur.get(
    "/formation/attestations", summary="Attestations inscrites au profil (le mien, ou d'un adhérent)"
)
def attestations(
    organisation_id: uuid.UUID | None = None,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    if organisation_id is None or organisation_id == ctx.utilisateur.organisation_id:
        ids = [ctx.utilisateur.id]
        if ctx.utilisateur.organisation_id:
            ids = list(
                session.scalars(
                    select(Utilisateur.id).where(
                        Utilisateur.organisation_id == ctx.utilisateur.organisation_id
                    )
                ).all()
            )
    else:
        exiger_saisie_pour(session, ctx, organisation_id)
        ids = list(
            session.scalars(
                select(Utilisateur.id).where(Utilisateur.organisation_id == organisation_id)
            ).all()
        )
    return [_sortie_attestation(session, a) for a in _attestations(session, ids) if a.numero_attestation]


@routeur.get("/public/attestations/{numero}", summary="Vérifier une attestation de formation (public)")
def verifier_attestation(numero: str, session: Session = Depends(obtenir_session)):
    a = session.scalar(select(ResultatQuiz).where(ResultatQuiz.numero_attestation == numero))
    if a is None:
        raise introuvable("Attestation")
    sortie = _sortie_attestation(session, a)
    # Vérification publique : le nom complet n'est pas divulgué
    titulaire = sortie["titulaire"] or ""
    return sortie | {
        "titulaire": titulaire.split(" ")[0]
        + (" " + titulaire.split(" ")[-1][:1] + "." if " " in titulaire else ""),
        "valide": True,
    }


@routeur.get("/formation/attestations/{numero}.pdf", summary="Attestation de formation en PDF")
def attestation_pdf(
    numero: str, ctx: Contexte = Depends(contexte_courant), session: Session = Depends(obtenir_session)
):
    a = session.scalar(select(ResultatQuiz).where(ResultatQuiz.numero_attestation == numero))
    if a is None:
        raise introuvable("Attestation")
    titulaire = session.get(Utilisateur, a.utilisateur_id)
    if titulaire.id != ctx.utilisateur.id and titulaire.organisation_id != ctx.utilisateur.organisation_id:
        if titulaire.organisation_id is None:
            raise interdit("Attestation d'un autre utilisateur")
        exiger_saisie_pour(session, ctx, titulaire.organisation_id)
    s = _sortie_attestation(session, a)
    tampon = io.BytesIO()
    styles = getSampleStyleSheet()
    SimpleDocTemplate(tampon, pagesize=A4, title=f"Attestation {numero}").build(
        [
            Paragraph("Attestation de formation", styles["Title"]),
            Spacer(1, 18),
            Paragraph(
                f"TraçaBénin atteste que <b>{s['titulaire']}</b> a suivi le module", styles["BodyText"]
            ),
            Paragraph(f"<b>{s['titre']}</b>", styles["Heading2"]),
            Paragraph(
                f"et réussi le quiz avec un score de {s['score']:.0%} (seuil : 70 %).", styles["BodyText"]
            ),
            Spacer(1, 12),
            Paragraph(f"Numéro : {numero} — date : {a.cree_le:%d/%m/%Y}", styles["BodyText"]),
            Paragraph(f"Vérification : {s['verification']}", styles["BodyText"]),
            Spacer(1, 12),
            Paragraph(
                "Attestation délivrée par la plateforme de démonstration : elle n'a pas de valeur de diplôme.",
                styles["Italic"],
            ),
        ]
    )
    return Response(tampon.getvalue(), media_type="application/pdf")


# --- Bibliothèque (A15.4) -----------------------------------------------------------------------------------


@routeur.get("/formation/ressources", summary="Bibliothèque : fiches techniques et textes officiels")
def ressources(filiere: str | None = None, _: Contexte = Depends(contexte_courant)):
    return [r for r in contenu.RESSOURCES if filiere is None or r["filiere"] in (None, filiere)]


@routeur.get("/formation/ressources/{code}.pdf", summary="Fiche technique en PDF (générée depuis le module)")
def fiche(code: str, session: Session = Depends(obtenir_session)):
    r = next((x for x in contenu.RESSOURCES if x["code"] == code and x.get("module")), None)
    if r is None:
        raise introuvable("Fiche")
    m = contenu.module(r["module"])
    styles = getSampleStyleSheet()
    elements = [
        Paragraph(m["titre"]["fr"], styles["Title"]),
        Paragraph(m["resume"], styles["Italic"]),
        Spacer(1, 10),
    ]
    for s in m["sections"]:
        elements += [Paragraph(s["titre"], styles["Heading2"]), Paragraph(s["texte"], styles["BodyText"])]
    elements += [Spacer(1, 10), Paragraph("Références", styles["Heading3"])]
    elements += [Paragraph(x, styles["BodyText"]) for x in m["references"]]
    tampon = io.BytesIO()
    SimpleDocTemplate(tampon, pagesize=A4, title=r["titre"]).build(elements)
    return Response(tampon.getvalue(), media_type="application/pdf")


# --- Mode agent de terrain (A15.6) --------------------------------------------------------------------------


def _exiger_agent(ctx: Contexte) -> uuid.UUID:
    if not ctx.a_role("agent_terrain", "gestionnaire_org") or ctx.utilisateur.organisation_id is None:
        raise interdit("Mode réservé aux agents de terrain et gestionnaires de coopérative")
    return ctx.utilisateur.organisation_id


@routeur.get("/agent/producteurs", summary="Producteurs adhérents que l'agent accompagne")
def producteurs_accompagnes(
    q: str = Query("", max_length=100),
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    coop = _exiger_agent(ctx)
    requete = (
        select(Organisation)
        .join(Adhesion, Adhesion.producteur_org_id == Organisation.id)
        .where(Adhesion.cooperative_id == coop, Adhesion.date_fin.is_(None))
        .order_by(Organisation.nom)
        .limit(100)
    )
    if q:
        requete = requete.where(Organisation.nom.ilike(f"%{q}%"))
    resultat = []
    for org in session.scalars(requete).all():
        resultat.append(
            {
                "organisation_id": str(org.id),
                "nom": org.nom,
                "commune": org.commune,
                "parcelles": session.scalar(select(func.count()).where(Parcelle.organisation_id == org.id)),
                "lots": session.scalar(select(func.count()).where(Lot.proprietaire_org_id == org.id)),
                "a_un_compte": session.scalar(
                    select(func.count()).where(Utilisateur.organisation_id == org.id)
                )
                > 0,
            }
        )
    return resultat


@routeur.get("/agent/saisies", summary="Saisies faites par l'agent au nom des producteurs (traçabilité)")
def saisies(ctx: Contexte = Depends(contexte_courant), session: Session = Depends(obtenir_session)):
    _exiger_agent(ctx)
    entrees = session.scalars(
        select(JournalActivite)
        .where(JournalActivite.utilisateur_id == ctx.utilisateur.id, JournalActivite.action == "saisie_agent")
        .order_by(JournalActivite.id.desc())
        .limit(100)
    ).all()
    noms: dict[str, str] = {}
    sortie = []
    for e in entrees:
        if e.objet_id and e.objet_id not in noms:
            org = session.get(Organisation, uuid.UUID(e.objet_id))
            noms[e.objet_id] = org.nom if org else "?"
        sortie.append(
            {
                "le": e.horodatage,
                "producteur": noms.get(e.objet_id or "", "?"),
                "operation": (e.details or {}).get("operation"),
            }
        )
    return sortie
