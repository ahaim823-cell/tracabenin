"""P7 Finition : USSD/SMS [SIMULÉ], API partenaires (clés), import/export CSV-Excel, mes données (accès et
retrait), jumeau numérique, métriques Prometheus."""

import hashlib
import hmac
import secrets
import time
import uuid
from collections import defaultdict, deque
from datetime import UTC, date, datetime

from fastapi import APIRouter, Depends, File, Header, Query, Request, UploadFile
from fastapi.responses import JSONResponse, PlainTextResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy import exists, func, or_, select, text
from sqlalchemy.orm import Session

from app.api.deps import Contexte, contexte_courant, exiger_roles, ip_client
from app.conformite import documents
from app.core import metriques
from app.core.config import parametres
from app.core.erreurs import ErreurMetier, interdit, introuvable
from app.db import obtenir_session
from app.finition import jumeau, mes_donnees, tableurs, ussd
from app.modeles import CleApi, Evenement, Lot, Organisation, Parcelle
from app.pilotage.rapports import xlsx
from app.services.acces import exiger_saisie_pour, organisations_rattachees, organisations_visibles
from app.services.auth import trouver_par_telephone
from app.services.journal import journaliser
from app.services.recoltes import enregistrer_recolte

routeur = APIRouter()


# --- USSD / SMS [SIMULÉ] (A3.8) --------------------------------------------------------------------------------


class SaisieUssd(BaseModel):
    session_id: str = Field(min_length=4, max_length=100, description="Identifiant de session USSD")
    texte: str = Field("", max_length=200, description="Touches cumulées depuis le début, séparées par *")


class SaisieUssdPasserelle(SaisieUssd):
    telephone: str = Field(min_length=8, max_length=20)


class SmsEntrant(BaseModel):
    texte: str = Field(min_length=1, max_length=160)


@routeur.post(
    "/ussd/simulateur",
    tags=["USSD / SMS (SIMULÉ)"],
    summary="SIMULÉ : menu *123# depuis le téléphone basique simulé (numéro du compte connecté)",
)
def ussd_simulateur(
    donnees: SaisieUssd,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    from app.core.securite import dechiffrer

    telephone = dechiffrer(ctx.utilisateur.telephone_chiffre)
    reponse = ussd.repondre(session, ctx.utilisateur, telephone, donnees.session_id, donnees.texte)
    return {"reponse": reponse, "fin": reponse.startswith("END"), "simule": True}


@routeur.post(
    "/ussd/passerelle",
    tags=["USSD / SMS (SIMULÉ)"],
    summary="Entrée d'une passerelle USSD d'opérateur (secret partagé) ; réponse texte CON/END",
    response_class=PlainTextResponse,
)
def ussd_passerelle(
    donnees: SaisieUssdPasserelle,
    x_secret_passerelle: str = Header(""),
    session: Session = Depends(obtenir_session),
):
    secret = parametres().ussd_secret_passerelle
    if not secret:
        raise ErreurMetier(503, "passerelle_inactive", "Aucune passerelle USSD configurée (SIMULÉ)")
    if not hmac.compare_digest(x_secret_passerelle, secret):
        raise interdit("Secret de passerelle invalide")
    utilisateur = trouver_par_telephone(session, donnees.telephone)
    return ussd.repondre(session, utilisateur, donnees.telephone, donnees.session_id, donnees.texte)


@routeur.post(
    "/sms/simulateur",
    tags=["USSD / SMS (SIMULÉ)"],
    summary="SIMULÉ : SMS entrant (RECOLTE <parcelle> <kg>, AIDE) ; la réponse arrive dans les SMS simulés",
)
def sms_simulateur(
    donnees: SmsEntrant,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    from app.core.securite import dechiffrer

    telephone = dechiffrer(ctx.utilisateur.telephone_chiffre)
    return {"reponse": ussd.sms_entrant(session, ctx.utilisateur, telephone, donnees.texte), "simule": True}


# --- Clés d'API des partenaires (A18.3) ------------------------------------------------------------------------

PORTEES = ("lots", "passeports", "statistiques")
LIMITE_PAR_MINUTE = 120
_appels: dict[uuid.UUID, deque] = defaultdict(deque)


class CleCreation(BaseModel):
    nom: str = Field(min_length=2, max_length=200)
    organisation_id: uuid.UUID | None = None
    portees: list[str] = Field(default_factory=lambda: list(PORTEES))


def _sortie_cle(session: Session, c: CleApi) -> dict:
    org = session.get(Organisation, c.organisation_id) if c.organisation_id else None
    return {
        "id": str(c.id),
        "nom": c.nom,
        "prefixe": c.prefixe,
        "organisation": org.nom if org else None,
        "portees": c.portees,
        "active": c.active,
        "cree_le": c.cree_le,
        "derniere_utilisation": c.derniere_utilisation,
        "nb_appels": c.nb_appels,
    }


@routeur.get("/admin/cles-api", tags=["API partenaires"], summary="Clés d'API des partenaires")
def lister_cles(_: Contexte = Depends(exiger_roles("admin")), session: Session = Depends(obtenir_session)):
    return [_sortie_cle(session, c) for c in session.scalars(select(CleApi).order_by(CleApi.cree_le.desc()))]


@routeur.post(
    "/admin/cles-api",
    tags=["API partenaires"],
    status_code=201,
    summary="Créer une clé d'API (affichée une seule fois)",
)
def creer_cle(
    donnees: CleCreation,
    request: Request,
    ctx: Contexte = Depends(exiger_roles("admin")),
    session: Session = Depends(obtenir_session),
):
    inconnues = set(donnees.portees) - set(PORTEES)
    if inconnues or not donnees.portees:
        raise ErreurMetier(422, "portee_invalide", "Portées possibles : " + ", ".join(PORTEES))
    if donnees.organisation_id and session.get(Organisation, donnees.organisation_id) is None:
        raise introuvable("Organisation")
    cle = "tbk_" + secrets.token_urlsafe(32)
    c = CleApi(
        nom=donnees.nom,
        organisation_id=donnees.organisation_id,
        prefixe=cle[:12],
        empreinte=hashlib.sha256(cle.encode()).hexdigest(),
        portees=sorted(set(donnees.portees)),
        cree_par=ctx.utilisateur.id,
        active=True,
        nb_appels=0,
    )
    session.add(c)
    session.flush()
    journaliser(
        session, "cle_api_creee", ctx.utilisateur, "cle_api", c.id, {"nom": c.nom}, ip_client(request)
    )
    return {
        **_sortie_cle(session, c),
        "cle": cle,
        "avertissement": "Copiez la clé maintenant : elle ne sera plus affichée.",
    }


@routeur.post("/admin/cles-api/{cle_id}/revoquer", tags=["API partenaires"], summary="Révoquer une clé d'API")
def revoquer_cle(
    cle_id: uuid.UUID,
    request: Request,
    ctx: Contexte = Depends(exiger_roles("admin")),
    session: Session = Depends(obtenir_session),
):
    c = session.get(CleApi, cle_id)
    if c is None:
        raise introuvable("Clé d'API")
    c.active = False
    journaliser(session, "cle_api_revoquee", ctx.utilisateur, "cle_api", c.id, {}, ip_client(request))
    return _sortie_cle(session, c)


def _partenaire(portee: str):
    """Dépendance : clé valide et active, portée accordée, au plus 120 appels par minute et par clé."""

    def verifier(
        x_cle_api: str = Header("", description="Clé d'API du partenaire"),
        session: Session = Depends(obtenir_session),
    ) -> CleApi:
        if not x_cle_api:
            raise ErreurMetier(401, "cle_api_absente", "En-tête X-Cle-Api requis")
        c = session.scalar(
            select(CleApi).where(CleApi.empreinte == hashlib.sha256(x_cle_api.encode()).hexdigest())
        )
        if c is None or not c.active:
            raise ErreurMetier(401, "cle_api_invalide", "Clé d'API invalide ou révoquée")
        if portee not in c.portees:
            raise interdit(f"Portée « {portee} » non accordée à cette clé")
        maintenant = time.monotonic()
        file = _appels[c.id]
        while file and maintenant - file[0] > 60:
            file.popleft()
        if len(file) >= LIMITE_PAR_MINUTE:
            raise ErreurMetier(429, "trop_de_requetes", f"Limite de {LIMITE_PAR_MINUTE} appels par minute")
        file.append(maintenant)
        c.nb_appels += 1
        c.derniere_utilisation = datetime.now(UTC)
        return c

    return verifier


def _lot_public(session: Session, lot: Lot) -> dict:
    """Vue publique d'un lot : aucune donnée confidentielle (prix, téléphones, identité des personnes)."""
    communes = session.scalars(
        text(
            "SELECT DISTINCT p.commune FROM lot_parcelle lp JOIN parcelle p ON p.id = lp.parcelle_id "
            "WHERE lp.lot_id = :id"
        ),
        {"id": lot.id},
    ).all()
    return {
        "code": lot.code,
        "filiere": lot.filiere,
        "quantite_kg": lot.quantite_kg_courante,
        "statut": lot.statut,
        "etape": lot.etape_courante,
        "grade": lot.grade,
        "communes_origine": sorted(c for c in communes if c),
        "cree_le": lot.cree_le,
        "ancre": lot.dernier_ancrage_tx is not None,
        "passeport": f"/api/v1/partenaires/v1/lots/{lot.code}/passeport",
    }


@routeur.get("/partenaires/v1/lots", tags=["API partenaires"], summary="Lots (vue publique, paginée)")
def partenaires_lots(
    response: Response,
    filiere: str | None = None,
    depuis: date | None = None,
    page: int = Query(1, ge=1),
    taille: int = Query(50, ge=1, le=200),
    _: CleApi = Depends(_partenaire("lots")),
    session: Session = Depends(obtenir_session),
):
    requete = select(Lot)
    if filiere:
        requete = requete.where(Lot.filiere == filiere)
    if depuis:
        requete = requete.where(Lot.cree_le >= datetime(depuis.year, depuis.month, depuis.day, tzinfo=UTC))
    response.headers["X-Total"] = str(session.scalar(select(func.count()).select_from(requete.subquery())))
    lots = session.scalars(
        requete.order_by(Lot.cree_le.desc(), Lot.code).offset((page - 1) * taille).limit(taille)
    )
    return [_lot_public(session, lot) for lot in lots]


def _lot_code(session: Session, code: str) -> Lot:
    lot = session.scalar(select(Lot).where(Lot.code == code.strip().upper()))
    if lot is None:
        raise introuvable("Lot")
    return lot


@routeur.get("/partenaires/v1/lots/{code}", tags=["API partenaires"], summary="Un lot (vue publique)")
def partenaires_lot(
    code: str, _: CleApi = Depends(_partenaire("lots")), session: Session = Depends(obtenir_session)
):
    return _lot_public(session, _lot_code(session, code))


@routeur.get(
    "/partenaires/v1/lots/{code}/passeport",
    tags=["API partenaires"],
    summary="Passeport numérique (JSON-LD, GS1, champs du passeport UE)",
)
def partenaires_passeport(
    code: str, _: CleApi = Depends(_partenaire("passeports")), session: Session = Depends(obtenir_session)
):
    return JSONResponse(
        documents.passeport(session, _lot_code(session, code)), media_type="application/ld+json"
    )


@routeur.get(
    "/partenaires/v1/lots/{code}/epcis", tags=["API partenaires"], summary="Événements EPCIS 2.0 (JSON-LD)"
)
def partenaires_epcis(
    code: str, _: CleApi = Depends(_partenaire("passeports")), session: Session = Depends(obtenir_session)
):
    return JSONResponse(documents.epcis(session, _lot_code(session, code)), media_type="application/ld+json")


@routeur.get(
    "/partenaires/v1/statistiques", tags=["API partenaires"], summary="Volumes agrégés par filière et commune"
)
def partenaires_statistiques(
    _: CleApi = Depends(_partenaire("statistiques")), session: Session = Depends(obtenir_session)
):
    lignes = session.execute(
        text(
            "SELECT l.filiere, p.commune, count(DISTINCT l.id) AS lots, round(sum(lp.quantite_kg)::numeric, 1) AS kg "
            "FROM lot l JOIN lot_parcelle lp ON lp.lot_id = l.id JOIN parcelle p ON p.id = lp.parcelle_id "
            "GROUP BY l.filiere, p.commune ORDER BY l.filiere, p.commune"
        )
    ).mappings()
    return [
        {"filiere": r["filiere"], "commune": r["commune"], "lots": r["lots"], "kg": float(r["kg"])}
        for r in lignes
    ]


# --- Import / export CSV et Excel (A18.5) ----------------------------------------------------------------------

ENTETES_LOTS = ["code", "filiere", "quantite_initiale_kg", "quantite_kg", "statut", "etape", "grade",
                "detenteur", "proprietaire", "cree_le", "ancre"]  # fmt: skip


def _lots_visibles(session: Session, ctx: Contexte, filiere: str | None):
    requete = select(Lot)
    visibles = organisations_visibles(session, ctx)
    if visibles is not None:
        requete = requete.where(
            or_(
                Lot.detenteur_org_id.in_(visibles),
                Lot.proprietaire_org_id.in_(visibles),
                exists().where(Evenement.lot_id == Lot.id, Evenement.acteur_org_id.in_(visibles)),
            )
        )
    if filiere:
        requete = requete.where(Lot.filiere == filiere)
    noms = dict(session.execute(select(Organisation.id, Organisation.nom)).all())
    return [
        [lot.code, lot.filiere, lot.quantite_kg_initiale, lot.quantite_kg_courante, lot.statut, lot.etape_courante,
         lot.grade, noms.get(lot.detenteur_org_id), noms.get(lot.proprietaire_org_id),
         lot.cree_le.isoformat(), "oui" if lot.dernier_ancrage_tx else "non"]
        for lot in session.scalars(requete.order_by(Lot.cree_le.desc()).limit(10_000))
    ]  # fmt: skip


@routeur.get("/export/lots.csv", tags=["Import / export"], summary="Mes lots visibles en CSV (séparateur ;)")
def export_lots_csv(
    filiere: str | None = None,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    return Response(
        tableurs.ecrire_csv(ENTETES_LOTS, _lots_visibles(session, ctx, filiere)),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="lots.csv"'},
    )


@routeur.get("/export/lots.xlsx", tags=["Import / export"], summary="Mes lots visibles en Excel")
def export_lots_xlsx(
    filiere: str | None = None,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    return Response(
        xlsx([("Lots", ENTETES_LOTS, _lots_visibles(session, ctx, filiere))]),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="lots.xlsx"'},
    )


@routeur.get(
    "/export/parcelles.geojson", tags=["Import / export"], summary="Mes parcelles visibles en GeoJSON (A18.4)"
)
def export_parcelles_geojson(
    ctx: Contexte = Depends(contexte_courant), session: Session = Depends(obtenir_session)
):
    visibles = organisations_visibles(session, ctx)
    filtre = "" if visibles is None else "WHERE p.organisation_id = ANY(:orgs)"
    collection = session.scalar(
        text(
            "SELECT json_build_object('type', 'FeatureCollection', 'features', COALESCE(json_agg(json_build_object("
            "'type', 'Feature', 'geometry', ST_AsGeoJSON(p.geom, 6)::json, 'properties', json_build_object("
            "'nom', p.nom, 'filiere', p.filiere, 'commune', p.commune, 'superficie_ha', round(p.superficie_ha::numeric, 4),"
            "'mode', p.mode))), '[]'::json)) "
            f"FROM parcelle p {filtre}"
        ),
        {"orgs": list(visibles or [])},
    )
    return JSONResponse(
        collection,
        media_type="application/geo+json",
        headers={"Content-Disposition": 'attachment; filename="parcelles.geojson"'},
    )


@routeur.get(
    "/import/modele-recoltes.csv", tags=["Import / export"], summary="Modèle CSV d'import des récoltes"
)
def modele_import(ctx: Contexte = Depends(contexte_courant), session: Session = Depends(obtenir_session)):
    org = ctx.utilisateur.organisation_id
    orgs = organisations_rattachees(session, org) if org else set()
    exemples = session.scalars(
        select(Parcelle).where(Parcelle.organisation_id.in_(orgs)).order_by(Parcelle.nom).limit(3)
    )
    lignes = [[p.nom, date.today().isoformat(), "250"] for p in exemples] or [
        ["Ma parcelle", date.today().isoformat(), "250"]
    ]
    return Response(
        tableurs.ecrire_csv(["parcelle", "date", "quantite_kg"], lignes),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="modele-recoltes.csv"'},
    )


def _date(valeur: str) -> date:
    valeur = valeur.strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(valeur, fmt).date()
        except ValueError:
            continue
    raise ValueError("date attendue au format AAAA-MM-JJ ou JJ/MM/AAAA")


@routeur.post(
    "/import/recoltes",
    tags=["Import / export"],
    summary="Importer des récoltes (CSV ou Excel : parcelle, date, quantite_kg) ; tout ou rien",
)
def importer_recoltes(
    request: Request,
    fichier: UploadFile = File(...),
    simulation: bool = Query(False, description="Vérifier seulement, sans rien enregistrer"),
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    try:
        lignes = tableurs.lire_tableau(fichier.filename or "", fichier.file.read(tableurs.TAILLE_MAX + 1))
    except tableurs.FichierIllisible as e:
        raise ErreurMetier(422, "fichier_illisible", str(e)) from e
    if not lignes:
        raise ErreurMetier(422, "fichier_vide", "Aucune ligne à importer")
    if len(lignes) > 5000:
        raise ErreurMetier(422, "fichier_trop_long", "5 000 lignes au plus par import")
    manquantes = {"parcelle", "date", "quantite_kg"} - set(lignes[0])
    if manquantes:
        raise ErreurMetier(
            422, "colonnes_manquantes", "Colonnes manquantes : " + ", ".join(sorted(manquantes))
        )
    org = ctx.utilisateur.organisation_id
    rattachees = organisations_rattachees(session, org) if org else set()
    if "admin" in ctx.roles:
        candidates = session.scalars(select(Parcelle)).all()
    else:
        candidates = session.scalars(select(Parcelle).where(Parcelle.organisation_id.in_(rattachees))).all()
    par_nom: dict[str, list[Parcelle]] = defaultdict(list)
    for p in candidates:
        par_nom[p.nom.strip().lower()].append(p)
    erreurs, valides = [], []
    for n, ligne in enumerate(lignes, start=2):  # ligne 1 = en-têtes
        trouvees = par_nom.get(ligne.get("parcelle", "").strip().lower(), [])
        try:
            if not trouvees:
                raise ValueError(
                    f"parcelle « {ligne.get('parcelle', '')} » inconnue ou hors de votre périmètre"
                )
            if len(trouvees) > 1:
                raise ValueError(f"nom de parcelle ambigu : « {ligne['parcelle']} »")
            jour = _date(ligne.get("date", ""))
            if jour > date.today():
                raise ValueError("date dans le futur")
            q = float(ligne.get("quantite_kg", "").replace(",", ".").replace(" ", ""))
            if not 0 < q <= 1_000_000:
                raise ValueError("quantité hors bornes (0 à 1 000 000 kg)")
        except ValueError as e:
            erreurs.append({"ligne": n, "message": str(e)})
            continue
        valides.append((trouvees[0], jour, q))
    creees = 0
    if not erreurs and not simulation:
        for p, jour, q in valides:
            exiger_saisie_pour(session, ctx, p.organisation_id, operation="import_recoltes")
            enregistrer_recolte(session, p, ctx.utilisateur, jour, q, "import")
            creees += 1
        journaliser(
            session, "import_recoltes", ctx.utilisateur, "fichier", None,
            {"nom": fichier.filename, "lignes": creees}, ip_client(request),
        )  # fmt: skip
    return {
        "lignes": len(lignes),
        "valides": len(valides),
        "erreurs": erreurs,
        "creees": creees,
        "simulation": simulation,
        "message": "Rien n'a été enregistré : corrigez les erreurs puis relancez." if erreurs else None,
    }


# --- Mes données : accès et retrait (A17.7) --------------------------------------------------------------------


class ConfirmationSuppression(BaseModel):
    confirmation: str = Field(description="Taper SUPPRIMER pour confirmer")


@routeur.get("/moi/donnees", tags=["Mes données"], summary="Exporter toutes mes données personnelles (JSON)")
def exporter_mes_donnees(
    request: Request, ctx: Contexte = Depends(contexte_courant), session: Session = Depends(obtenir_session)
):
    donnees = mes_donnees.exporter(session, ctx.utilisateur)
    journaliser(
        session,
        "export_mes_donnees",
        ctx.utilisateur,
        "utilisateur",
        ctx.utilisateur.id,
        {},
        ip_client(request),
    )
    return JSONResponse(
        donnees, headers={"Content-Disposition": 'attachment; filename="mes-donnees-tracabenin.json"'}
    )


@routeur.post(
    "/moi/suppression", tags=["Mes données"], summary="Supprimer mon compte (anonymisation irréversible)"
)
def supprimer_mon_compte(
    donnees: ConfirmationSuppression,
    request: Request,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    if donnees.confirmation != "SUPPRIMER":
        raise ErreurMetier(422, "confirmation_requise", "Tapez SUPPRIMER pour confirmer")
    journaliser(
        session,
        "compte_anonymise",
        ctx.utilisateur,
        "utilisateur",
        ctx.utilisateur.id,
        {},
        ip_client(request),
    )
    return mes_donnees.anonymiser(session, ctx.utilisateur)


# --- Vitrine : chiffres lus en base (refonte) -------------------------------------------------------------------


@routeur.get("/public/statistiques", tags=["Public"], summary="Chiffres de la vitrine, lus en base (public)")
def statistiques_publiques(session: Session = Depends(obtenir_session)):
    """Aucun chiffre n'est inventé : comptes réels de la base. `donnees_demo` signale que la base contient le seed
    de démonstration (la vitrine affiche alors « Données de démonstration »)."""
    from app.modeles import Filiere
    from app.scripts.seed import MARQUEUR

    compter = lambda sql: int(session.scalar(text(sql)) or 0)  # noqa: E731
    return {
        "producteurs": compter("SELECT count(*) FROM organisation WHERE type_acteur = 'producteur'"),
        "parcelles": compter("SELECT count(*) FROM parcelle"),
        "lots": compter("SELECT count(*) FROM lot"),
        "filieres": session.scalar(select(func.count()).select_from(Filiere)) or 0,
        "donnees_demo": session.scalar(select(Organisation.id).where(Organisation.nom == MARQUEUR))
        is not None,
    }


# --- Jumeau numérique (A19.8) ----------------------------------------------------------------------------------


@routeur.get(
    "/jumeau/flux", tags=["Jumeau numérique"], summary="Transports en cours, flux de lots et positions"
)
def jumeau_flux(ctx: Contexte = Depends(contexte_courant), session: Session = Depends(obtenir_session)):
    return jumeau.flux(session, organisations_visibles(session, ctx))


# --- Métriques Prometheus (A18.7) : servies à la racine, hors /api/v1 -----------------------------------------

routeur_racine = APIRouter()


@routeur_racine.get(
    "/metriques",
    tags=["Système"],
    summary="Métriques Prometheus (format texte)",
    response_class=PlainTextResponse,
)
def lire_metriques(authorization: str = Header(""), session: Session = Depends(obtenir_session)):
    jeton = parametres().metriques_jeton
    if jeton and not hmac.compare_digest(authorization, f"Bearer {jeton}"):
        raise ErreurMetier(401, "non_authentifie", "Jeton de métriques requis")
    compter = lambda sql: float(session.scalar(text(sql)) or 0)  # noqa: E731
    jauges = {
        "tracabenin_lots_total": ("Lots enregistrés", compter("SELECT count(*) FROM lot")),
        "tracabenin_evenements_total": ("Événements de chaîne", compter("SELECT count(*) FROM evenement")),
        "tracabenin_ancrages_en_attente": (
            "Ancrages blockchain en attente",
            compter("SELECT count(*) FROM ancrage WHERE statut <> 'confirme'"),
        ),
        "tracabenin_alertes_ouvertes": (
            "Alertes non résolues",
            compter("SELECT count(*) FROM alerte WHERE statut = 'ouverte'"),
        ),
        "tracabenin_utilisateurs_actifs": (
            "Comptes actifs",
            compter("SELECT count(*) FROM utilisateur WHERE actif"),
        ),
    }
    return PlainTextResponse(metriques.exposer(jauges), media_type="text/plain; version=0.0.4; charset=utf-8")
