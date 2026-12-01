"""API IA (§7) : analyse qualité par photo, maladies des feuilles, NDVI, prévisions, météo, conseils, chatbot, scores."""

from pathlib import Path

import pytest
from sqlalchemy import select

from app.db import FabriqueSession
from app.modeles import AnalyseQualite, Evenement, JournalActivite, Lot, NdviMesure, Parametre
from tests.integration.aides_p1 import acteur, image_png, producteur_avec_lot
from tests.integration.conftest import connecter

API = "/api/v1"
DONNEES = Path(__file__).resolve().parents[1] / "donnees"
MODELES = Path(__file__).resolve().parents[2] / "app" / "ia" / "modeles"
modeles_presents = pytest.mark.skipif(
    not (MODELES / "anacarde_amandes.onnx").exists(), reason="modèles de vision non entraînés (ia/scripts)"
)


def _photo(nom: str, type_mime: str = "image/png"):
    return {"photo": (nom, (DONNEES / nom).read_bytes(), type_mime)}


@modeles_presents
def test_photo_de_noix_grade_et_lot_mis_a_jour(client, admin):
    h, org, _, lot = producteur_avec_lot(client, admin)
    r = client.post(
        f"{API}/ia/qualite",
        headers=h,
        files=_photo("amande_240.png"),
        data={"filiere": "anacarde", "lot": lot["code"], "humidite": "7.5"},
    )
    assert r.status_code == 201, r.text
    res = r.json()
    assert res["grade"] in ("A", "B", "C")
    assert abs(sum(res["probabilites"].values()) - 1) < 1e-3
    assert set(res["probabilites"]) == {"240", "Blackcashew", "Rawcashew", "SW", "Split", "White"}
    # Humidité saisie : pas d'estimation ; défauts toujours estimés par l'image (A7.a2-a3)
    assert res["mesures"]["humidite"] == 7.5 and "humidite" not in res["estimations"]
    assert res["estimations"]["defauts"]
    assert res["modele_demo"] is False
    with FabriqueSession() as s:
        lot_db = s.scalar(select(Lot).where(Lot.code == lot["code"]))
        assert lot_db.grade == res["grade"]  # A7.a4 : grade attribué automatiquement
        inspection = s.scalar(
            select(Evenement).where(Evenement.lot_id == lot_db.id, Evenement.type == "inspection")
        )
        assert inspection.donnees["methode"] == "analyse_image"
        a = s.get(AnalyseQualite, res["id"])
        assert a.organisation_id is not None and a.grade == res["grade"]
        assert s.scalar(select(JournalActivite).where(JournalActivite.action == "ia.qualite")) is not None
    # Le score qualité du lot suit le barème A=1, B=0,6, C=0,2
    q = client.get(f"{API}/ia/scores/qualite_lot/{lot['code']}", headers=h).json()
    assert q["valeur"] == {"A": 1.0, "B": 0.6, "C": 0.2}[res["grade"]] and q["source"] == "analyse d'image"
    # Historique de l'organisation
    assert client.get(f"{API}/ia/qualite", headers=h).json()[0]["id"] == res["id"]


@modeles_presents
def test_autres_filieres_demo_et_feuilles(client, admin):
    h, _ = acteur(client, admin, "+22997100002", "producteur", "Producteur Soja")
    r = client.post(f"{API}/ia/qualite", headers=h, files={"photo": ("s.png", image_png((215, 190, 130)), "image/png")},
                    data={"filiere": "soja"})  # fmt: skip
    assert r.status_code == 201, r.text
    res = r.json()
    assert res["modele_demo"] is True and res["demo"] is True
    assert set(res["probabilites"]) == {"soja_sain", "soja_casse", "soja_impuretes"}
    assert "humidite" in res["estimations"]  # capteur SIMULÉ + régression [DÉMO]
    r = client.post(f"{API}/ia/feuilles", headers=h, files=_photo("feuille_anthracnose.jpg", "image/jpeg"))
    assert r.status_code == 200, r.text
    f = r.json()
    assert f["classe"] in f["probabilites"] and f["avertissement"]
    assert set(f["probabilites"]) == {"anthracnose", "gumosis", "healthy", "leaf miner", "red rust"}
    modeles = client.get(f"{API}/ia/modeles", headers=h).json()["modeles"]
    assert {m["nom"] for m in modeles if m["disponible"]} == {
        "anacarde_amandes",
        "anacarde_feuilles",
        "autres_filieres_demo",
    }


def test_qualite_controles(client, admin):
    h, _, _, lot = producteur_avec_lot(client, admin)
    # Filière incohérente avec le lot, fichier non image, lot d'une autre organisation
    r = client.post(f"{API}/ia/qualite", headers=h, files={"photo": ("a.png", image_png(), "image/png")},
                    data={"filiere": "soja", "lot": lot["code"]})  # fmt: skip
    assert r.status_code == 422 and r.json()["code"] == "filiere_differente"
    r = client.post(f"{API}/ia/qualite", headers=h, files={"photo": ("a.pdf", b"%PDF-1.4", "application/pdf")},
                    data={"filiere": "anacarde"})  # fmt: skip
    assert r.status_code == 415
    autre, _ = acteur(client, admin, "+22997100003", "producteur", "Autre")
    r = client.post(f"{API}/ia/qualite", headers=autre, files={"photo": ("a.png", image_png(), "image/png")},
                    data={"filiere": "anacarde", "lot": lot["code"]})  # fmt: skip
    assert r.status_code == 403
    assert client.post(f"{API}/ia/qualite", files={"photo": ("a.png", image_png(), "image/png")},
                       data={"filiere": "anacarde"}).status_code == 401  # fmt: skip


def test_ndvi_eudr_stress_et_conseils(client, admin):
    h, _, p, _ = producteur_avec_lot(client, admin)
    r = client.get(f"{API}/parcelles/{p['id']}/ndvi", headers=h)
    assert r.status_code == 200, r.text
    n = r.json()
    assert n["simule"] is True and n["statut_eudr"] == "conforme" and n["stress_hydrique"] is False
    assert len(n["serie"]) == 41
    # La valeur stockée est bien (NIR − Rouge) / (NIR + Rouge)
    m = n["serie"][-1]
    assert m["ndvi"] == pytest.approx((m["nir"] - m["rouge"]) / (m["nir"] + m["rouge"]), abs=1e-4)
    # Scénario SIMULÉ « déboisement » : non conforme EUDR + alerte ; « stress » : alerte de stress (A7.b2-b3)
    with FabriqueSession() as s:
        s.merge(Parametre(cle="scenarios_ndvi", valeur={p["id"]: "deforestation"}, description="test"))
        s.query(NdviMesure).delete()
        s.commit()
    n = client.get(f"{API}/parcelles/{p['id']}/ndvi", headers=h).json()
    assert n["statut_eudr"] == "non_conforme" and n["ndvi_2020"] > 0.6 > 0.4 > n["ndvi_actuel"]
    alertes = client.get(f"{API}/alertes?taille=50", headers=h).json()
    assert any(a["type"] == "deforestation" for a in alertes)
    c = client.get(f"{API}/ia/conseils?parcelle_id={p['id']}", headers=h).json()
    assert "TOUS-EUDR" in [x["regle"] for x in c["conseils"]]
    with FabriqueSession() as s:
        s.merge(Parametre(cle="scenarios_ndvi", valeur={p["id"]: "stress"}, description="test"))
        s.query(NdviMesure).delete()
        s.commit()
    n = client.get(f"{API}/parcelles/{p['id']}/ndvi", headers=h).json()
    assert n["stress_hydrique"] is True and n["baisse_30j"] > 0.2
    assert any(
        a["type"] == "stress_hydrique" for a in client.get(f"{API}/alertes?taille=50", headers=h).json()
    )
    # Une autre organisation ne voit pas la parcelle
    autre, _ = acteur(client, admin, "+22997100004", "producteur", "Autre")
    assert client.get(f"{API}/parcelles/{p['id']}/ndvi", headers=autre).status_code == 403


def test_previsions_meteo(client, admin):
    h = connecter(client, "+22990000000")
    r = client.get(f"{API}/ia/previsions?filiere=karite&type=prix", headers=h)
    assert r.status_code == 200, r.text
    p = r.json()
    assert p["demo"] is True and len(p["prevision"]["valeurs"]) == 12
    assert p["test"]["mape_pct"] < 15  # mesuré sur 12 mois jamais vus
    # A7.d2 : le mois conseillé est celui du prix prévu maximal
    i = p["prevision"]["valeurs"].index(max(p["prevision"]["valeurs"]))
    assert p["recommandation_vente"]["mois"] == p["prevision"]["mois"][i]
    # Deuxième appel : servi depuis la table prevision (même résultat)
    assert client.get(f"{API}/ia/previsions?filiere=karite&type=prix", headers=h).json() == p
    rdt = client.get(f"{API}/ia/previsions?filiere=karite&type=rendement", headers=h).json()
    assert len(rdt["prevision"]["valeurs"]) == 3 and rdt["test"]["mape_pct"] >= 0
    m = client.get(f"{API}/ia/meteo?commune=Natitingou", headers=h).json()
    assert m["simule"] is True and len(m["previsions_7j"]) == 7
    assert client.get(f"{API}/ia/meteo?commune=Paris", headers=h).status_code == 404
    assert client.get(f"{API}/ia/previsions?filiere=karite").status_code == 401


def test_chatbot_public_et_assistant_acheteur(client, admin):
    r = client.post(f"{API}/ia/chat", json={"question": "Comment vérifier un produit ?", "langue": "fr"})
    assert (
        r.status_code == 200 and r.json()["id"] == "verifier_produit" and r.json()["conversation_id"] is None
    )
    r = client.post(
        f"{API}/ia/chat", json={"question": "Báwo ni mo ṣe lè forúkọ sílẹ̀?", "langue": "yo"}
    ).json()
    assert r["id"] == "inscription" and r["langue"] == "yo" and r["traduction_a_valider"] is True
    # Assistant acheteur : réponse construite à partir des données du lot
    h, _, _, lot = producteur_avec_lot(client, admin)
    r = client.post(
        f"{API}/ia/chat", json={"question": f"D'où vient le produit {lot['code'].lower()} ?"}
    ).json()
    assert r["type"] == "lot" and r["code"] == lot["code"]
    assert "1000 kg" in r["reponse"] and r["lien"] == f"/scan/{lot['code']}"
    assert (
        client.post(f"{API}/ia/chat", json={"question": "TB-ACJ-2026-ZZZZZZ"}).json()["type"] == "lot_inconnu"
    )
    # Utilisateur connecté : conversation enregistrée et poursuivie
    r1 = client.post(f"{API}/ia/chat", headers=h, json={"question": "Bonjour"}).json()
    r2 = client.post(
        f"{API}/ia/chat", headers=h, json={"question": "prix", "conversation_id": r1["conversation_id"]}
    ).json()
    assert r1["conversation_id"] and r2["conversation_id"] == r1["conversation_id"]


def test_scores_conformite_et_credit(client, admin):
    h, org_id, _, _ = producteur_avec_lot(client, admin)
    c = client.get(f"{API}/ia/scores/conformite/{org_id}", headers=h).json()
    assert [t["nom"] for t in c["termes"]] == [
        "documents",
        "tracabilite",
        "qualite",
        "environnement",
        "livraison",
    ]
    # C = Σ w_i·s_i, recalculé ici à partir des termes affichés
    assert c["valeur"] == pytest.approx(sum(t["poids"] * t["s"] for t in c["termes"]), abs=1e-3)
    termes = {t["nom"]: t for t in c["termes"]}
    assert termes["tracabilite"]["s"] == 1.0  # la récolte est rattachée à un lot
    assert termes["livraison"]["s"] == 0.5 and "non mesuré" in termes["livraison"]["note"]
    credit = client.get(f"{API}/ia/scores/credit/{org_id}", headers=h).json()
    assert 0 <= credit["valeur"] <= 1 and credit["demo"] is True
    assert len(credit["variables_influentes"]) == 7
    contributions = [abs(v["contribution"]) for v in credit["variables_influentes"]]
    assert contributions == sorted(contributions, reverse=True)
    # Crédit : invisible pour une autre organisation, même un financeur, tant qu'il n'y a pas de consentement (P5)
    banque = connecter(client, "+22990000000")  # l'admin voit tout
    assert client.get(f"{API}/ia/scores/credit/{org_id}", headers=banque).status_code == 200
    autre, _ = acteur(client, admin, "+22997100005", "banque", "Banque")
    assert client.get(f"{API}/ia/scores/credit/{org_id}", headers=autre).status_code == 403
    # Risque d'un lot sans anomalie : 0
    lots = client.get(f"{API}/lots", headers=h).json()
    code = (lots["lots"] if isinstance(lots, dict) else lots)[0]["code"]
    assert client.get(f"{API}/ia/scores/risque/{code}", headers=h).json()["valeur"] == 0.0
