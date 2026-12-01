"""Règles pures de la conformité (sans base de données) : testées à la main dans tests/unit/test_conformite.py."""

import uuid
from collections import deque
from datetime import date, timedelta

JOURS_RAPPEL_EXPIRATION = 30


def statut_expiration(expire_le: date | None, aujourd_hui: date) -> str:
    """« expiree » si la date est dépassée, « a_renouveler » à J-30 ou moins, sinon « valide » (A8.4).

    Le certificat reste valide le jour même de son expiration (borne incluse)."""
    if expire_le is None:
        return "valide"
    if aujourd_hui > expire_le:
        return "expiree"
    if expire_le - aujourd_hui <= timedelta(days=JOURS_RAPPEL_EXPIRATION):
        return "a_renouveler"
    return "valide"


def date_expiration(emise_le: date, duree_mois: int) -> date:
    """Veille du même jour `duree_mois` plus tard (15/03/2026 + 12 mois → 14/03/2027).

    Si ce jour n'existe pas (31/01 + 1 mois), le certificat court jusqu'au dernier jour du mois (28/02)."""
    mois = emise_le.month - 1 + duree_mois
    annee, mois = emise_le.year + mois // 12, mois % 12 + 1
    try:
        return date(annee, mois, emise_le.day) - timedelta(days=1)
    except ValueError:
        suivant = date(annee + (mois == 12), mois % 12 + 1, 1)
        return suivant - timedelta(days=1)


def motif_scan_suspect(
    *,
    statut_lot: str,
    scans_derniere_heure: int,
    maximum_heure: int,
    pays: str | None,
    pays_origine: str = "BJ",
    pays_destination: str | None = None,
) -> str | None:
    """Motif de suspicion d'un scan de QR (SPEC §5.14), ou None si le scan est normal.

    - lot rappelé scanné ;
    - plus de N scans en une heure (QR photocopié) ;
    - pays du scan incohérent : lot non exporté scanné hors du Bénin, ou lot exporté scanné dans un pays qui
      n'est ni le Bénin ni le pays de destination. Pays inconnu → pas de conclusion.
    """
    if statut_lot == "rappele":
        return "lot rappelé scanné"
    if scans_derniere_heure > maximum_heure:
        return f"plus de {maximum_heure} scans en une heure (QR possiblement copié)"
    if pays:
        pays = pays.upper()
        if statut_lot != "exporte" and pays != pays_origine:
            return f"lot non exporté scanné à l'étranger ({pays})"
        if (
            statut_lot == "exporte"
            and pays_destination
            and pays not in (pays_origine, pays_destination.upper())
        ):
            return f"scan dans un pays incohérent ({pays}, destination {pays_destination.upper()})"
    return None


def part_producteur(prix_producteur: float | None, prix_export: float | None) -> float | None:
    """Part de revenu du producteur = prix payé au producteur / prix export (A9.5) ; None si inconnu."""
    if prix_producteur is None or not prix_export:
        return None
    if prix_producteur < 0 or prix_export < 0:
        raise ValueError("prix négatif")
    return prix_producteur / prix_export


def selection_rappel(
    depart: uuid.UUID,
    liens: list[tuple[uuid.UUID, uuid.UUID]],
    parcelles_par_lot: dict[uuid.UUID, set[uuid.UUID]],
    lots_candidats_par_parcelle: dict[uuid.UUID, set[uuid.UUID]],
) -> dict[uuid.UUID, str]:
    """Lots concernés par un rappel (SPEC §5.13) → raison de chacun.

    1. sources = le lot de départ, ses ascendants (lots dont il est issu, récursivement) et les lots récoltés
       sur les mêmes parcelles d'origine (`lots_candidats_par_parcelle`, déjà restreints à la même campagne) ;
    2. concernés = sources + tous leurs descendants (fusions, divisions), récursivement.
    `liens` = (parent, enfant). Parcours en largeur : chaque lot n'est visité qu'une fois (O(lots + liens)).
    """
    enfants: dict[uuid.UUID, list[uuid.UUID]] = {}
    parents: dict[uuid.UUID, list[uuid.UUID]] = {}
    for p, e in liens:
        enfants.setdefault(p, []).append(e)
        parents.setdefault(e, []).append(p)

    raisons: dict[uuid.UUID, str] = {depart: "lot_origine"}
    # 1a. Ascendants
    file = deque([depart])
    while file:
        courant = file.popleft()
        for p in parents.get(courant, []):
            if p not in raisons:
                raisons[p] = "ascendant"
                file.append(p)
    # 1b. Lots partageant une parcelle d'origine (avec le lot de départ ou un de ses ascendants)
    parcelles: set[uuid.UUID] = set()
    for lot_id in list(raisons):
        parcelles |= parcelles_par_lot.get(lot_id, set())
    for parcelle in parcelles:
        for lot_id in lots_candidats_par_parcelle.get(parcelle, set()):
            if lot_id not in raisons:
                raisons[lot_id] = "meme_parcelle"
    # 2. Descendants de toutes les sources
    file = deque(raisons)
    while file:
        courant = file.popleft()
        for e in enfants.get(courant, []):
            if e not in raisons:
                raisons[e] = "descendant"
                file.append(e)
    return raisons
