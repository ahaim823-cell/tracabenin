"""Gouvernance du consortium (A16.2, A16.5), synchronisée avec le contrat `Gouvernance` :

- l'administrateur gère directement la liste des validateurs (démarrage) et le quorum ;
- un nœud validateur propose l'entrée ou la sortie d'une organisation ; les autres nœuds votent ; la décision est
  exécutée par le contrat lui-même dès que le quorum est atteint (le contrat refuse tout compte non validateur,
  un double vote ou un vote sur une proposition close).

Les règles sont vérifiées ici AVANT la transaction pour renvoyer un message clair (403/409), puis par le contrat.
"""

from eth_account import Account
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.blockchain import service as bc
from app.blockchain.client import Client
from app.core.erreurs import ErreurMetier, interdit
from app.core.securite import chiffrer, dechiffrer
from app.modeles import Noeud, Organisation

TYPES_NOEUD = ("cooperative", "institution", "laboratoire", "certificateur")

REGLES = [
    {
        "regle": "Qui peut valider une livraison ancrée",
        "valeur": "Un nœud validateur actif inscrit dans le contrat Gouvernance (vérifié par LotRegistry)",
    },
    {
        "regle": "Qui peut devenir nœud",
        "valeur": "Coopératives, institutions, laboratoires et certificateurs dont le KYC est vérifié",
    },
    {
        "regle": "Qui peut ajouter ou retirer un nœud",
        "valeur": "L'administrateur du consortium (démarrage) ou les nœuds par vote, exécuté au quorum",
    },
    {"regle": "Qui peut modifier le quorum", "valeur": "L'administrateur du consortium uniquement"},
    {
        "regle": "Vote",
        "valeur": "Un vote par nœud et par proposition ; la proposition compte comme vote du proposant",
    },
]


def _gouvernance(session: Session, client: Client):
    adresses = bc.assurer_deploiement(session, client)
    return client.contrat("Gouvernance", adresses["Gouvernance"]), adresses


def etat(session: Session, client: Client) -> dict:
    gouv, _ = _gouvernance(session, client)
    noeuds = session.scalars(select(Noeud).order_by(Noeud.cree_le)).all()
    par_adresse = {n.adresse.lower(): n for n in noeuds}
    propositions = []
    for i in range(gouv.functions.nombrePropositions().call()):
        cible, ajout, nom, votes, executee = gouv.functions.propositions(i).call()
        n = par_adresse.get(cible.lower())
        votants = [
            session.get(Organisation, m.organisation_id).nom
            for m in noeuds
            if gouv.functions.aVote(i, m.adresse).call()
        ]
        propositions.append(
            {
                "id": i,
                "cible": cible,
                "organisation": session.get(Organisation, n.organisation_id).nom if n else nom,
                "ajout": ajout,
                "votes": votes,
                "votants": votants,
                "executee": executee,
            }
        )
    return {
        "quorum": gouv.functions.quorum().call(),
        "nombre_validateurs": gouv.functions.nombreValidateurs().call(),
        "contrat": gouv.address,
        "noeuds": [
            {
                "id": str(n.id),
                "organisation_id": str(n.organisation_id),
                "organisation": session.get(Organisation, n.organisation_id).nom,
                "adresse": n.adresse,
                "actif": n.actif,
                "validateur_sur_la_chaine": gouv.functions.estValidateur(n.adresse).call(),
            }
            for n in noeuds
        ],
        "propositions": propositions,
        "regles": REGLES,
    }


def modifier_quorum(session: Session, client: Client, quorum: int) -> int:
    if quorum < 1:
        raise ErreurMetier(422, "quorum_invalide", "Le quorum doit être au moins 1")
    gouv, _ = _gouvernance(session, client)
    client.transaction(gouv.functions.modifierQuorum(quorum))
    return quorum


def retirer(session: Session, client: Client, n: Noeud) -> None:
    gouv, _ = _gouvernance(session, client)
    if gouv.functions.estValidateur(n.adresse).call():
        client.transaction(gouv.functions.retirerValidateur(n.adresse))
    n.actif = False


def _noeud_actif(session: Session, organisation_id) -> Noeud | None:
    return session.scalar(
        select(Noeud).where(Noeud.organisation_id == organisation_id, Noeud.actif.is_(True))
    )


def _exiger_candidat(org: Organisation) -> None:
    if org.type_acteur not in TYPES_NOEUD:
        raise ErreurMetier(
            422, "noeud_invalide", "Nœuds : coopératives, institutions, laboratoires, certificateurs"
        )
    if org.kyc_statut != "verifie":
        raise ErreurMetier(409, "kyc_requis", "L'organisation doit avoir un KYC vérifié pour devenir nœud")


def proposer(session: Session, client: Client, proposant_org_id, cible: Organisation, ajout: bool) -> dict:
    """Le nœud de l'organisation du proposant signe la proposition (elle compte comme son vote)."""
    proposant = _noeud_actif(session, proposant_org_id)
    if proposant is None:
        raise interdit("Seul un nœud validateur actif peut proposer")
    gouv, adresses = _gouvernance(session, client)
    bc._inscrire_noeud(session, client, adresses, proposant)
    existant = session.scalar(select(Noeud).where(Noeud.organisation_id == cible.id))
    if ajout:
        _exiger_candidat(cible)
        if existant is not None and existant.actif:
            raise ErreurMetier(409, "deja_validateur", f"{cible.nom} est déjà un nœud validateur")
        if existant is None:
            compte = Account.create()
            existant = Noeud(
                organisation_id=cible.id,
                adresse=compte.address,
                cle_chiffree=chiffrer(compte.key.hex()),
                actif=False,
            )
            session.add(existant)
            session.flush()
    elif existant is None or not existant.actif:
        raise ErreurMetier(409, "pas_validateur", f"{cible.nom} n'est pas un nœud validateur")
    client.transaction(
        gouv.functions.proposer(existant.adresse, ajout, cible.nom),
        cle_privee=dechiffrer(proposant.cle_chiffree),
    )
    identifiant = gouv.functions.nombrePropositions().call() - 1
    return _apres_vote(session, client, gouv, identifiant, existant)


def voter(session: Session, client: Client, votant_org_id, identifiant: int) -> dict:
    votant = _noeud_actif(session, votant_org_id)
    if votant is None:
        raise interdit("Seul un nœud validateur actif peut voter")
    gouv, adresses = _gouvernance(session, client)
    if identifiant < 0 or identifiant >= gouv.functions.nombrePropositions().call():
        raise ErreurMetier(404, "introuvable", "Proposition introuvable")
    cible, _, _, _, executee = gouv.functions.propositions(identifiant).call()
    if executee:
        raise ErreurMetier(409, "proposition_close", "Cette proposition a déjà été exécutée")
    if gouv.functions.aVote(identifiant, votant.adresse).call():
        raise ErreurMetier(409, "deja_vote", "Votre nœud a déjà voté pour cette proposition")
    bc._inscrire_noeud(session, client, adresses, votant)
    client.transaction(gouv.functions.voter(identifiant), cle_privee=dechiffrer(votant.cle_chiffree))
    n = session.scalar(select(Noeud).where(Noeud.adresse == cible))
    return _apres_vote(session, client, gouv, identifiant, n)


def _apres_vote(session: Session, client: Client, gouv, identifiant: int, n: Noeud | None) -> dict:
    """Reporte en base la décision exécutée par le contrat (nœud activé ou retiré)."""
    cible, ajout, nom, votes, executee = gouv.functions.propositions(identifiant).call()
    if executee and n is not None:
        n.actif = gouv.functions.estValidateur(cible).call()
        if n.actif and client.chain_id == bc.CHAIN_ID_LOCAL:
            # Frais de transaction du nouveau nœud (réseau local, monnaie de test)
            from app.core.config import parametres

            client.financer(n.adresse, parametres().blockchain_fonds_noeud_eth)
    session.flush()
    return {
        "id": identifiant,
        "cible": cible,
        "organisation": nom,
        "ajout": ajout,
        "votes": votes,
        "quorum": gouv.functions.quorum().call(),
        "executee": executee,
    }
