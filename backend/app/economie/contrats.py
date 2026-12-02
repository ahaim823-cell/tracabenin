"""Contrats de vente (A10.4), commandes et factures (A10.8), paiement conditionnel par séquestre (A10.6).

Cycle : propose (signé par le proposant) → signe (deux signatures ECDSA valides ; commande et facture créées)
→ en_sequestre (si paiement par séquestre : fonds bloqués dans le contrat Sequestre) → livre (le vendeur déclare la
livraison, l'acheteur la réceptionne : transferts de propriété et de garde, événement « livraison » ancré)
→ paye (séquestre libéré une fois la livraison validée sur la chaîne, ou facture payée par mobile money)."""

import hashlib
import secrets
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session
from web3 import Web3

from app.blockchain.client import BlockchainIndisponible, Client, hex_tx, identifiant_lot
from app.conformite.documents import pdf
from app.conformite.notifications import notifier_organisations
from app.core.erreurs import ErreurMetier, interdit
from app.core.securite import dechiffrer
from app.economie import paiements
from app.economie.regles import WEI_PAR_FCFA, fcfa_en_wei
from app.modeles import (
    Annonce,
    Commande,
    Contrat,
    Evenement,
    Facture,
    Fichier,
    Lot,
    Organisation,
    Paiement,
    Transfert,
    Utilisateur,
)
from app.services import chaine
from app.services import lots as service_lots
from app.services.identite_numerique import did_de, signer, verifier_signature

MODES_PAIEMENT = ("sequestre", "mobile_money", "virement")
STATUTS_LOT_VENDABLES = ("cree", "stocke", "transforme")


def identifiant_contrat(numero: str) -> bytes:
    return Web3.keccak(text=numero)


def message(session: Session, c: Contrat) -> dict:
    """Contenu signé par les deux parties (JSON canonique RFC 8785, ECDSA P-256)."""
    lot = session.get(Lot, c.lot_id) if c.lot_id else None
    return {
        "contrat": c.numero,
        "vendeur": did_de(session, session.get(Organisation, c.vendeur_org_id)).did,
        "acheteur": did_de(session, session.get(Organisation, c.acheteur_org_id)).did,
        "lot": lot.code if lot else None,
        "hash_lot": lot.hash_courant if lot else None,
        "filiere": c.filiere,
        "quantite_kg": c.quantite_kg,
        "prix_fcfa_kg": c.prix_fcfa_kg,
        "montant_fcfa": c.montant_fcfa,
        "conditions": c.conditions,
    }


def proposer(
    session: Session,
    proposant: Organisation,
    *,
    vendeur: Organisation,
    acheteur: Organisation,
    filiere: str,
    quantite_kg: float,
    prix_fcfa_kg: float,
    conditions: dict,
    lot: Lot | None = None,
    annonce: Annonce | None = None,
) -> Contrat:
    if proposant.id not in (vendeur.id, acheteur.id):
        raise interdit("Seules les deux parties proposent un contrat")
    if vendeur.id == acheteur.id:
        raise ErreurMetier(422, "parties_identiques", "Le vendeur et l'acheteur doivent être différents")
    if quantite_kg <= 0 or prix_fcfa_kg <= 0:
        raise ErreurMetier(422, "valeurs_invalides", "Quantité et prix doivent être positifs")
    if conditions.get("mode_paiement", "mobile_money") not in MODES_PAIEMENT:
        raise ErreurMetier(422, "mode_paiement", f"Modes : {', '.join(MODES_PAIEMENT)}")
    if lot is not None:
        if lot.proprietaire_org_id != vendeur.id:
            raise ErreurMetier(409, "pas_proprietaire", "Le vendeur n'est pas propriétaire du lot")
        if lot.statut not in STATUTS_LOT_VENDABLES:
            raise ErreurMetier(409, "lot_indisponible", f"Lot {lot.code} non vendable (statut {lot.statut})")
        if quantite_kg > lot.quantite_kg_courante + 1e-6:
            raise ErreurMetier(422, "quantite_excessive", "Quantité supérieure à celle du lot")
        if lot.filiere != filiere:
            raise ErreurMetier(422, "filiere", "La filière ne correspond pas au lot")
    c = Contrat(
        numero=f"TB-CTR-{date.today().year}-{secrets.token_hex(3).upper()}",
        annonce_id=annonce.id if annonce else None,
        vendeur_org_id=vendeur.id,
        acheteur_org_id=acheteur.id,
        lot_id=lot.id if lot else None,
        filiere=filiere,
        quantite_kg=quantite_kg,
        prix_fcfa_kg=prix_fcfa_kg,
        montant_fcfa=round(quantite_kg * prix_fcfa_kg),
        conditions={"mode_paiement": "mobile_money", "incoterm": "FCA", **conditions},
        propose_par=proposant.id,
        statut="propose",
    )
    session.add(c)
    session.flush()
    c.message_signe = message(session, c)
    signature = signer(session, proposant, c.message_signe)
    if proposant.id == vendeur.id:
        c.signature_vendeur = signature
    else:
        c.signature_acheteur = signature
    autre = acheteur if proposant.id == vendeur.id else vendeur
    notifier_organisations(
        session,
        [autre.id],
        type_="contrat",
        titre="Contrat à signer",
        contenu=f"{proposant.nom} propose le contrat {c.numero} : {c.quantite_kg:g} kg de {c.filiere} à "
        f"{c.prix_fcfa_kg:g} FCFA/kg.",
        lien=f"/contrats/{c.id}",
        objet_id=str(c.id),
    )
    session.flush()
    return c


def signatures_valides(session: Session, c: Contrat) -> bool:
    if not (c.signature_vendeur and c.signature_acheteur):
        return False
    pv = did_de(session, session.get(Organisation, c.vendeur_org_id)).cle_publique
    pa = did_de(session, session.get(Organisation, c.acheteur_org_id)).cle_publique
    return verifier_signature(pv, c.message_signe, c.signature_vendeur) and verifier_signature(
        pa, c.message_signe, c.signature_acheteur
    )


def signer_contrat(session: Session, c: Contrat, org: Organisation) -> Contrat:
    if c.statut != "propose":
        raise ErreurMetier(409, "contrat_non_signable", f"Contrat {c.statut}")
    if org.id not in (c.vendeur_org_id, c.acheteur_org_id):
        raise interdit("Seules les parties signent le contrat")
    if c.lot_id and session.get(Lot, c.lot_id).hash_courant != c.message_signe.get("hash_lot"):
        raise ErreurMetier(
            409, "lot_modifie", "Le lot a changé depuis la proposition : nouvelle proposition requise"
        )
    signature = signer(session, org, c.message_signe)
    if org.id == c.vendeur_org_id:
        if c.signature_vendeur:
            raise ErreurMetier(409, "deja_signe", "Contrat déjà signé par le vendeur")
        c.signature_vendeur = signature
    else:
        if c.signature_acheteur:
            raise ErreurMetier(409, "deja_signe", "Contrat déjà signé par l'acheteur")
        c.signature_acheteur = signature
    if not signatures_valides(session, c):
        raise ErreurMetier(409, "signature_invalide", "Signatures invalides : contrat sans effet")
    c.statut = "signe"
    c.signe_le = datetime.now(UTC)
    if c.annonce_id:
        session.get(Annonce, c.annonce_id).statut = "attribuee"
    commande = Commande(contrat_id=c.id, statut="en_cours")
    session.add(commande)
    session.flush()
    emettre_facture(session, c, commande)
    notifier_organisations(
        session,
        [c.vendeur_org_id, c.acheteur_org_id],
        type_="contrat",
        titre="Contrat signé",
        contenu=f"Le contrat {c.numero} est signé par les deux parties ({c.montant_fcfa:,.0f} FCFA).".replace(
            ",", " "
        ),
        lien=f"/contrats/{c.id}",
        objet_id=str(c.id),
    )
    return c


def emettre_facture(session: Session, c: Contrat, commande: Commande) -> Facture:
    vendeur = session.get(Organisation, c.vendeur_org_id)
    acheteur = session.get(Organisation, c.acheteur_org_id)
    lot = session.get(Lot, c.lot_id) if c.lot_id else None
    livraison = c.conditions.get("date_livraison")
    echeance = (date.fromisoformat(livraison) if livraison else date.today()) + timedelta(days=30)
    numero = f"TB-FAC-{date.today().year}-{secrets.token_hex(3).upper()}"
    contenu = pdf(
        "Facture",
        numero,
        [
            ("Vendeur", [vendeur.nom, vendeur.commune or ""]),
            ("Acheteur", [acheteur.nom, acheteur.commune or ""]),
            (
                "Désignation",
                [
                    f"Contrat {c.numero}" + (f" — lot {lot.code}" if lot else ""),
                    f"{c.quantite_kg:,.1f} kg de {c.filiere} × {c.prix_fcfa_kg:,.0f} FCFA/kg".replace(
                        ",", " "
                    ),
                    f"Montant total : {c.montant_fcfa:,.0f} FCFA".replace(",", " "),
                    f"Conditions : {c.conditions.get('incoterm', '')}, paiement {c.conditions.get('mode_paiement')}",
                ],
            ),
            ("Échéance", [f"Paiement attendu au plus tard le {echeance:%d/%m/%Y}"]),
        ],
        f"/contrats/{c.id}",
    )
    f = Fichier(
        nom=f"facture_{numero}.pdf",
        type_mime="application/pdf",
        taille=len(contenu),
        sha256=hashlib.sha256(contenu).hexdigest(),
        contenu=contenu,
    )
    session.add(f)
    session.flush()
    facture = Facture(
        commande_id=commande.id,
        numero=numero,
        montant_fcfa=c.montant_fcfa,
        echeance=echeance,
        fichier_id=f.id,
    )
    session.add(facture)
    session.flush()
    return facture


def facture_de(session: Session, c: Contrat) -> Facture | None:
    commande = session.scalar(select(Commande).where(Commande.contrat_id == c.id))
    if commande is None:
        return None
    return session.scalar(select(Facture).where(Facture.commande_id == commande.id))


def facture_payee(session: Session, facture_id) -> None:
    facture = session.get(Facture, facture_id)
    if facture is None or facture.statut == "payee":
        return
    facture.statut = "payee"
    commande = session.get(Commande, facture.commande_id)
    commande.statut = "payee"
    c = session.get(Contrat, commande.contrat_id)
    c.statut = "paye"
    session.flush()


# --- Séquestre sur la blockchain locale ---------------------------------------------------------------------------


def _adresses(session: Session, client: Client) -> dict:
    from app.blockchain.service import assurer_deploiement

    return assurer_deploiement(session, client)


def deposer_sequestre(session: Session, client: Client, c: Contrat, acheteur: Organisation) -> Paiement:
    from app.blockchain.service import adresse_organisation

    if acheteur.id != c.acheteur_org_id:
        raise interdit("Seul l'acheteur dépose les fonds")
    if c.statut != "signe":
        raise ErreurMetier(409, "contrat_non_signe", "Le contrat doit être signé par les deux parties")
    if c.conditions.get("mode_paiement") != "sequestre" or c.lot_id is None:
        raise ErreurMetier(409, "mode_paiement", "Ce contrat n'est pas payé par séquestre")
    if not client.disponible():
        raise BlockchainIndisponible("Nœud blockchain injoignable")
    adresses = _adresses(session, client)
    lot = session.get(Lot, c.lot_id)
    registre = client.contrat("LotRegistry", adresses["LotRegistry"])
    if registre.functions.livre(identifiant_lot(lot.code)).call():
        # Le registre marque la livraison par lot : une ancienne livraison validée débloquerait les fonds trop tôt
        raise ErreurMetier(
            409,
            "lot_deja_livre",
            "Ce lot est déjà marqué livré sur la chaîne : séquestre impossible, payez directement",
        )
    vendeur = session.get(Organisation, c.vendeur_org_id)
    adresse_acheteur = adresse_organisation(session, acheteur)
    adresse_vendeur = adresse_organisation(session, vendeur)
    valeur = fcfa_en_wei(c.montant_fcfa)
    # Monnaie de test du réseau local : l'acheteur reçoit de quoi déposer le montant et payer les frais
    client.financer(adresse_acheteur, valeur / 10**18 + 0.05)
    echeance = int((datetime.now(UTC) + timedelta(days=60)).timestamp())
    cle = dechiffrer(did_de(session, acheteur).cle_eth_chiffree)
    sequestre = client.contrat("Sequestre", adresses["Sequestre"])
    recu = client.transaction(
        sequestre.functions.deposer(
            identifiant_contrat(c.numero),
            identifiant_lot(lot.code),
            Web3.to_checksum_address(adresse_vendeur),
            echeance,
        ),
        cle_privee=cle,
        valeur=valeur,
    )
    c.escrow_tx = hex_tx(recu["transactionHash"])
    c.escrow_etat = "depose"
    c.statut = "en_sequestre"
    p = paiements.creer(
        session,
        objet_type="contrat",
        objet_id=c.id,
        canal="sequestre",
        montant_fcfa=c.montant_fcfa,
        payeur_org_id=acheteur.id,
        beneficiaire_org_id=vendeur.id,
    )
    notifier_organisations(
        session,
        [vendeur.id],
        type_="contrat",
        titre="Fonds en séquestre",
        contenu=f"L'acheteur a déposé {c.montant_fcfa:,.0f} FCFA en séquestre pour {c.numero}. Ils seront libérés "
        "dès la livraison validée.".replace(",", " "),
        lien=f"/contrats/{c.id}",
        objet_id=str(c.id),
    )
    return p


def etat_sequestre(session: Session, client: Client, c: Contrat) -> dict | None:
    if not c.escrow_tx or not client.disponible():
        return None
    adresses = _adresses(session, client)
    d = (
        client.contrat("Sequestre", adresses["Sequestre"])
        .functions.depots(identifiant_contrat(c.numero))
        .call()
    )
    lot = session.get(Lot, c.lot_id)
    livre = (
        client.contrat("LotRegistry", adresses["LotRegistry"])
        .functions.livre(identifiant_lot(lot.code))
        .call()
    )
    etats = {0: "aucun", 1: "depose", 2: "libere", 3: "rembourse"}
    return {
        "etat": etats.get(d[5], str(d[5])),
        "montant_fcfa": d[3] // WEI_PAR_FCFA,
        "livraison_confirmee": livre,
        "contrat": adresses["Sequestre"],
    }


def liberer(session: Session, client: Client, c: Contrat) -> Contrat:
    """Libère les fonds si la livraison est confirmée sur la chaîne (condition vérifiée par le contrat lui-même)."""
    if c.escrow_etat != "depose":
        raise ErreurMetier(409, "pas_de_sequestre", "Aucun fonds en séquestre pour ce contrat")
    adresses = _adresses(session, client)
    lot = session.get(Lot, c.lot_id)
    if (
        not client.contrat("LotRegistry", adresses["LotRegistry"])
        .functions.livre(identifiant_lot(lot.code))
        .call()
    ):
        raise ErreurMetier(
            409,
            "livraison_non_confirmee",
            "Livraison pas encore validée sur la chaîne : un validateur du consortium doit valider l'ancrage de "
            "l'événement « livraison »",
        )
    recu = client.transaction(
        client.contrat("Sequestre", adresses["Sequestre"]).functions.liberer(identifiant_contrat(c.numero))
    )
    c.liberation_tx = hex_tx(recu["transactionHash"])
    c.escrow_etat = "libere"
    p = session.scalar(
        select(Paiement).where(
            Paiement.objet_type == "contrat", Paiement.objet_id == str(c.id), Paiement.canal == "sequestre"
        )
    )
    if p is not None and p.statut == "en_attente":
        p.statut = "succes"
        p.maj_le = datetime.now(UTC)
    facture = facture_de(session, c)
    if facture is not None:
        facture_payee(session, facture.id)
    c.statut = "paye"
    notifier_organisations(
        session,
        [c.vendeur_org_id, c.acheteur_org_id],
        type_="paiement",
        titre="Séquestre libéré",
        contenu=f"Les fonds du contrat {c.numero} ({c.montant_fcfa:,.0f} FCFA) ont été versés au vendeur.".replace(
            ",", " "
        ),
        lien=f"/contrats/{c.id}",
        objet_id=str(c.id),
    )
    session.flush()
    return c


def rembourser(session: Session, client: Client, c: Contrat, acheteur: Organisation) -> Contrat:
    """P6 : l'acheteur récupère ses fonds passé l'échéance du dépôt si la livraison n'a pas été validée.

    Le contrat Sequestre vérifie lui-même l'appelant (l'acheteur), l'échéance et l'absence de livraison."""
    from app.blockchain.service import adresse_organisation

    if acheteur.id != c.acheteur_org_id:
        raise interdit("Seul l'acheteur peut demander le remboursement")
    if c.escrow_etat != "depose":
        raise ErreurMetier(409, "pas_de_sequestre", "Aucun fonds en séquestre pour ce contrat")
    adresses = _adresses(session, client)
    sequestre = client.contrat("Sequestre", adresses["Sequestre"])
    depot = sequestre.functions.depots(identifiant_contrat(c.numero)).call()
    maintenant = client.horodatage_bloc(client.w3.eth.block_number)
    if maintenant < depot[4]:
        echeance = datetime.fromtimestamp(depot[4], UTC)
        raise ErreurMetier(
            409, "echeance_non_atteinte", f"Remboursement possible après l'échéance du {echeance:%d/%m/%Y}"
        )
    lot = session.get(Lot, c.lot_id)
    if (
        client.contrat("LotRegistry", adresses["LotRegistry"])
        .functions.livre(identifiant_lot(lot.code))
        .call()
    ):
        raise ErreurMetier(409, "deja_livre", "La livraison a été validée : les fonds reviennent au vendeur")
    adresse_organisation(session, acheteur)
    cle = dechiffrer(did_de(session, acheteur).cle_eth_chiffree)
    recu = client.transaction(sequestre.functions.rembourser(identifiant_contrat(c.numero)), cle_privee=cle)
    c.liberation_tx = hex_tx(recu["transactionHash"])
    c.escrow_etat = "rembourse"
    c.statut = "annule"
    p = session.scalar(
        select(Paiement).where(
            Paiement.objet_type == "contrat", Paiement.objet_id == str(c.id), Paiement.canal == "sequestre"
        )
    )
    if p is not None and p.statut == "en_attente":
        p.statut, p.motif_echec, p.maj_le = (
            "echec",
            "remboursé à l'acheteur (échéance dépassée)",
            datetime.now(UTC),
        )
    notifier_organisations(
        session,
        [c.vendeur_org_id, c.acheteur_org_id],
        type_="paiement",
        titre="Séquestre remboursé",
        contenu=f"Les fonds du contrat {c.numero} ont été rendus à l'acheteur (échéance dépassée sans livraison).",
        lien=f"/contrats/{c.id}",
        objet_id=str(c.id),
    )
    session.flush()
    return c


def liberer_pour_lot(session: Session, client: Client, lot: Lot) -> list[str]:
    """Après validation d'une livraison : libère les séquestres en attente de ce lot (si la chaîne le confirme)."""
    liberes = []
    for c in session.scalars(
        select(Contrat).where(Contrat.lot_id == lot.id, Contrat.escrow_etat == "depose")
    ).all():
        try:
            liberer(session, client, c)
            liberes.append(c.numero)
        except ErreurMetier:
            continue
    return liberes


# --- Livraison et réception ---------------------------------------------------------------------------------------


def declarer_livraison(session: Session, c: Contrat, vendeur: Organisation) -> Transfert:
    if vendeur.id != c.vendeur_org_id:
        raise interdit("Seul le vendeur déclare la livraison")
    if c.statut not in ("signe", "en_sequestre"):
        raise ErreurMetier(409, "contrat_statut", f"Livraison impossible : contrat {c.statut}")
    if c.conditions.get("mode_paiement") == "sequestre" and c.statut != "en_sequestre":
        raise ErreurMetier(
            409, "sequestre_attendu", "Attendre le dépôt des fonds en séquestre par l'acheteur"
        )
    if c.lot_id is None:
        raise ErreurMetier(409, "sans_lot", "Contrat sans lot : livraison hors plateforme")
    lot = session.get(Lot, c.lot_id)
    acheteur = session.get(Organisation, c.acheteur_org_id)
    t = chaine.creer_transfert(session, lot, vendeur, acheteur, "propriete")
    notifier_organisations(
        session,
        [acheteur.id],
        type_="contrat",
        titre="Livraison à réceptionner",
        contenu=f"{vendeur.nom} déclare livrer le lot {lot.code} ({c.numero}). Confirmez la réception.",
        lien=f"/contrats/{c.id}",
        objet_id=str(c.id),
    )
    return t


def confirmer_reception(
    session: Session, c: Contrat, acheteur: Organisation, utilisateur: Utilisateur | None
) -> Evenement:
    """L'acheteur signe le transfert de propriété (et de garde) ; l'événement « livraison » est chaîné et ancré."""
    if acheteur.id != c.acheteur_org_id:
        raise interdit("Seul l'acheteur confirme la réception")
    lot = session.get(Lot, c.lot_id)
    t = session.scalar(
        select(Transfert).where(
            Transfert.lot_id == lot.id, Transfert.statut == "en_attente", Transfert.vers_org_id == acheteur.id
        )
    )
    if t is None:
        raise ErreurMetier(409, "pas_de_livraison", "Le vendeur n'a pas encore déclaré la livraison")
    chaine.signer_transfert(session, t, acheteur, utilisateur)
    vendeur = session.get(Organisation, c.vendeur_org_id)
    if lot.detenteur_org_id == vendeur.id:
        # La déclaration de livraison du vendeur vaut aussi remise de la garde du lot
        garde = chaine.creer_transfert(session, lot, vendeur, acheteur, "garde")
        chaine.signer_transfert(session, garde, acheteur, utilisateur)
    evt = service_lots.ajouter_evenement(
        session,
        lot,
        "livraison",
        acheteur,
        utilisateur,
        donnees={"contrat": c.numero, "de": vendeur.nom, "vers": acheteur.nom, "receptionnee": True},
    )
    c.statut = "livre"
    commande = session.scalar(select(Commande).where(Commande.contrat_id == c.id))
    if commande is not None and commande.statut == "en_cours":
        commande.statut = "livree"
    notifier_organisations(
        session,
        [vendeur.id],
        type_="contrat",
        titre="Livraison réceptionnée",
        contenu=f"{acheteur.nom} a réceptionné le lot {lot.code}. "
        + (
            "Les fonds seront libérés dès la validation de la livraison sur la chaîne."
            if c.escrow_etat == "depose"
            else "La facture peut être payée."
        ),
        lien=f"/contrats/{c.id}",
        objet_id=str(c.id),
    )
    session.flush()
    return evt


def pdf_facture(session: Session, facture: Facture) -> bytes:
    return session.get(Fichier, facture.fichier_id).contenu if facture.fichier_id else b""
