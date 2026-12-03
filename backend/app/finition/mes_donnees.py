"""Droit d'accès et droit de retrait (SPEC A17.7).

- `exporter` : toutes les données personnelles de l'utilisateur et de son exploitation, en JSON lisible ;
- `anonymiser` : le compte est vidé de ses données personnelles et désactivé.

Ce qui n'est PAS effacé, et pourquoi (affiché à l'utilisateur avant confirmation) :
- les lots, événements et transferts restent : obligation de traçabilité (règlements UE 178/2002 et
  2023/1115) et la blockchain est immuable. Ils ne contiennent ni nom ni téléphone : seulement l'identifiant
  de l'organisation, dont le nom est lui-même anonymisé si l'utilisateur en est le seul membre ;
- le journal d'activité est append-only (A16.3) : il garde l'identifiant technique, sans nom ni téléphone.
"""

import hashlib
import uuid
from datetime import UTC, datetime

from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session

from app.core.erreurs import ErreurMetier
from app.core.securite import chiffrer, dechiffrer
from app.modeles import (
    AbonnementPush,
    ActiviteCulturale,
    Adhesion,
    Consentement,
    JournalActivite,
    Lot,
    Message,
    Notification,
    Organisation,
    Parcelle,
    Recolte,
    SessionUtilisateur,
    Utilisateur,
)


def _iso(v):
    return v.isoformat() if hasattr(v, "isoformat") else v


def exporter(session: Session, u: Utilisateur) -> dict:
    org = u.organisation
    seul_membre = org is not None and len(org.utilisateurs) == 1
    donnees: dict = {
        "format": "TraçaBénin — export des données personnelles (JSON)",
        "genere_le": datetime.now(UTC).isoformat(),
        "utilisateur": {
            "id": str(u.id),
            "nom": u.nom,
            "telephone": dechiffrer(u.telephone_chiffre),
            "email": dechiffrer(u.email_chiffre) if u.email_chiffre else None,
            "langue": u.langue,
            "roles": u.noms_roles,
            "preferences_notification": u.preferences_notification,
            "cree_le": _iso(u.cree_le),
        },
        "organisation": None,
        "sessions": [
            {"ouverte_le": _iso(s.cree_le), "expire_le": _iso(s.expire_le), "revoquee": s.revoquee}
            for s in session.scalars(
                select(SessionUtilisateur).where(SessionUtilisateur.utilisateur_id == u.id)
            )
        ],
        "notifications": [
            {"titre": n.titre, "contenu": n.contenu, "canal": n.canal, "envoye_le": _iso(n.envoye_le)}
            for n in session.scalars(select(Notification).where(Notification.utilisateur_id == u.id))
        ],
        "messages": [
            {
                "sens": "envoye" if m.expediteur_id == u.id else "recu",
                "contenu": m.contenu,
                "date": _iso(m.cree_le),
            }
            for m in session.scalars(
                select(Message).where(or_(Message.expediteur_id == u.id, Message.destinataire_id == u.id))
            )
        ],
        "journal": [
            {"action": j.action, "date": _iso(j.horodatage), "objet": j.objet_type}
            for j in session.scalars(
                select(JournalActivite)
                .where(JournalActivite.utilisateur_id == u.id)
                .order_by(JournalActivite.horodatage)
            )
        ],
    }
    if org is not None:
        parcelles = session.scalars(select(Parcelle).where(Parcelle.organisation_id == org.id)).all()
        ids = [p.id for p in parcelles]
        donnees["organisation"] = {
            "id": str(org.id),
            "nom": org.nom,
            "type": org.type_acteur,
            "commune": org.commune,
            "did": org.did,
            "seul_membre": seul_membre,
            "parcelles": [
                {"nom": p.nom, "filiere": p.filiere, "superficie_ha": p.superficie_ha, "commune": p.commune}
                for p in parcelles
            ],
            "recoltes": [
                {"parcelle_id": str(r.parcelle_id), "date": _iso(r.date), "quantite_kg": r.quantite_kg}
                for r in session.scalars(select(Recolte).where(Recolte.parcelle_id.in_(ids)))
            ],
            "activites": [
                {"type": a.type, "date": _iso(a.date), "canal": a.canal}
                for a in session.scalars(
                    select(ActiviteCulturale).where(ActiviteCulturale.parcelle_id.in_(ids))
                )
            ],
            "lots": [
                {
                    "code": lot.code,
                    "filiere": lot.filiere,
                    "quantite_kg": lot.quantite_kg_courante,
                    "statut": lot.statut,
                }
                for lot in session.scalars(select(Lot).where(Lot.proprietaire_org_id == org.id))
            ],
            "consentements": [
                {
                    "beneficiaire_org_id": str(c.beneficiaire_org_id),
                    "portee": c.portee,
                    "accorde_le": _iso(c.accorde_le),
                    "retire_le": _iso(c.retire_le),
                }
                for c in session.scalars(select(Consentement).where(Consentement.producteur_org_id == org.id))
            ],
        }
    return donnees


def anonymiser(session: Session, u: Utilisateur) -> dict:
    """Retire les données personnelles et désactive le compte. Irréversible."""
    if u.anonymise_le is not None:
        raise ErreurMetier(409, "deja_anonymise", "Ce compte est déjà anonymisé")
    if "admin" in u.noms_roles:
        autres = session.scalars(
            select(Utilisateur).where(Utilisateur.actif.is_(True), Utilisateur.id != u.id)
        ).all()
        if not any("admin" in a.noms_roles for a in autres):
            raise ErreurMetier(
                409, "dernier_admin", "Le dernier administrateur ne peut pas supprimer son compte"
            )
    maintenant = datetime.now(UTC)
    jeton = uuid.uuid4().hex
    # Téléphone : l'empreinte de recherche est remplacée par une valeur aléatoire → plus aucune connexion
    # possible avec ce numéro, qui peut servir à une nouvelle inscription.
    u.telephone_hash = hashlib.sha256(f"anonymise:{jeton}".encode()).hexdigest()
    u.telephone_chiffre = chiffrer("anonymisé")
    u.email_chiffre = None
    u.nom = "Compte supprimé"
    u.actif = False
    u.preferences_notification = {"canaux": ["app"]}
    u.anonymise_le = maintenant
    session.execute(
        update(SessionUtilisateur).where(SessionUtilisateur.utilisateur_id == u.id).values(revoquee=True)
    )
    for a in session.scalars(select(AbonnementPush).where(AbonnementPush.utilisateur_id == u.id)):
        session.delete(a)
    org_anonymisee = False
    org = session.get(Organisation, u.organisation_id) if u.organisation_id else None
    if org is not None and len(org.utilisateurs) == 1 and org.type_acteur == "producteur":
        org.nom = f"Producteur anonymisé {str(org.id)[:8]}"
        org.telephone_chiffre = None
        org.profil_public = {}
        # Les consentements de partage tombent avec le compte
        session.execute(
            update(Consentement)
            .where(Consentement.producteur_org_id == org.id, Consentement.retire_le.is_(None))
            .values(retire_le=maintenant)
        )
        # L'adhésion en cours est close
        session.execute(
            update(Adhesion)
            .where(Adhesion.producteur_org_id == org.id, Adhesion.date_fin.is_(None))
            .values(date_fin=maintenant.date())
        )
        org_anonymisee = True
    session.flush()
    return {"anonymise_le": maintenant.isoformat(), "organisation_anonymisee": org_anonymisee}
