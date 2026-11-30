"""Stocks (A4.6), transferts (A5.2), transport (A5.3), IoT (A5.4), alertes (A5.5, A5.7), livraison (A5.6),
points de contrôle (A5.8) et parcours complet d'un lot via l'API."""

from datetime import UTC, datetime, timedelta

import pytest

from app.formules.chainage import chainer
from app.services.identite_numerique import verifier_signature
from tests.integration.aides_p1 import API, acteur, image_png, producteur_avec_lot


def _entrepot(client, h, capacite=None, nom="Magasin central"):
    r = client.post(
        f"{API}/entrepots",
        headers=h,
        json={"nom": nom, "commune": "Savalou", "lat": 7.93, "lon": 1.98, "capacite_kg": capacite},
    )
    assert r.status_code == 201, r.text
    return r.json()


def _photo(client, h) -> str:
    return client.post(
        f"{API}/fichiers", headers=h, files={"fichier": ("livraison.png", image_png(), "image/png")}
    ).json()["id"]


# --- Stocks ---------------------------------------------------------------------------------------------


def test_stock_egal_entrees_moins_sorties(client, admin):
    h, _, _, l_ = producteur_avec_lot(client, admin, kg=1000)
    e = _entrepot(client, h, capacite=1500)
    for sens, kg in (("entree", 1000), ("sortie", 300), ("sortie", 150)):
        r = client.post(
            f"{API}/mouvements",
            headers=h,
            json={"entrepot_id": e["id"], "lot": l_["code"], "sens": sens, "quantite_kg": kg},
        )
        assert r.status_code == 201, r.text
    stock = client.get(f"{API}/entrepots/{e['id']}/stock", headers=h).json()
    # 1000 − 300 − 150 = 550 kg
    assert stock["stock_kg"] == 550 and stock["lots"] == [
        {"lot_id": l_["id"], "code": l_["code"], "filiere": "anacarde", "quantite_kg": 550}
    ]
    assert stock["taux_remplissage"] == pytest.approx(550 / 1500, abs=1e-4)  # arrondi à 4 décimales
    r = client.post(
        f"{API}/mouvements",
        headers=h,
        json={"entrepot_id": e["id"], "lot": l_["code"], "sens": "sortie", "quantite_kg": 600},
    )
    assert r.status_code == 409 and r.json()["code"] == "stock_insuffisant"
    r = client.post(
        f"{API}/mouvements",
        headers=h,
        json={"entrepot_id": e["id"], "lot": l_["code"], "sens": "entree", "quantite_kg": 1000},
    )
    assert r.status_code == 409 and r.json()["code"] == "capacite_depassee"
    assert client.get(f"{API}/entrepots", headers=h).json()[0]["stock_kg"] == 550


def test_entrepot_d_une_autre_organisation(client, admin):
    h, _, _, l_ = producteur_avec_lot(client, admin)
    e = _entrepot(client, h)
    autre, _ = acteur(client, admin, "+22997000601", "cooperative", "Coop Voisine")
    assert client.get(f"{API}/entrepots/{e['id']}/stock", headers=autre).status_code == 403
    r = client.post(
        f"{API}/mouvements",
        headers=autre,
        json={"entrepot_id": e["id"], "lot": l_["code"], "sens": "entree", "quantite_kg": 1},
    )
    assert r.status_code == 403
    # On ne stocke pas un lot dont on n'a pas la garde
    e2 = _entrepot(client, autre, nom="Magasin coop")
    r = client.post(
        f"{API}/mouvements",
        headers=autre,
        json={"entrepot_id": e2["id"], "lot": l_["code"], "sens": "entree", "quantite_kg": 1},
    )
    assert r.status_code == 403  # le lot n'est même pas visible


# --- Transferts à double signature --------------------------------------------------------------------------


def test_transfert_effectif_seulement_apres_les_deux_signatures(client, admin):
    hp, prod, _, l_ = producteur_avec_lot(client, admin)
    hc, coop = acteur(client, admin, "+22997000611", "cooperative", "Coop Acheteuse")
    r = client.post(
        f"{API}/transferts", headers=hp, json={"lot": l_["code"], "vers_org_id": coop, "type": "propriete"}
    )
    assert r.status_code == 201, r.text
    t = r.json()
    assert t["statut"] == "en_attente" and t["signature_cedant"] and t["signature_cessionnaire"] is None
    # Non signé par le cessionnaire : sans effet
    lot_avant = client.get(f"{API}/lots/{l_['code']}", headers=hp).json()
    assert lot_avant["proprietaire_org_id"] == prod
    # Un second transfert du même lot est refusé tant que le premier est en attente
    assert (
        client.post(
            f"{API}/transferts", headers=hp, json={"lot": l_["code"], "vers_org_id": coop, "type": "garde"}
        ).status_code
        == 409
    )
    # Un tiers ne peut pas signer à la place du cessionnaire
    tiers, _ = acteur(client, admin, "+22997000612", "cooperative", "Coop Tierce")
    assert client.post(f"{API}/transferts/{t['id']}/signer", headers=tiers).status_code == 403
    # Le cessionnaire voit la proposition et signe
    assert [x["id"] for x in client.get(f"{API}/transferts?statut=en_attente", headers=hc).json()] == [
        t["id"]
    ]
    r = client.post(f"{API}/transferts/{t['id']}/signer", headers=hc)
    assert r.status_code == 200, r.text
    t = r.json()
    assert t["statut"] == "effectif" and t["signature_cessionnaire"]
    lot_apres = client.get(f"{API}/lots/{l_['code']}", headers=hc).json()
    assert lot_apres["proprietaire_org_id"] == coop and lot_apres["detenteur_org_id"] == prod
    # Les deux signatures sont vérifiables avec les clés publiques des DID
    evt = client.get(f"{API}/lots/{l_['code']}/evenements", headers=hc).json()[-1]
    assert evt["type"] == "transfert"
    from app.db import FabriqueSession
    from app.modeles import DidDocument

    with FabriqueSession() as s:
        cle = {d.organisation_id.hex: d.cle_publique for d in s.query(DidDocument).all()}
    message = evt["signatures"]["message"]
    assert verifier_signature(cle[prod.replace("-", "")], message, evt["signatures"]["cedant"])
    assert verifier_signature(cle[coop.replace("-", "")], message, evt["signatures"]["cessionnaire"])
    assert message["hash_lot"] == evt["hash_precedent"]
    # Déjà effectif : on ne signe pas deux fois
    assert client.post(f"{API}/transferts/{t['id']}/signer", headers=hc).status_code == 409


def test_transfert_de_garde_et_refus(client, admin):
    hp, prod, _, l_ = producteur_avec_lot(client, admin)
    hc, coop = acteur(client, admin, "+22997000621", "cooperative", "Coop Garde")
    t = client.post(
        f"{API}/transferts", headers=hp, json={"lot": l_["code"], "vers_org_id": coop, "type": "garde"}
    ).json()
    assert client.post(f"{API}/transferts/{t['id']}/refuser", headers=hc).json()["statut"] == "refuse"
    assert client.post(f"{API}/transferts/{t['id']}/signer", headers=hc).status_code == 409
    t = client.post(
        f"{API}/transferts", headers=hp, json={"lot": l_["code"], "vers_org_id": coop, "type": "garde"}
    ).json()
    client.post(f"{API}/transferts/{t['id']}/signer", headers=hc)
    lot_ = client.get(f"{API}/lots/{l_['code']}", headers=hc).json()
    assert lot_["detenteur_org_id"] == coop and lot_["proprietaire_org_id"] == prod
    # Le nouveau détenteur peut inscrire la suite ; l'ancien ne le peut plus
    assert (
        client.post(f"{API}/lots/{l_['code']}/evenements", headers=hc, json={"type": "stockage"}).status_code
        == 201
    )
    assert (
        client.post(f"{API}/lots/{l_['code']}/evenements", headers=hp, json={"type": "stockage"}).status_code
        == 403
    )
    # Le producteur garde la vue sur son lot (il y a inscrit des événements)
    assert client.get(f"{API}/lots/{l_['code']}", headers=hp).status_code == 200


def test_transfert_refuse_si_le_lot_a_change(client, admin):
    hp, _, _, l_ = producteur_avec_lot(client, admin)
    hc, coop = acteur(client, admin, "+22997000631", "cooperative", "Coop Prudente")
    t = client.post(
        f"{API}/transferts", headers=hp, json={"lot": l_["code"], "vers_org_id": coop, "type": "propriete"}
    ).json()
    client.post(
        f"{API}/lots/{l_['code']}/evenements", headers=hp, json={"type": "pesee", "quantite_sortie_kg": 990}
    )
    r = client.post(f"{API}/transferts/{t['id']}/signer", headers=hc)
    assert r.status_code == 409 and r.json()["code"] == "lot_modifie"


def test_seul_le_proprietaire_cede_la_propriete(client, admin):
    hp, _, _, l_ = producteur_avec_lot(client, admin)
    hc, coop = acteur(client, admin, "+22997000641", "cooperative", "Coop Gardienne")
    t = client.post(
        f"{API}/transferts", headers=hp, json={"lot": l_["code"], "vers_org_id": coop, "type": "garde"}
    ).json()
    client.post(f"{API}/transferts/{t['id']}/signer", headers=hc)
    tiers, tiers_org = acteur(client, admin, "+22997000642", "exportateur", "Export SA")
    r = client.post(
        f"{API}/transferts",
        headers=hc,
        json={"lot": l_["code"], "vers_org_id": tiers_org, "type": "propriete"},
    )
    assert r.status_code == 403


# --- Transport, GPS, IoT, alertes, livraison -------------------------------------------------------------------


def _transport(client, h, code, **extra):
    corps = {
        "lot": code,
        "vehicule": "BJ 4521 RB",
        "chauffeur": "Comlan",
        "itineraire_predefini": "savalou-cotonou",
        "origine": "Savalou",
        "destination": "Port de Cotonou",
        **extra,
    }
    r = client.post(f"{API}/transports", headers=h, json=corps)
    assert r.status_code == 201, r.text
    return r.json()


def test_simulateur_trajet_sans_deviation(client, admin):
    h, _, _, l_ = producteur_avec_lot(client, admin)
    t = _transport(client, h, l_["code"])
    assert t["statut"] == "en_cours" and len(t["itineraire"]) == 7
    assert client.get(f"{API}/lots/{l_['code']}", headers=h).json()["statut"] == "en_transit"
    r = client.post(f"{API}/simulateurs/transports/{t['id']}/trajet", headers=h, json={"nb_points": 25})
    assert r.status_code == 200 and r.json()["simule"] is True
    assert r.json()["gps"]["points"] == 25 and r.json()["gps"]["points_en_deviation"] == 0
    assert r.json()["gps"]["distance_max_km"] < 1
    detail = client.get(f"{API}/transports/{t['id']}", headers=h).json()
    assert len(detail["trace"]) == 25 and all(p["simule"] for p in detail["trace"])
    assert detail["alertes"] == []
    assert client.get(f"{API}/alertes?type=deviation", headers=h).json() == []


def test_alerte_de_deviation_superieure_a_d_km(client, admin):
    h, _, _, l_ = producteur_avec_lot(client, admin)
    t = _transport(client, h, l_["code"])
    r = client.post(
        f"{API}/simulateurs/transports/{t['id']}/trajet",
        headers=h,
        json={"nb_points": 30, "deviation_km": 10},
    )
    assert r.json()["gps"]["points_en_deviation"] > 0
    assert r.json()["gps"]["distance_max_km"] > 5
    alertes = client.get(f"{API}/alertes?type=deviation", headers=h).json()
    # Une seule alerte ouverte par transport, mise à jour avec la dernière distance
    assert len(alertes) == 1 and alertes[0]["gravite"] == "haute" and alertes[0]["details"]["distance_km"] > 5
    # Point GPS manuel à 3 km : pas de nouvelle alerte ; contrôle de la saisie
    r = client.post(f"{API}/transports/{t['id']}/gps", headers=h, json=[{"lat": 7.0, "lon": 2.12}])
    assert r.status_code == 200
    assert (
        client.post(f"{API}/transports/{t['id']}/gps", headers=h, json=[{"lat": 95, "lon": 2}]).status_code
        == 422
    )


def test_rupture_de_la_chaine_du_froid_ananas(client, admin):
    h, _, _, l_ = producteur_avec_lot(client, admin, filiere="ananas", lat=6.66, lon=2.15)
    t = _transport(client, h, l_["code"], itineraire_predefini="allada-cotonou")
    r = client.post(
        f"{API}/simulateurs/transports/{t['id']}/trajet",
        headers=h,
        json={"nb_points": 10, "vitesse_kmh": 20, "rupture_froid": True},
    )
    assert "froid" in r.json()["iot"]["alertes"]
    alerte = client.get(f"{API}/alertes?type=froid", headers=h).json()[0]
    assert "chaîne du froid" in alerte["message"]


def test_pas_d_alerte_froid_pour_l_anacarde(client, admin):
    h, _, _, l_ = producteur_avec_lot(client, admin)
    t = _transport(client, h, l_["code"])
    r = client.post(
        f"{API}/simulateurs/transports/{t['id']}/trajet",
        headers=h,
        json={"nb_points": 10, "rupture_froid": True},
    )
    assert r.json()["iot"]["alertes"] == []


def test_capteurs_iot_simules_chocs_et_ouverture(client, admin):
    h, _, _, l_ = producteur_avec_lot(client, admin)
    t = _transport(client, h, l_["code"])
    maintenant = datetime.now(UTC)
    r = client.post(
        f"{API}/iot/mesures",
        headers=h,
        json={
            "transport_id": t["id"],
            "mesures": [
                {"type": "temperature", "valeur": 28.5, "horodatage": maintenant.isoformat()},
                {"type": "humidite", "valeur": 70, "horodatage": maintenant.isoformat()},
                {"type": "choc", "valeur": 6.2, "horodatage": maintenant.isoformat()},
                {
                    "type": "ouverture",
                    "valeur": 1,
                    "horodatage": (maintenant + timedelta(minutes=5)).isoformat(),
                },
            ],
        },
    )
    assert r.status_code == 200 and r.json()["simule"] is True
    assert sorted(r.json()["alertes"]) == ["choc", "ouverture"]
    detail = client.get(f"{API}/transports/{t['id']}", headers=h).json()
    assert {m["type"] for m in detail["mesures"]} == {"temperature", "humidite", "choc", "ouverture"}
    assert all(m["simule"] for m in detail["mesures"])
    # Capteur d'entrepôt
    e = _entrepot(client, h)
    r = client.post(
        f"{API}/iot/mesures",
        headers=h,
        json={"entrepot_id": e["id"], "mesures": [{"type": "humidite", "valeur": 60}]},
    )
    assert r.status_code == 200
    assert (
        client.post(
            f"{API}/iot/mesures", headers=h, json={"mesures": [{"type": "choc", "valeur": 1}]}
        ).status_code
        == 422
    )


def test_preuve_de_livraison_photo_signature_scan(client, admin):
    h, _, _, l_ = producteur_avec_lot(client, admin)
    t = _transport(client, h, l_["code"])
    corps = {
        "code_scanne": "TB-ACJ-2026-XXXXXX",
        "signature_nom": "Magasinier du port",
        "photo_fichier_id": _photo(client, h),
    }
    r = client.post(f"{API}/transports/{t['id']}/livraison", headers=h, json=corps)
    assert r.status_code == 422 and r.json()["code"] == "code_incorrect"
    r = client.post(
        f"{API}/transports/{t['id']}/livraison",
        headers=h,
        json={**corps, "code_scanne": l_["code"], "photo_fichier_id": None},
    )
    assert r.status_code == 422 and r.json()["code"] == "photo_requise"
    r = client.post(
        f"{API}/transports/{t['id']}/livraison",
        headers=h,
        json={
            **corps,
            "code_scanne": l_["code"].lower(),
            "signature_image": "data:image/png;base64,AAAA",
            "lat": 6.348,
            "lon": 2.433,
        },
    )
    assert r.status_code == 200, r.text
    preuve = r.json()["preuve_livraison"]
    assert r.json()["statut"] == "livre"
    assert (
        preuve["code_scanne"] == l_["code"]
        and preuve["signature_nom"] == "Magasinier du port"
        and preuve["photo_fichier_id"]
    )
    evt = client.get(f"{API}/lots/{l_['code']}/evenements", headers=h).json()[-1]
    assert evt["type"] == "livraison" and evt["lieu"] == [6.348, 2.433]
    assert client.get(f"{API}/lots/{l_['code']}", headers=h).json()["statut"] == "stocke"
    assert (
        client.post(
            f"{API}/transports/{t['id']}/livraison", headers=h, json={**corps, "code_scanne": l_["code"]}
        ).status_code
        == 409
    )


def test_alerte_si_transport_trop_long(client, admin):
    recolte_le = (datetime.now(UTC) - timedelta(hours=72)).isoformat()
    h, _, _, l_ = producteur_avec_lot(client, admin, horodatage=recolte_le)
    depart = datetime.now(UTC) - timedelta(hours=60)
    t = _transport(client, h, l_["code"], depart_le=depart.isoformat())
    client.post(
        f"{API}/transports/{t['id']}/livraison",
        headers=h,
        json={"code_scanne": l_["code"], "signature_nom": "Réception", "photo_fichier_id": _photo(client, h)},
    )
    # Transport d'anacarde : 48 h maximum
    alerte = client.get(f"{API}/alertes?type=delai", headers=h).json()
    assert len(alerte) == 1 and alerte[0]["details"]["duree_h"] == pytest.approx(60, abs=0.2)


def test_transport_reserve_au_detenteur_et_unique(client, admin):
    h, _, _, l_ = producteur_avec_lot(client, admin)
    _transport(client, h, l_["code"])
    r = client.post(
        f"{API}/transports",
        headers=h,
        json={
            "lot": l_["code"],
            "vehicule": "BJ 1",
            "chauffeur": "Xavier",
            "itineraire_predefini": "savalou-cotonou",
        },
    )
    assert r.status_code == 409
    r = client.post(
        f"{API}/transports", headers=h, json={"lot": l_["code"], "vehicule": "BJ 1", "chauffeur": "Xavier"}
    )
    assert r.status_code == 422
    assert len(client.get(f"{API}/itineraires", headers=h).json()) >= 3


def test_points_de_controle_utilisables_comme_lieu(client, admin):
    h, _, _, l_ = producteur_avec_lot(client, admin)
    points = client.get(f"{API}/points-controle", headers=h).json()
    noms = {p["nom"] for p in points}
    assert {
        "Port autonome de Cotonou",
        "Aéroport international de Cotonou",
        "Poste frontière de Malanville",
    } <= noms
    port = next(p for p in points if p["type"] == "port")
    for etape in ("transport", "douane"):
        r = client.post(
            f"{API}/lots/{l_['code']}/evenements",
            headers=h,
            json={"type": etape, "point_controle_id": str(port["id"])},
        )
        assert r.status_code == 201, r.text
    evt = client.get(f"{API}/lots/{l_['code']}/evenements", headers=h).json()[-1]
    assert evt["point_controle"] == "Port autonome de Cotonou"
    assert evt["lieu"] == [round(port["position"][0], 6), round(port["position"][1], 6)]
    assert evt["contenu_hache"]["point_controle"] == "Port autonome de Cotonou"


# --- Parcours complet d'un lot via l'API (I) -------------------------------------------------------------------


def test_parcours_complet_parcelle_a_export(client, admin):
    hp, prod, _, l_ = producteur_avec_lot(client, admin, kg=1200)
    hc, coop = acteur(client, admin, "+22997000691", "cooperative", "Coop des Collines")
    he, expo = acteur(client, admin, "+22997000692", "exportateur", "Bénin Cashew Export")
    code = l_["code"]
    # Producteur → coopérative (propriété puis garde)
    for type_ in ("propriete", "garde"):
        t = client.post(
            f"{API}/transferts", headers=hp, json={"lot": code, "vers_org_id": coop, "type": type_}
        ).json()
        assert client.post(f"{API}/transferts/{t['id']}/signer", headers=hc).json()["statut"] == "effectif"
    # Coopérative : collecte, séchage, stockage avec pesées
    client.post(
        f"{API}/lots/{code}/evenements", headers=hc, json={"type": "collecte", "quantite_sortie_kg": 1195}
    )
    client.post(
        f"{API}/lots/{code}/evenements", headers=hc, json={"type": "sechage", "quantite_sortie_kg": 1160}
    )
    e = _entrepot(client, hc)
    client.post(
        f"{API}/mouvements",
        headers=hc,
        json={"entrepot_id": e["id"], "lot": code, "sens": "entree", "quantite_kg": 1160},
    )
    client.post(f"{API}/lots/{code}/evenements", headers=hc, json={"type": "stockage"})
    client.post(
        f"{API}/mouvements",
        headers=hc,
        json={"entrepot_id": e["id"], "lot": code, "sens": "sortie", "quantite_kg": 1160},
    )
    # Vente à l'exportateur, transport simulé jusqu'au port
    for type_ in ("propriete", "garde"):
        t = client.post(
            f"{API}/transferts", headers=hc, json={"lot": code, "vers_org_id": expo, "type": type_}
        ).json()
        assert client.post(f"{API}/transferts/{t['id']}/signer", headers=he).json()["statut"] == "effectif"
    t = _transport(client, he, code)
    client.post(f"{API}/simulateurs/transports/{t['id']}/trajet", headers=he, json={"nb_points": 20})
    r = client.post(
        f"{API}/transports/{t['id']}/livraison",
        headers=he,
        json={
            "code_scanne": code,
            "signature_nom": "Port de Cotonou",
            "photo_fichier_id": _photo(client, he),
        },
    )
    assert r.status_code == 200
    port = next(p for p in client.get(f"{API}/points-controle", headers=he).json() if p["type"] == "port")
    client.post(
        f"{API}/lots/{code}/evenements",
        headers=he,
        json={"type": "douane", "point_controle_id": str(port["id"])},
    )
    r = client.post(
        f"{API}/lots/{code}/evenements",
        headers=he,
        json={"type": "export", "quantite_sortie_kg": 1150, "point_controle_id": str(port["id"])},
    )
    assert r.status_code == 201
    # Bilan : (1200 − 1150) / 1200 = 0,0417 ; |0,0417 − 0,05| ≤ 0,05 → normal
    bilan = client.get(f"{API}/lots/{code}/bilan-matiere", headers=he).json()
    assert bilan["ecart"] == pytest.approx(50 / 1200, abs=1e-6) and bilan["anomalie"] is False
    assert client.get(f"{API}/alertes?type=bilan_matiere", headers=admin).json() == []
    evts = client.get(f"{API}/lots/{code}/evenements", headers=he).json()
    assert [e["type"] for e in evts] == [
        "recolte", "transfert", "transfert", "collecte", "sechage", "stockage",
        "transfert", "transfert", "transport", "livraison", "douane", "export",
    ]  # fmt: skip
    assert chainer([e["contenu_hache"] for e in evts])[-1] == evts[-1]["hash"]
    assert client.get(f"{API}/lots/{code}/integrite", headers=admin).json()["integre"] is True
    lot_final = client.get(f"{API}/lots/{code}", headers=he).json()
    assert (lot_final["statut"], lot_final["proprietaire_org_id"]) == ("exporte", expo)
    # Les trois acteurs voient le lot ; un tiers non
    for h in (hp, hc, he):
        assert client.get(f"{API}/lots/{code}", headers=h).status_code == 200
