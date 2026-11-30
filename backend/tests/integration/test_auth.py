"""Intégration : inscription, OTP (A1.7), sessions (A17.2), chiffrement au repos (A17.1)."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import text, update

from app.db import FabriqueSession
from app.modeles import Otp
from tests.integration.conftest import connecter, inscrire

TEL = "+22997000001"


def test_sante_postgis(client):
    r = client.get("/api/v1/sante")
    assert r.status_code == 200
    assert r.json()["postgis"]


def test_inscription_et_connexion(client):
    u = inscrire(client, "97 00 00 01", "producteur", "Koffi Agossou")
    assert u["telephone"] == TEL  # normalisé avec +229
    assert u["roles"] == ["producteur"]
    assert u["organisation"]["type_acteur"] == "producteur"
    entetes = connecter(client, TEL)
    moi = client.get("/api/v1/moi", headers=entetes).json()
    assert moi["nom"] == "Koffi Agossou"


def test_inscription_double_refusee(client):
    inscrire(client, TEL, "producteur")
    r = client.post(
        "/api/v1/auth/inscription", json={"telephone": TEL, "nom": "Autre", "type_acteur": "acheteur"}
    )
    assert r.status_code == 409
    assert r.json()["code"] == "telephone_existant"


def test_les_dix_types_d_acteurs(client):
    types = [
        "producteur",
        "cooperative",
        "transformateur",
        "transporteur",
        "exportateur",
        "laboratoire",
        "certificateur",
        "acheteur",
        "banque",
        "institution",
    ]
    for i, t in enumerate(types):
        u = inscrire(client, f"+2299710000{i}", t, f"Acteur {t}")
        assert u["organisation"]["type_acteur"] == t
    assert (
        client.post(
            "/api/v1/auth/inscription",
            json={"telephone": "+22997199999", "nom": "X", "type_acteur": "pirate"},
        ).status_code
        == 422
    )


def test_otp_numero_inconnu(client):
    assert client.post("/api/v1/auth/otp/demande", json={"telephone": "+22996999999"}).status_code == 404


def test_otp_format_et_simulation(client, admin):
    inscrire(client, TEL, "producteur")
    r = client.post("/api/v1/auth/otp/demande", json={"telephone": TEL}).json()
    assert r["simule"] is True
    assert len(r["code_demo"]) == 6 and r["code_demo"].isdigit()
    assert r["expire_dans_s"] == 300
    # Le SMS SIMULÉ est visible dans la console admin, numéro masqué
    sms = client.get("/api/v1/admin/sms-simules", headers=admin).json()
    assert any(r["code_demo"] in s["contenu"] for s in sms)
    assert all("****" in s["telephone"] for s in sms)


def test_otp_mauvais_code_puis_blocage_apres_5_essais(client):
    inscrire(client, TEL, "producteur")
    code = client.post("/api/v1/auth/otp/demande", json={"telephone": TEL}).json()["code_demo"]
    faux = "000000" if code != "000000" else "111111"
    for restant in (4, 3, 2, 1, 0):
        r = client.post("/api/v1/auth/otp/verifie", json={"telephone": TEL, "code": faux})
        assert r.status_code == 401
        assert r.json()["details"]["essais_restants"] == restant
    # Même le bon code est refusé après 5 essais
    assert client.post("/api/v1/auth/otp/verifie", json={"telephone": TEL, "code": code}).status_code == 401


def test_otp_expire_apres_5_minutes(client):
    inscrire(client, TEL, "producteur")
    code = client.post("/api/v1/auth/otp/demande", json={"telephone": TEL}).json()["code_demo"]
    with FabriqueSession() as s:
        s.execute(update(Otp).values(expire_le=datetime.now(UTC) - timedelta(seconds=1)))
        s.commit()
    r = client.post("/api/v1/auth/otp/verifie", json={"telephone": TEL, "code": code})
    assert r.status_code == 401 and r.json()["code"] == "otp_expire"


def test_otp_usage_unique(client):
    inscrire(client, TEL, "producteur")
    code = client.post("/api/v1/auth/otp/demande", json={"telephone": TEL}).json()["code_demo"]
    assert client.post("/api/v1/auth/otp/verifie", json={"telephone": TEL, "code": code}).status_code == 200
    assert client.post("/api/v1/auth/otp/verifie", json={"telephone": TEL, "code": code}).status_code == 401


def test_limitation_des_demandes_otp(client):
    inscrire(client, TEL, "producteur")
    for _ in range(3):
        assert client.post("/api/v1/auth/otp/demande", json={"telephone": TEL}).status_code == 200
    assert client.post("/api/v1/auth/otp/demande", json={"telephone": TEL}).status_code == 429


def test_deconnexion_revoque_le_jeton(client):
    inscrire(client, TEL, "producteur")
    entetes = connecter(client, TEL)
    assert client.post("/api/v1/auth/logout", headers=entetes).status_code == 204
    r = client.get("/api/v1/moi", headers=entetes)
    assert r.status_code == 401 and r.json()["code"] == "session_revoquee"


def test_refresh_rotation(client):
    inscrire(client, TEL, "producteur")
    code = client.post("/api/v1/auth/otp/demande", json={"telephone": TEL}).json()["code_demo"]
    jetons = client.post("/api/v1/auth/otp/verifie", json={"telephone": TEL, "code": code}).json()
    nouveaux = client.post("/api/v1/auth/refresh", json={"jeton_refresh": jetons["jeton_refresh"]})
    assert nouveaux.status_code == 200
    entetes = {"Authorization": f"Bearer {nouveaux.json()['jeton_acces']}"}
    assert client.get("/api/v1/moi", headers=entetes).status_code == 200
    # L'ancien refresh est révoqué après usage
    assert (
        client.post("/api/v1/auth/refresh", json={"jeton_refresh": jetons["jeton_refresh"]}).status_code
        == 401
    )


def test_sans_jeton_ou_jeton_invalide(client):
    assert client.get("/api/v1/moi").status_code == 401
    assert client.get("/api/v1/moi", headers={"Authorization": "Bearer abc"}).status_code == 401


def test_compte_desactive(client, admin):
    u = inscrire(client, TEL, "producteur")
    entetes = connecter(client, TEL)
    assert (
        client.put(f"/api/v1/admin/utilisateurs/{u['id']}/actif?actif=false", headers=admin).status_code
        == 200
    )
    assert client.get("/api/v1/moi", headers=entetes).status_code == 401


def test_telephone_chiffre_au_repos(client):
    inscrire(client, TEL, "producteur")
    with FabriqueSession() as s:
        ligne = s.execute(
            text("SELECT telephone_hash, telephone_chiffre FROM utilisateur WHERE nom = 'Test Acteur'")
        ).one()
        org = s.execute(
            text("SELECT telephone_chiffre FROM organisation WHERE type_acteur='producteur'")
        ).scalar()
    assert "97000001" not in ligne.telephone_hash
    assert "97000001" not in ligne.telephone_chiffre
    assert "97000001" not in org
