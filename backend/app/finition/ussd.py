"""SIMULÉ : menu USSD *123# et SMS entrants pour les téléphones basiques (SPEC A3.8).

Aucun opérateur n'est connecté. Le protocole imite celui des passerelles USSD du marché : à chaque touche,
la passerelle renvoie TOUT le texte saisi depuis le début de la session, séparé par « * » (ex. « 1*2*250 »).
Le serveur est donc sans état : il rejoue le chemin à chaque appel. La réponse commence par « CON » (le menu
continue) ou « END » (fin de session).

Menu :
  1. Déclarer une récolte → choix de la parcelle → quantité (kg) → confirmation → SMS de confirmation
  2. Mes lots (3 derniers)
  3. Prix du jour (prix de référence bord champ)
  0 dans un sous-menu : retour au menu principal

SMS entrant : « RECOLTE <n° de parcelle> <kg> » (ex. « RECOLTE 1 250 ») ; « AIDE » donne la syntaxe.
"""

from datetime import date

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.modeles import ActiviteCulturale, Lot, Parcelle, PrixReference, Utilisateur
from app.services.recoltes import enregistrer_recolte
from app.simulateurs.sms import envoyer_sms

ROLES_SAISIE = {"producteur", "agent_terrain", "gestionnaire_org", "admin"}
MAX_PARCELLES = 5
QUANTITE_MAX_KG = 100_000
NOMS_FILIERES = {
    "anacarde": "Anacarde",
    "ananas": "Ananas",
    "soja": "Soja",
    "karite": "Karité",
    "cacao": "Cacao",
}


def _parcelles(session: Session, utilisateur: Utilisateur) -> list[Parcelle]:
    return list(
        session.scalars(
            select(Parcelle)
            .where(Parcelle.organisation_id == utilisateur.organisation_id)
            .order_by(Parcelle.nom)
            .limit(MAX_PARCELLES)
        )
    )


def _quantite(texte: str) -> float | None:
    try:
        q = float(texte.replace(",", "."))
    except ValueError:
        return None
    return q if 0 < q <= QUANTITE_MAX_KG else None


def _menu() -> str:
    return "CON TraçaBénin\n1. Déclarer une récolte\n2. Mes lots\n3. Prix du jour"


def _deja_enregistree(session: Session, session_ussd: str) -> ActiviteCulturale | None:
    """Une passerelle peut renvoyer la dernière touche : une session USSD ne crée qu'une récolte."""
    return session.scalar(
        select(ActiviteCulturale).where(
            ActiviteCulturale.canal == "ussd",
            ActiviteCulturale.details["session_ussd"].astext == session_ussd,
        )
    )


def _declarer(
    session: Session, utilisateur: Utilisateur, telephone: str, session_ussd: str, saisies: list[str]
) -> str:
    parcelles = _parcelles(session, utilisateur)
    if not parcelles:
        return "END Aucune parcelle enregistrée. Demandez à votre coopérative de l'ajouter."
    if not saisies:
        lignes = [
            f"{i}. {p.nom} ({NOMS_FILIERES.get(p.filiere, p.filiere)})" for i, p in enumerate(parcelles, 1)
        ]
        return "CON Choisissez la parcelle\n" + "\n".join(lignes) + "\n0. Retour"
    choix = saisies[0]
    if not choix.isdigit() or not 1 <= int(choix) <= len(parcelles):
        return "END Choix de parcelle invalide. Recomposez *123#."
    parcelle = parcelles[int(choix) - 1]
    if len(saisies) == 1:
        return f"CON {parcelle.nom}\nQuantité récoltée (kg) :"
    quantite = _quantite(saisies[1])
    if quantite is None:
        return "END Quantité invalide (nombre de kg attendu). Recomposez *123#."
    if len(saisies) == 2:
        return (
            f"CON Confirmer : {quantite:g} kg sur {parcelle.nom} le {date.today():%d/%m/%Y}\n"
            "1. Confirmer\n2. Annuler"
        )
    if saisies[2] != "1":
        return "END Déclaration annulée."
    if _deja_enregistree(session, session_ussd) is None:
        r, avertissements = enregistrer_recolte(
            session, parcelle, utilisateur, date.today(), quantite, "ussd", {"session_ussd": session_ussd}
        )
        message = (
            f"TraçaBénin : récolte de {quantite:g} kg enregistrée sur {parcelle.nom}. Réf. {str(r.id)[:8]}."
        )
        if avertissements:
            message += " Attention : délai pesticide non respecté."
        envoyer_sms(session, telephone, message)
    return "END Récolte enregistrée. Vous allez recevoir un SMS de confirmation."


def _mes_lots(session: Session, utilisateur: Utilisateur) -> str:
    lots = session.scalars(
        select(Lot)
        .where(
            or_(
                Lot.proprietaire_org_id == utilisateur.organisation_id,
                Lot.detenteur_org_id == utilisateur.organisation_id,
            )
        )
        .order_by(Lot.cree_le.desc())
        .limit(3)
    ).all()
    if not lots:
        return "END Aucun lot pour le moment."
    lignes = [
        f"{lot.code} : {lot.quantite_kg_courante:g} kg, {lot.etape_courante or lot.statut}" for lot in lots
    ]
    return "END Vos derniers lots\n" + "\n".join(lignes)


def _prix(session: Session) -> str:
    derniere = (
        select(PrixReference.filiere, func.max(PrixReference.date).label("d"))
        .where(PrixReference.marche == "bord_champ")
        .group_by(PrixReference.filiere)
        .subquery()
    )
    lignes = session.execute(
        select(PrixReference.filiere, func.avg(PrixReference.prix_fcfa_kg))
        .join(derniere, (PrixReference.filiere == derniere.c.filiere) & (PrixReference.date == derniere.c.d))
        .where(PrixReference.marche == "bord_champ")
        .group_by(PrixReference.filiere)
        .order_by(PrixReference.filiere)
    ).all()
    if not lignes:
        return "END Pas de prix de référence disponible."
    return "END Prix bord champ (FCFA/kg)\n" + "\n".join(
        f"{NOMS_FILIERES.get(f, f)} : {p:.0f}" for f, p in lignes
    )


def repondre(
    session: Session, utilisateur: Utilisateur | None, telephone: str, session_ussd: str, texte: str
) -> str:
    """Réponse USSD pour le texte cumulé `texte` (« » au premier appel, puis « 1 », « 1*2 », …)."""
    if utilisateur is None or not utilisateur.actif:
        return "END Numéro inconnu. Inscrivez-vous auprès de votre coopérative."
    saisies = [s.strip() for s in texte.split("*")] if texte else []
    # « 0 » (retour) remet le parcours au menu principal : on ne garde que ce qui suit le dernier 0
    while "0" in saisies:
        saisies = saisies[saisies.index("0") + 1 :]
    if not saisies:
        return _menu()
    choix, suite = saisies[0], saisies[1:]
    if choix == "1":
        if not ROLES_SAISIE.intersection(utilisateur.noms_roles):
            return "END Service réservé aux producteurs."
        return _declarer(session, utilisateur, telephone, session_ussd, suite)
    if choix == "2":
        return _mes_lots(session, utilisateur)
    if choix == "3":
        return _prix(session)
    return "END Choix invalide. Recomposez *123#."


def sms_entrant(session: Session, utilisateur: Utilisateur | None, telephone: str, texte: str) -> str:
    """SMS entrant « RECOLTE <n° parcelle> <kg> » : la réponse est aussi déposée dans la boîte des SMS simulés."""
    mots = texte.strip().upper().split()
    if utilisateur is None or not utilisateur.actif:
        reponse = "TraçaBénin : numéro inconnu."
    elif not mots or mots[0] in ("AIDE", "HELP"):
        parcelles = _parcelles(session, utilisateur)
        liste = ", ".join(f"{i}={p.nom}" for i, p in enumerate(parcelles, 1)) or "aucune parcelle"
        reponse = f"TraçaBénin : envoyez RECOLTE <parcelle> <kg>. Vos parcelles : {liste}."
    elif mots[0] == "RECOLTE" and len(mots) == 3:
        parcelles = _parcelles(session, utilisateur)
        quantite = _quantite(mots[2])
        if not ROLES_SAISIE.intersection(utilisateur.noms_roles):
            reponse = "TraçaBénin : service réservé aux producteurs."
        elif not mots[1].isdigit() or not 1 <= int(mots[1]) <= len(parcelles):
            reponse = "TraçaBénin : numéro de parcelle invalide. Envoyez AIDE."
        elif quantite is None:
            reponse = "TraçaBénin : quantité invalide. Exemple : RECOLTE 1 250"
        else:
            p = parcelles[int(mots[1]) - 1]
            r, _ = enregistrer_recolte(session, p, utilisateur, date.today(), quantite, "sms")
            reponse = (
                f"TraçaBénin : récolte de {quantite:g} kg enregistrée sur {p.nom}. Réf. {str(r.id)[:8]}."
            )
    else:
        reponse = "TraçaBénin : message non compris. Envoyez AIDE."
    envoyer_sms(session, telephone, reponse)
    return reponse
