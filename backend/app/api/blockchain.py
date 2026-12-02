"""Blockchain (§6) et pages publiques (§9 v1) : ancrage, vérificateur public, preuves de Merkle, scan du QR,
vérification express, fichiers, nœuds validateurs, jetons, export d'audit."""

import csv
import hashlib
import io
import time
import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, File, Query, Request, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import Contexte, contexte_courant, exiger_roles, ip_client
from app.api.lots import lot_lisible
from app.blockchain import merkle
from app.blockchain import service as bc
from app.blockchain.client import BlockchainIndisponible, Client, client_partage
from app.conformite.public import enrichissement
from app.core.erreurs import ErreurMetier, interdit, introuvable
from app.db import obtenir_session
from app.modeles import (
    Ancrage,
    ContratBlockchain,
    Fichier,
    JournalActivite,
    Lot,
    Noeud,
    Organisation,
    Parametre,
)
from app.pilotage.tableaux import label_lot
from app.services.etiquettes import url_scan
from app.services.journal import journaliser
from app.services.scan import enregistrer_scan, histoire

routeur = APIRouter(tags=["Blockchain et vérification publique"])

COULEURS = {
    "verifie": "vert",
    "partiel": "orange",
    "non_ancre": "orange",
    "indisponible": "orange",
    "non_conforme": "rouge",
}
MESSAGES = {
    "verifie": "Origine vérifiée : l'historique correspond à l'empreinte ancrée sur la blockchain.",
    "partiel": "Historique intègre ; les dernières étapes ne sont pas encore ancrées sur la blockchain.",
    "non_ancre": "Historique intègre mais pas encore ancré sur la blockchain.",
    "indisponible": "Historique intègre ; blockchain momentanément injoignable.",
    "non_conforme": "ATTENTION : l'historique ne correspond pas à l'empreinte ancrée. Ne pas se fier à ce lot.",
}


class AncrageSortie(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    objet_type: str
    objet_id: str
    hash: str
    racine_merkle: str | None
    sequence: int | None
    raison: str
    statut: str
    tentatives: int
    erreur: str | None
    tx_hash: str | None
    bloc: int | None
    horodatage_chaine: datetime | None
    reseau: str | None
    chain_id: int | None
    cree_le: datetime


def _client() -> Client:
    return client_partage()


def _lot_public(session: Session, code: str) -> Lot:
    lot = session.scalar(select(Lot).where(Lot.code == code.strip().upper()))
    if lot is None:
        raise introuvable("Lot")
    return lot


# --- Ancrage (authentifié) ------------------------------------------------------------------------------------


@routeur.post(
    "/lots/{identifiant}/ancrer", response_model=AncrageSortie, summary="Ancrer maintenant H_n du lot"
)
def ancrer(
    identifiant: str,
    request: Request,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    lot = lot_lisible(session, ctx, identifiant)
    org = ctx.utilisateur.organisation_id
    if "admin" not in ctx.roles and org not in (lot.detenteur_org_id, lot.proprietaire_org_id):
        raise interdit("Seuls le détenteur, le propriétaire ou l'admin demandent un ancrage")
    a = bc.mettre_en_file_lot(session, lot, "demande")
    try:
        bc.traiter_file(session, _client(), lot_id=lot.id)
    except BlockchainIndisponible as e:
        raise ErreurMetier(503, "blockchain_indisponible", str(e)) from e
    journaliser(session, "lot_ancre", ctx.utilisateur, "lot", lot.id, {"tx": a.tx_hash}, ip_client(request))
    return a


@routeur.get("/lots/{identifiant}/ancrages", response_model=list[AncrageSortie], summary="Ancrages du lot")
def ancrages_lot(
    identifiant: str, ctx: Contexte = Depends(contexte_courant), session: Session = Depends(obtenir_session)
):
    lot = lot_lisible(session, ctx, identifiant)
    return session.scalars(select(Ancrage).where(Ancrage.lot_id == lot.id).order_by(Ancrage.cree_le)).all()


@routeur.get("/ancrages/livraisons", summary="Livraisons ancrées à valider par mon nœud du consortium")
def livraisons_a_valider(
    ctx: Contexte = Depends(exiger_roles("validateur", "gestionnaire_org", "auditeur")),
    session: Session = Depends(obtenir_session),
):
    noeud = session.scalar(
        select(Noeud).where(Noeud.organisation_id == ctx.utilisateur.organisation_id, Noeud.actif.is_(True))
    )
    if noeud is None:
        raise interdit("Votre organisation n'est pas un nœud validateur du consortium")
    try:
        return bc.livraisons_a_valider(session, _client(), noeud)
    except BlockchainIndisponible as e:
        raise ErreurMetier(503, "blockchain_indisponible", str(e)) from e


@routeur.get("/ancrages/{ancrage_id}", response_model=AncrageSortie, summary="Détail d'un ancrage")
def detail_ancrage(
    ancrage_id: uuid.UUID,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    a = session.get(Ancrage, ancrage_id)
    if a is None:
        raise introuvable("Ancrage")
    if a.lot_id is not None:
        lot_lisible(session, ctx, str(a.lot_id))
    return a


@routeur.post(
    "/ancrages/{ancrage_id}/valider", summary="Validation d'un ancrage par un nœud validateur du consortium"
)
def valider(
    ancrage_id: uuid.UUID,
    request: Request,
    ctx: Contexte = Depends(exiger_roles("validateur", "gestionnaire_org", "auditeur")),
    session: Session = Depends(obtenir_session),
):
    a = session.get(Ancrage, ancrage_id)
    if a is None or a.objet_type != "lot":
        raise introuvable("Ancrage de lot")
    if a.statut != "confirme":
        raise ErreurMetier(
            409, "ancrage_non_confirme", "L'ancrage n'est pas encore confirmé sur la blockchain"
        )
    noeud = session.scalar(
        select(Noeud).where(Noeud.organisation_id == ctx.utilisateur.organisation_id, Noeud.actif.is_(True))
    )
    if noeud is None:
        raise interdit("Votre organisation n'est pas un nœud validateur du consortium")
    try:
        resultat = bc.valider_ancrage(session, _client(), a, noeud)
    except BlockchainIndisponible as e:
        raise ErreurMetier(503, "blockchain_indisponible", str(e)) from e
    except Exception as e:  # le contrat refuse (déjà validé…)
        raise ErreurMetier(409, "validation_refusee", f"Validation refusée par le contrat : {e}"[:300]) from e
    journaliser(session, "ancrage_valide", ctx.utilisateur, "ancrage", a.id, resultat, ip_client(request))
    if resultat.get("livre") and a.lot_id:
        # Paiement conditionnel (A10.6) : la livraison est confirmée sur la chaîne → séquestres libérés
        from app.economie.contrats import liberer_pour_lot

        resultat["sequestres_liberes"] = liberer_pour_lot(session, _client(), session.get(Lot, a.lot_id))
    return resultat


@routeur.post(
    "/lots/{identifiant}/jeton", summary="Représenter le lot par un jeton ERC-721 détenu par son propriétaire"
)
def jeton_lot(
    identifiant: str,
    request: Request,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    lot = lot_lisible(session, ctx, identifiant)
    if "admin" not in ctx.roles and ctx.utilisateur.organisation_id != lot.proprietaire_org_id:
        raise interdit("Seul le propriétaire du lot demande son jeton")
    try:
        j = bc.emettre_jeton_lot(session, _client(), lot, url_scan(lot.code))
    except BlockchainIndisponible as e:
        raise ErreurMetier(503, "blockchain_indisponible", str(e)) from e
    journaliser(
        session, "jeton_emis", ctx.utilisateur, "lot", lot.id, {"token_id": j.token_id}, ip_client(request)
    )
    return {
        "token_id": j.token_id,
        "contrat": j.contrat,
        "proprietaire": j.proprietaire,
        "tx_hash": j.tx_hash,
    }


# --- Vérificateur public (sans authentification) ---------------------------------------------------------------


@routeur.get(
    "/verifier/{code}", summary="Vérification publique : recalcul de la chaîne et comparaison on-chain"
)
def verifier(code: str, session: Session = Depends(obtenir_session)):
    resultat = bc.verifier_lot(session, _lot_public(session, code))
    return {**resultat, "couleur": COULEURS[resultat["statut"]], "message": MESSAGES[resultat["statut"]]}


@routeur.get(
    "/verifier/{code}/evenements/{sequence}/preuve",
    summary="Preuve de Merkle d'un événement (révèle cet événement seulement)",
)
def preuve(code: str, sequence: int, session: Session = Depends(obtenir_session)):
    try:
        return bc.preuve_evenement(session, _lot_public(session, code), sequence)
    except IndexError as e:
        raise introuvable("Événement") from e


class PreuveEntree(BaseModel):
    lot: str
    racine: str = Field(pattern=r"^(0x)?[0-9a-fA-F]{64}$")
    chemin: list[dict]
    evenement: dict | None = Field(
        default=None, description="Contenu de l'événement (on recalcule la feuille)"
    )
    feuille: str | None = None


@routeur.post(
    "/verifier/preuve", summary="Vérifier une preuve de Merkle : donnée + chemin → valide et ancrée ?"
)
def verifier_preuve(donnees: PreuveEntree, session: Session = Depends(obtenir_session)):
    if donnees.evenement is None and donnees.feuille is None:
        raise ErreurMetier(422, "preuve_incomplete", "Fournir l'événement ou sa feuille")
    f = merkle.feuille(donnees.evenement) if donnees.evenement is not None else donnees.feuille
    racine = donnees.racine.removeprefix("0x").lower()
    valide = merkle.verifier(f, donnees.chemin, racine)
    return {
        "feuille": f,
        "chemin_valide": valide,
        "racine_ancree": valide and bc.racine_ancree(session, donnees.lot, racine),
    }


@routeur.post("/verifier/fichier", summary="Ce fichier est-il celui dont l'empreinte a été ancrée ? (public)")
def verifier_fichier_public(fichier: UploadFile = File(...), session: Session = Depends(obtenir_session)):
    empreinte = hashlib.sha256(fichier.file.read()).hexdigest()
    horodatage = bc.horodatage_fichier(session, empreinte)
    return {"sha256": empreinte, "ancre": horodatage is not None, "horodatage_chaine": horodatage}


@routeur.get(
    "/fichiers/{fichier_id}/verification", summary="Intégrité d'un fichier stocké hors chaîne (A6.6)"
)
def verifier_fichier(
    fichier_id: uuid.UUID,
    _: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    f = session.get(Fichier, fichier_id)
    if f is None:
        raise introuvable("Fichier")
    recalcule = hashlib.sha256(f.contenu).hexdigest()
    horodatage = bc.horodatage_fichier(session, f.sha256)
    return {
        "sha256_enregistre": f.sha256,
        "sha256_recalcule": recalcule,
        "ancre": horodatage is not None,
        "horodatage_chaine": horodatage,
        "integre": recalcule == f.sha256 and horodatage is not None,
    }


# --- Page de scan publique (§9 v1) ---------------------------------------------------------------------------------


@routeur.get("/public/lot-vedette", summary="Code du lot de démonstration Savalou → Cotonou (public)")
def lot_vedette(session: Session = Depends(obtenir_session)):
    p = session.get(Parametre, "lot_vedette")
    if p is None:
        raise introuvable("Lot vedette")
    return {"code": p.valeur}


@routeur.get(
    "/scan/{code}", summary="Fiche publique d'un lot (scan du QR) : origine, parcours, carte, vérification"
)
def scan(code: str, request: Request, session: Session = Depends(obtenir_session)):
    lot = _lot_public(session, code)
    # Pays du visiteur : en-tête posé par le serveur frontal ou le CDN (pas de base GeoIP embarquée)
    pays = request.headers.get("x-pays-client") or request.headers.get("cf-ipcountry")
    scan_ = enregistrer_scan(session, lot, ip_client(request), request.headers.get("user-agent"), pays)
    verification = bc.verifier_lot(session, lot)
    return {
        **histoire(session, lot),
        **enrichissement(session, lot),
        "verification": {
            "statut": verification["statut"],
            "couleur": COULEURS[verification["statut"]],
            "message": MESSAGES[verification["statut"]],
            "ancrages": verification["ancrages"],
            "reseau": verification["reseau"],
        },
        "alerte_contrefacon": scan_.motif,
        # P6 : label « Made in Bénin certifié » (A19.6), calculé avec la vérification ci-dessus (une seule requête)
        "label": label_lot(session, lot, verification["statut"] == "verifie"),
    }


@routeur.get("/scan/{code}/verification-express", summary="Feu vert / rouge en quelques secondes (A19.3)")
def verification_express(code: str, session: Session = Depends(obtenir_session)):
    debut = time.perf_counter()
    lot = session.scalar(select(Lot).where(Lot.code == code.strip().upper()))
    if lot is None:
        return {
            "code": code.upper(),
            "statut": "inconnu",
            "couleur": "rouge",
            "message": "Code inconnu : produit non enregistré.",
            "duree_ms": 0,
        }
    v = bc.verifier_lot(session, lot)
    return {
        "code": lot.code,
        "filiere": lot.filiere,
        "statut": v["statut"],
        "couleur": COULEURS[v["statut"]],
        "message": MESSAGES[v["statut"]],
        "duree_ms": round((time.perf_counter() - debut) * 1000),
    }


# --- Administration du consortium et audit ----------------------------------------------------------------------------


@routeur.get("/blockchain/etat", summary="Réseau, contrats, compte de service, file d'ancrage, nœuds")
def etat(
    _: Contexte = Depends(exiger_roles("admin", "auditeur")), session: Session = Depends(obtenir_session)
):
    client = _client()
    disponible = client.disponible()
    file_ = dict(session.execute(select(Ancrage.statut, func.count()).group_by(Ancrage.statut)).all())
    contrats = []
    if disponible:
        contrats = [
            {"nom": c.nom, "adresse": c.adresse, "tx_hash": c.tx_hash}
            for c in session.scalars(
                select(ContratBlockchain).where(ContratBlockchain.chain_id == client.chain_id)
            )
        ]
    noeuds = [
        {
            "organisation": session.get(Organisation, n.organisation_id).nom,
            "adresse": n.adresse,
            "actif": n.actif,
        }
        for n in session.scalars(select(Noeud).order_by(Noeud.cree_le))
    ]
    return {
        "disponible": disponible,
        "reseau": client.reseau,
        "url": client.url,
        "chain_id": client.chain_id if disponible else None,
        "compte_service": client.adresse_service if disponible else None,
        "contrats": contrats,
        "file": file_,
        "noeuds": noeuds,
        "consensus": "SIMULÉ : validateurs inscrits dans le contrat Gouvernance sur un seul nœud",
    }


@routeur.post("/blockchain/traiter", summary="Vider la file d'ancrage maintenant (admin)")
def traiter(_: Contexte = Depends(exiger_roles("admin")), session: Session = Depends(obtenir_session)):
    try:
        return bc.traiter_file(session, _client(), limite=500)
    except BlockchainIndisponible as e:
        raise ErreurMetier(503, "blockchain_indisponible", str(e)) from e


class NoeudCreation(BaseModel):
    organisation_id: uuid.UUID


@routeur.post("/admin/noeuds", status_code=201, summary="Inscrire une organisation comme nœud validateur")
def ajouter_noeud(
    donnees: NoeudCreation,
    request: Request,
    ctx: Contexte = Depends(exiger_roles("admin")),
    session: Session = Depends(obtenir_session),
):
    org = session.get(Organisation, donnees.organisation_id)
    if org is None:
        raise introuvable("Organisation")
    if org.type_acteur not in ("cooperative", "institution", "laboratoire", "certificateur"):
        raise ErreurMetier(
            422, "noeud_invalide", "Nœuds : coopératives, institutions, laboratoires, certificateurs"
        )
    if session.scalar(select(Noeud).where(Noeud.organisation_id == org.id)):
        raise ErreurMetier(409, "noeud_existant", "Cette organisation est déjà un nœud")
    try:
        n = bc.ajouter_noeud(session, _client(), org)
    except BlockchainIndisponible as e:
        raise ErreurMetier(503, "blockchain_indisponible", str(e)) from e
    journaliser(
        session,
        "noeud_ajoute",
        ctx.utilisateur,
        "organisation",
        org.id,
        {"adresse": n.adresse},
        ip_client(request),
    )
    return {"organisation": org.nom, "adresse": n.adresse, "actif": n.actif}


@routeur.get("/noeuds", summary="Nœuds validateurs du consortium (public)")
def noeuds(session: Session = Depends(obtenir_session)):
    return [
        {
            "organisation": session.get(Organisation, n.organisation_id).nom,
            "adresse": n.adresse,
            "actif": n.actif,
        }
        for n in session.scalars(select(Noeud).order_by(Noeud.cree_le))
    ]


def _csv(lignes: list[list], entetes: list[str], nom: str) -> StreamingResponse:
    tampon = io.StringIO()
    ecrivain = csv.writer(tampon, delimiter=";")
    ecrivain.writerow(entetes)
    ecrivain.writerows(lignes)
    # BOM UTF-8 : le fichier s'ouvre correctement dans Excel
    return StreamingResponse(
        iter(["﻿" + tampon.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{nom}.csv"'},
    )


@routeur.get("/audit/export.csv", summary="Export CSV du journal d'audit ou des ancrages (A6.5)")
def export_audit(
    type: str = Query("journal", pattern="^(journal|ancrages)$"),
    _: Contexte = Depends(exiger_roles("admin", "auditeur")),
    session: Session = Depends(obtenir_session),
):
    if type == "ancrages":
        lignes = [
            [a.cree_le.isoformat(), a.objet_type, a.objet_id, a.raison, a.sequence, a.hash, a.racine_merkle, a.statut,
             a.tx_hash, a.bloc, a.horodatage_chaine.isoformat() if a.horodatage_chaine else "", a.reseau]
            for a in session.scalars(select(Ancrage).order_by(Ancrage.cree_le))
        ]  # fmt: skip
        entetes = ["cree_le", "objet", "identifiant", "raison", "sequence", "hash", "racine_merkle", "statut",
                   "tx_hash", "bloc", "horodatage_chaine", "reseau"]  # fmt: skip
        return _csv(lignes, entetes, "ancrages")
    lignes = [
        [j.id, j.horodatage.isoformat(), j.utilisateur_id or "", j.organisation_id or "", j.action, j.objet_type or "",
         j.objet_id or "", j.details]
        for j in session.scalars(select(JournalActivite).order_by(JournalActivite.id))
    ]  # fmt: skip
    return _csv(
        lignes,
        ["id", "horodatage", "utilisateur", "organisation", "action", "objet", "identifiant", "details"],
        "journal",
    )
