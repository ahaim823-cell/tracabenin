"""Intégration P6 sur un vrai nœud Hardhat : règles de gouvernance du consortium appliquées par le contrat
(A16.2, A16.5) et remboursement du séquestre à l'acheteur passé l'échéance (litiges, A16.4)."""

from sqlalchemy import select

from app.blockchain import service as bc
from app.db import FabriqueSession
from app.economie.contrats import identifiant_contrat
from app.modeles import Noeud
from tests.integration.aides_p1 import acteur, producteur_avec_lot

API = "/api/v1"


def test_gouvernance_proposition_vote_quorum_et_retrait(client, admin, noeud_hardhat):
    hc, coop = acteur(client, admin, "+22997500001", "cooperative", "Coop Nœud")
    hv, certif = acteur(client, admin, "+22997500002", "certificateur", "Certif Nœud")
    hl, labo = acteur(client, admin, "+22997500003", "laboratoire", "Labo Candidat")
    hp, prod = acteur(client, admin, "+22997500004", "producteur", "Producteur")
    for org in (coop, certif):
        assert (
            client.post(f"{API}/admin/noeuds", headers=admin, json={"organisation_id": org}).status_code
            == 201
        )
    etat = client.get(f"{API}/gouvernance", headers=hc).json()
    assert etat["quorum"] == 2 and etat["nombre_validateurs"] == 2 and len(etat["regles"]) == 5
    # Règles : un non-nœud ne propose pas ; un producteur ne peut pas devenir nœud
    assert (
        client.post(f"{API}/gouvernance/propositions", headers=hl, json={"organisation_id": labo}).status_code
        == 403
    )
    r = client.post(f"{API}/gouvernance/propositions", headers=hc, json={"organisation_id": prod})
    assert r.status_code == 422
    # La coopérative propose le laboratoire : 1 vote sur 2, pas encore exécuté
    r = client.post(f"{API}/gouvernance/propositions", headers=hc, json={"organisation_id": labo})
    assert r.status_code == 201, r.text
    p = r.json()
    assert p["votes"] == 1 and p["executee"] is False and p["quorum"] == 2
    assert client.get(f"{API}/ancrages/livraisons", headers=hl).status_code == 403  # pas encore nœud
    # Double vote refusé (règle vérifiée avant la transaction, puis par le contrat)
    r = client.post(f"{API}/gouvernance/propositions/{p['id']}/voter", headers=hc)
    assert r.status_code == 409 and r.json()["code"] == "deja_vote"
    # Le certificateur vote : quorum atteint, le contrat exécute l'ajout
    r = client.post(f"{API}/gouvernance/propositions/{p['id']}/voter", headers=hv).json()
    assert r["votes"] == 2 and r["executee"] is True
    assert client.post(f"{API}/gouvernance/propositions/{p['id']}/voter", headers=hv).status_code == 409
    etat = client.get(f"{API}/gouvernance", headers=hl).json()
    noeud_labo = next(n for n in etat["noeuds"] if n["organisation"] == "Labo Candidat")
    assert noeud_labo["actif"] and noeud_labo["validateur_sur_la_chaine"] and etat["nombre_validateurs"] == 3
    assert sorted(etat["propositions"][0]["votants"]) == ["Certif Nœud", "Coop Nœud"]
    assert client.get(f"{API}/ancrages/livraisons", headers=hl).status_code == 200  # le labo valide désormais
    # Quorum : administrateur seulement ; retrait d'un nœud par l'administrateur (synchronisé sur la chaîne)
    assert client.put(f"{API}/admin/gouvernance/quorum", headers=hc, json={"quorum": 3}).status_code == 403
    assert client.put(f"{API}/admin/gouvernance/quorum", headers=admin, json={"quorum": 3}).json() == {
        "quorum": 3
    }
    assert client.post(f"{API}/admin/noeuds/{noeud_labo['id']}/retirer", headers=admin).json() == {
        "actif": False
    }
    etat = client.get(f"{API}/gouvernance", headers=hc).json()
    assert etat["quorum"] == 3 and etat["nombre_validateurs"] == 2
    labo_apres = next(n for n in etat["noeuds"] if n["organisation"] == "Labo Candidat")
    assert labo_apres["actif"] is False and labo_apres["validateur_sur_la_chaine"] is False
    assert client.get(f"{API}/ancrages/livraisons", headers=hl).status_code == 403
    # Sortie par vote : il faut désormais 3 votes, la proposition reste ouverte avec 1 vote
    r = client.post(
        f"{API}/gouvernance/propositions", headers=hc, json={"organisation_id": certif, "ajout": False}
    )
    assert r.json()["executee"] is False and r.json()["votes"] == 1
    with FabriqueSession() as s:
        assert len(s.scalars(select(Noeud).where(Noeud.actif.is_(True))).all()) == 2


def test_sequestre_rembourse_apres_echeance_sans_livraison(client, admin, noeud_hardhat):
    # Le test avance l'horloge du réseau : instantané pris avant, rétabli après (les autres tests n'en dépendent pas)
    instantane = noeud_hardhat.w3.provider.make_request("evm_snapshot", [])["result"]
    try:
        _rembourser(client, admin, noeud_hardhat)
    finally:
        noeud_hardhat.w3.provider.make_request("evm_revert", [instantane])


def _rembourser(client, admin, noeud_hardhat):
    h, vendeur, _, lot = producteur_avec_lot(client, admin, tel="+22997500011")
    ha, _ = acteur(client, admin, "+22997500012", "acheteur", "Acheteur Remboursé")
    a = client.post(f"{API}/annonces", headers=h, json={"type": "offre", "filiere": "anacarde", "lot": lot["code"],
                    "quantite_kg": 1000, "prix_fcfa_kg": 300}).json()  # fmt: skip
    c = client.post(
        f"{API}/contrats", headers=ha, json={"annonce_id": a["id"], "mode_paiement": "sequestre"}
    ).json()
    client.post(f"{API}/contrats/{c['id']}/signer", headers=h)
    assert client.post(f"{API}/contrats/{c['id']}/sequestre", headers=ha).status_code == 200
    # Litige ouvert par l'acheteur, tranché en sa faveur : la décision rappelle la règle du séquestre
    x = client.post(f"{API}/litiges", headers=ha, json={"contrat_id": c["id"], "motif": "retard",
                    "description": "Lot jamais livré malgré les relances."}).json()  # fmt: skip
    client.post(f"{API}/litiges/{x['id']}/instruire", headers=admin)
    d = client.post(f"{API}/litiges/{x['id']}/decider", headers=admin,
                    json={"decision": "en_faveur_plaignant", "motivation": "Livraison non effectuée."}).json()  # fmt: skip
    assert "remboursement" in d["suite_sequestre"]
    # Avant l'échéance (60 jours) : refusé ; le vendeur ne peut jamais se faire rembourser
    r = client.post(f"{API}/contrats/{c['id']}/rembourser", headers=ha)
    assert r.status_code == 409 and r.json()["code"] == "echeance_non_atteinte"
    assert client.post(f"{API}/contrats/{c['id']}/rembourser", headers=h).status_code == 403
    # Le temps du réseau local avance de 61 jours
    noeud_hardhat.w3.provider.make_request("evm_increaseTime", [61 * 24 * 3600])
    noeud_hardhat.w3.provider.make_request("evm_mine", [])
    with FabriqueSession() as s:
        from app.modeles import Organisation

        acheteur_org = s.scalar(select(Organisation).where(Organisation.nom == "Acheteur Remboursé"))
        adresse = bc.adresse_organisation(s, acheteur_org)
        s.commit()
    solde_avant = noeud_hardhat.w3.eth.get_balance(adresse)
    r = client.post(f"{API}/contrats/{c['id']}/rembourser", headers=ha)
    assert r.status_code == 200, r.text
    assert r.json()["statut"] == "annule" and r.json()["escrow_etat"] == "rembourse"
    # 300 000 FCFA rendus exactement : gain du compte + frais de la transaction de remboursement
    recu = noeud_hardhat.w3.eth.get_transaction_receipt(r.json()["tx"])
    frais = recu["gasUsed"] * recu["effectiveGasPrice"]
    assert noeud_hardhat.w3.eth.get_balance(adresse) - solde_avant + frais == 300_000 * 10**9
    with FabriqueSession() as s:
        adresses = bc.assurer_deploiement(s, noeud_hardhat)
    depot = (
        noeud_hardhat.contrat("Sequestre", adresses["Sequestre"])
        .functions.depots(identifiant_contrat(c["numero"]))
        .call()
    )
    assert depot[5] == 3  # Etat.Rembourse sur la chaîne
    assert client.post(f"{API}/contrats/{c['id']}/rembourser", headers=ha).status_code == 409
