"""Intégration P7 : synchronisation hors ligne idempotente, USSD/SMS [SIMULÉ], clés d'API partenaires, import /
export CSV-Excel-GeoJSON, mes données (export, anonymisation), jumeau numérique, métriques Prometheus,
seed final, sauvegarde/restauration."""

import json
import uuid
from datetime import date

from sqlalchemy import func, select

from app.core.metriques import registre
from app.db import FabriqueSession
from app.modeles import (
    ActiviteCulturale,
    CleApi,
    Lot,
    Organisation,
    Recolte,
    SmsSimule,
    Transport,
    Utilisateur,
)
from app.pilotage.rapports import xlsx
from tests.integration.aides_p1 import acteur, parcelle, producteur_avec_lot
from tests.integration.conftest import connecter

API = "/api/v1"


def _nb_recoltes(parcelle_id: str) -> int:
    with FabriqueSession() as s:
        return s.scalar(
            select(func.count()).select_from(Recolte).where(Recolte.parcelle_id == uuid.UUID(parcelle_id))
        )


# --- Hors ligne : file de synchronisation idempotente (A3.6) ---------------------------------------------------


def test_synchronisation_hors_ligne_sans_doublon(client, admin):
    h, _ = acteur(client, admin, "+22997700001", "producteur", "Producteur hors ligne")
    p = parcelle(client, h)
    cle_recolte, cle_lot = str(uuid.uuid4()), str(uuid.uuid4())
    corps_recolte = {"date": "2026-11-25", "quantite_kg": 300, "canal": "hors_ligne"}
    corps_lot = {"filiere": "anacarde", "parcelles": [{"parcelle_id": p["id"], "quantite_kg": 290}]}

    # Première synchronisation : la récolte puis le lot saisis en mode avion
    r1 = client.post(
        f"{API}/parcelles/{p['id']}/recoltes",
        headers={**h, "Idempotency-Key": cle_recolte},
        json=corps_recolte,
    )
    l1 = client.post(f"{API}/lots", headers={**h, "Idempotency-Key": cle_lot}, json=corps_lot)
    assert (r1.status_code, l1.status_code) == (201, 201), (r1.text, l1.text)
    assert "idempotent-replay" not in r1.headers

    # La réponse s'est perdue : le téléphone rejoue toute la file → mêmes réponses, aucun doublon
    r2 = client.post(
        f"{API}/parcelles/{p['id']}/recoltes",
        headers={**h, "Idempotency-Key": cle_recolte},
        json=corps_recolte,
    )
    l2 = client.post(f"{API}/lots", headers={**h, "Idempotency-Key": cle_lot}, json=corps_lot)
    assert (r2.status_code, l2.status_code) == (201, 201)
    assert r2.headers["idempotent-replay"] == "true" and l2.headers["idempotent-replay"] == "true"
    assert r2.json() == r1.json() and l2.json()["code"] == l1.json()["code"]
    assert _nb_recoltes(p["id"]) == 1
    with FabriqueSession() as s:
        assert s.scalar(select(func.count()).select_from(Lot).where(Lot.code == l1.json()["code"])) == 1
        assert (
            s.scalar(
                select(ActiviteCulturale.canal).where(ActiviteCulturale.parcelle_id == uuid.UUID(p["id"]))
            )
            == "hors_ligne"
        )

    # Même clé, autre contenu → refus ; même clé par un autre utilisateur → refus
    autre_corps = {**corps_recolte, "quantite_kg": 999}
    r = client.post(
        f"{API}/parcelles/{p['id']}/recoltes", headers={**h, "Idempotency-Key": cle_recolte}, json=autre_corps
    )
    assert r.status_code == 422 and r.json()["code"] == "cle_idempotence_conflit"
    h2, _ = acteur(client, admin, "+22997700002", "producteur", "Autre producteur")
    r = client.post(
        f"{API}/parcelles/{p['id']}/recoltes",
        headers={**h2, "Idempotency-Key": cle_recolte},
        json=corps_recolte,
    )
    assert r.status_code == 409 and r.json()["code"] == "cle_idempotence_reutilisee"
    assert _nb_recoltes(p["id"]) == 1


def test_idempotence_un_echec_libere_la_cle(client, admin):
    """Un échec (ici : jeton absent, 401) n'est pas mémorisé : le rejeu après reconnexion aboutit."""
    h, _ = acteur(client, admin, "+22997700003", "producteur", "Producteur jeton expiré")
    p = parcelle(client, h)
    cle = str(uuid.uuid4())
    corps = {"date": "2026-11-25", "quantite_kg": 120, "canal": "hors_ligne"}
    r = client.post(f"{API}/parcelles/{p['id']}/recoltes", headers={"Idempotency-Key": cle}, json=corps)
    assert r.status_code == 401
    r = client.post(f"{API}/parcelles/{p['id']}/recoltes", headers={**h, "Idempotency-Key": cle}, json=corps)
    assert r.status_code == 201 and "idempotent-replay" not in r.headers
    assert _nb_recoltes(p["id"]) == 1
    r = client.post(
        f"{API}/parcelles/{p['id']}/recoltes", headers={**h, "Idempotency-Key": "court"}, json=corps
    )
    assert r.status_code == 422 and r.json()["code"] == "cle_idempotence_invalide"


# --- USSD / SMS [SIMULÉ] (A3.8) --------------------------------------------------------------------------------


def test_ussd_declaration_de_recolte_de_bout_en_bout(client, admin):
    h, _ = acteur(client, admin, "+22997700010", "producteur", "Producteur USSD")
    p = parcelle(client, h, nom="Champ du marigot")
    session_id = "ussd-test-1"

    def touche(texte):
        r = client.post(f"{API}/ussd/simulateur", headers=h, json={"session_id": session_id, "texte": texte})
        assert r.status_code == 200, r.text
        return r.json()

    assert touche("")["reponse"].startswith("CON TraçaBénin\n1. Déclarer une récolte")
    assert "1. Champ du marigot (Anacarde)" in touche("1")["reponse"]
    assert "Quantité récoltée (kg)" in touche("1*1")["reponse"]
    confirmation = touche("1*1*250")["reponse"]
    assert confirmation.startswith("CON Confirmer : 250 kg sur Champ du marigot")
    fin = touche("1*1*250*1")
    assert (
        fin["fin"] is True and fin["simule"] is True and fin["reponse"].startswith("END Récolte enregistrée")
    )
    # La passerelle renvoie la dernière touche : pas de seconde récolte pour la même session
    touche("1*1*250*1")
    assert _nb_recoltes(p["id"]) == 1
    with FabriqueSession() as s:
        a = s.scalar(select(ActiviteCulturale).where(ActiviteCulturale.parcelle_id == uuid.UUID(p["id"])))
        assert (a.canal, a.details["session_ussd"]) == ("ussd", session_id)
        sms = s.scalars(select(SmsSimule).order_by(SmsSimule.cree_le.desc())).first()
        assert "récolte de 250 kg enregistrée sur Champ du marigot" in sms.contenu

    # Saisies invalides, annulation, retour (0), autres menus
    assert touche("1*7")["reponse"].startswith("END Choix de parcelle invalide")
    assert touche("1*1*abc")["reponse"].startswith("END Quantité invalide")
    assert (
        client.post(
            f"{API}/ussd/simulateur", headers=h, json={"session_id": "ussd-2", "texte": "1*1*10*2"}
        ).json()["reponse"]
        == "END Déclaration annulée."
    )
    assert (
        client.post(f"{API}/ussd/simulateur", headers=h, json={"session_id": "ussd-3", "texte": "1*0"})
        .json()["reponse"]
        .startswith("CON TraçaBénin")
    )
    assert touche("3")["reponse"].startswith("END")
    assert touche("2")["reponse"] == "END Aucun lot pour le moment."
    assert _nb_recoltes(p["id"]) == 1


def test_sms_entrant_et_passerelle_fermee(client, admin):
    h, _ = acteur(client, admin, "+22997700011", "producteur", "Producteur SMS")
    p = parcelle(client, h, nom="Bas-fond")
    aide = client.post(f"{API}/sms/simulateur", headers=h, json={"texte": "aide"}).json()["reponse"]
    assert "1=Bas-fond" in aide
    r = client.post(f"{API}/sms/simulateur", headers=h, json={"texte": "RECOLTE 1 180,5"}).json()
    assert "récolte de 180.5 kg enregistrée sur Bas-fond" in r["reponse"]
    assert (
        client.post(f"{API}/sms/simulateur", headers=h, json={"texte": "RECOLTE 9 10"})
        .json()["reponse"]
        .endswith("Envoyez AIDE.")
    )
    assert _nb_recoltes(p["id"]) == 1
    # Sans secret configuré, l'entrée « passerelle opérateur » est fermée
    r = client.post(
        f"{API}/ussd/passerelle", json={"session_id": "x123", "texte": "", "telephone": "+22997700011"}
    )
    assert r.status_code == 503


def test_ussd_passerelle_avec_secret(client, admin, monkeypatch):
    from app.core.config import parametres

    acteur(client, admin, "+22997700012", "producteur", "Producteur passerelle")
    monkeypatch.setattr(parametres(), "ussd_secret_passerelle", "secret-de-test")
    corps = {"session_id": "op-1", "texte": "", "telephone": "+22997700012"}
    assert (
        client.post(f"{API}/ussd/passerelle", json=corps, headers={"X-Secret-Passerelle": "faux"}).status_code
        == 403
    )
    r = client.post(f"{API}/ussd/passerelle", json=corps, headers={"X-Secret-Passerelle": "secret-de-test"})
    assert r.status_code == 200 and r.text.startswith("CON TraçaBénin")
    inconnu = {**corps, "telephone": "+22997799999"}
    r = client.post(f"{API}/ussd/passerelle", json=inconnu, headers={"X-Secret-Passerelle": "secret-de-test"})
    assert r.text.startswith("END Numéro inconnu")


# --- API partenaires (A18.3) -----------------------------------------------------------------------------------


def test_cles_api_partenaires(client, admin):
    hp, _, _, le_lot = producteur_avec_lot(client, admin, tel="+22997700020")
    r = client.post(
        f"{API}/admin/cles-api", headers=admin, json={"nom": "Importateur Lyon", "portees": ["lots"]}
    )
    assert r.status_code == 201, r.text
    cle = r.json()["cle"]
    assert cle.startswith("tbk_") and r.json()["prefixe"] == cle[:12]
    with FabriqueSession() as s:
        stockee = s.scalar(select(CleApi))
        assert cle not in (stockee.empreinte, stockee.prefixe) and len(stockee.empreinte) == 64

    assert client.get(f"{API}/partenaires/v1/lots").status_code == 401
    assert client.get(f"{API}/partenaires/v1/lots", headers={"X-Cle-Api": "tbk_faux"}).status_code == 401
    r = client.get(f"{API}/partenaires/v1/lots", headers={"X-Cle-Api": cle})
    assert r.status_code == 200 and r.headers["X-Total"] == "1"
    vue = r.json()[0]
    assert vue["code"] == le_lot["code"] and vue["communes_origine"] == ["Savalou"]
    # Vue publique : ni prix, ni identité, ni téléphone
    assert not {"prix", "proprietaire", "detenteur", "telephone"} & set(vue)
    # Portée non accordée
    assert (
        client.get(
            f"{API}/partenaires/v1/lots/{le_lot['code']}/passeport", headers={"X-Cle-Api": cle}
        ).status_code
        == 403
    )
    # Une clé avec la portée « passeports » lit le passeport JSON-LD
    cle2 = client.post(
        f"{API}/admin/cles-api",
        headers=admin,
        json={"nom": "Douane UE", "portees": ["passeports", "statistiques"]},
    ).json()["cle"]
    r = client.get(f"{API}/partenaires/v1/lots/{le_lot['code']}/passeport", headers={"X-Cle-Api": cle2})
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/ld+json")
    assert (
        client.get(f"{API}/partenaires/v1/statistiques", headers={"X-Cle-Api": cle2}).json()[0]["commune"]
        == "Savalou"
    )
    # Seul l'admin gère les clés ; une clé révoquée ne passe plus ; le compteur d'appels est tenu
    assert client.post(f"{API}/admin/cles-api", headers=hp, json={"nom": "x"}).status_code == 403
    cles = client.get(f"{API}/admin/cles-api", headers=admin).json()
    premiere = next(c for c in cles if c["nom"] == "Importateur Lyon")
    # Seuls les appels acceptés sont comptés (l'appel refusé pour portée manquante ne l'est pas)
    assert premiere["nb_appels"] == 1 and "cle" not in premiere
    client.post(f"{API}/admin/cles-api/{premiere['id']}/revoquer", headers=admin)
    assert client.get(f"{API}/partenaires/v1/lots", headers={"X-Cle-Api": cle}).status_code == 401
    r = client.post(
        f"{API}/admin/cles-api", headers=admin, json={"nom": "Portée inconnue", "portees": ["tout"]}
    )
    assert r.status_code == 422


# --- Import / export (A18.4, A18.5) ----------------------------------------------------------------------------


def test_export_lots_csv_xlsx_et_parcelles_geojson(client, admin):
    hp, _, _, le_lot = producteur_avec_lot(client, admin, tel="+22997700030")
    producteur_avec_lot(client, admin, tel="+22997700031", lat=7.95, lon=1.99)  # un autre producteur
    r = client.get(f"{API}/export/lots.csv", headers=hp)
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    texte = r.content.decode("utf-8-sig").splitlines()
    assert (
        texte[0].startswith("code;filiere;quantite_initiale_kg") and len(texte) == 2
    )  # isolation : 1 seul lot
    assert texte[1].startswith(le_lot["code"] + ";anacarde;1000")
    r = client.get(f"{API}/export/lots.xlsx", headers=hp)
    from app.finition.tableurs import lire_xlsx

    lignes = lire_xlsx(r.content)
    assert [x["code"] for x in lignes] == [le_lot["code"]] and lignes[0]["quantite_initiale_kg"] == "1000.0"
    assert (
        len(client.get(f"{API}/export/lots.csv", headers=admin).content.decode("utf-8-sig").splitlines()) == 3
    )
    geo = client.get(f"{API}/export/parcelles.geojson", headers=hp).json()
    assert geo["type"] == "FeatureCollection" and len(geo["features"]) == 1
    assert geo["features"][0]["geometry"]["type"] == "Polygon"


def test_import_recoltes_csv_et_excel_tout_ou_rien(client, admin):
    h, _ = acteur(client, admin, "+22997700040", "producteur", "Producteur import")
    p1 = parcelle(client, h, nom="Nord")
    p2 = parcelle(client, h, nom="Sud", lat=7.94)
    modele = client.get(f"{API}/import/modele-recoltes.csv", headers=h).content.decode("utf-8-sig")
    assert modele.splitlines()[0] == "parcelle;date;quantite_kg" and "Nord" in modele

    # Une ligne fausse : rien n'est enregistré, chaque erreur est localisée
    mauvais = "parcelle;date;quantite_kg\nNord;2026-11-01;250\nInconnue;2026-11-02;100\nSud;31/02/2026;80\nSud;2026-11-03;-5\n"
    r = client.post(
        f"{API}/import/recoltes", headers=h, files={"fichier": ("r.csv", mauvais.encode(), "text/csv")}
    )
    assert r.status_code == 200
    assert r.json()["creees"] == 0 and [e["ligne"] for e in r.json()["erreurs"]] == [3, 4, 5]
    assert _nb_recoltes(p1["id"]) == 0

    # Simulation : contrôle sans écriture
    bon = 'parcelle,date,quantite_kg\nNord,2026-11-01,250\nSud,03/11/2026,"80,5"\n'
    r = client.post(
        f"{API}/import/recoltes?simulation=true",
        headers=h,
        files={"fichier": ("r.csv", bon.encode(), "text/csv")},
    )
    assert (r.json()["valides"], r.json()["creees"]) == (2, 0)
    r = client.post(
        f"{API}/import/recoltes", headers=h, files={"fichier": ("r.csv", bon.encode(), "text/csv")}
    )
    assert (r.json()["valides"], r.json()["creees"], r.json()["erreurs"]) == (2, 2, [])
    assert (_nb_recoltes(p1["id"]), _nb_recoltes(p2["id"])) == (1, 1)

    # Excel (dates au format numérique Excel : 46334 = 08/11/2026)
    classeur = xlsx(
        [("Récoltes", ["parcelle", "date", "quantite_kg"], [["Nord", 46334, 120], ["sud", "2026-11-09", 60]])]
    )
    r = client.post(
        f"{API}/import/recoltes",
        headers=h,
        files={"fichier": ("r.xlsx", classeur, "application/octet-stream")},
    )
    assert r.json()["creees"] == 2, r.json()
    with FabriqueSession() as s:
        dates = sorted(s.scalars(select(Recolte.date).where(Recolte.parcelle_id == uuid.UUID(p1["id"]))))
        assert dates == [date(2026, 11, 1), date(2026, 11, 8)]
        assert (
            s.scalar(
                select(func.count()).select_from(ActiviteCulturale).where(ActiviteCulturale.canal == "import")
            )
            == 4
        )

    # Parcelle d'un autre producteur : hors périmètre
    h2, _ = acteur(client, admin, "+22997700041", "producteur", "Voisin")
    r = client.post(
        f"{API}/import/recoltes", headers=h2, files={"fichier": ("r.csv", bon.encode(), "text/csv")}
    )
    assert r.json()["creees"] == 0 and len(r.json()["erreurs"]) == 2
    r = client.post(
        f"{API}/import/recoltes", headers=h, files={"fichier": ("r.pdf", b"%PDF", "application/pdf")}
    )
    assert r.status_code == 422 and r.json()["code"] == "fichier_illisible"
    r = client.post(
        f"{API}/import/recoltes", headers=h, files={"fichier": ("r.csv", b"nom;kg\nx;1\n", "text/csv")}
    )
    assert r.status_code == 422 and r.json()["code"] == "colonnes_manquantes"


# --- Mes données (A17.7) ---------------------------------------------------------------------------------------


def test_export_et_anonymisation_de_mes_donnees(client, admin):
    h, org_id, p, le_lot = producteur_avec_lot(client, admin, tel="+22997700050")
    r = client.get(f"{API}/moi/donnees", headers=h)
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    export = r.json()
    assert export["utilisateur"]["telephone"] == "+22997700050"
    assert export["organisation"]["lots"][0]["code"] == le_lot["code"]
    assert export["organisation"]["parcelles"][0]["nom"] == p["nom"]
    assert any(j["action"] == "lot_cree" for j in export["journal"])

    assert client.post(f"{API}/moi/suppression", headers=h, json={"confirmation": "oui"}).status_code == 422
    r = client.post(f"{API}/moi/suppression", headers=h, json={"confirmation": "SUPPRIMER"})
    assert r.status_code == 200 and r.json()["organisation_anonymisee"] is True
    # Session révoquée immédiatement, numéro inconnu ensuite
    assert client.get(f"{API}/moi", headers=h).status_code == 401
    assert client.post(f"{API}/auth/otp/demande", json={"telephone": "+22997700050"}).status_code == 404
    with FabriqueSession() as s:
        u = s.scalar(select(Utilisateur).where(Utilisateur.organisation_id == uuid.UUID(org_id)))
        assert (u.nom, u.actif, u.anonymise_le is not None) == ("Compte supprimé", False, True)
        assert s.get(Organisation, uuid.UUID(org_id)).nom.startswith("Producteur anonymisé")
        # Traçabilité conservée : le lot existe toujours, sans donnée personnelle
        assert s.scalar(select(Lot).where(Lot.code == le_lot["code"])) is not None
    # Le numéro peut servir à une nouvelle inscription
    r = client.post(
        f"{API}/auth/inscription",
        json={
            "telephone": "+22997700050",
            "nom": "Nouveau",
            "type_acteur": "producteur",
            "commune": "Savalou",
        },
    )
    assert r.status_code == 201, r.text


def test_le_dernier_admin_ne_peut_pas_se_supprimer(client, admin):
    r = client.post(f"{API}/moi/suppression", headers=admin, json={"confirmation": "SUPPRIMER"})
    assert r.status_code == 409 and r.json()["code"] == "dernier_admin"


# --- Jumeau numérique, métriques, seed final -------------------------------------------------------------------


def test_metriques_prometheus(client, admin, monkeypatch):
    registre.reinitialiser()
    client.get(f"{API}/sante")
    client.get(f"{API}/lots/inconnu", headers=admin)
    r = client.get("/metriques")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/plain; version=0.0.4")
    texte = r.text
    assert 'tracabenin_http_requetes_total{methode="GET",route="/api/v1/sante",statut="200"} 1' in texte
    # Gabarit de route, pas l'URL réelle (nombre de séries borné)
    assert 'route="/api/v1/lots/{identifiant}",statut="404"} 1' in texte
    assert 'tracabenin_http_duree_secondes_bucket{methode="GET",route="/api/v1/sante",le="+Inf"} 1' in texte
    assert "# TYPE tracabenin_lots_total gauge" in texte and "tracabenin_utilisateurs_actifs 1" in texte
    from app.core.config import parametres

    monkeypatch.setattr(parametres(), "metriques_jeton", "jeton-prometheus")
    assert client.get("/metriques").status_code == 401
    assert client.get("/metriques", headers={"Authorization": "Bearer jeton-prometheus"}).status_code == 200


def test_seed_final_campagne_2025_et_jumeau(client):
    from datetime import UTC, datetime

    from app.modeles import Alerte
    from app.scripts.seed import seeder

    with FabriqueSession() as s:
        # Instant fixé : les camions partent de stocks de soja récoltés en octobre 2026, encore dans le délai
        resultat = seeder(
            s, nb_producteurs=25, fraudes=False, maintenant=datetime(2026, 12, 3, 12, tzinfo=UTC)
        )
        s.commit()
    assert resultat["transports_en_cours"] >= 2
    with FabriqueSession() as s:
        # Données propres : ni la campagne 2025 ni les départs ne déclenchent d'alerte (délai de stockage, doublon…)
        assert s.scalar(select(func.count()).select_from(Alerte)) == 0
    with FabriqueSession() as s:
        lots_2025 = s.scalar(select(func.count()).select_from(Lot).where(Lot.code.like("TB-%-2025-%")))
        lots_2026 = s.scalar(select(func.count()).select_from(Lot).where(Lot.code.like("TB-%-2026-%")))
        # ≈ 1,5 lot 2025 par parcelle ordinaire : le seed complet (400 parcelles) dépasse 1 000 lots
        assert 48 <= lots_2025 <= 96 and resultat["lots"] == lots_2025 + lots_2026
        assert (
            s.scalar(select(func.count()).select_from(Transport).where(Transport.statut == "en_cours"))
            == resultat["transports_en_cours"]
        )
    h = connecter(client, "+22990000000")
    j = client.get(f"{API}/jumeau/flux", headers=h).json()
    assert j["en_transit"] == resultat["transports_en_cours"] and j["interpolation_simulee"] is True
    en_route = [t for t in j["transports"] if t["statut"] == "en_cours"]
    assert all(0 < t["progression"] < 1 and len(t["itineraire"]) == 2 for t in en_route)
    assert {t["destination"] for t in en_route} == {"Port autonome de Cotonou"}
    assert j["flux"] and all(f["kg"] > 0 for f in j["flux"])
    # Un producteur ne voit pas les transports des autres
    hp = connecter(client, "+22997000001")
    assert all(
        t["lot"] != en_route[0]["lot"]
        for t in client.get(f"{API}/jumeau/flux", headers=hp).json()["transports"]
    )


def test_journal_json_structure(client):
    import logging

    from app.core.logs import FormatJSON

    # Gestionnaire explicite (la suite complète tourne avec -p no:logging : pas de fixture caplog)
    recus: list[logging.LogRecord] = []

    class Collecteur(logging.Handler):
        def emit(self, record):
            recus.append(record)

    journal = logging.getLogger("tracabenin.http")
    collecteur = Collecteur()
    journal.addHandler(collecteur)
    try:
        client.get(f"{API}/sante")
    finally:
        journal.removeHandler(collecteur)
    ligne = json.loads(FormatJSON().format(recus[-1]))
    assert ligne["http"]["route"] == "/api/v1/sante" and ligne["http"]["statut"] == 200
    assert isinstance(ligne["http"]["duree_ms"], float)


def test_csv_et_xlsx_aller_retour():
    from app.finition.tableurs import ecrire_csv, lire_csv, lire_xlsx

    contenu = ecrire_csv(["parcelle", "date", "quantite_kg"], [["Zè ; Dassa", "2026-11-01", 12.5]])
    assert lire_csv(contenu) == [{"parcelle": "Zè ; Dassa", "date": "2026-11-01", "quantite_kg": "12.5"}]
    assert lire_xlsx(xlsx([("F", ["a", "b"], [["é", 3]])])) == [{"a": "é", "b": "3"}]


def test_sauvegarde_et_restauration(client, admin, tmp_path):
    """A17.6 : pg_dump de la base de test, restauration dans une base neuve, comptes identiques."""
    from app.scripts import sauvegarde

    producteur_avec_lot(client, admin, tel="+22997700060")
    fichier = sauvegarde.sauvegarder(tmp_path / "test.dump")
    assert fichier.stat().st_size > 1000
    resultat = sauvegarde.verifier(fichier)
    assert resultat["identique"], resultat
    assert resultat["restauree"]["lot"] == 1 and resultat["restauree"]["evenement"] >= 1
    # Une base existante n'est jamais écrasée
    import pytest
    from sqlalchemy.engine import make_url

    from app.core.config import parametres

    with pytest.raises(FileExistsError):
        sauvegarde.restaurer(fichier, make_url(parametres().database_url).database)


def test_statistiques_publiques_de_la_vitrine(client, admin):
    """Refonte : la vitrine n'affiche que des comptes lus en base, et sait si ce sont des données de démonstration."""
    r = client.get(f"{API}/public/statistiques")
    assert r.status_code == 200
    assert r.json() == {
        "producteurs": 0,
        "parcelles": 0,
        "lots": 0,
        "filieres": r.json()["filieres"],
        "donnees_demo": False,
    }
    assert r.json()["filieres"] >= 4
    producteur_avec_lot(client, admin, tel="+22997700070")
    r = client.get(f"{API}/public/statistiques").json()
    assert (r["producteurs"], r["parcelles"], r["lots"]) == (1, 1, 1)
