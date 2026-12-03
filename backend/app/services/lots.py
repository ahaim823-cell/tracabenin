"""Lots : création, événements chaînés (H_n), fusion, division, bilan matière, origine parcellaire."""

import uuid
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.erreurs import ErreurMetier, interdit, introuvable
from app.formules.bilan_matiere import ecart_bilan, est_anomalie_bilan
from app.formules.chainage import H_0, hash_evenement
from app.modeles import (
    Evenement,
    Filiere,
    Lot,
    LotLien,
    LotParcelle,
    Organisation,
    Parcelle,
    PointControle,
    Recolte,
    Utilisateur,
)
from app.services import regles
from app.services.alertes import creer_alerte
from app.services.geo import lat_lon, wkt_point

# Les 9 étapes types (A5.1) ; l'ordre effectif de chaque filière vient de filiere.etapes
ETAPES = (
    "recolte",
    "collecte",
    "sechage",
    "stockage",
    "transformation",
    "conditionnement",
    "transport",
    "douane",
    "export",
)
# Événements hors étapes : ils ne modifient pas l'étape courante
AUTRES_TYPES = ("pesee", "inspection", "transfert", "livraison", "fusion", "division", "rappel", "correction")
TYPES_EVENEMENT = ETAPES + AUTRES_TYPES
STATUTS_CLOS = ("fusionne", "divise", "rappele")
TOLERANCE_HORLOGE = timedelta(minutes=5)
STATUT_APRES = {
    "recolte": "cree",
    "collecte": "cree",
    "sechage": "cree",
    "stockage": "stocke",
    "transformation": "transforme",
    "conditionnement": "transforme",
    "transport": "en_transit",
    "douane": "en_transit",
    "export": "exporte",
    "livraison": "stocke",
    "rappel": "rappele",
}
# Le bilan matière est comparé à la perte normale p_f en fin de chaîne (export) : en cours de chaîne, la perte
# normale n'est pas encore atteinte et chaque lot frais serait signalé. Un écart négatif (plus de sorties que
# d'entrées) est en revanche signalé à tout moment. Le bilan reste consultable à tout instant (GET).
EVENEMENTS_BILAN = ("export",)


# Événements clés ancrés automatiquement sur la blockchain (SPEC §5.2) ; tout lot peut aussi être ancré à la demande
EVENEMENTS_ANCRES = (
    "recolte",
    "collecte",
    "transfert",
    "transformation",
    "livraison",
    "export",
    "fusion",
    "division",
    "rappel",
)


def contenu_evenement(
    code_lot: str,
    sequence: int,
    type_: str,
    horodatage: datetime,
    acteur: str,
    lieu: tuple[float, float] | None,
    point_controle: str | None,
    donnees: dict,
    quantite_entree_kg: float | None,
    quantite_sortie_kg: float | None,
) -> dict:
    """Contenu exact qui entre dans H_n : uniquement des types JSON simples, pour que tout tiers puisse le recalculer.

    Le vérificateur le reconstruit à partir des colonnes de la base : toute modification d'une colonne est détectée.
    """
    return {
        "lot": code_lot,
        "sequence": sequence,
        "type": type_,
        "horodatage": horodatage.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "acteur": acteur,
        "lieu": [round(lieu[0], 6), round(lieu[1], 6)] if lieu else None,
        "point_controle": point_controle,
        "donnees": donnees,
        "quantite_entree_kg": quantite_entree_kg,
        "quantite_sortie_kg": quantite_sortie_kg,
    }


def filiere_de(session: Session, code: str) -> Filiere:
    f = session.get(Filiere, code)
    if f is None or not f.actif:
        raise ErreurMetier(422, "filiere_inconnue", f"Filière inconnue : {code}")
    return f


def lot_par_code_ou_id(session: Session, identifiant: str) -> Lot:
    lot = None
    try:
        lot = session.get(Lot, uuid.UUID(identifiant))
    except ValueError:
        lot = session.scalar(select(Lot).where(Lot.code == identifiant.upper()))
    if lot is None:
        raise introuvable("Lot")
    return lot


def _nouveau_code(session: Session, filiere: Filiere, annee: int) -> str:
    return regles.generer_code_lot(
        filiere.code_court,
        annee,
        existe=lambda c: session.scalar(select(func.count()).select_from(Lot).where(Lot.code == c)) > 0,
    )


def exiger_kyc(org: Organisation) -> None:
    """Un acteur non vérifié ne peut pas créer de lot (A1.3)."""
    if org.kyc_statut != "verifie":
        raise ErreurMetier(
            403, "kyc_requis", "Votre organisation doit être vérifiée (KYC) avant de créer des lots"
        )


def _horodatage(h: datetime | None) -> datetime:
    if h is None:
        return datetime.now(UTC)
    return h if h.tzinfo else h.replace(tzinfo=UTC)


def ajouter_evenement(
    session: Session,
    lot: Lot,
    type_: str,
    acteur: Organisation,
    utilisateur: Utilisateur | None,
    *,
    horodatage: datetime | None = None,
    lieu: tuple[float, float] | None = None,
    point_controle_id: uuid.UUID | None = None,
    donnees: dict | None = None,
    quantite_entree_kg: float | None = None,
    quantite_sortie_kg: float | None = None,
    signatures: dict | None = None,
    autoriser_clos: bool = False,
) -> Evenement:
    """Ajoute l'événement n au lot et calcule H_n = SHA-256(JSON_canonique(evt_n) || H_(n-1))."""
    if type_ not in TYPES_EVENEMENT:
        raise ErreurMetier(422, "type_evenement", f"Type d'événement inconnu : {type_}")
    if lot.statut in STATUTS_CLOS and not autoriser_clos:
        raise ErreurMetier(
            409, "lot_clos", f"Le lot {lot.code} est {lot.statut} : plus aucun événement possible"
        )
    for q in (quantite_entree_kg, quantite_sortie_kg):
        if q is not None and q < 0:
            raise ErreurMetier(422, "quantite_invalide", "Les quantités doivent être positives")
    filiere = filiere_de(session, lot.filiere)
    h = _horodatage(horodatage)
    # Chronologie : un événement ne peut pas être antérieur au précédent (tolérance de 5 min entre appareils)
    dernier = session.scalar(select(func.max(Evenement.horodatage)).where(Evenement.lot_id == lot.id))
    if dernier is not None and h < dernier - TOLERANCE_HORLOGE:
        raise ErreurMetier(
            422,
            "chronologie",
            f"Date antérieure au dernier événement du lot ({dernier:%d/%m/%Y %H:%M} UTC)",
        )

    precedent_etape = session.scalar(
        select(Evenement)
        .where(Evenement.lot_id == lot.id, Evenement.type.in_(ETAPES))
        .order_by(Evenement.sequence.desc())
        .limit(1)
    )
    if type_ in ETAPES:
        try:
            regles.verifier_ordre_etape(filiere.etapes, lot.etape_courante, type_)
        except ValueError as e:
            raise ErreurMetier(422, "ordre_etape", str(e)) from e

    nom_point = None
    if point_controle_id is not None:
        pc = session.get(PointControle, point_controle_id)
        if pc is None:
            raise introuvable("Point de contrôle")
        nom_point = pc.nom
        lieu = lat_lon(session, pc.geom)

    sequence = (
        session.scalar(
            select(func.coalesce(func.max(Evenement.sequence), 0)).where(Evenement.lot_id == lot.id)
        )
        + 1
    )
    # Contenu haché : uniquement des types JSON simples, pour que tout tiers puisse recalculer H_n
    contenu = contenu_evenement(
        lot.code,
        sequence,
        type_,
        h,
        acteur.did or str(acteur.id),
        lieu,
        nom_point,
        donnees or {},
        quantite_entree_kg,
        quantite_sortie_kg,
    )
    precedent_hash = lot.hash_courant
    nouveau_hash = hash_evenement(contenu, precedent_hash)
    evt = Evenement(
        lot_id=lot.id,
        sequence=sequence,
        type=type_,
        horodatage=h,
        acteur_org_id=acteur.id,
        saisi_par=utilisateur.id if utilisateur else None,
        lieu=wkt_point(*lieu) if lieu else None,
        point_controle_id=point_controle_id,
        donnees=donnees or {},
        quantite_entree_kg=quantite_entree_kg,
        quantite_sortie_kg=quantite_sortie_kg,
        contenu_hache=contenu,
        hash_precedent=precedent_hash,
        hash=nouveau_hash,
        signatures=signatures or {},
    )
    session.add(evt)
    lot.hash_courant = nouveau_hash

    if type_ in ETAPES:
        # Délai de l'étape précédente (A5.7) : mesuré quand on passe à une autre étape
        if precedent_etape is not None and precedent_etape.type != type_:
            delai = (filiere.delais_etapes_h or {}).get(precedent_etape.type)
            if regles.depassement_delai(precedent_etape.horodatage, h, delai):
                duree = regles.duree_heures(precedent_etape.horodatage, h)
                creer_alerte(
                    session,
                    "delai",
                    f"Lot {lot.code} : l'étape « {precedent_etape.type} » a duré {duree:.0f} h "
                    f"(maximum {delai} h)",
                    organisation_id=lot.detenteur_org_id,
                    lot_id=lot.id,
                    objet_type="evenement",
                    objet_id=precedent_etape.id,
                    details={"etape": precedent_etape.type, "duree_h": round(duree, 1), "delai_max_h": delai},
                    cle=f"delai:{lot.id}:{precedent_etape.id}",
                )
        lot.etape_courante = type_
    if type_ in STATUT_APRES:
        lot.statut = STATUT_APRES[type_]
    if quantite_sortie_kg is not None:
        lot.quantite_kg_courante = quantite_sortie_kg
    session.flush()
    if type_ in EVENEMENTS_BILAN or (quantite_sortie_kg is not None):
        controler_bilan(session, lot, evaluer_perte=type_ in EVENEMENTS_BILAN)
    if type_ in EVENEMENTS_ANCRES:
        # Seul H_n (et la racine de Merkle des événements) part vers la blockchain (SPEC §5.2)
        from app.blockchain.service import mettre_en_file_lot

        mettre_en_file_lot(session, lot, type_, livraison=type_ == "livraison")
    return evt


# --- Bilan matière (formule 3) ---------------------------------------------------------------------


def bilan_matiere(session: Session, lot: Lot) -> dict:
    """écart = (Σ entrées − Σ sorties) / Σ entrées, anomalie si |écart − p_f| > τ.

    Σ entrées = quantité initiale du lot (parcelles ou lots parents).
    Σ sorties = quantité courante + quantités transmises aux lots enfants (fusion, division).
    """
    filiere = filiere_de(session, lot.filiere)
    vers_enfants = session.scalars(select(LotLien).where(LotLien.parent_id == lot.id)).all()
    entrees = [lot.quantite_kg_initiale]
    sorties = [lot.quantite_kg_courante] + [lien.quantite_kg for lien in vers_enfants]
    ecart = ecart_bilan(entrees, sorties)
    evenements = session.scalars(
        select(Evenement).where(Evenement.lot_id == lot.id).order_by(Evenement.sequence)
    ).all()
    etapes = []
    quantite = lot.quantite_kg_initiale
    for e in evenements:
        if e.quantite_sortie_kg is None:
            continue
        entree = e.quantite_entree_kg if e.quantite_entree_kg is not None else quantite
        etapes.append(
            {
                "sequence": e.sequence,
                "type": e.type,
                "entree_kg": entree,
                "sortie_kg": e.quantite_sortie_kg,
                "perte_kg": round(entree - e.quantite_sortie_kg, 3),
            }
        )
        quantite = e.quantite_sortie_kg
    return {
        "lot": lot.code,
        "filiere": lot.filiere,
        "somme_entrees_kg": sum(entrees),
        "somme_sorties_kg": sum(sorties),
        "ecart": round(ecart, 6),
        "perte_normale_pf": filiere.perte_normale_pf,
        "seuil_tau": filiere.seuil_tau,
        "anomalie": est_anomalie_bilan(ecart, filiere.perte_normale_pf, filiere.seuil_tau),
        "sorties_superieures_aux_entrees": ecart < 0,
        "vers_lots_enfants": [
            {"enfant_id": str(x.enfant_id), "type": x.type, "quantite_kg": x.quantite_kg}
            for x in vers_enfants
        ],
        "etapes": etapes,
        "formule": "écart = (Σ entrées − Σ sorties) / Σ entrées ; anomalie si |écart − p_f| > τ",
    }


def controler_bilan(session: Session, lot: Lot, evaluer_perte: bool) -> None:
    """Un écart négatif est toujours signalé ; l'écart à la perte normale l'est aux événements de clôture."""
    b = bilan_matiere(session, lot)
    if b["sorties_superieures_aux_entrees"] or (evaluer_perte and b["anomalie"]):
        creer_alerte(
            session,
            "bilan_matiere",
            f"Lot {lot.code} : bilan matière anormal (écart {b['ecart'] * 100:.1f} %, perte normale "
            f"{b['perte_normale_pf'] * 100:.0f} % ± {b['seuil_tau'] * 100:.0f} %)",
            organisation_id=lot.detenteur_org_id,
            lot_id=lot.id,
            objet_type="lot",
            objet_id=lot.id,
            gravite="haute",
            details={k: b[k] for k in ("ecart", "somme_entrees_kg", "somme_sorties_kg")},
            cle=f"bilan:{lot.id}",
        )


# --- Création, fusion, division --------------------------------------------------------------------


def quantite_disponible_parcelle(session: Session, parcelle_id: uuid.UUID) -> float:
    """Récoltes déclarées de la parcelle moins les quantités déjà affectées à des lots."""
    recolte = session.scalar(
        select(func.coalesce(func.sum(Recolte.quantite_kg), 0.0)).where(Recolte.parcelle_id == parcelle_id)
    )
    affecte = session.scalar(
        select(func.coalesce(func.sum(LotParcelle.quantite_kg), 0.0)).where(
            LotParcelle.parcelle_id == parcelle_id
        )
    )
    return float(recolte) - float(affecte)


def _nouveau_lot(
    session: Session,
    filiere: Filiere,
    org: Organisation,
    utilisateur: Utilisateur | None,
    quantite: float,
    annee: int | None = None,
) -> Lot:
    aujourd_hui = date.today()
    lot = Lot(
        # Année du code = année de création réelle (un lot saisi a posteriori garde l'année de sa récolte)
        code=_nouveau_code(session, filiere, annee or aujourd_hui.year),
        filiere=filiere.code,
        quantite_kg_initiale=quantite,
        quantite_kg_courante=quantite,
        statut="cree",
        detenteur_org_id=org.id,
        proprietaire_org_id=org.id,
        date_peremption=regles.date_peremption(aujourd_hui, filiere.duree_conservation_jours),
        hash_courant=H_0,
        cree_par=utilisateur.id if utilisateur else None,
    )
    session.add(lot)
    session.flush()
    return lot


def creer_lot(
    session: Session,
    org: Organisation,
    utilisateur: Utilisateur | None,
    filiere_code: str,
    parcelles: list[tuple[uuid.UUID, float]],
    *,
    horodatage: datetime | None = None,
    lieu: tuple[float, float] | None = None,
    donnees: dict | None = None,
    nfc_id: str | None = None,
    parcelles_autorisees: set[uuid.UUID] | None = None,
) -> Lot:
    """Lot issu de 1..n parcelles (A4.3). Les quantités ne peuvent pas dépasser les récoltes déclarées."""
    exiger_kyc(org)
    filiere = filiere_de(session, filiere_code)
    if not parcelles:
        raise ErreurMetier(422, "parcelles_requises", "Un lot provient d'au moins une parcelle")
    if len({p for p, _ in parcelles}) != len(parcelles):
        raise ErreurMetier(422, "parcelle_en_double", "Une parcelle est citée deux fois")
    total = 0.0
    for parcelle_id, quantite in parcelles:
        parcelle = session.get(Parcelle, parcelle_id)
        if parcelle is None:
            raise introuvable("Parcelle")
        if parcelles_autorisees is not None and parcelle.organisation_id not in parcelles_autorisees:
            raise interdit("Cette parcelle n'appartient ni à votre organisation ni à ses adhérents")
        if parcelle.filiere != filiere.code:
            raise ErreurMetier(
                422, "filiere_differente", f"La parcelle {parcelle.nom} n'est pas en {filiere.code}"
            )
        if quantite <= 0:
            raise ErreurMetier(422, "quantite_invalide", "Les quantités doivent être positives")
        disponible = quantite_disponible_parcelle(session, parcelle_id)
        if quantite > disponible + 1e-6:
            raise ErreurMetier(
                409,
                "quantite_superieure_recolte",
                f"Parcelle {parcelle.nom} : {quantite} kg demandés, {disponible:.1f} kg récoltés disponibles",
                {"disponible_kg": round(disponible, 3)},
            )
        total += quantite
    annee = _horodatage(horodatage).year if horodatage is not None else None
    lot = _nouveau_lot(session, filiere, org, utilisateur, total, annee)
    lot.nfc_id = nfc_id
    if horodatage is not None:
        # Lot saisi a posteriori : la péremption court à partir de la date réelle de création
        lot.date_peremption = regles.date_peremption(
            _horodatage(horodatage).date(), filiere.duree_conservation_jours
        )
    for parcelle_id, quantite in parcelles:
        session.add(LotParcelle(lot_id=lot.id, parcelle_id=parcelle_id, quantite_kg=quantite))
    session.flush()
    # Premier événement : récolte (producteur) ou collecte (coopérative, transformateur…)
    premiere = "recolte" if org.type_acteur == "producteur" else "collecte"
    if premiere not in filiere.etapes:
        premiere = filiere.etapes[0]
    ajouter_evenement(
        session,
        lot,
        premiere,
        org,
        utilisateur,
        horodatage=horodatage,
        lieu=lieu,
        donnees={
            **(donnees or {}),
            "parcelles": [{"parcelle": str(p), "quantite_kg": q} for p, q in parcelles],
        },
        quantite_sortie_kg=total,
    )
    return lot


def _exiger_detenteur(lot: Lot, org: Organisation) -> None:
    if lot.detenteur_org_id != org.id:
        raise interdit(f"Seul le détenteur du lot {lot.code} peut faire cette opération")


def _etape_la_plus_avancee(filiere: Filiere, etapes: list[str | None]) -> str | None:
    connues = [e for e in etapes if e in filiere.etapes]
    return max(connues, key=filiere.etapes.index) if connues else None


def fusionner(session: Session, org: Organisation, utilisateur: Utilisateur | None, codes: list[str]) -> Lot:
    """Fusion : quantité de l'enfant = Σ parents ; les parents passent en « fusionne » (SPEC §5.3)."""
    exiger_kyc(org)
    parents = [lot_par_code_ou_id(session, c) for c in codes]
    if len({p.id for p in parents}) != len(parents):
        raise ErreurMetier(422, "lot_en_double", "Un lot est cité deux fois")
    filieres = {p.filiere for p in parents}
    if len(filieres) != 1:
        raise ErreurMetier(422, "filieres_differentes", "On ne fusionne que des lots de la même filière")
    for p in parents:
        _exiger_detenteur(p, org)
        if p.statut in STATUTS_CLOS or p.statut in ("en_transit", "exporte"):
            raise ErreurMetier(409, "lot_indisponible", f"Le lot {p.code} est {p.statut}")
    try:
        quantite = regles.quantite_fusion([p.quantite_kg_courante for p in parents])
    except ValueError as e:
        raise ErreurMetier(422, "fusion_invalide", str(e)) from e
    filiere = filiere_de(session, filieres.pop())
    enfant = _nouveau_lot(session, filiere, org, utilisateur, quantite)
    enfant.etape_courante = _etape_la_plus_avancee(filiere, [p.etape_courante for p in parents])
    perimes = [p.date_peremption for p in parents if p.date_peremption]
    enfant.date_peremption = min(perimes) if perimes else enfant.date_peremption
    for p in parents:
        session.add(
            LotLien(parent_id=p.id, enfant_id=enfant.id, type="fusion", quantite_kg=p.quantite_kg_courante)
        )
    session.flush()
    ajouter_evenement(
        session,
        enfant,
        "fusion",
        org,
        utilisateur,
        donnees={
            "parents": [
                {"lot": p.code, "hash": p.hash_courant, "quantite_kg": p.quantite_kg_courante}
                for p in parents
            ]
        },
        quantite_entree_kg=quantite,
        quantite_sortie_kg=quantite,
    )
    for p in parents:
        ajouter_evenement(
            session,
            p,
            "fusion",
            org,
            utilisateur,
            donnees={"enfant": enfant.code},
            quantite_entree_kg=p.quantite_kg_courante,
            quantite_sortie_kg=0.0,
        )
        p.statut = "fusionne"
    session.flush()
    return enfant


def diviser(
    session: Session,
    org: Organisation,
    utilisateur: Utilisateur | None,
    identifiant: str,
    quantites: list[float],
) -> list[Lot]:
    """Division : Σ enfants ≤ quantité du parent ; le parent passe en « divise » (SPEC §5.3)."""
    exiger_kyc(org)
    parent = lot_par_code_ou_id(session, identifiant)
    _exiger_detenteur(parent, org)
    if parent.statut in STATUTS_CLOS or parent.statut in ("en_transit", "exporte"):
        raise ErreurMetier(409, "lot_indisponible", f"Le lot {parent.code} est {parent.statut}")
    try:
        reste = regles.verifier_division(parent.quantite_kg_courante, quantites)
    except ValueError as e:
        raise ErreurMetier(422, "division_invalide", str(e)) from e
    filiere = filiere_de(session, parent.filiere)
    enfants = []
    quantite_parent = parent.quantite_kg_courante
    for q in quantites:
        enfant = _nouveau_lot(session, filiere, org, utilisateur, q)
        enfant.etape_courante = parent.etape_courante
        enfant.date_peremption = parent.date_peremption
        enfant.proprietaire_org_id = parent.proprietaire_org_id
        session.add(LotLien(parent_id=parent.id, enfant_id=enfant.id, type="division", quantite_kg=q))
        session.flush()
        ajouter_evenement(
            session,
            enfant,
            "division",
            org,
            utilisateur,
            donnees={"parent": {"lot": parent.code, "hash": parent.hash_courant}},
            quantite_entree_kg=q,
            quantite_sortie_kg=q,
        )
        enfants.append(enfant)
    ajouter_evenement(
        session,
        parent,
        "division",
        org,
        utilisateur,
        donnees={
            "enfants": [{"lot": e.code, "quantite_kg": e.quantite_kg_initiale} for e in enfants],
            "reste_kg": reste,
        },
        quantite_entree_kg=quantite_parent,
        quantite_sortie_kg=0.0,
    )
    parent.statut = "divise"
    session.flush()
    return enfants


# --- Généalogie et origine ---------------------------------------------------------------------------


def ascendants(session: Session, lot: Lot) -> list[Lot]:
    """Tous les lots dont celui-ci est issu (récursif)."""
    vus: dict[uuid.UUID, Lot] = {}
    a_traiter = [lot.id]
    while a_traiter:
        courant = a_traiter.pop()
        for lien in session.scalars(select(LotLien).where(LotLien.enfant_id == courant)).all():
            if lien.parent_id not in vus:
                vus[lien.parent_id] = session.get(Lot, lien.parent_id)
                a_traiter.append(lien.parent_id)
    return list(vus.values())


def descendants(session: Session, lot: Lot) -> list[Lot]:
    vus: dict[uuid.UUID, Lot] = {}
    a_traiter = [lot.id]
    while a_traiter:
        courant = a_traiter.pop()
        for lien in session.scalars(select(LotLien).where(LotLien.parent_id == courant)).all():
            if lien.enfant_id not in vus:
                vus[lien.enfant_id] = session.get(Lot, lien.enfant_id)
                a_traiter.append(lien.enfant_id)
    return list(vus.values())


def origine_parcellaire(session: Session, lot: Lot) -> list[dict]:
    """Parcelles d'origine du lot, y compris celles héritées via fusion/division."""
    ids = [lot.id] + [a.id for a in ascendants(session, lot)]
    lignes = session.execute(
        select(LotParcelle, Parcelle, Lot)
        .join(Parcelle, LotParcelle.parcelle_id == Parcelle.id)
        .join(Lot, LotParcelle.lot_id == Lot.id)
        .where(LotParcelle.lot_id.in_(ids))
    ).all()
    return [
        {
            "parcelle_id": str(p.id),
            "parcelle": p.nom,
            "commune": p.commune,
            "organisation_id": str(p.organisation_id),
            "quantite_kg": lp.quantite_kg,
            "via_lot": lot_src.code,
        }
        for lp, p, lot_src in lignes
    ]
