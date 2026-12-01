"""Place de marché (§10) : annuaire filtrable, annonces d'offre et de demande, mise en relation, enchères,
prix de référence et prix observés sur la plateforme."""

import uuid
from collections import defaultdict
from datetime import UTC, date, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.conformite.certifications import certifications_valides
from app.conformite.notifications import notifier_organisations
from app.conformite.regles import statut_expiration
from app.core.erreurs import ErreurMetier, interdit
from app.economie import contrats
from app.economie.regles import OffreSimple, gagnant_enchere, offre_acceptable, score_correspondance
from app.ia import previsions
from app.modeles import Annonce, Certification, Contrat, Lot, OffreEnchere, Organisation, PrixReference
from app.services.alertes import valeur_parametre

STATUTS_DISPONIBLES = ("cree", "stocke", "transforme")


# --- Annonces ------------------------------------------------------------------------------------------------------


def creer_annonce(session: Session, auteur: Organisation, donnees: dict, lot: Lot | None) -> Annonce:
    if donnees["type"] == "offre" and lot is not None:
        if lot.proprietaire_org_id != auteur.id:
            raise interdit("Seul le propriétaire du lot peut le mettre en vente")
        if lot.statut not in STATUTS_DISPONIBLES:
            raise ErreurMetier(
                409, "lot_indisponible", f"Lot {lot.code} non disponible (statut {lot.statut})"
            )
        if donnees["quantite_kg"] > lot.quantite_kg_courante + 1e-6:
            raise ErreurMetier(422, "quantite_excessive", "Quantité supérieure à celle du lot")
        if lot.filiere != donnees["filiere"]:
            raise ErreurMetier(422, "filiere", "La filière ne correspond pas au lot")
        ouverte = session.scalar(
            select(Annonce).where(Annonce.lot_id == lot.id, Annonce.statut == "ouverte").limit(1)
        )
        if ouverte is not None:
            raise ErreurMetier(409, "annonce_existante", "Ce lot a déjà une annonce ouverte")
    if donnees.get("enchere"):
        if donnees["type"] != "offre":
            raise ErreurMetier(422, "enchere_offre", "Seule une offre de vente peut être mise aux enchères")
        if not donnees.get("date_fin") or donnees["date_fin"] <= datetime.now(UTC):
            raise ErreurMetier(422, "date_fin", "Indiquez une date de fin d'enchère dans le futur")
    a = Annonce(
        type=donnees["type"],
        filiere=donnees["filiere"],
        lot_id=lot.id if lot else None,
        quantite_kg=donnees["quantite_kg"],
        prix_fcfa_kg=donnees["prix_fcfa_kg"],
        grade_min=donnees.get("grade_min") or (lot.grade if lot else None),
        certifications=donnees.get("certifications") or [],
        commune=donnees.get("commune") or auteur.commune,
        departement=donnees.get("departement") or auteur.departement,
        description=donnees.get("description"),
        auteur_org_id=auteur.id,
        enchere=bool(donnees.get("enchere")),
        date_fin=donnees.get("date_fin"),
        prix_reserve=donnees.get("prix_reserve"),
    )
    if a.type == "offre" and lot is not None and not a.certifications:
        a.certifications = sorted({c.standard for c in certifications_valides(session, lot)})
    session.add(a)
    session.flush()
    return a


def _profil(a: Annonce, session: Session) -> dict:
    lot = session.get(Lot, a.lot_id) if a.lot_id else None
    return {
        "filiere": a.filiere,
        "quantite_kg": a.quantite_kg,
        "prix_fcfa_kg": a.prix_fcfa_kg,
        "grade": (lot.grade if lot else None) or a.grade_min,
        "grade_min": a.grade_min,
        "certifications": a.certifications or [],
        "departement": a.departement,
    }


def correspondances(session: Session, a: Annonce, limite: int = 10) -> list[dict]:
    """Annonces de type opposé, même filière, triées par score de correspondance (A10.3)."""
    oppose = "demande" if a.type == "offre" else "offre"
    candidates = session.scalars(
        select(Annonce).where(
            Annonce.type == oppose,
            Annonce.filiere == a.filiere,
            Annonce.statut == "ouverte",
            Annonce.auteur_org_id != a.auteur_org_id,
        )
    ).all()
    resultats = []
    for b in candidates:
        offre, demande = (a, b) if a.type == "offre" else (b, a)
        score, criteres = score_correspondance(_profil(offre, session), _profil(demande, session))
        resultats.append(
            {
                "annonce": b,
                "score": round(score, 3),
                "criteres": {k: round(v, 3) for k, v in criteres.items()},
            }
        )
    resultats.sort(key=lambda r: -r["score"])
    return resultats[:limite]


# --- Enchères ------------------------------------------------------------------------------------------------------


def meilleure_offre(session: Session, a: Annonce) -> OffreEnchere | None:
    return session.scalar(
        select(OffreEnchere)
        .where(OffreEnchere.annonce_id == a.id)
        .order_by(OffreEnchere.montant_fcfa_kg.desc(), OffreEnchere.cree_le)
        .limit(1)
    )


def encherir(session: Session, a: Annonce, auteur: Organisation, montant: float) -> OffreEnchere:
    if not a.enchere or a.statut != "ouverte":
        raise ErreurMetier(409, "enchere_fermee", "Cette annonce n'est pas une enchère ouverte")
    if a.date_fin and datetime.now(UTC) >= a.date_fin:
        raise ErreurMetier(409, "enchere_terminee", "L'enchère est terminée")
    if auteur.id == a.auteur_org_id:
        raise interdit("Le vendeur ne peut pas enchérir sur sa propre annonce")
    pas = float(valeur_parametre(session, "enchere_pas_fcfa_kg", 5))
    actuelle = meilleure_offre(session, a)
    if not offre_acceptable(montant, actuelle.montant_fcfa_kg if actuelle else None, a.prix_fcfa_kg, pas):
        minimum = (actuelle.montant_fcfa_kg + pas) if actuelle else a.prix_fcfa_kg
        raise ErreurMetier(422, "offre_trop_basse", f"Offre minimale : {minimum:g} FCFA/kg")
    o = OffreEnchere(annonce_id=a.id, auteur_org_id=auteur.id, montant_fcfa_kg=montant)
    session.add(o)
    session.flush()
    if actuelle is not None and actuelle.auteur_org_id != auteur.id:
        notifier_organisations(
            session,
            [actuelle.auteur_org_id],
            type_="enchere",
            titre="Votre offre a été dépassée",
            contenu=f"Nouvelle meilleure offre : {montant:g} FCFA/kg.",
            lien=f"/marche/annonces/{a.id}",
            objet_id=str(a.id),
        )
    return o


def cloturer_enchere(session: Session, a: Annonce, maintenant: datetime | None = None) -> Contrat | None:
    """À l'échéance : la meilleure offre au moins égale au prix de réserve gagne ; un contrat est proposé (A10.5)."""
    maintenant = maintenant or datetime.now(UTC)
    if not a.enchere or a.statut != "ouverte":
        raise ErreurMetier(409, "enchere_fermee", "Enchère déjà clôturée")
    if a.date_fin and maintenant < a.date_fin:
        raise ErreurMetier(409, "enchere_en_cours", "L'enchère n'est pas terminée")
    offres = session.scalars(select(OffreEnchere).where(OffreEnchere.annonce_id == a.id)).all()
    gagnante = gagnant_enchere(
        [OffreSimple(str(o.id), o.montant_fcfa_kg, o.cree_le) for o in offres], a.prix_reserve
    )
    if gagnante is None:
        a.statut = "close"
        notifier_organisations(
            session,
            [a.auteur_org_id],
            type_="enchere",
            titre="Enchère sans gagnant",
            contenu="Aucune offre n'a atteint le prix de réserve.",
            lien=f"/marche/annonces/{a.id}",
            objet_id=str(a.id),
        )
        return None
    o = next(x for x in offres if str(x.id) == gagnante.auteur)
    vendeur = session.get(Organisation, a.auteur_org_id)
    acheteur = session.get(Organisation, o.auteur_org_id)
    lot = session.get(Lot, a.lot_id) if a.lot_id else None
    c = contrats.proposer(
        session,
        vendeur,
        vendeur=vendeur,
        acheteur=acheteur,
        filiere=a.filiere,
        quantite_kg=a.quantite_kg,
        prix_fcfa_kg=o.montant_fcfa_kg,
        conditions={"origine": "enchere"},
        lot=lot,
        annonce=a,
    )
    a.statut = "attribuee"
    return c


# --- Annuaire (A10.1) ----------------------------------------------------------------------------------------------


def annuaire(
    session: Session,
    *,
    filiere: str | None = None,
    grade: str | None = None,
    certification: str | None = None,
    region: str | None = None,
    volume_min: float | None = None,
) -> list[dict]:
    """Organisations qui détiennent des lots disponibles, avec volume, grades et certifications valides."""
    q = select(Lot).where(Lot.statut.in_(STATUTS_DISPONIBLES))
    if filiere:
        q = q.where(Lot.filiere == filiere)
    if grade:
        q = q.where(Lot.grade == grade)
    lots = session.scalars(q).all()
    par_org: dict[uuid.UUID, list[Lot]] = defaultdict(list)
    for x in lots:
        par_org[x.proprietaire_org_id].append(x)
    if not par_org:
        return []
    orgs = {
        o.id: o for o in session.scalars(select(Organisation).where(Organisation.id.in_(list(par_org)))).all()
    }
    aujourd_hui = date.today()
    certifs: dict[uuid.UUID, set[str]] = defaultdict(set)
    for c in session.scalars(
        select(Certification).where(
            Certification.statut == "emise", Certification.organisation_id.in_(list(par_org))
        )
    ).all():
        if statut_expiration(c.expire_le, aujourd_hui) != "expiree":
            certifs[c.organisation_id].add(c.standard)
    resultats = []
    for org_id, liste in par_org.items():
        o = orgs[org_id]
        if region and region.lower() not in {(o.commune or "").lower(), (o.departement or "").lower()}:
            continue
        if certification and certification not in certifs[org_id]:
            continue
        volume = sum(x.quantite_kg_courante for x in liste)
        if volume_min and volume < volume_min:
            continue
        resultats.append(
            {
                "organisation_id": str(o.id),
                "nom": o.nom,
                "type_acteur": o.type_acteur,
                "commune": o.commune,
                "departement": o.departement,
                "kyc_verifie": o.kyc_statut == "verifie",
                "filieres": sorted({x.filiere for x in liste}),
                "volume_disponible_kg": round(volume, 1),
                "nb_lots": len(liste),
                "grades": sorted({x.grade for x in liste if x.grade}),
                "certifications": sorted(certifs[org_id]),
            }
        )
    resultats.sort(key=lambda r: -r["volume_disponible_kg"])
    return resultats


# --- Prix de référence (A10.9) -------------------------------------------------------------------------------------

SOURCE_DEMO = "Série de démonstration SIMULÉE (aucune série publique fiable téléchargeable)"


def assurer_prix_reference(session: Session, fin: date | None = None) -> int:
    """Remplit les prix bord-champ mensuels SIMULÉS (mêmes séries que les prévisions [DÉMO]) s'ils manquent."""
    fin = fin or date.today()
    ajoutes = 0
    for filiere in previsions.PROFILS_PRIX:
        existants = {
            d
            for d in session.scalars(
                select(PrixReference.date).where(
                    PrixReference.filiere == filiere, PrixReference.source == SOURCE_DEMO
                )
            ).all()
        }
        mois, prix = previsions.serie_prix(filiere, fin)
        for m, p in zip(mois, prix, strict=True):
            d = date.fromisoformat(f"{m}-01")
            if d not in existants:
                session.add(
                    PrixReference(
                        filiere=filiere,
                        marche="bord_champ",
                        date=d,
                        prix_fcfa_kg=round(p, 1),
                        source=SOURCE_DEMO,
                    )
                )
                ajoutes += 1
    session.flush()
    return ajoutes


def prix(session: Session, filiere: str, mois: int = 36) -> dict:
    assurer_prix_reference(session)
    reference = session.scalars(
        select(PrixReference)
        .where(PrixReference.filiere == filiere, PrixReference.marche == "bord_champ")
        .order_by(PrixReference.date.desc())
        .limit(mois)
    ).all()[::-1]
    # Prix observés sur la plateforme : moyenne mensuelle pondérée par la quantité des contrats signés
    mois_contrat = func.date_trunc("month", Contrat.signe_le)
    observes = session.execute(
        select(
            mois_contrat,
            func.sum(Contrat.prix_fcfa_kg * Contrat.quantite_kg) / func.sum(Contrat.quantite_kg),
            func.count(),
        )
        .where(Contrat.filiere == filiere, Contrat.signe_le.is_not(None), Contrat.statut != "annule")
        .group_by(mois_contrat)
        .order_by(mois_contrat)
    ).all()
    return {
        "filiere": filiere,
        "reference": [{"mois": p.date.isoformat()[:7], "prix_fcfa_kg": p.prix_fcfa_kg} for p in reference],
        "source_reference": SOURCE_DEMO,
        "demo": True,
        "plateforme": [
            {"mois": m.date().isoformat()[:7], "prix_fcfa_kg": round(float(p), 1), "contrats": n}
            for m, p, n in observes
        ],
        "dernier_prix": reference[-1].prix_fcfa_kg if reference else None,
        "variation_12_mois_pct": round(
            (reference[-1].prix_fcfa_kg / reference[-13].prix_fcfa_kg - 1) * 100, 1
        )
        if len(reference) >= 13
        else None,
    }
