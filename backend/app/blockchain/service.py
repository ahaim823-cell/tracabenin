"""Service blockchain : déploiement, file d'ancrage avec reprise sur échec, vérification publique, preuves.

Règles (SPEC §5.1, §5.2, A6.1) :
- seules des empreintes partent sur la chaîne : H_n et racine de Merkle d'un lot (identifié par keccak256 de son
  code), SHA-256 des fichiers, empreintes des documents DID ;
- l'horodatage de référence est block.timestamp ;
- la vérification recalcule la chaîne depuis les colonnes de la base et compare au registre on-chain.
"""

import hashlib
import logging
import uuid
from datetime import UTC, datetime, timedelta

from eth_account import Account
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.blockchain import merkle
from app.blockchain.client import (
    NOMS,
    Client,
    client_partage,
    empreinte_code,
    hex_tx,
    identifiant_lot,
    octets32,
)
from app.core.config import parametres
from app.core.securite import chiffrer, dechiffrer
from app.formules.chainage import H_0, hash_evenement
from app.modeles import (
    Ancrage,
    ContratBlockchain,
    DidDocument,
    Evenement,
    Fichier,
    Jeton,
    Lot,
    Noeud,
    Organisation,
    PointControle,
)

journal = logging.getLogger(__name__)
ESSAIS_MAX = 5
CHAIN_ID_LOCAL = 31337


# --- File d'attente ------------------------------------------------------------------------------------------


def feuilles_lot(session: Session, lot: Lot) -> list[str]:
    evts = session.scalars(
        select(Evenement).where(Evenement.lot_id == lot.id).order_by(Evenement.sequence)
    ).all()
    return [merkle.feuille(e.contenu_hache) for e in evts]


def mettre_en_file_lot(session: Session, lot: Lot, raison: str, livraison: bool = False) -> Ancrage:
    session.flush()
    feuilles = feuilles_lot(session, lot)
    a = Ancrage(
        objet_type="lot",
        objet_id=lot.code,
        lot_id=lot.id,
        hash=lot.hash_courant,
        racine_merkle=merkle.racine(feuilles),
        sequence=len(feuilles),
        livraison=livraison,
        raison=raison,
        statut="en_attente",
        tentatives=0,
    )
    session.add(a)
    session.flush()
    return a


def mettre_en_file_fichier(session: Session, fichier: Fichier) -> Ancrage:
    a = Ancrage(
        objet_type="fichier", objet_id=str(fichier.id), hash=fichier.sha256, raison="fichier", tentatives=0
    )
    session.add(a)
    session.flush()
    return a


def empreinte_did(did: str) -> str:
    return hashlib.sha256(did.encode()).hexdigest()


def mettre_en_file_did(session: Session, doc: DidDocument) -> Ancrage:
    a = Ancrage(objet_type="did", objet_id=doc.did, hash=doc.hash_document, raison="did", tentatives=0)
    session.add(a)
    session.flush()
    return a


# --- Déploiement ---------------------------------------------------------------------------------------------


def assurer_deploiement(session: Session, client: Client) -> dict[str, str]:
    """Adresses des contrats sur le réseau courant ; (re)déploie si absents (premier démarrage, nœud local remis à zéro)."""
    client.exiger()
    cid = client.chain_id
    lignes = {
        c.nom: c for c in session.scalars(select(ContratBlockchain).where(ContratBlockchain.chain_id == cid))
    }
    if (
        set(lignes) == set(NOMS)
        and all(c.empreinte_code == empreinte_code(c.nom) for c in lignes.values())
        and all(client.code_present(c.adresse) for c in lignes.values())
    ):
        return {nom: c.adresse for nom, c in lignes.items()}
    if cid != CHAIN_ID_LOCAL and lignes:
        raise RuntimeError("Contrats introuvables sur le réseau public : redéploiement manuel requis")
    for c in lignes.values():
        session.delete(c)
    session.flush()
    adresses: dict[str, str] = {}
    gouv, tx = client.deployer("Gouvernance", parametres().blockchain_quorum)
    adresses["Gouvernance"] = gouv
    session.add(
        ContratBlockchain(
            nom="Gouvernance",
            chain_id=cid,
            adresse=gouv,
            tx_hash=tx,
            empreinte_code=empreinte_code("Gouvernance"),
        )
    )
    for nom, argument in (
        ("LotRegistry", "Gouvernance"),
        ("Sequestre", "LotRegistry"),
        ("CertificatNFT", "Gouvernance"),
    ):
        adresse, tx = client.deployer(nom, adresses[argument])
        adresses[nom] = adresse
        session.add(
            ContratBlockchain(
                nom=nom, chain_id=cid, adresse=adresse, tx_hash=tx, empreinte_code=empreinte_code(nom)
            )
        )
    service = client.adresse_service
    client.transaction(
        client.contrat("LotRegistry", adresses["LotRegistry"]).functions.autoriserEmetteur(service, True)
    )
    client.transaction(
        client.contrat("CertificatNFT", adresses["CertificatNFT"]).functions.autoriserEmetteur(service, True)
    )
    # Les nœuds validateurs sont réinscrits dans la nouvelle gouvernance
    for n in session.scalars(select(Noeud).where(Noeud.actif.is_(True))).all():
        _inscrire_noeud(session, client, adresses, n)
    # Les ancrages faits sur un ancien déploiement de ce réseau sont refaits sur le nouveau (reprise).
    # Tous, sans filtrer sur l'adresse : un nœud local remis à zéro redonne souvent les MÊMES adresses
    # (même compte, même ordre de déploiement), alors que les ancrages ont disparu de la chaîne.
    session.execute(
        update(Ancrage)
        .where(Ancrage.chain_id == cid)
        .values(statut="en_attente", tentatives=0, erreur=None, tx_hash=None, bloc=None, prochain_essai=None)
    )
    # Les marques « ancré » des événements seront reposées par les nouveaux ancrages
    session.execute(update(Evenement).where(Evenement.ancre.is_(True)).values(ancre=False, tx_hash=None))
    session.flush()
    journal.info("Contrats déployés sur le réseau %s : %s", cid, adresses)
    return adresses


def _inscrire_noeud(session: Session, client: Client, adresses: dict[str, str], n: Noeud) -> None:
    if client.chain_id == CHAIN_ID_LOCAL:
        client.financer(n.adresse, parametres().blockchain_fonds_noeud_eth)
    org = session.get(Organisation, n.organisation_id)
    gouv = client.contrat("Gouvernance", adresses["Gouvernance"])
    if not gouv.functions.estValidateur(n.adresse).call():
        client.transaction(gouv.functions.ajouterValidateur(n.adresse, org.nom))


# --- Traitement de la file -----------------------------------------------------------------------------------


def _retrouver_ancrage_lot(registre, lot_id: bytes, hash_hex: str, sequence: int) -> int | None:
    """Reprise : la transaction est peut-être passée sans que la base l'ait enregistré."""
    n = registre.functions.nombreAncrages(lot_id).call()
    for i in range(n - 1, -1, -1):
        a = registre.functions.ancrage(lot_id, i).call()
        if a[0] == octets32(hash_hex) and a[2] == sequence:
            return i
        if a[2] < sequence:
            break
    return None


def _transaction_d_origine(registre, lot_id: bytes, index: int) -> tuple[str | None, int | None]:
    try:
        for journal_evt in registre.events.LotAncre().get_logs(
            from_block=0, argument_filters={"lotId": lot_id}
        ):
            if journal_evt["args"]["index"] == index:
                return hex_tx(journal_evt["transactionHash"]), journal_evt["blockNumber"]
    except Exception:  # noqa: BLE001 — certains nœuds publics limitent get_logs : l'horodatage suffit alors
        journal.warning("Journaux d'événements indisponibles pour retrouver la transaction")
    return None, None


def _confirmer(
    a: Ancrage, recu: dict | None, client: Client, adresse_registre: str, horodatage: int | None
) -> None:
    a.statut = "confirme"
    a.erreur = None
    a.contrat = adresse_registre
    a.chain_id = client.chain_id
    a.reseau = client.reseau
    if recu is not None:
        a.tx_hash = hex_tx(recu["transactionHash"])
        a.bloc = recu["blockNumber"]
        horodatage = client.horodatage_bloc(recu["blockNumber"])
    if horodatage:
        a.horodatage_chaine = datetime.fromtimestamp(horodatage, tz=UTC)


def traiter_ancrage(session: Session, client: Client, adresses: dict[str, str], a: Ancrage) -> None:
    registre = client.contrat("LotRegistry", adresses["LotRegistry"])
    a.tentatives += 1
    try:
        if a.objet_type == "lot":
            lot_id = identifiant_lot(a.objet_id)
            recu = None
            try:
                recu = client.transaction(
                    registre.functions.ancrer(
                        lot_id, octets32(a.hash), octets32(a.racine_merkle), a.sequence, a.livraison
                    )
                )
                index = registre.functions.nombreAncrages(lot_id).call() - 1
            except Exception:
                # Reprise : la même empreinte est peut-être déjà sur la chaîne (envoi précédent non enregistré)
                index = _retrouver_ancrage_lot(registre, lot_id, a.hash, a.sequence)
                if index is None:
                    raise
            if recu is not None:
                _confirmer(a, recu, client, adresses["LotRegistry"], None)
            else:
                # Déjà sur la chaîne (même empreinte) : on retrouve la transaction d'origine dans les journaux
                horodatage = registre.functions.ancrage(lot_id, index).call()[3]
                _confirmer(a, None, client, adresses["LotRegistry"], horodatage)
                a.tx_hash, a.bloc = _transaction_d_origine(registre, lot_id, index)
            a.index_chaine = index
            # Les événements couverts par cet ancrage sont marqués ancrés (champs autorisés par le trigger)
            session.execute(
                update(Evenement)
                .where(
                    Evenement.lot_id == a.lot_id, Evenement.sequence <= a.sequence, Evenement.ancre.is_(False)
                )
                .values(ancre=True, tx_hash=a.tx_hash)
            )
        elif a.objet_type == "fichier":
            deja = registre.functions.fichiers(octets32(a.hash)).call()
            if deja:
                # Même contenu déjà ancré (fichier déposé deux fois) : on reprend l'horodatage existant
                _confirmer(a, None, client, adresses["LotRegistry"], deja)
            else:
                recu = client.transaction(registre.functions.ancrerFichier(octets32(a.hash)))
                _confirmer(a, recu, client, adresses["LotRegistry"], None)
        elif a.objet_type == "did":
            recu = client.transaction(
                registre.functions.ancrerDid(octets32(empreinte_did(a.objet_id)), octets32(a.hash))
            )
            _confirmer(a, recu, client, adresses["LotRegistry"], None)
            doc = session.scalar(select(DidDocument).where(DidDocument.did == a.objet_id))
            if doc is not None:
                doc.hash_ancre = a.tx_hash
    except Exception as e:  # noqa: BLE001 — l'échec est enregistré et la transaction retentée plus tard
        a.erreur = str(e)[:500]
        if a.tentatives >= ESSAIS_MAX:
            a.statut = "echec"
        else:
            # Attente exponentielle : 2, 4, 8, 16 s
            a.prochain_essai = datetime.now(UTC) + timedelta(seconds=2**a.tentatives)
        journal.warning("Ancrage %s (%s) en échec : %s", a.id, a.objet_type, a.erreur)


def traiter_file(
    session: Session, client: Client, limite: int = 100, lot_id: uuid.UUID | None = None
) -> dict:
    adresses = assurer_deploiement(session, client)
    maintenant = datetime.now(UTC)
    requete = select(Ancrage).where(
        Ancrage.statut == "en_attente",
        (Ancrage.prochain_essai.is_(None)) | (Ancrage.prochain_essai <= maintenant),
    )
    if lot_id is not None:
        requete = requete.where(Ancrage.lot_id == lot_id)
    resultat = {"traites": 0, "confirmes": 0, "echecs": 0}
    for a in session.scalars(requete.order_by(Ancrage.cree_le, Ancrage.sequence).limit(limite)).all():
        traiter_ancrage(session, client, adresses, a)
        session.flush()
        resultat["traites"] += 1
        if a.statut == "confirme":
            resultat["confirmes"] += 1
        elif a.statut == "echec":
            resultat["echecs"] += 1
    return resultat


# --- Vérification publique -------------------------------------------------------------------------------------


def contenus_depuis_colonnes(session: Session, lot: Lot) -> list[tuple[Evenement, dict]]:
    """Reconstruit le contenu haché de chaque événement à partir des colonnes (et non de la copie stockée)."""
    from app.services.lots import contenu_evenement

    resultat = []
    # Une seule requête pour les événements et leurs positions (latitude, longitude)
    lignes = session.execute(
        select(Evenement, func.ST_Y(Evenement.lieu), func.ST_X(Evenement.lieu))
        .where(Evenement.lot_id == lot.id)
        .order_by(Evenement.sequence)
    ).all()
    for e, lat, lon in lignes:
        acteur = session.get(Organisation, e.acteur_org_id)
        pc = session.get(PointControle, e.point_controle_id) if e.point_controle_id else None
        contenu = contenu_evenement(
            lot.code,
            e.sequence,
            e.type,
            e.horodatage,
            (acteur.did or str(acteur.id)) if acteur else "?",
            (lat, lon) if lat is not None else None,
            pc.nom if pc else None,
            e.donnees,
            e.quantite_entree_kg,
            e.quantite_sortie_kg,
        )
        resultat.append((e, contenu))
    return resultat


def adresse_registre(session: Session, client: Client) -> str | None:
    c = session.scalar(
        select(ContratBlockchain).where(
            ContratBlockchain.nom == "LotRegistry", ContratBlockchain.chain_id == client.chain_id
        )
    )
    return c.adresse if c else None


def verifier_lot(session: Session, lot: Lot, client: Client | None = None) -> dict:
    """Vérification en deux temps : recalcul local de H_0 → H_n, puis comparaison avec le registre on-chain.

    statut : verifie (vert) | partiel (orange : derniers événements pas encore ancrés) | non_ancre |
             non_conforme (rouge) | indisponible (blockchain injoignable, contrôle local seulement).
    """
    paires = contenus_depuis_colonnes(session, lot)
    h = H_0
    hashes_recalcules: list[str] = []
    feuilles: list[str] = []
    anomalies: list[dict] = []
    for e, contenu in paires:
        h = hash_evenement(contenu, h)
        hashes_recalcules.append(h)
        feuilles.append(merkle.feuille(contenu))
        if contenu != e.contenu_hache or h != e.hash:
            anomalies.append({"sequence": e.sequence, "motif": "événement modifié en base"})
    if (hashes_recalcules[-1] if hashes_recalcules else H_0) != lot.hash_courant:
        anomalies.append({"sequence": None, "motif": "empreinte courante du lot incohérente"})
    integre_local = not anomalies
    resultat = {
        "lot": lot.code,
        "nb_evenements": len(paires),
        "hash_recalcule": hashes_recalcules[-1] if hashes_recalcules else H_0,
        "integre_local": integre_local,
        "anomalies": anomalies,
        "ancrages": [],
        "derniere_sequence_ancree": 0,
        "reseau": None,
    }

    client = client or client_partage()
    if not client.disponible():
        resultat["statut"] = "indisponible" if integre_local else "non_conforme"
        return resultat
    adresse = adresse_registre(session, client)
    historique = None
    if adresse is not None:
        try:
            historique = (
                client.contrat("LotRegistry", adresse).functions.historique(identifiant_lot(lot.code)).call()
            )
        except Exception:  # noqa: BLE001 — registre absent (nœud réinitialisé, ancienne version des contrats)
            historique = None
    if historique is None:
        # Nœud joignable mais registre pas (encore) déployé : rien n'a pu être ancré
        resultat["statut"] = "non_ancre" if integre_local else "non_conforme"
        return resultat
    n = len(historique)
    resultat["reseau"] = {"nom": client.reseau, "chain_id": client.chain_id, "registre": adresse}
    tx_par_index = {
        a.index_chaine: a
        for a in session.scalars(
            select(Ancrage).where(
                Ancrage.lot_id == lot.id, Ancrage.contrat == adresse, Ancrage.statut == "confirme"
            )
        )
    }
    for i, (hash_chaine, racine, sequence, horodatage, _auteur, validations, livraison) in enumerate(
        historique
    ):
        attendu_hash = hashes_recalcules[sequence - 1] if 0 < sequence <= len(hashes_recalcules) else None
        attendu_racine = merkle.racine(feuilles[:sequence]) if 0 < sequence <= len(feuilles) else None
        conforme = (
            attendu_hash is not None
            and octets32(attendu_hash) == hash_chaine
            and octets32(attendu_racine) == racine
        )
        if not conforme:
            anomalies.append(
                {"sequence": sequence, "motif": "empreinte différente de celle ancrée sur la blockchain"}
            )
        enregistre = tx_par_index.get(i)
        resultat["ancrages"].append(
            {
                "index": i,
                "sequence": sequence,
                "hash": "0x" + hash_chaine.hex(),
                "racine_merkle": "0x" + racine.hex(),
                "horodatage_chaine": datetime.fromtimestamp(horodatage, tz=UTC).isoformat(),
                "validations": validations,
                "livraison": livraison,
                "conforme": conforme,
                "tx_hash": enregistre.tx_hash if enregistre else None,
                "bloc": enregistre.bloc if enregistre else None,
            }
        )
        resultat["derniere_sequence_ancree"] = max(resultat["derniere_sequence_ancree"], sequence)
    # Ancrages confirmés en base mais absents de la chaîne : historique tronqué
    if any(i >= n for i in tx_par_index):
        anomalies.append({"sequence": None, "motif": "ancrage enregistré introuvable sur la blockchain"})
    if anomalies:
        resultat["statut"] = "non_conforme"
    elif n == 0:
        resultat["statut"] = "non_ancre"
    elif resultat["derniere_sequence_ancree"] < len(paires):
        resultat["statut"] = "partiel"
    else:
        resultat["statut"] = "verifie"
    return resultat


def preuve_evenement(session: Session, lot: Lot, sequence: int, client: Client | None = None) -> dict:
    """Preuve de Merkle d'UN événement par rapport à la racine ancrée la plus proche qui le couvre."""
    paires = contenus_depuis_colonnes(session, lot)
    if not 1 <= sequence <= len(paires):
        raise IndexError("événement inconnu")
    ancrage = session.scalar(
        select(Ancrage)
        .where(Ancrage.lot_id == lot.id, Ancrage.statut == "confirme", Ancrage.sequence >= sequence)
        .order_by(Ancrage.sequence)
        .limit(1)
    )
    taille = ancrage.sequence if ancrage else len(paires)
    feuilles = [merkle.feuille(c) for _, c in paires[:taille]]
    return {
        "lot": lot.code,
        "sequence": sequence,
        "evenement": paires[sequence - 1][1],
        "feuille": feuilles[sequence - 1],
        "chemin": merkle.preuve(feuilles, sequence - 1),
        "racine": merkle.racine(feuilles),
        "ancrage": {
            "tx_hash": ancrage.tx_hash,
            "bloc": ancrage.bloc,
            "sequence": ancrage.sequence,
            "horodatage_chaine": ancrage.horodatage_chaine.isoformat() if ancrage.horodatage_chaine else None,
        }
        if ancrage
        else None,
    }


def racine_ancree(session: Session, code_lot: str, racine_hex: str, client: Client | None = None) -> bool:
    client = client or client_partage()
    if not client.disponible():
        return False
    adresse = adresse_registre(session, client)
    if adresse is None:
        return False
    registre = client.contrat("LotRegistry", adresse)
    lot_id = identifiant_lot(code_lot)
    cible = octets32(racine_hex)
    return any(
        registre.functions.ancrage(lot_id, i).call()[1] == cible
        for i in range(registre.functions.nombreAncrages(lot_id).call())
    )


def horodatage_fichier(session: Session, sha256_hex: str, client: Client | None = None) -> datetime | None:
    client = client or client_partage()
    if not client.disponible():
        return None
    adresse = adresse_registre(session, client)
    if adresse is None:
        return None
    t = client.contrat("LotRegistry", adresse).functions.fichiers(octets32(sha256_hex)).call()
    return datetime.fromtimestamp(t, tz=UTC) if t else None


# --- Nœuds validateurs, validation, jetons -------------------------------------------------------------------------


def ajouter_noeud(session: Session, client: Client, org: Organisation) -> Noeud:
    adresses = assurer_deploiement(session, client)
    compte = Account.create()
    n = Noeud(organisation_id=org.id, adresse=compte.address, cle_chiffree=chiffrer(compte.key.hex()))
    session.add(n)
    session.flush()
    _inscrire_noeud(session, client, adresses, n)
    return n


def valider_ancrage(session: Session, client: Client, a: Ancrage, noeud: Noeud) -> dict:
    """Le nœud validateur signe lui-même la validation : le contrat refuse tout compte non inscrit (A6.7)."""
    adresses = assurer_deploiement(session, client)
    # Un nœud ajouté en base après le déploiement (ex. par le seed) est inscrit dans la gouvernance au besoin
    _inscrire_noeud(session, client, adresses, noeud)
    registre = client.contrat("LotRegistry", adresses["LotRegistry"])
    recu = client.transaction(
        registre.functions.valider(identifiant_lot(a.objet_id), a.index_chaine),
        cle_privee=dechiffrer(noeud.cle_chiffree),
    )
    etat = registre.functions.ancrage(identifiant_lot(a.objet_id), a.index_chaine).call()
    return {
        "tx_hash": hex_tx(recu["transactionHash"]),
        "validations": etat[5],
        "livre": registre.functions.livre(identifiant_lot(a.objet_id)).call(),
    }


def adresse_organisation(session: Session, org: Organisation) -> str:
    """Compte Ethereum de l'organisation (créé à la demande) : détenteur de ses jetons."""
    from app.services.identite_numerique import did_de

    doc = did_de(session, org)
    if not doc.adresse_eth:
        compte = Account.create()
        doc.adresse_eth = compte.address
        doc.cle_eth_chiffree = chiffrer(compte.key.hex())
        session.flush()
    return doc.adresse_eth


def emettre_jeton_lot(session: Session, client: Client, lot: Lot, uri: str) -> Jeton:
    adresses = assurer_deploiement(session, client)
    proprietaire = session.get(Organisation, lot.proprietaire_org_id)
    destinataire = adresse_organisation(session, proprietaire)
    nft = client.contrat("CertificatNFT", adresses["CertificatNFT"])
    recu = client.transaction(nft.functions.emettre(destinataire, 0, octets32(lot.hash_courant), uri))
    evenement = nft.events.JetonEmis().process_receipt(recu)[0]
    j = Jeton(
        type="lot",
        token_id=evenement["args"]["tokenId"],
        contrat=adresses["CertificatNFT"],
        chain_id=client.chain_id,
        objet_id=lot.code,
        proprietaire=destinataire,
        organisation_id=proprietaire.id,
        tx_hash=hex_tx(recu["transactionHash"]),
    )
    session.add(j)
    session.flush()
    return j


def integrite_locale(session: Session, lot: Lot) -> bool:
    """Contrôle local seul (sans blockchain) : la chaîne H_0 → H_n recalculée depuis les colonnes est intacte."""
    h = H_0
    for e, contenu in contenus_depuis_colonnes(session, lot):
        h = hash_evenement(contenu, h)
        if contenu != e.contenu_hache or h != e.hash:
            return False
    return h == lot.hash_courant


def emettre_jeton_certification(
    session: Session, client: Client, certification, empreinte_hex: str, uri: str
) -> Jeton:
    """Jeton ERC-721 de type Certification (enum 1) détenu par le titulaire ; empreinte = SHA-256 du certificat."""
    adresses = assurer_deploiement(session, client)
    org_id = certification.organisation_id or session.get(Lot, certification.lot_id).proprietaire_org_id
    titulaire = session.get(Organisation, org_id)
    destinataire = adresse_organisation(session, titulaire)
    nft = client.contrat("CertificatNFT", adresses["CertificatNFT"])
    recu = client.transaction(nft.functions.emettre(destinataire, 1, octets32(empreinte_hex), uri))
    evenement = nft.events.JetonEmis().process_receipt(recu)[0]
    j = Jeton(
        type="certification",
        token_id=evenement["args"]["tokenId"],
        contrat=adresses["CertificatNFT"],
        chain_id=client.chain_id,
        objet_id=str(certification.id),
        proprietaire=destinataire,
        organisation_id=titulaire.id,
        tx_hash=hex_tx(recu["transactionHash"]),
    )
    session.add(j)
    session.flush()
    return j


def livraisons_a_valider(session: Session, client: Client, noeud: Noeud, limite: int = 30) -> list[dict]:
    """Ancrages de livraison confirmés, avec leur état sur la chaîne et la validation éventuelle de ce nœud."""
    adresses = assurer_deploiement(session, client)
    registre = client.contrat("LotRegistry", adresses["LotRegistry"])
    resultat = []
    for a in session.scalars(
        select(Ancrage)
        .where(
            Ancrage.livraison.is_(True),
            Ancrage.statut == "confirme",
            Ancrage.contrat == adresses["LotRegistry"],
        )
        .order_by(Ancrage.cree_le.desc())
        .limit(limite)
    ).all():
        lot_id = identifiant_lot(a.objet_id)
        etat = registre.functions.ancrage(lot_id, a.index_chaine).call()
        resultat.append(
            {
                "ancrage_id": str(a.id),
                "lot": a.objet_id,
                "sequence": a.sequence,
                "horodatage_chaine": a.horodatage_chaine,
                "validations": etat[5],
                "valide_par_moi": registre.functions.aValide(lot_id, a.index_chaine, noeud.adresse).call(),
                "livre": registre.functions.livre(lot_id).call(),
            }
        )
    return resultat
