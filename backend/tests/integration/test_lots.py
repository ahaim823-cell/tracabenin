"""§4 Lots et événements chaînés : A4.1 à A4.8, A5.1, A5.7 (I), SPEC §5.1 et §5.3."""

import re
from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import text

from app.formules.chainage import H_0, chainer
from tests.integration.aides_p1 import API, acteur, lot, parcelle, producteur_avec_lot, recolte


def test_code_qr_et_etiquette(client, admin):
    h, _, _, l_ = producteur_avec_lot(client, admin)
    assert re.fullmatch(r"TB-ACJ-\d{4}-[2-9A-HJKMNP-Z]{6}", l_["code"])
    assert l_["url_scan"].endswith(f"/scan/{l_['code']}")
    r = client.get(f"{API}/lots/{l_['code']}/qr.png", headers=h)
    assert (
        r.status_code == 200
        and r.headers["content-type"] == "image/png"
        and r.content[:8] == b"\x89PNG\r\n\x1a\n"
    )
    r = client.get(f"{API}/lots/{l_['id']}/etiquette.pdf", headers=h)
    assert (
        r.status_code == 200 and r.headers["content-type"] == "application/pdf" and r.content[:5] == b"%PDF-"
    )
    # Le QR encode bien l'URL publique de scan
    from app.services.etiquettes import url_scan

    assert url_scan(l_["code"]) == l_["url_scan"]
    # Le code est insensible à la casse lors d'une recherche
    assert client.get(f"{API}/lots/{l_['code'].lower()}", headers=h).json()["id"] == l_["id"]


def test_lot_multi_parcelles_et_controle_des_recoltes(client, admin):
    h, _ = acteur(client, admin, "+22997000501", "producteur", "Multi")
    p1 = parcelle(client, h, lat=7.93, nom="P1")
    p2 = parcelle(client, h, lat=7.95, nom="P2")
    recolte(client, h, p1["id"], 300)
    recolte(client, h, p2["id"], 500)
    r = client.post(
        f"{API}/lots",
        headers=h,
        json={
            "filiere": "anacarde",
            "parcelles": [
                {"parcelle_id": p1["id"], "quantite_kg": 300},
                {"parcelle_id": p2["id"], "quantite_kg": 450},
            ],
        },
    )
    assert r.status_code == 201, r.text
    l_ = r.json()
    assert l_["quantite_kg_initiale"] == 750 and l_["statut"] == "cree" and l_["etape_courante"] == "recolte"
    origine = client.get(f"{API}/lots/{l_['code']}/origine", headers=h).json()
    assert {(o["parcelle"], o["quantite_kg"]) for o in origine["parcelles"]} == {("P1", 300), ("P2", 450)}
    # Il reste 50 kg récoltés sur P2 : 60 kg sont refusés (anti-fraude), 50 acceptés
    r = client.post(
        f"{API}/lots",
        headers=h,
        json={"filiere": "anacarde", "parcelles": [{"parcelle_id": p2["id"], "quantite_kg": 60}]},
    )
    assert r.status_code == 409 and r.json()["details"]["disponible_kg"] == 50
    assert lot(client, h, p2["id"], 50)["quantite_kg_initiale"] == 50
    # Mauvaise filière
    r = client.post(
        f"{API}/lots",
        headers=h,
        json={"filiere": "soja", "parcelles": [{"parcelle_id": p1["id"], "quantite_kg": 1}]},
    )
    assert r.status_code == 422 and r.json()["code"] == "filiere_differente"


def test_lot_sur_parcelle_d_un_autre_refuse(client, admin):
    _, _, p, _ = producteur_avec_lot(client, admin, kg=100)
    autre, _ = acteur(client, admin, "+22997000511", "producteur", "Voleur")
    r = client.post(
        f"{API}/lots",
        headers=autre,
        json={"filiere": "anacarde", "parcelles": [{"parcelle_id": p["id"], "quantite_kg": 1}]},
    )
    assert r.status_code == 403
    # Un acheteur ne crée pas de lot
    ach, _ = acteur(client, admin, "+22997000512", "acheteur", "Acheteur")
    assert (
        client.post(
            f"{API}/lots",
            headers=ach,
            json={"filiere": "anacarde", "parcelles": [{"parcelle_id": p["id"], "quantite_kg": 1}]},
        ).status_code
        == 403
    )


def test_lot_invisible_pour_un_tiers(client, admin):
    _, _, _, l_ = producteur_avec_lot(client, admin)
    autre, _ = acteur(client, admin, "+22997000521", "producteur", "Tiers")
    assert client.get(f"{API}/lots/{l_['code']}", headers=autre).status_code == 403
    assert client.get(f"{API}/lots/{l_['code']}/evenements", headers=autre).status_code == 403
    assert client.get(f"{API}/lots", headers=autre).json() == []
    assert len(client.get(f"{API}/lots", headers=admin).json()) == 1


def test_fusion_et_division(client, admin):
    h, _ = acteur(client, admin, "+22997000531", "producteur", "Fusion")
    p = parcelle(client, h)
    recolte(client, h, p["id"], 1000)
    a, b = lot(client, h, p["id"], 400), lot(client, h, p["id"], 350.5)
    r = client.post(f"{API}/lots/fusion", headers=h, json={"lots": [a["code"], b["code"]]})
    assert r.status_code == 201, r.text
    enfant = r.json()
    assert enfant["quantite_kg_initiale"] == 750.5
    assert client.get(f"{API}/lots/{a['code']}", headers=h).json()["statut"] == "fusionne"
    assert client.get(f"{API}/lots/{b['code']}", headers=h).json()["quantite_kg_courante"] == 0
    # Un lot fusionné ne peut plus être utilisé
    assert (
        client.post(f"{API}/lots/fusion", headers=h, json={"lots": [a["code"], enfant["code"]]}).status_code
        == 409
    )
    assert (
        client.post(f"{API}/lots/{a['code']}/evenements", headers=h, json={"type": "stockage"}).status_code
        == 409
    )
    # Division supérieure à la quantité : refusée
    r = client.post(f"{API}/lots/{enfant['code']}/division", headers=h, json={"quantites_kg": [500, 300]})
    assert r.status_code == 422 and "dépasse" in r.json()["message"]
    r = client.post(f"{API}/lots/{enfant['code']}/division", headers=h, json={"quantites_kg": [500, 240]})
    assert r.status_code == 201, r.text
    petits = r.json()
    assert [x["quantite_kg_initiale"] for x in petits] == [500, 240]
    assert client.get(f"{API}/lots/{enfant['code']}", headers=h).json()["statut"] == "divise"
    # Généalogie : l'origine parcellaire est héritée par les petits-enfants
    origine = client.get(f"{API}/lots/{petits[0]['code']}/origine", headers=h).json()
    assert origine["parents"] == [{"lot": enfant["code"], "type": "division", "quantite_kg": 500}]
    assert set(origine["ascendants"]) == {enfant["code"], a["code"], b["code"]}
    assert {o["parcelle"] for o in origine["parcelles"]} == {"Parcelle A"}
    assert set(client.get(f"{API}/lots/{a['code']}/origine", headers=h).json()["descendants"]) == {
        enfant["code"],
        petits[0]["code"],
        petits[1]["code"],
    }
    # Bilan du lot divisé : 750,5 entrés, 740 transmis → écart = 10,5 / 750,5
    bilan = client.get(f"{API}/lots/{enfant['code']}/bilan-matiere", headers=h).json()
    assert bilan["ecart"] == pytest.approx(10.5 / 750.5, abs=1e-6)
    # Le lot enfant chaîne le hash de ses parents
    evts = client.get(f"{API}/lots/{enfant['code']}/evenements", headers=h).json()
    assert evts[0]["type"] == "fusion"
    assert {x["lot"] for x in evts[0]["donnees"]["parents"]} == {a["code"], b["code"]}


def test_fusion_refusee_entre_filieres_ou_lot_d_autrui(client, admin):
    h, _, _, l1 = producteur_avec_lot(client, admin, kg=100)
    p_ana = parcelle(client, h, filiere="ananas", lat=6.66, lon=2.15)
    recolte(client, h, p_ana["id"], 100)
    l2 = lot(client, h, p_ana["id"], 100, filiere="ananas")
    assert (
        client.post(f"{API}/lots/fusion", headers=h, json={"lots": [l1["code"], l2["code"]]}).json()["code"]
        == "filieres_differentes"
    )
    h2, _, _, l3 = producteur_avec_lot(client, admin, tel="+22997000541", kg=100, lat=8.1)
    assert (
        client.post(f"{API}/lots/fusion", headers=h, json={"lots": [l1["code"], l3["code"]]}).status_code
        == 403
    )
    assert (
        client.post(f"{API}/lots/fusion", headers=h, json={"lots": [l1["code"], l1["code"]]}).status_code
        == 422
    )


def test_pesees_et_bilan_matiere_calcule_a_la_main(client, admin):
    h, _, _, l_ = producteur_avec_lot(client, admin, kg=1000)
    code = l_["code"]
    r = client.post(
        f"{API}/lots/{code}/evenements",
        headers=h,
        json={"type": "sechage", "quantite_entree_kg": 1000, "quantite_sortie_kg": 975},
    )
    assert r.status_code == 201
    r = client.post(
        f"{API}/lots/{code}/evenements",
        headers=h,
        json={"type": "pesee", "quantite_entree_kg": 975, "quantite_sortie_kg": 960},
    )
    assert r.status_code == 201
    bilan = client.get(f"{API}/lots/{code}/bilan-matiere", headers=h).json()
    # écart = (1000 − 960) / 1000 = 0,04 ; |0,04 − 0,05| = 0,01 ≤ 0,05 → pas d'anomalie
    assert bilan["ecart"] == pytest.approx(0.04)
    assert bilan["anomalie"] is False
    assert [(e["type"], e["perte_kg"]) for e in bilan["etapes"]] == [
        ("recolte", 0),
        ("sechage", 25),
        ("pesee", 15),
    ]
    assert client.get(f"{API}/lots/{code}", headers=h).json()["quantite_kg_courante"] == 960


def test_sorties_superieures_aux_entrees_toujours_signalees(client, admin):
    h, _, _, l_ = producteur_avec_lot(client, admin, kg=500)
    client.post(
        f"{API}/lots/{l_['code']}/evenements", headers=h, json={"type": "pesee", "quantite_sortie_kg": 560}
    )
    alertes = client.get(f"{API}/alertes?type=bilan_matiere", headers=h).json()
    assert len(alertes) == 1 and alertes[0]["details"]["ecart"] == pytest.approx(-0.12)


def test_perte_anormale_signalee_a_l_export(client, admin):
    h, _, _, l_ = producteur_avec_lot(client, admin, kg=1000)
    # 1000 → 800 kg à l'export : écart 0,20 ; |0,20 − 0,05| = 0,15 > 0,05
    r = client.post(
        f"{API}/lots/{l_['code']}/evenements", headers=h, json={"type": "export", "quantite_sortie_kg": 800}
    )
    assert r.status_code == 201
    assert client.get(f"{API}/lots/{l_['code']}", headers=h).json()["statut"] == "exporte"
    assert len(client.get(f"{API}/alertes?type=bilan_matiere", headers=h).json()) == 1


def test_ordre_des_etapes_controle_par_la_filiere(client, admin):
    h, _, _, l_ = producteur_avec_lot(client, admin, filiere="ananas", lat=6.66, lon=2.15)
    code = l_["code"]
    # L'ananas n'a pas d'étape de séchage
    r = client.post(f"{API}/lots/{code}/evenements", headers=h, json={"type": "sechage"})
    assert r.status_code == 422 and r.json()["code"] == "ordre_etape"
    for etape in ("collecte", "stockage", "stockage", "conditionnement"):
        assert (
            client.post(f"{API}/lots/{code}/evenements", headers=h, json={"type": etape}).status_code == 201
        ), etape
    r = client.post(f"{API}/lots/{code}/evenements", headers=h, json={"type": "collecte"})
    assert r.status_code == 422 and "ne peut pas suivre" in r.json()["message"]
    # Les opérations dédiées ne passent pas par cette route
    for t in ("transfert", "fusion", "livraison", "inconnu"):
        assert client.post(f"{API}/lots/{code}/evenements", headers=h, json={"type": t}).status_code == 422
    # Une inspection et une correction sont possibles à tout moment
    assert (
        client.post(
            f"{API}/lots/{code}/evenements",
            headers=h,
            json={"type": "inspection", "donnees": {"resultat": "conforme"}},
        ).status_code
        == 201
    )
    assert (
        client.post(
            f"{API}/lots/{code}/evenements", headers=h, json={"type": "correction", "donnees": {}}
        ).status_code
        == 422
    )
    r = client.post(
        f"{API}/lots/{code}/evenements",
        headers=h,
        json={"type": "correction", "donnees": {"corrige_sequence": 3, "motif": "poids mal saisi"}},
    )
    assert r.status_code == 201


def test_seul_le_detenteur_ajoute_des_evenements(client, admin):
    _, _, _, l_ = producteur_avec_lot(client, admin)
    autre, _ = acteur(client, admin, "+22997000551", "cooperative", "Coop Ext")
    assert (
        client.post(
            f"{API}/lots/{l_['code']}/evenements", headers=autre, json={"type": "stockage"}
        ).status_code
        == 403
    )


def test_chainage_hn_recalculable_et_integrite(client, admin):
    h, _, _, l_ = producteur_avec_lot(client, admin)
    code = l_["code"]
    for etape in ("collecte", "sechage", "stockage"):
        client.post(
            f"{API}/lots/{code}/evenements", headers=h, json={"type": etape, "lat": 7.93, "lon": 1.97}
        )
    evts = client.get(f"{API}/lots/{code}/evenements", headers=h).json()
    assert [e["sequence"] for e in evts] == [1, 2, 3, 4]
    assert evts[0]["hash_precedent"] == H_0
    for precedent, courant in zip(evts, evts[1:], strict=False):
        assert courant["hash_precedent"] == precedent["hash"]
    # Recalcul indépendant de H_n à partir du contenu publié
    assert chainer([e["contenu_hache"] for e in evts]) == [e["hash"] for e in evts]
    assert evts[-1]["hash"] == client.get(f"{API}/lots/{code}", headers=h).json()["hash_courant"]
    assert evts[1]["lieu"] == [7.93, 1.97]
    integ = client.get(f"{API}/lots/{code}/integrite", headers=h).json()
    assert integ["integre"] is True and integ["nb_evenements"] == 4


def test_evenements_immuables_en_base(client, admin):
    from app.db import moteur

    _, _, _, l_ = producteur_avec_lot(client, admin)
    with pytest.raises(Exception, match="immuable"), moteur.begin() as c:
        c.execute(text("UPDATE evenement SET quantite_sortie_kg = 1 WHERE sequence = 1"))
    with pytest.raises(Exception, match="immuable"), moteur.begin() as c:
        c.execute(text("DELETE FROM evenement"))
    # Les champs d'ancrage (P2) restent modifiables
    with moteur.begin() as c:
        c.execute(text("UPDATE evenement SET ancre = true, tx_hash = '0xabc' WHERE sequence = 1"))


def test_falsification_detectee_par_le_recalcul(client, admin):
    from app.db import moteur

    h, _, _, l_ = producteur_avec_lot(client, admin)
    client.post(f"{API}/lots/{l_['code']}/evenements", headers=h, json={"type": "collecte"})
    # Un attaquant qui contourne les triggers modifie la quantité stockée dans le contenu haché
    with moteur.begin() as c:
        c.execute(text("SET session_replication_role = replica"))
        c.execute(
            text(
                "UPDATE evenement SET contenu_hache = jsonb_set(contenu_hache, '{quantite_sortie_kg}', '5000') "
                "WHERE sequence = 1"
            )
        )
    integ = client.get(f"{API}/lots/{l_['code']}/integrite", headers=h).json()
    assert integ["integre"] is False and integ["premier_ecart_sequence"] == 1


def test_alerte_de_delai_entre_etapes(client, admin):
    h, _, _, l_ = producteur_avec_lot(client, admin)
    debut = datetime.now(UTC)
    client.post(
        f"{API}/lots/{l_['code']}/evenements",
        headers=h,
        json={"type": "collecte", "horodatage": debut.isoformat()},
    )
    # La collecte d'anacarde ne doit pas dépasser 72 h : séchage 100 h plus tard → alerte
    plus_tard = (debut + timedelta(hours=100)).isoformat()
    client.post(
        f"{API}/lots/{l_['code']}/evenements", headers=h, json={"type": "sechage", "horodatage": plus_tard}
    )
    alertes = client.get(f"{API}/alertes?type=delai", headers=h).json()
    assert len(alertes) == 1
    assert alertes[0]["details"]["etape"] == "collecte" and alertes[0]["details"]["duree_h"] == pytest.approx(
        100, abs=0.1
    )


def test_peremption_et_alerte_j_moins_7(client, admin):
    h, _, _, l_ = producteur_avec_lot(client, admin, filiere="ananas", lat=6.66, lon=2.15)
    peremption = date.fromisoformat(l_["date_peremption"])
    assert peremption == date.today() + timedelta(days=14)
    veille = (peremption - timedelta(days=8)).isoformat()
    j7 = (peremption - timedelta(days=7)).isoformat()
    assert client.post(f"{API}/alertes/verifier-peremptions?jour={veille}", headers=h).json()["crees"] == 0
    assert client.post(f"{API}/alertes/verifier-peremptions?jour={j7}", headers=h).json()["crees"] == 1
    assert client.post(f"{API}/alertes/verifier-peremptions?jour={j7}", headers=h).json()["crees"] == 0
    a = client.get(f"{API}/alertes?type=peremption", headers=h).json()[0]
    assert a["details"]["jours_restants"] == 7
    # Traiter l'alerte la retire des alertes ouvertes
    assert client.post(f"{API}/alertes/{a['id']}/traiter", headers=h).json()["statut"] == "traitee"
    assert client.get(f"{API}/alertes?type=peremption", headers=h).json() == []


def test_chronologie_des_evenements_controlee(client, admin):
    h, _, _, l_ = producteur_avec_lot(client, admin)
    hier = (datetime.now(UTC) - timedelta(days=1)).isoformat()
    r = client.post(
        f"{API}/lots/{l_['code']}/evenements", headers=h, json={"type": "collecte", "horodatage": hier}
    )
    assert r.status_code == 422 and r.json()["code"] == "chronologie"
    # Tolérance de quelques minutes entre les horloges des appareils
    proche = (datetime.now(UTC) - timedelta(minutes=2)).isoformat()
    assert (
        client.post(
            f"{API}/lots/{l_['code']}/evenements", headers=h, json={"type": "collecte", "horodatage": proche}
        ).status_code
        == 201
    )


def test_nfc_optionnel_et_pagination(client, admin):
    h, _ = acteur(client, admin, "+22997000561", "producteur", "Pages")
    p = parcelle(client, h)
    recolte(client, h, p["id"], 100)
    for i in range(3):
        lot(client, h, p["id"], 10, nfc_id=f"04:A2:{i}")
    r = client.get(f"{API}/lots?taille=2", headers=h)
    assert r.headers["X-Total"] == "3" and len(r.json()) == 2
    assert r.json()[0]["nfc_id"].startswith("04:A2")
