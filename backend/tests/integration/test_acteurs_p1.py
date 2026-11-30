"""§1 Acteurs (P1) : DID (A1.2), KYC (A1.3), adhésions (A1.5), fichiers."""

import re

from app.services.identite_numerique import verifier_signature
from tests.integration.aides_p1 import API, acteur, image_png, parcelle
from tests.integration.conftest import connecter, inscrire


def test_did_unique_resolvable_et_document_w3c(client, admin):
    _, org1 = acteur(client, admin, "+22997000101", "producteur", "Awa", verifie=False)
    _, org2 = acteur(client, admin, "+22997000102", "cooperative", "Coop Savalou", verifie=False)
    d1 = client.get(f"{API}/organisations/{org1}/did").json()
    d2 = client.get(f"{API}/organisations/{org2}/did").json()
    assert re.fullmatch(r"did:tracabenin:[0-9a-f]{32}", d1["did"])
    assert d1["did"] != d2["did"]
    doc = d1["document"]
    assert doc["id"] == d1["did"]
    assert "https://www.w3.org/ns/did/v1" in doc["@context"]
    methode = doc["verificationMethod"][0]
    assert methode["controller"] == d1["did"] and methode["type"] == "JsonWebKey2020"
    assert methode["publicKeyJwk"]["crv"] == "P-256" and "d" not in methode["publicKeyJwk"]
    assert doc["authentication"] == [methode["id"]]
    assert len(d1["hash_document"]) == 64 and d1["ancre"] is False  # ancrage en P2
    # Résolution par le DID, sans authentification
    assert client.get(f"{API}/did/{d1['did']}").json()["document"] == doc
    assert client.get(f"{API}/did/did:tracabenin:inconnu").status_code == 404
    # Le DID figure aussi sur l'organisation
    assert client.get(f"{API}/organisations/{org1}/profil-public").status_code == 200


def test_kyc_trois_types_validation_et_blocage_des_lots(client, admin):
    h, org = acteur(client, admin, "+22997000111", "producteur", "Bio Kossi", verifie=False)
    assert client.get(f"{API}/moi", headers=h).json()["organisation"]["kyc_statut"] == "en_attente"
    # Un acteur non vérifié ne peut pas créer de lot (A1.3)
    p = parcelle(client, h)
    client.post(
        f"{API}/parcelles/{p['id']}/recoltes", headers=h, json={"date": "2026-11-20", "quantite_kg": 100}
    )
    r = client.post(
        f"{API}/lots",
        headers=h,
        json={"filiere": "anacarde", "parcelles": [{"parcelle_id": p["id"], "quantite_kg": 50}]},
    )
    assert r.status_code == 403 and r.json()["code"] == "kyc_requis"

    ids = {}
    for type_ in ("piece_identite", "attestation_coop", "telephone"):
        r = client.post(
            f"{API}/organisations/{org}/kyc",
            headers=h,
            data={"type": type_},
            files={"fichier": (f"{type_}.png", image_png(), "image/png")},
        )
        assert r.status_code == 201, r.text
        ids[type_] = r.json()["id"]
    assert (
        client.post(
            f"{API}/organisations/{org}/kyc",
            headers=h,
            data={"type": "passeport"},
            files={"fichier": ("x.png", image_png(), "image/png")},
        ).status_code
        == 422
    )

    # Un validateur (laboratoire) voit la file d'attente
    inscrire(client, "+22997000112", "certificateur", "Ecocert Bénin")
    v = connecter(client, "+22997000112")
    file_ = client.get(f"{API}/kyc", headers=v).json()
    assert {d["id"] for d in file_} >= set(ids.values())
    assert all(d["organisation_nom"] for d in file_)
    # Le producteur ne peut pas valider lui-même
    assert (
        client.post(
            f"{API}/kyc/{ids['telephone']}/valider", headers=h, json={"decision": "verifie"}
        ).status_code
        == 403
    )
    # Rejet sans motif refusé
    assert (
        client.post(
            f"{API}/kyc/{ids['telephone']}/valider", headers=v, json={"decision": "rejete"}
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"{API}/kyc/{ids['telephone']}/valider",
            headers=v,
            json={"decision": "rejete", "motif": "Illisible"},
        ).status_code
        == 200
    )
    assert client.get(f"{API}/moi", headers=h).json()["organisation"]["kyc_statut"] == "en_attente"
    r = client.post(f"{API}/kyc/{ids['piece_identite']}/valider", headers=v, json={"decision": "verifie"})
    assert r.status_code == 200 and r.json()["statut"] == "verifie"
    assert client.get(f"{API}/moi", headers=h).json()["organisation"]["kyc_statut"] == "verifie"
    statuts = {d["type"]: d["statut"] for d in client.get(f"{API}/organisations/{org}/kyc", headers=h).json()}
    assert statuts == {"piece_identite": "verifie", "attestation_coop": "en_attente", "telephone": "rejete"}
    # Désormais le lot peut être créé
    r = client.post(
        f"{API}/lots",
        headers=h,
        json={"filiere": "anacarde", "parcelles": [{"parcelle_id": p["id"], "quantite_kg": 50}]},
    )
    assert r.status_code == 201, r.text


def test_validateur_ne_valide_pas_sa_propre_organisation(client, admin):
    inscrire(client, "+22997000121", "laboratoire", "Labo Qualité")
    v = connecter(client, "+22997000121")
    org = client.get(f"{API}/moi", headers=v).json()["organisation"]["id"]
    r = client.post(
        f"{API}/organisations/{org}/kyc",
        headers=v,
        data={"type": "piece_identite"},
        files={"fichier": ("cni.png", image_png(), "image/png")},
    )
    assert r.status_code == 201
    r = client.post(f"{API}/kyc/{r.json()['id']}/valider", headers=v, json={"decision": "verifie"})
    assert r.status_code == 403
    # Personne ne dépose de pièce pour une autre organisation
    autre, autre_org = acteur(client, admin, "+22997000122", "producteur", "Autre", verifie=False)
    r = client.post(
        f"{API}/organisations/{org}/kyc",
        headers=autre,
        data={"type": "piece_identite"},
        files={"fichier": ("cni.png", image_png(), "image/png")},
    )
    assert r.status_code == 403


def test_pieces_kyc_confidentielles(client, admin):
    h, org = acteur(client, admin, "+22997000131", "producteur", "Confidentiel", verifie=False)
    r = client.post(
        f"{API}/organisations/{org}/kyc",
        headers=h,
        data={"type": "piece_identite"},
        files={"fichier": ("cni.png", image_png(), "image/png")},
    )
    fichier = r.json()["fichier_id"]
    assert client.get(f"{API}/fichiers/{fichier}", headers=h).status_code == 200
    assert client.get(f"{API}/fichiers/{fichier}", headers=admin).status_code == 200
    autre, _ = acteur(client, admin, "+22997000132", "producteur", "Curieux", verifie=False)
    assert client.get(f"{API}/fichiers/{fichier}", headers=autre).status_code == 403
    assert client.get(f"{API}/organisations/{org}/kyc", headers=autre).status_code == 403


def test_fichier_type_et_taille_controles(client, admin):
    h, _ = acteur(client, admin, "+22997000141", "producteur", "Fichiers", verifie=False)
    r = client.post(
        f"{API}/fichiers", headers=h, files={"fichier": ("x.exe", b"MZ...", "application/x-msdownload")}
    )
    assert r.status_code == 415
    r = client.post(f"{API}/fichiers", headers=h, files={"fichier": ("vide.png", b"", "image/png")})
    assert r.status_code == 422
    r = client.post(f"{API}/fichiers", headers=h, files={"fichier": ("ok.png", image_png(), "image/png")})
    assert r.status_code == 201 and len(r.json()["sha256"]) == 64


def test_adhesion_historique_et_changement_de_cooperative(client, admin):
    hp, prod = acteur(client, admin, "+22997000151", "producteur", "Sika", verifie=False)
    hc1, coop1 = acteur(client, admin, "+22997000152", "cooperative", "Coop A", verifie=False)
    hc2, coop2 = acteur(client, admin, "+22997000153", "cooperative", "Coop B", verifie=False)
    r = client.post(
        f"{API}/adhesions",
        headers=hc1,
        json={"producteur_org_id": prod, "cooperative_id": coop1, "date_debut": "2025-01-10"},
    )
    assert r.status_code == 201, r.text
    # Doublon refusé
    assert (
        client.post(
            f"{API}/adhesions", headers=hp, json={"producteur_org_id": prod, "cooperative_id": coop1}
        ).status_code
        == 409
    )
    # Producteur et coopérative doivent avoir le bon type
    assert (
        client.post(
            f"{API}/adhesions", headers=admin, json={"producteur_org_id": coop1, "cooperative_id": coop2}
        ).status_code
        == 422
    )
    # Une tierce coopérative ne peut pas rattacher le producteur à une autre
    assert (
        client.post(
            f"{API}/adhesions", headers=hc1, json={"producteur_org_id": prod, "cooperative_id": coop2}
        ).status_code
        == 403
    )
    # Le producteur change de coopérative : l'adhésion précédente est close, l'historique conservé
    assert (
        client.post(
            f"{API}/adhesions", headers=hp, json={"producteur_org_id": prod, "cooperative_id": coop2}
        ).status_code
        == 201
    )
    hist = client.get(f"{API}/organisations/{prod}/adhesions", headers=hp).json()
    assert [(a["cooperative_nom"], a["date_fin"] is None) for a in hist] == [
        ("Coop A", False),
        ("Coop B", True),
    ]
    # La coopérative B voit son adhérent et ses parcelles ; la A ne le voit plus
    p = parcelle(client, hp)
    assert client.get(f"{API}/parcelles/{p['id']}", headers=hc2).status_code == 200
    assert client.get(f"{API}/parcelles/{p['id']}", headers=hc1).status_code == 403
    en_cours = client.get(f"{API}/organisations/{coop2}/adhesions?en_cours=true", headers=hc2).json()
    assert len(en_cours) == 1 and en_cours[0]["producteur_nom"] == "Sika"
    # Fin d'adhésion
    r = client.post(f"{API}/adhesions/{en_cours[0]['id']}/fin", headers=hp)
    assert r.status_code == 200 and r.json()["date_fin"] is not None
    assert client.get(f"{API}/parcelles/{p['id']}", headers=hc2).status_code == 403


def test_signature_ecdsa_verifiable_avec_la_cle_du_did(client, admin):
    from app.db import FabriqueSession
    from app.modeles import DidDocument, Organisation
    from app.services.identite_numerique import signer

    _, org = acteur(client, admin, "+22997000161", "producteur", "Signataire", verifie=False)
    with FabriqueSession() as s:
        o = s.get(Organisation, org)
        message = {"lot": "TB-ACJ-2026-ABCDEF", "montant": 10}
        sig = signer(s, o, message)
        cle = s.query(DidDocument).filter_by(organisation_id=o.id).one().cle_publique
        assert verifier_signature(cle, message, sig)
        assert not verifier_signature(cle, {**message, "montant": 11}, sig)
        assert not verifier_signature(cle, message, "AAAA")
