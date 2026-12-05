"""§6 Blockchain et vérification publique, contre un vrai nœud Hardhat (A6.1 à A6.9, A9.1, A19.3)."""

import json
import time
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select, text, update
from web3.exceptions import ContractLogicError

from app.blockchain import service as bc
from app.blockchain.client import Client, identifiant_lot, octets32
from app.db import FabriqueSession, moteur
from app.modeles import Ancrage, ContratBlockchain, Lot, Parametre
from tests.integration.aides_p1 import API, acteur, image_png, producteur_avec_lot
from tests.integration.conftest import connecter


@pytest.fixture
def chaine(noeud_hardhat):
    return noeud_hardhat


def vider_file(client: Client | None = None) -> dict:
    with FabriqueSession() as s:
        r = bc.traiter_file(s, client or Client(), limite=1000)
        s.commit()
    return r


def ancrages(code: str) -> list[Ancrage]:
    with FabriqueSession() as s:
        return list(s.scalars(select(Ancrage).where(Ancrage.objet_id == code).order_by(Ancrage.cree_le)))


def alterer(sql: str, **valeurs) -> None:
    """Simule un attaquant qui modifie la base en contournant les triggers d'immuabilité."""
    with moteur.begin() as c:
        c.execute(text("SET session_replication_role = replica"))
        c.execute(text(sql), valeurs)


def test_ancrage_a_la_demande_seuls_des_hash_sur_la_chaine(client, admin, chaine):
    h, _, _, l_ = producteur_avec_lot(client, admin)
    r = client.post(f"{API}/lots/{l_['code']}/ancrer", headers=h)
    assert r.status_code == 200, r.text
    a = r.json()
    assert a["statut"] == "confirme" and a["tx_hash"].startswith("0x") and a["bloc"] > 0
    assert a["hash"] == client.get(f"{API}/lots/{l_['code']}", headers=h).json()["hash_courant"]
    # A6.3 : horodatage = block.timestamp du bloc de la transaction
    assert datetime.fromisoformat(a["horodatage_chaine"]).timestamp() == chaine.horodatage_bloc(a["bloc"])
    # A6.1 : la transaction ne contient que le sélecteur et 5 mots de 32 octets (identifiants et empreintes)
    tx = chaine.w3.eth.get_transaction(a["tx_hash"])
    donnees = bytes(tx["input"])
    assert len(donnees) == 4 + 5 * 32
    assert l_["code"].encode() not in donnees and b"Producteur" not in donnees
    assert identifiant_lot(l_["code"]) in donnees and octets32(a["hash"]) in donnees


def test_ancrage_automatique_des_evenements_cles_et_verification_verte(client, admin, chaine):
    hp, _, _, l_ = producteur_avec_lot(client, admin)
    hc, coop = acteur(client, admin, "+22997000701", "cooperative", "Coop Chaîne")
    code = l_["code"]
    t = client.post(
        f"{API}/transferts", headers=hp, json={"lot": code, "vers_org_id": coop, "type": "garde"}
    ).json()
    client.post(f"{API}/transferts/{t['id']}/signer", headers=hc)
    client.post(
        f"{API}/lots/{code}/evenements", headers=hc, json={"type": "collecte", "quantite_sortie_kg": 990}
    )
    # recolte, transfert, collecte : 3 ancrages en file (les pesées ne sont pas des événements clés)
    assert [a.raison for a in ancrages(code)] == ["recolte", "transfert", "collecte"]
    assert all(a.statut == "en_attente" for a in ancrages(code))
    assert client.get(f"{API}/verifier/{code}").json()["statut"] == "non_ancre"
    resultat = vider_file(chaine)
    assert resultat["echecs"] == 0
    assert [a.statut for a in ancrages(code)] == ["confirme"] * 3
    v = client.get(f"{API}/verifier/{code}").json()
    assert (v["statut"], v["couleur"]) == ("verifie", "vert")
    assert [a["sequence"] for a in v["ancrages"]] == [1, 2, 3] and all(a["conforme"] for a in v["ancrages"])
    assert all(a["tx_hash"] for a in v["ancrages"])
    # Les événements sont marqués ancrés
    assert all(e["ancre"] for e in client.get(f"{API}/lots/{code}/evenements", headers=hc).json())
    # Une étape non clé ajoutée ensuite : vérification « partielle » jusqu'au prochain ancrage
    client.post(
        f"{API}/lots/{code}/evenements", headers=hc, json={"type": "pesee", "quantite_sortie_kg": 985}
    )
    assert client.get(f"{API}/verifier/{code}").json()["statut"] == "partiel"
    client.post(f"{API}/lots/{code}/ancrer", headers=hc)
    assert client.get(f"{API}/verifier/{code}").json()["statut"] == "verifie"


def test_alteration_en_base_detectee(client, admin, chaine):
    h, _, _, l_ = producteur_avec_lot(client, admin, kg=1000)
    code = l_["code"]
    client.post(
        f"{API}/lots/{code}/evenements", headers=h, json={"type": "collecte", "quantite_sortie_kg": 995}
    )
    vider_file(chaine)
    assert client.get(f"{API}/verifier/{code}").json()["statut"] == "verifie"
    # 1. Modification brute d'une colonne : le recalcul local échoue
    alterer(
        "UPDATE evenement SET quantite_sortie_kg = 1500 WHERE sequence = 2 AND lot_id = CAST(:id AS uuid)",
        id=l_["id"],
    )
    v = client.get(f"{API}/verifier/{code}").json()
    assert (v["statut"], v["couleur"]) == ("non_conforme", "rouge")
    assert v["integre_local"] is False and 2 in [x["sequence"] for x in v["anomalies"]]
    # 2. Attaquant qui recalcule toute la chaîne en base : seule la blockchain le trahit
    with FabriqueSession() as s:
        lot = s.get(Lot, l_["id"])
        paires = bc.contenus_depuis_colonnes(s, lot)
    from app.formules.chainage import H_0, hash_evenement

    precedent = H_0
    for e, contenu in paires:
        nouveau = hash_evenement(contenu, precedent)
        alterer(
            "UPDATE evenement SET contenu_hache = CAST(:c AS jsonb), hash_precedent = :p, hash = :h WHERE id = CAST(:id AS uuid)",
            c=json.dumps(contenu),
            p=precedent,
            h=nouveau,
            id=str(e.id),
        )
        precedent = nouveau
    alterer("UPDATE lot SET hash_courant = :h WHERE id = CAST(:id AS uuid)", h=precedent, id=l_["id"])
    v = client.get(f"{API}/verifier/{code}").json()
    assert v["integre_local"] is True  # la base est cohérente avec elle-même…
    assert v["statut"] == "non_conforme"  # … mais plus avec l'empreinte ancrée
    assert any("blockchain" in x["motif"] for x in v["anomalies"])
    assert client.get(f"{API}/scan/{code}/verification-express").json()["couleur"] == "rouge"


def test_preuve_de_merkle_d_un_evenement(client, admin, chaine):
    h, _, _, l_ = producteur_avec_lot(client, admin)
    code = l_["code"]
    for etape in ("collecte", "sechage", "stockage"):
        client.post(f"{API}/lots/{code}/evenements", headers=h, json={"type": etape})
    client.post(f"{API}/lots/{code}/ancrer", headers=h)
    p = client.get(f"{API}/verifier/{code}/evenements/3/preuve").json()
    assert p["evenement"]["type"] == "sechage" and p["ancrage"]["sequence"] == 4
    # La preuve ne révèle que cet événement : 2 frères (hash opaques) pour 4 feuilles
    assert len(p["chemin"]) == 2 and all(set(x) == {"hash", "position"} for x in p["chemin"])
    corps = {"lot": code, "racine": p["racine"], "chemin": p["chemin"], "evenement": p["evenement"]}
    r = client.post(f"{API}/verifier/preuve", json=corps).json()
    assert r["chemin_valide"] is True and r["racine_ancree"] is True
    falsifie = {**p["evenement"], "quantite_sortie_kg": 1}
    r = client.post(f"{API}/verifier/preuve", json={**corps, "evenement": falsifie}).json()
    assert r["chemin_valide"] is False and r["racine_ancree"] is False
    assert client.post(f"{API}/verifier/preuve", json={**corps, "evenement": None}).status_code == 422
    assert client.get(f"{API}/verifier/{code}/evenements/99/preuve").status_code == 404


def test_fichiers_hors_chaine_empreinte_ancree(client, admin, chaine):
    h, _ = acteur(client, admin, "+22997000711", "producteur", "Fichiers", verifie=False)
    contenu = image_png((1, 2, 3))
    f = client.post(f"{API}/fichiers", headers=h, files={"fichier": ("p.png", contenu, "image/png")}).json()
    vider_file(chaine)
    v = client.get(f"{API}/fichiers/{f['id']}/verification", headers=h).json()
    assert v["integre"] is True and v["ancre"] is True
    # Vérification publique par un tiers qui détient le fichier
    assert (
        client.post(f"{API}/verifier/fichier", files={"fichier": ("x.png", contenu, "image/png")}).json()[
            "ancre"
        ]
        is True
    )
    assert (
        client.post(f"{API}/verifier/fichier", files={"fichier": ("x.png", b"autre", "image/png")}).json()[
            "ancre"
        ]
        is False
    )
    # Altération du fichier stocké
    alterer("UPDATE fichier SET contenu = :c WHERE id = CAST(:id AS uuid)", c=b"falsifie", id=f["id"])
    v = client.get(f"{API}/fichiers/{f['id']}/verification", headers=h).json()
    assert v["integre"] is False and v["sha256_recalcule"] != v["sha256_enregistre"]
    # Le même contenu déposé deux fois n'échoue pas : l'horodatage d'origine est repris
    client.post(f"{API}/fichiers", headers=h, files={"fichier": ("p2.png", contenu, "image/png")})
    assert vider_file(chaine)["echecs"] == 0


def test_did_ancre(client, admin, chaine):
    _, org = acteur(client, admin, "+22997000721", "cooperative", "Coop DID", verifie=False)
    assert client.get(f"{API}/organisations/{org}/did").json()["ancre"] is False
    vider_file(chaine)
    d = client.get(f"{API}/organisations/{org}/did").json()
    assert d["ancre"] is True and d["hash_ancre"].startswith("0x")
    with FabriqueSession() as s:
        registre = chaine.contrat("LotRegistry", bc.adresse_registre(s, chaine))
    assert registre.functions.dids(octets32(bc.empreinte_did(d["did"]))).call() == octets32(
        d["hash_document"]
    )


def test_reprise_apres_echec_et_redeploiement(client, admin, chaine, monkeypatch):
    h, _, _, l_ = producteur_avec_lot(client, admin)
    code = l_["code"]
    # 1. Échec d'envoi : nouvel essai programmé, pas de perte
    originale = Client.transaction
    appels = {"n": 0}

    def en_panne(self, fonction, *a, **k):
        if getattr(fonction, "fn_name", "") == "ancrer" and appels["n"] == 0:
            appels["n"] += 1
            raise ConnectionError("nœud momentanément injoignable")
        return originale(self, fonction, *a, **k)

    monkeypatch.setattr(Client, "transaction", en_panne)
    vider_file(chaine)
    a = next(x for x in ancrages(code) if x.objet_type == "lot")
    assert (a.statut, a.tentatives) == ("en_attente", 1) and "injoignable" in a.erreur
    with FabriqueSession() as s:
        s.execute(
            update(Ancrage)
            .where(Ancrage.id == a.id)
            .values(prochain_essai=datetime.now(UTC) - timedelta(seconds=1))
        )
        s.commit()
    vider_file(chaine)
    assert next(x for x in ancrages(code) if x.objet_type == "lot").statut == "confirme"
    # 2. Le nœud local est réinitialisé (contrats disparus) : redéploiement automatique et réancrage
    with FabriqueSession() as s:
        s.execute(update(ContratBlockchain).values(adresse="0x000000000000000000000000000000000000dEaD"))
        s.commit()
    vider_file(chaine)
    v = client.get(f"{API}/verifier/{code}").json()
    assert (
        v["statut"] == "verifie" and v["reseau"]["registre"] != "0x000000000000000000000000000000000000dEaD"
    )


def test_redeploiement_aux_memes_adresses_refait_les_ancrages(client, admin, chaine, monkeypatch):
    """Nœud local remis à zéro (hébergement qui redémarre) : les contrats reviennent aux mêmes adresses,
    mais les ancrages ont disparu de la chaîne ; ils doivent tous être refaits."""
    h, _, _, l_ = producteur_avec_lot(client, admin)
    code = l_["code"]
    vider_file(chaine)
    assert next(x for x in ancrages(code) if x.objet_type == "lot").statut == "confirme"
    with FabriqueSession() as s:
        anciennes = {c.nom: c.adresse for c in s.scalars(select(ContratBlockchain)).all()}
        # Empreinte de code périmée : force le chemin de redéploiement
        s.execute(update(ContratBlockchain).values(empreinte_code="perimee"))
        s.commit()
    # Nouveau nœud vierge : le déploiement redonne exactement les mêmes adresses
    monkeypatch.setattr(Client, "deployer", lambda self, nom, *a: (anciennes[nom], "0x" + "00" * 32))
    with FabriqueSession() as s:
        bc.assurer_deploiement(s, chaine)
        s.commit()
    a = next(x for x in ancrages(code) if x.objet_type == "lot")
    assert (a.statut, a.tx_hash) == ("en_attente", None)


def test_transaction_passee_mais_non_enregistree_retrouvee(client, admin, chaine):
    h, _, _, l_ = producteur_avec_lot(client, admin)
    code = l_["code"]
    with FabriqueSession() as s:
        adresses = bc.assurer_deploiement(s, chaine)
        s.commit()
        a = s.scalar(select(Ancrage).where(Ancrage.objet_id == code))
        registre = chaine.contrat("LotRegistry", adresses["LotRegistry"])
        # La transaction part… puis l'API s'arrête avant d'avoir noté le résultat
        chaine.transaction(
            registre.functions.ancrer(
                identifiant_lot(code), octets32(a.hash), octets32(a.racine_merkle), a.sequence, False
            )
        )
    vider_file(chaine)
    a = next(x for x in ancrages(code) if x.objet_type == "lot")
    assert a.statut == "confirme" and a.index_chaine == 0
    with FabriqueSession() as s:
        registre = chaine.contrat("LotRegistry", bc.adresse_registre(s, chaine))
    assert registre.functions.nombreAncrages(identifiant_lot(code)).call() == 1  # pas de doublon


def test_noeuds_validateurs_et_livraison(client, admin, chaine):
    h, _, _, l_ = producteur_avec_lot(client, admin)
    hc, coop = acteur(client, admin, "+22997000731", "cooperative", "Coop Validatrice")
    _, labo = acteur(client, admin, "+22997000732", "laboratoire", "Labo Non Nœud", verifie=False)
    labo_h = connecter(client, "+22997000732")
    assert client.post(f"{API}/admin/noeuds", headers=hc, json={"organisation_id": coop}).status_code == 403
    r = client.post(f"{API}/admin/noeuds", headers=admin, json={"organisation_id": coop})
    assert r.status_code == 201, r.text
    assert (
        client.post(f"{API}/admin/noeuds", headers=admin, json={"organisation_id": coop}).status_code == 409
    )
    _, prod_org = acteur(client, admin, "+22997000733", "producteur", "Pas un nœud", verifie=False)
    assert (
        client.post(f"{API}/admin/noeuds", headers=admin, json={"organisation_id": prod_org}).status_code
        == 422
    )
    assert client.get(f"{API}/noeuds").json()[0]["organisation"] == "Coop Validatrice"
    # Transport puis livraison : l'ancrage de la livraison est validable
    code = l_["code"]
    t = client.post(
        f"{API}/transports",
        headers=h,
        json={
            "lot": code,
            "vehicule": "BJ 1",
            "chauffeur": "Codjo",
            "itineraire_predefini": "savalou-cotonou",
        },
    ).json()
    photo = client.post(
        f"{API}/fichiers", headers=h, files={"fichier": ("l.png", image_png(), "image/png")}
    ).json()["id"]
    client.post(
        f"{API}/transports/{t['id']}/livraison",
        headers=h,
        json={"code_scanne": code, "signature_nom": "Port", "photo_fichier_id": photo},
    )
    vider_file(chaine)
    livraison = next(a for a in ancrages(code) if a.livraison)
    # Un validateur dont l'organisation n'est pas un nœud : refusé
    assert client.post(f"{API}/ancrages/{livraison.id}/valider", headers=labo_h).status_code == 403
    r = client.post(f"{API}/ancrages/{livraison.id}/valider", headers=hc)
    assert r.status_code == 200, r.text
    assert r.json()["validations"] == 1 and r.json()["livre"] is True
    assert client.post(f"{API}/ancrages/{livraison.id}/valider", headers=hc).status_code == 409
    # Côté contrat aussi, un compte non inscrit ne peut pas valider (A6.7)
    with FabriqueSession() as s:
        registre = chaine.contrat("LotRegistry", bc.adresse_registre(s, chaine))
    # Le nœud Hardhat refuse la transaction avec l'erreur personnalisée NonAutorise() du contrat
    with pytest.raises(ContractLogicError, match="NonAutorise"):
        chaine.transaction(registre.functions.valider(identifiant_lot(code), 0))
    etat = client.get(f"{API}/blockchain/etat", headers=admin).json()
    assert etat["disponible"] and len(etat["contrats"]) == 4 and etat["noeuds"][0]["actif"]
    assert "SIMULÉ" in etat["consensus"]


def test_jeton_erc721_du_lot(client, admin, chaine):
    h, org, _, l_ = producteur_avec_lot(client, admin)
    autre, _ = acteur(client, admin, "+22997000741", "cooperative", "Pas propriétaire")
    assert client.post(f"{API}/lots/{l_['code']}/jeton", headers=autre).status_code == 403
    r = client.post(f"{API}/lots/{l_['code']}/jeton", headers=h)
    assert r.status_code == 200, r.text
    j = r.json()
    nft = chaine.contrat("CertificatNFT", j["contrat"])
    assert nft.functions.ownerOf(j["token_id"]).call() == j["proprietaire"]
    assert nft.functions.tokenURI(j["token_id"]).call().endswith(f"/scan/{l_['code']}")


def test_export_csv_du_journal_et_des_ancrages(client, admin, chaine):
    h, _, _, l_ = producteur_avec_lot(client, admin)
    client.post(f"{API}/lots/{l_['code']}/ancrer", headers=h)
    r = client.get(f"{API}/audit/export.csv", headers=admin)
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    lignes = r.text.lstrip("﻿").splitlines()
    assert lignes[0].startswith("id;horodatage;utilisateur") and any("lot_cree" in x for x in lignes)
    r = client.get(f"{API}/audit/export.csv?type=ancrages", headers=admin)
    assert l_["code"] in r.text and "confirme" in r.text
    assert client.get(f"{API}/audit/export.csv", headers=h).status_code == 403
    assert client.get(f"{API}/audit/export.csv?type=autre", headers=admin).status_code == 422


def test_page_publique_de_scan(client, admin, chaine):
    h, _, _, l_ = producteur_avec_lot(client, admin)
    code = l_["code"]
    client.post(
        f"{API}/lots/{code}/evenements",
        headers=h,
        json={"type": "sechage", "donnees": {"methode": "solaire", "prix_fcfa": 450}},
    )
    client.post(f"{API}/lots/{code}/ancrer", headers=h)
    debut = time.perf_counter()
    r = client.get(f"{API}/scan/{code.lower()}")  # sans authentification
    assert time.perf_counter() - debut < 2
    assert r.status_code == 200
    fiche = r.json()
    assert fiche["code"] == code and fiche["communes"] == ["Savalou"] and fiche["date_recolte"]
    assert fiche["producteurs"][0]["nom"] == "Producteur Test" and fiche["producteurs"][0]["verifie"]
    assert [e["type"] for e in fiche["parcours"]] == ["recolte", "sechage"]
    assert fiche["parcours"][1]["details"] == {"methode": "solaire"}  # le prix n'est pas publié
    assert fiche["verification"]["couleur"] == "vert" and fiche["verification"]["ancrages"][0]["tx_hash"]
    # Aucune donnée privée : ni téléphone ni identifiants internes d'utilisateur
    brut = r.text
    assert "+229" not in brut and "telephone" not in brut and "prix" not in brut
    # Position de la parcelle arrondie (~1 km)
    lat, lon = fiche["parcelles"][0]["position"]
    assert lat == round(lat, 2) and lon == round(lon, 2)
    assert client.get(f"{API}/scan/TB-ACJ-2026-INCONU").status_code == 404


def test_scans_suspects_et_alerte_contrefacon(client, admin, chaine):
    h, _, _, l_ = producteur_avec_lot(client, admin)
    with FabriqueSession() as s:
        s.merge(Parametre(cle="qr_scans_max_heure", valeur=3, description="test"))
        s.commit()
    for _ in range(3):
        assert client.get(f"{API}/scan/{l_['code']}").json()["alerte_contrefacon"] is None
    assert "scans en une heure" in client.get(f"{API}/scan/{l_['code']}").json()["alerte_contrefacon"]
    alertes = client.get(f"{API}/alertes?type=contrefacon", headers=h).json()
    assert len(alertes) == 1 and alertes[0]["gravite"] == "haute"


def test_verification_express(client, admin, chaine):
    h, _, _, l_ = producteur_avec_lot(client, admin)
    client.post(f"{API}/lots/{l_['code']}/ancrer", headers=h)
    r = client.get(f"{API}/scan/{l_['code']}/verification-express").json()
    assert (r["couleur"], r["statut"]) == ("vert", "verifie") and r["duree_ms"] < 5000
    r = client.get(f"{API}/scan/TB-XXX-2026-AAAAAA/verification-express").json()
    assert (r["couleur"], r["statut"]) == ("rouge", "inconnu")


def test_blockchain_injoignable(client, admin, monkeypatch):
    h, _, _, l_ = producteur_avec_lot(client, admin)
    monkeypatch.setenv("BLOCKCHAIN_RPC_URL", "http://127.0.0.1:9")
    from app.core.config import parametres

    parametres.cache_clear()
    try:
        assert client.post(f"{API}/lots/{l_['code']}/ancrer", headers=h).status_code == 503
        v = client.get(f"{API}/verifier/{l_['code']}").json()
        assert v["statut"] == "indisponible" and v["integre_local"] is True
    finally:
        monkeypatch.undo()
        parametres.cache_clear()


def test_falsification_de_demo_par_l_administrateur(client, admin, chaine):
    """DÉMO en ligne : l'admin falsifie un lot depuis l'interface (sans accès à la base), la vérification passe
    au rouge, puis la restauration la remet au vert. Le trigger d'immuabilité est rétabli après coup."""
    h, _, _, l_ = producteur_avec_lot(client, admin)
    code = l_["code"]
    client.post(f"{API}/lots/{code}/ancrer", headers=h)
    assert client.get(f"{API}/verifier/{code}").json()["statut"] == "verifie"
    # Réservé à l'administrateur
    assert client.post(f"{API}/admin/demo/falsification", json={"code": code}, headers=h).status_code == 403

    r = client.post(f"{API}/admin/demo/falsification", json={"code": code}, headers=admin)
    assert r.status_code == 200 and r.json()["en_cours"] is True
    assert client.get(f"{API}/admin/demo/falsification", headers=admin).json() == {
        "en_cours": True,
        "code": code,
    }
    assert client.get(f"{API}/verifier/{code}").json()["statut"] == "non_conforme"
    # Une seule falsification à la fois
    assert (
        client.post(f"{API}/admin/demo/falsification", json={"code": code}, headers=admin).status_code == 409
    )
    # Le trigger est bien rétabli : une modification ordinaire reste interdite
    with pytest.raises(Exception, match="immuable"), moteur.begin() as c:
        c.execute(
            text(
                "UPDATE evenement SET quantite_sortie_kg = 1 "
                "WHERE lot_id = (SELECT id FROM lot WHERE code = :code)"
            ),
            {"code": code},
        )

    r = client.post(f"{API}/admin/demo/falsification/restaurer", headers=admin)
    assert r.status_code == 200 and r.json()["en_cours"] is False
    assert client.get(f"{API}/verifier/{code}").json()["statut"] == "verifie"
    assert client.post(f"{API}/admin/demo/falsification/restaurer", headers=admin).status_code == 409
