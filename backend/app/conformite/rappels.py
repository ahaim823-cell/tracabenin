"""Rappel de lots (A8.9, SPEC §5.13) : sélection par généalogie et parcelles communes, événement « rappel »
chaîné sur chaque lot encore actif, notification (application + SMS simulé) de chaque détenteur et propriétaire."""

import time
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.conformite.notifications import notifier_organisations
from app.conformite.regles import selection_rappel
from app.modeles import Lot, LotLien, LotParcelle, Organisation, Rappel, Utilisateur
from app.services import lots as service_lots
from app.services.alertes import creer_alerte, valeur_parametre

STATUTS_SANS_EVENEMENT = ("fusionne", "divise", "rappele")


def apercu(session: Session, lot: Lot) -> tuple[dict[uuid.UUID, str], float]:
    """Lots concernés → raison, et durée de la sélection (ms). Trois requêtes, puis parcours en mémoire."""
    debut = time.perf_counter()
    fenetre = timedelta(days=float(valeur_parametre(session, "rappel_fenetre_jours", 120)))
    liens = [(p, e) for p, e in session.execute(select(LotLien.parent_id, LotLien.enfant_id)).all()]
    parcelles_par_lot: dict[uuid.UUID, set[uuid.UUID]] = {}
    for lot_id, parcelle_id in session.execute(select(LotParcelle.lot_id, LotParcelle.parcelle_id)).all():
        parcelles_par_lot.setdefault(lot_id, set()).add(parcelle_id)
    # Même campagne : lots créés à ± fenêtre de la création du lot de départ
    candidats: dict[uuid.UUID, set[uuid.UUID]] = {}
    for parcelle_id, lot_id in session.execute(
        select(LotParcelle.parcelle_id, LotParcelle.lot_id)
        .join(Lot, Lot.id == LotParcelle.lot_id)
        .where(Lot.cree_le >= lot.cree_le - fenetre, Lot.cree_le <= lot.cree_le + fenetre)
    ).all():
        candidats.setdefault(parcelle_id, set()).add(lot_id)
    raisons = selection_rappel(lot.id, liens, parcelles_par_lot, candidats)
    return raisons, (time.perf_counter() - debut) * 1000


def lancer(session: Session, lot: Lot, motif: str, utilisateur: Utilisateur) -> Rappel:
    debut = time.perf_counter()
    raisons, duree_selection = apercu(session, lot)
    lots = {x.id: x for x in session.scalars(select(Lot).where(Lot.id.in_(list(raisons)))).all()}
    rappel = Rappel(
        motif=motif,
        lot_origine_id=lot.id,
        lots_concernes=list(raisons),
        lance_par=utilisateur.id,
        statut="lance",
    )
    session.add(rappel)
    session.flush()
    acteur = session.get(Organisation, utilisateur.organisation_id)
    rappeles = 0
    par_org: dict[uuid.UUID, list[str]] = {}
    for lot_id in raisons:
        x = lots[lot_id]
        for org in {x.detenteur_org_id, x.proprietaire_org_id}:
            par_org.setdefault(org, []).append(x.code)
        if x.statut in STATUTS_SANS_EVENEMENT:
            continue
        # Événement chaîné et ancré (« rappel » fait partie des événements clés) : le lot passe en `rappele`
        service_lots.ajouter_evenement(
            session,
            x,
            "rappel",
            acteur,
            utilisateur,
            donnees={"rappel": str(rappel.id), "motif": motif, "raison": raisons[lot_id]},
        )
        rappeles += 1
    for org_id, codes in par_org.items():
        liste = ", ".join(sorted(codes)[:10]) + (f" et {len(codes) - 10} autres" if len(codes) > 10 else "")
        notifier_organisations(
            session,
            [org_id],
            type_="rappel",
            titre=f"RAPPEL de produits ({len(codes)} lot(s))",
            contenu=f"Motif : {motif}. Lots : {liste}. Ne plus vendre ni expédier ces lots.",
            lien=f"/rappels/{rappel.id}",
            objet_id=str(rappel.id),
            sms=True,
        )
        creer_alerte(
            session,
            "rappel",
            f"Rappel : {len(codes)} lot(s) concerné(s) — {motif}",
            organisation_id=org_id,
            lot_id=lot.id,
            objet_type="rappel",
            objet_id=rappel.id,
            gravite="haute",
            details={"lots": sorted(codes)},
            cle=f"rappel:{rappel.id}:{org_id}",
        )
    rappel.notifie_le = datetime.now(UTC)
    rappel.details = {
        "raisons": {lots[i].code: r for i, r in raisons.items()},
        "lots_rappeles": rappeles,
        "organisations_notifiees": len(par_org),
        "duree_selection_ms": round(duree_selection, 1),
        "duree_totale_ms": round((time.perf_counter() - debut) * 1000, 1),
    }
    session.flush()
    return rappel
