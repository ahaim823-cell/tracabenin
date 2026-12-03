"""Intégration P6 : tableaux de bord par rôle, KPI, carte thermique, comparaisons, rapports PDF/Excel et planifiés,
canaux de notification (Web Push vers un service push local, SMS / e-mail / WhatsApp simulés), 5 règles
d'alerte, messagerie, diffusions ciblées, événements, forum, formation et attestations, mode agent de terrain,
litiges, consentements, filière cacao par configuration, badges et label."""

import io
import json
import threading
import uuid
import zipfile
from datetime import UTC, date, datetime, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer

from cryptography.hazmat.primitives.asymmetric import ec
from sqlalchemy import select

from app.db import FabriqueSession
from app.modeles import (
    Alerte,
    AnalyseLabo,
    Certification,
    Consentement,
    JournalActivite,
    Lot,
    NonConformite,
    PrixReference,
    SmsSimule,
    Transfert,
    Transport,
    Utilisateur,
)
from app.pilotage import alertes_metier, formation_contenu, webpush
from tests.integration.aides_p1 import acteur, lot, parcelle, producteur_avec_lot, recolte
from tests.integration.conftest import connecter

API = "/api/v1"


def notifications(client, h) -> list[dict]:
    return client.get(f"{API}/notifications", headers=h).json()["notifications"]


def coop_avec_membre(client, admin, tel_prod="+22997400001", tel_coop="+22997400002"):
    hp, prod = acteur(client, admin, tel_prod, "producteur", "Membre Test")
    hc, coop = acteur(client, admin, tel_coop, "cooperative", "Coop Test")
    r = client.post(f"{API}/adhesions", headers=hp, json={"producteur_org_id": prod, "cooperative_id": coop})
    assert r.status_code == 201, r.text
    return hp, prod, hc, coop


# --- Tableaux de bord (A12.1-A12.4) -------------------------------------------------------------------------


def test_tableau_producteur_quatre_indicateurs_et_isolation(client, admin):
    h, org, _, lt = producteur_avec_lot(client, admin)
    d = client.get(f"{API}/tableaux/producteur", headers=h).json()
    assert set(d["indicateurs"]) == {"mes_lots", "mes_revenus", "ma_conformite", "mes_alertes"}
    assert d["indicateurs"]["mes_lots"]["cree"] == {"nombre": 1, "kg": 1000.0}
    assert d["indicateurs"]["mes_revenus"]["contrats_payes"] == 0
    assert 0 <= d["indicateurs"]["ma_conformite"]["score"] <= 1
    assert set(d["kpi"]) >= {
        "taux_conformite",
        "taux_rejet",
        "temps_moyen_transit_h",
        "part_valeur_producteur",
    }
    assert any(b["code"] == "premier_lot" for b in d["gamification"]["badges_obtenus"])
    assert "producteur" in client.get(f"{API}/tableaux", headers=h).json()["tableaux"]
    # Isolation : un autre producteur ne voit pas ce tableau ; l'institution est réservée
    h2, _ = acteur(client, admin, "+22997400009", "producteur", "Autre")
    assert (
        client.get(f"{API}/tableaux/producteur", headers=h2, params={"organisation_id": org}).status_code
        == 403
    )
    assert client.get(f"{API}/tableaux/institution", headers=h).status_code == 403
    assert (
        client.get(f"{API}/tableaux/producteur", headers=admin, params={"organisation_id": org}).status_code
        == 200
    )


def test_tableau_cooperative(client, admin):
    hp, prod, hc, coop = coop_avec_membre(client, admin)
    p = parcelle(client, hp)
    recolte(client, hp, p["id"], 500)
    lot(client, hp, p["id"], 500)
    d = client.get(f"{API}/tableaux/cooperative", headers=hc).json()
    i = d["indicateurs"]
    assert set(i) == {"membres", "volumes_collectes", "qualite", "paiements", "stocks"}
    assert i["membres"]["producteurs_adherents"] == 1 and i["membres"]["parcelles"] == 1
    assert i["volumes_collectes"] == [{"filiere": "anacarde", "lots": 1, "kg": 500.0}]
    # Le gestionnaire de la coopérative voit aussi le tableau d'un adhérent ; le producteur ne voit pas la coop
    assert (
        client.get(f"{API}/tableaux/producteur", headers=hc, params={"organisation_id": prod}).status_code
        == 200
    )
    assert (
        client.get(f"{API}/tableaux/cooperative", headers=hp, params={"organisation_id": coop}).status_code
        == 403
    )


def test_tableau_exportateur(client, admin):
    he, _ = acteur(client, admin, "+22997400011", "exportateur", "Export Test")
    d = client.get(f"{API}/tableaux/exportateur", headers=he).json()
    assert set(d["indicateurs"]) == {"lots_prets_export", "documents_manquants", "delais", "risques"}
    assert d["marche"] == "UE"
    # Mauvais type d'organisation
    h, *_ = producteur_avec_lot(client, admin)
    assert client.get(f"{API}/tableaux/exportateur", headers=h).status_code == 422


def test_tableau_institution_et_carte_thermique(client, admin):
    hp, _ = acteur(client, admin, "+22997400021", "producteur", "P Savalou")
    p = parcelle(client, hp)
    recolte(client, hp, p["id"], 700)
    hi, _ = acteur(client, admin, "+22997400022", "institution", "Ministère Test")
    # P7 : une institution arrive d'abord sur son propre tableau (affiché par défaut)
    assert client.get(f"{API}/tableaux", headers=hi).json()["tableaux"][0] == "institution"
    d = client.get(f"{API}/tableaux/institution", headers=hi).json()
    i = d["indicateurs"]
    assert set(i) >= {
        "volumes_par_filiere",
        "volumes_par_commune",
        "carte_production",
        "conformite",
        "fraude",
    }
    assert i["volumes_par_filiere"] == [{"filiere": "anacarde", "kg": 700.0}]
    assert i["statistiques"]["parcelles"] == 1
    carte = client.get(f"{API}/tableaux/carte-thermique", headers=hp).json()["communes"]
    assert len(carte) == 1 and carte[0]["kg"] == 700.0 and carte[0]["intensite"] == 1.0
    assert 7.9 < carte[0]["position"][0] < 8.0


def test_kpi_extraits_de_la_base_calcules_a_la_main(client, admin):
    h, org, _, lt = producteur_avec_lot(client, admin)
    h2, org2 = acteur(client, admin, "+22997400031", "producteur", "Voisin")
    with FabriqueSession() as s:
        lot_db = s.scalar(select(Lot).where(Lot.code == lt["code"]))
        # 1 lot évalué, analyse non conforme → taux de conformité 0
        s.add(AnalyseLabo(lot_id=lot_db.id, laboratoire_org_id=lot_db.proprietaire_org_id, type="aflatoxines",
                          resultat=9, limite=4, unite="µg/kg", conforme=False, reference_limite="UE 2023/915"))  # fmt: skip
        # Transferts : 3 effectifs, 1 refusé, 1 en attente → taux de rejet 1/4
        for statut in ("effectif", "effectif", "effectif", "refuse", "en_attente"):
            s.add(Transfert(lot_id=lot_db.id, de_org_id=uuid.UUID(org), vers_org_id=uuid.UUID(org2), type="garde",
                            message_signe={}, statut=statut))  # fmt: skip
        # Transports livrés : 10 h et 20 h → 15 h
        t0 = datetime(2026, 11, 1, 6, tzinfo=UTC)
        for heures in (10, 20):
            s.add(Transport(lot_id=lot_db.id, transporteur_org_id=uuid.UUID(org2), vehicule="AB", chauffeur="C",
                            statut="livre", depart_le=t0, arrivee_le=t0 + timedelta(hours=heures)))  # fmt: skip
        s.commit()
    k = client.get(f"{API}/kpi", headers=h).json()
    assert k["taux_conformite"] == 0.0 and k["lots_evalues"] == 1
    assert k["taux_rejet"] == 0.25 and k["transferts_conclus"] == 4
    assert k["temps_moyen_transit_h"] == 15.0 and k["transports_livres"] == 2
    assert k["part_valeur_producteur"] is None  # aucun prix producteur/FOB dans la chaîne


def test_comparaisons_inter_saisons_regions_filieres(client, admin):
    hp, _ = acteur(client, admin, "+22997400041", "producteur", "Comparé")
    p1 = parcelle(client, hp)
    recolte(client, hp, p1["id"], 400, jour="2025-03-10")
    recolte(client, hp, p1["id"], 600, jour="2026-03-10")
    p2 = parcelle(client, hp, filiere="soja", lat=8.1, lon=2.1)
    recolte(client, hp, p2["id"], 300, jour="2026-09-10")
    saisons = client.get(f"{API}/tableaux/comparaisons", headers=hp, params={"dimension": "saison"}).json()[
        "lignes"
    ]
    assert [(x["groupe"], x["volume_kg"]) for x in saisons] == [("2025", 400.0), ("2026", 900.0)]
    assert saisons[1]["variation_volume"] == 1.25  # (900 − 400) / 400
    filieres = client.get(f"{API}/tableaux/comparaisons", headers=hp, params={"dimension": "filiere"}).json()
    assert {x["groupe"]: x["volume_kg"] for x in filieres["lignes"]} == {"anacarde": 1000.0, "soja": 300.0}
    a = next(x for x in filieres["lignes"] if x["groupe"] == "anacarde")
    # Rendement = Σ récoltes / superficie exacte de la parcelle (et non la superficie arrondie affichée)
    from app.modeles import Parcelle

    with FabriqueSession() as s:
        ha_exacte = s.get(Parcelle, uuid.UUID(p1["id"])).superficie_ha
    assert a["rendement_kg_ha"] == round(1000 / ha_exacte, 1)
    regions = client.get(f"{API}/tableaux/comparaisons", headers=hp, params={"dimension": "region"}).json()
    assert sum(x["volume_kg"] for x in regions["lignes"]) == 1300.0


# --- Rapports (A12.7) --------------------------------------------------------------------------------------


def test_rapports_pdf_excel_et_planifie(client, admin):
    h, *_ = producteur_avec_lot(client, admin)
    pdf = client.get(f"{API}/rapports/producteur.pdf", headers=h)
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    xl = client.get(f"{API}/rapports/producteur.xlsx", headers=h)
    assert xl.status_code == 200
    with zipfile.ZipFile(io.BytesIO(xl.content)) as z:
        assert "xl/workbook.xml" in z.namelist() and b"KPI" in z.read("xl/workbook.xml")
    r = client.post(f"{API}/rapports/planifies", headers=h, json={"tableau": "producteur", "format": "xlsx"})
    assert r.status_code == 201 and date.fromisoformat(r.json()["prochain_envoi"]).weekday() == 0
    assert client.post(f"{API}/rapports/planifies", headers=h, json={"tableau": "producteur", "format": "xlsx"}).status_code == 409  # fmt: skip
    assert (
        client.post(f"{API}/rapports/planifies", headers=h, json={"tableau": "institution"}).status_code
        == 403
    )
    # Tâche hebdomadaire SIMULÉE : rien d'échu aujourd'hui sans forcer, puis envoi forcé → notification
    assert client.post(f"{API}/rapports/planifies/executer", headers=h).status_code == 403
    envoyes = client.post(f"{API}/rapports/planifies/executer", headers=admin, params={"forcer": True}).json()
    assert len(envoyes["envoyes"]) == 1 and envoyes["envoyes"][0]["octets"] > 0
    assert notifications(client, h)[0]["type"] == "rapport"
    assert client.get(f"{API}/rapports/planifies", headers=h).json()[0]["dernier_envoi"] is not None


# --- Canaux de notification (A14.1) ------------------------------------------------------------------------


class ServicePush(BaseHTTPRequestHandler):
    """Service push factice : reçoit le message chiffré comme le ferait FCM ou Mozilla."""

    recus: list[tuple[dict, bytes]] = []
    code = 201

    def do_POST(self):  # noqa: N802
        corps = self.rfile.read(int(self.headers["Content-Length"]))
        ServicePush.recus.append((dict(self.headers), corps))
        self.send_response(ServicePush.code)
        self.end_headers()

    def log_message(self, *args):
        pass


def test_preferences_web_push_reel_et_canaux_simules(client, admin):
    h, *_ = producteur_avec_lot(client, admin)
    serveur = HTTPServer(("127.0.0.1", 0), ServicePush)
    threading.Thread(target=serveur.serve_forever, daemon=True).start()
    ServicePush.recus.clear()
    ServicePush.code = 201
    try:
        cle_ua = ec.generate_private_key(ec.SECP256R1())
        p256dh = webpush.b64url(webpush._publique_brute(cle_ua.public_key()))
        auth = webpush.b64url(b"secret-auth-1234")
        endpoint = f"http://127.0.0.1:{serveur.server_port}/push/abc"
        assert len(webpush.b64url_decoder(client.get(f"{API}/notifications/push/cle", headers=h).json()["cle_publique"])) == 65  # fmt: skip
        r = client.post(f"{API}/notifications/push/abonnements", headers=h,
                        json={"endpoint": endpoint, "keys": {"p256dh": p256dh, "auth": auth}})  # fmt: skip
        assert r.status_code == 201
        # E-mail exigé pour le canal e-mail ; adresse chiffrée au repos et masquée en sortie
        r = client.put(f"{API}/notifications/preferences", headers=h, json={"canaux": ["push", "email"]})
        assert r.status_code == 422
        r = client.put(f"{API}/notifications/preferences", headers=h,
                       json={"canaux": ["push", "sms", "email", "whatsapp"], "email": "koffi@example.org"})  # fmt: skip
        assert (
            r.json()["canaux"] == ["app", "push", "sms", "email", "whatsapp"]
            and r.json()["email"] == "k***@example.org"
        )
        envois = client.post(f"{API}/notifications/test", headers=h).json()["envois"]
        assert {e["canal"]: e["statut"] for e in envois} == {
            "app": "envoye", "push": "envoye", "sms": "simule", "email": "simule", "whatsapp": "simule"
        }  # fmt: skip
        # Le service push a reçu un message chiffré et signé VAPID que seul le navigateur peut lire
        entetes, corps = ServicePush.recus[-1]
        assert entetes["Content-Encoding"] == "aes128gcm" and entetes["Authorization"].startswith("vapid t=")
        charge = json.loads(webpush.dechiffrer_message(corps, cle_ua, auth))
        assert charge["titre"] == "Notification de test" and charge["lien"] == "/notifications"
        assert b"Notification de test" not in corps
        with FabriqueSession() as s:
            u = s.scalar(select(Utilisateur).where(Utilisateur.nom == "Producteur Test"))
            assert u.email_chiffre and "koffi" not in u.email_chiffre
        # Abonnement expiré (410) : désactivé, plus d'envoi push ensuite
        ServicePush.code = 410
        envois = client.post(f"{API}/notifications/test", headers=h).json()["envois"]
        assert [e["statut"] for e in envois if e["canal"] == "push"] == ["echec"]
        envois = client.post(f"{API}/notifications/test", headers=h).json()["envois"]
        assert [e for e in envois if e["canal"] == "push"] == []
    finally:
        serveur.shutdown()
    journal = client.get(f"{API}/admin/envois", headers=admin, params={"canal": "whatsapp"}).json()
    assert journal["envois"][0]["simule"] is True and journal["statistiques"]["whatsapp:simule"] == 3
    assert client.get(f"{API}/admin/envois", headers=h).status_code == 403


def test_push_injoignable_journalise_en_echec(client, admin):
    h, *_ = producteur_avec_lot(client, admin)
    cle_ua = ec.generate_private_key(ec.SECP256R1())
    client.post(f"{API}/notifications/push/abonnements", headers=h, json={"endpoint": "http://127.0.0.1:9/push",
                "keys": {"p256dh": webpush.b64url(webpush._publique_brute(cle_ua.public_key())),
                         "auth": webpush.b64url(b"0123456789abcdef")}})  # fmt: skip
    envois = client.post(f"{API}/notifications/test", headers=h).json()["envois"]
    push = [e for e in envois if e["canal"] == "push"]
    assert push[0]["statut"] == "echec" and "injoignable" in push[0]["detail"]


# --- 5 règles d'alerte (A14.2) -----------------------------------------------------------------------------


def test_cinq_regles_d_alerte_notifiees_une_seule_fois(client, admin, monkeypatch):
    h, org, p, lt = producteur_avec_lot(client, admin)
    hc, certif = acteur(client, admin, "+22997400051", "certificateur", "Certif Test")
    aujourd_hui = date.today()
    org_id = uuid.UUID(org)
    monkeypatch.setattr(
        alertes_metier.meteo,
        "meteo_commune",
        lambda commune, d=None: {"alertes": [
            {"type": "forte_pluie", "date": aujourd_hui.isoformat(), "message": "Fortes pluies prévues (80 mm)"},
            {"type": "forte_pluie", "date": (aujourd_hui + timedelta(days=1)).isoformat(), "message": "idem"},
        ]},
    )  # fmt: skip
    with FabriqueSession() as s:
        lot_db = s.scalar(select(Lot).where(Lot.code == lt["code"]))
        mois = aujourd_hui.replace(day=1)
        precedent = (mois - timedelta(days=1)).replace(day=1)
        s.add_all([
            PrixReference(filiere="anacarde", marche="bord_champ", date=precedent, prix_fcfa_kg=500, source="test"),
            PrixReference(filiere="anacarde", marche="bord_champ", date=mois, prix_fcfa_kg=420, source="test"),
            NonConformite(objet_type="lot", objet_id=str(lot_db.id), lot_id=lot_db.id, organisation_id=org_id,
                          description="Humidité trop élevée", gravite="majeure", echeance=aujourd_hui - timedelta(days=2)),
            Transport(lot_id=lot_db.id, transporteur_org_id=org_id, vehicule="TR-1", chauffeur="X", statut="en_cours",
                      depart_le=datetime.now(UTC) - timedelta(hours=500)),
            Certification(standard="bio", organisation_id=org_id, statut="emise", certificateur_org_id=uuid.UUID(certif),
                          numero="BIO-TEST-1", emise_le=aujourd_hui - timedelta(days=300),
                          expire_le=aujourd_hui + timedelta(days=20)),
        ])  # fmt: skip
        s.commit()
    assert client.post(f"{API}/notifications/verifier-regles", headers=h).status_code == 403
    r = client.post(f"{API}/notifications/verifier-regles", headers=admin).json()
    assert r["meteo"] == 1 and r["prix"] == 1 and r["non_conformite"] == 1
    assert r["retard_transport"] == 1 and r["certificat_expirant"] == 1
    types = {n["type"] for n in notifications(client, h)}
    assert {
        "alerte_meteo",
        "alerte_prix",
        "alerte_non_conformite",
        "alerte_retard_transport",
        "expiration",
    } <= types
    # Retard (gravité haute) : SMS simulé en plus ; pas de doublon au second passage
    with FabriqueSession() as s:
        assert s.scalar(select(SmsSimule).where(SmsSimule.contenu.contains("retard transport"))) is not None
        assert not s.scalars(select(Alerte).where(Alerte.notifiee.is_(False))).all()
    avant = len(notifications(client, h))
    r2 = client.post(f"{API}/notifications/verifier-regles", headers=admin).json()
    assert r2 == {k: 0 for k in r2}
    assert len(notifications(client, h)) == avant


# --- Messagerie, diffusions, événements (A14.3-A14.5) ------------------------------------------------------


def test_messagerie_interne(client, admin):
    h1, _ = acteur(client, admin, "+22997400061", "producteur", "Alice Producteur")
    h2, _ = acteur(client, admin, "+22997400062", "acheteur", "Bruno Acheteur")
    contacts = client.get(f"{API}/messagerie/contacts", headers=h1, params={"q": "Bruno"}).json()
    assert [c["nom"] for c in contacts] == ["Bruno Acheteur"]
    bruno = contacts[0]["id"]
    assert client.post(f"{API}/messages", headers=h1, json={"destinataire_id": bruno, "contenu": "Bonjour, lot dispo ?"}).status_code == 201  # fmt: skip
    conv = client.get(f"{API}/messages", headers=h2).json()
    assert conv[0]["avec"]["nom"] == "Alice Producteur" and conv[0]["non_lus"] == 1
    assert notifications(client, h2)[0]["type"] == "message"
    alice = conv[0]["avec"]["id"]
    fil = client.get(f"{API}/messages/{alice}", headers=h2).json()
    assert [m["contenu"] for m in fil["messages"]] == ["Bonjour, lot dispo ?"] and fil["messages"][0][
        "de_moi"
    ] is False
    assert client.get(f"{API}/messages", headers=h2).json()[0]["non_lus"] == 0
    client.post(f"{API}/messages", headers=h2, json={"destinataire_id": alice, "contenu": "Oui, 2 tonnes"})
    assert [m["de_moi"] for m in client.get(f"{API}/messages/{bruno}", headers=h1).json()["messages"]] == [
        True,
        False,
    ]


def test_diffusion_ciblee_par_cooperative(client, admin):
    hp, prod, hc, coop = coop_avec_membre(client, admin)
    parcelle(client, hp)  # anacarde
    hp2, prod2 = acteur(client, admin, "+22997400071", "producteur", "Membre Soja")
    client.post(f"{API}/adhesions", headers=hp2, json={"producteur_org_id": prod2, "cooperative_id": coop})
    parcelle(client, hp2, filiere="soja", lat=8.2, lon=2.2)
    hx, _ = acteur(client, admin, "+22997400072", "producteur", "Non membre")
    parcelle(client, hx, lat=8.4, lon=2.4)
    avis = {"type": "avis", "titre": "Collecte samedi", "contenu": "Apportez vos noix séchées au magasin.",
            "filiere": "anacarde"}  # fmt: skip
    assert client.post(f"{API}/diffusions", headers=hp, json=avis).status_code == 403
    r = client.post(f"{API}/diffusions", headers=hc, json=avis)
    assert r.status_code == 201 and r.json()["organisations_ciblees"] == 1
    assert notifications(client, hp)[0]["titre"].endswith("Collecte samedi")
    assert all(n["type"] != "diffusion_avis" for n in notifications(client, hp2))  # filière soja
    assert all(n["type"] != "diffusion_avis" for n in notifications(client, hx))  # pas adhérent
    assert [d["titre"] for d in client.get(f"{API}/diffusions", headers=hp).json()] == ["Collecte samedi"]
    assert client.get(f"{API}/diffusions", headers=hx).json() == []
    assert client.get(f"{API}/diffusions/{r.json()['id']}", headers=hx).status_code == 403
    # Événement (A14.5) : date requise, visible de tous dans l'agenda
    ev = {
        "type": "formation",
        "titre": "Atelier séchage",
        "contenu": "Démonstration au centre.",
        "lieu": "Savalou",
    }
    assert client.post(f"{API}/diffusions", headers=hc, json=ev).status_code == 422
    jour = (date.today() + timedelta(days=10)).isoformat()
    assert client.post(f"{API}/diffusions", headers=hc, json=ev | {"date_evenement": jour}).status_code == 201
    agenda = client.get(f"{API}/evenements", headers=hx).json()
    assert [(e["titre"], e["date_evenement"]) for e in agenda] == [("Atelier séchage", jour)]
    assert client.post(f"{API}/diffusions", headers=hc, json=ev | {"date_evenement": jour}).json()["nb_destinataires"] == 2  # fmt: skip


def test_diffusion_par_institution_vers_tous_les_producteurs(client, admin):
    hp, _ = acteur(client, admin, "+22997400081", "producteur", "P1")
    hi, _ = acteur(client, admin, "+22997400082", "institution", "Ministère")
    r = client.post(f"{API}/diffusions", headers=hi, json={"type": "campagne", "titre": "Campagne 2027",
                    "contenu": "Ouverture officielle de la campagne.", "sms": True})  # fmt: skip
    assert r.status_code == 201 and r.json()["organisations_ciblees"] == 1
    assert notifications(client, hp)[0]["type"] == "diffusion_campagne"


# --- Forum (A15.5) -----------------------------------------------------------------------------------------


def test_forum_entraide_et_moderation(client, admin):
    h1, _ = acteur(client, admin, "+22997400091", "producteur", "Ali")
    h2, _ = acteur(client, admin, "+22997400092", "producteur", "Bea")
    s = client.post(f"{API}/forum", headers=h1, json={"titre": "Noix moisies ?", "contenu": "Que faire ?",
                                                      "filiere": "anacarde"}).json()  # fmt: skip
    client.post(f"{API}/forum/{s['id']}/reponses", headers=h2, json={"contenu": "Séchez sur bâche."})
    assert notifications(client, h1)[0]["type"] == "forum"
    assert client.get(f"{API}/forum", headers=h2, params={"filiere": "anacarde"}).json()[0]["reponses"] == 1
    assert client.get(f"{API}/forum/{s['id']}", headers=h1).json()["reponses"][0]["auteur"] == "Bea"
    assert client.post(f"{API}/forum/{s['id']}/masquer", headers=h2).status_code == 403
    assert client.post(f"{API}/forum/{s['id']}/masquer", headers=admin).status_code == 200
    assert client.get(f"{API}/forum", headers=h2).json() == []
    assert client.get(f"{API}/forum/{s['id']}", headers=h2).status_code == 404


# --- Formation, attestations, agent de terrain (A15.1-A15.4, A15.6) -----------------------------------------


def bonnes_reponses(code: str) -> list[int]:
    return [q["reponse"] for q in formation_contenu.module(code)["quiz"]]


def test_modules_quiz_attestation_et_bibliotheque(client, admin):
    h, *_ = producteur_avec_lot(client, admin)
    modules = client.get(f"{API}/formation/modules", headers=h, params={"langue": "fon"}).json()
    assert len(modules) >= 4 and {"anacarde", "ananas", "soja", "karite"} <= {m["filiere"] for m in modules}
    m = next(x for x in modules if x["code"] == "anacarde-sechage")
    assert (
        m["titre"].startswith("Kajú") and m["audio"]["fr"]["simule"] is False and m["audio"]["fon"]["simule"]
    )
    detail = client.get(f"{API}/formation/modules/anacarde-sechage", headers=h).json()
    assert "reponse" not in detail["quiz"][0] and detail["seuil_reussite"] == 0.7
    url = f"{API}/formation/modules/anacarde-sechage/quiz"
    assert client.post(url, headers=h, json={"reponses": [0]}).status_code == 422
    rate = client.post(
        url, headers=h, json={"reponses": [(x + 1) % 3 for x in bonnes_reponses("anacarde-sechage")]}
    )
    assert rate.json()["reussi"] is False and rate.json()["attestation"] is None
    ok = client.post(url, headers=h, json={"reponses": bonnes_reponses("anacarde-sechage")}).json()
    assert ok["score"] == 1.0 and ok["attestation"].startswith("ATT-")
    att = client.get(f"{API}/formation/attestations", headers=h).json()
    assert [a["numero"] for a in att] == [ok["attestation"]]
    assert client.get(f"{API}/formation/modules", headers=h).json()[0]["attestation"] in (True, False)
    pub = client.get(f"{API}/public/attestations/{ok['attestation']}").json()
    assert pub["valide"] and pub["titulaire"] == "Producteur T."
    assert client.get(f"{API}/formation/attestations/{ok['attestation']}.pdf", headers=h).content.startswith(
        b"%PDF"
    )
    # Contribution aux badges (A15.3)
    badges = client.get(f"{API}/badges", headers=h).json()
    assert next(b for b in badges["badges"] if b["code"] == "producteur_forme")["obtenu"] is True
    # Bibliothèque (A15.4)
    ressources = client.get(f"{API}/formation/ressources", headers=h).json()
    assert {r["type"] for r in ressources} == {"fiche_technique", "texte_officiel"}
    fiche = client.get(f"{API}/formation/ressources/fiche-soja-eudr.pdf", headers=h)
    assert fiche.status_code == 200 and fiche.content.startswith(b"%PDF")


def test_mode_agent_de_terrain_trace(client, admin):
    hp, prod, hc, coop = coop_avec_membre(client, admin)
    r = client.post(f"{API}/organisations/{coop}/membres", headers=hc,
                    json={"telephone": "+22997400101", "nom": "Agent Terrain", "roles": ["agent_terrain"]})  # fmt: skip
    assert r.status_code == 201
    agent = connecter(client, "+22997400101")
    producteurs = client.get(f"{API}/agent/producteurs", headers=agent).json()
    assert [(p["organisation_id"], p["a_un_compte"]) for p in producteurs] == [(prod, True)]
    assert client.get(f"{API}/agent/producteurs", headers=hp).status_code == 403
    # Saisie d'une exploitation au nom du producteur, puis quiz passé avec lui
    r = client.post(
        f"{API}/exploitations", headers=agent, json={"organisation_id": prod, "nom": "Ferme relevée"}
    )
    assert r.status_code == 201
    q = client.post(f"{API}/formation/modules/soja-eudr/quiz", headers=agent,
                    json={"reponses": bonnes_reponses("soja-eudr"), "pour_organisation_id": prod}).json()  # fmt: skip
    assert q["reussi"] and q["beneficiaire"] == "Membre Test" and q["saisi_par_agent"] is True
    att = client.get(f"{API}/formation/attestations", headers=hp).json()
    assert att[0]["saisi_par_agent"] is True
    saisies = client.get(f"{API}/agent/saisies", headers=agent).json()
    assert {s["operation"] for s in saisies} == {"creer_exploitation", "quiz_formation"}
    assert all(s["producteur"] == "Membre Test" for s in saisies)
    with FabriqueSession() as s:
        assert (
            s.scalars(select(JournalActivite).where(JournalActivite.action == "saisie_agent")).first()
            is not None
        )
    # Hors de sa coopérative : refusé
    _, autre = acteur(client, admin, "+22997400102", "producteur", "Étranger")
    r = client.post(f"{API}/formation/modules/soja-eudr/quiz", headers=agent,
                    json={"reponses": bonnes_reponses("soja-eudr"), "pour_organisation_id": autre})  # fmt: skip
    assert r.status_code == 403
    assert (
        client.get(f"{API}/tableaux/producteur", headers=agent, params={"organisation_id": prod}).status_code
        == 200
    )


# --- Litiges, consentements, filière par configuration (A16.4, A16.6, A16.7) --------------------------------


def test_litige_sur_contrat_instruit_et_tranche(client, admin):
    h, vendeur, _, lt = producteur_avec_lot(client, admin)
    ha, acheteur = acteur(client, admin, "+22997400111", "acheteur", "Acheteur Litige")
    a = client.post(f"{API}/annonces", headers=h, json={"type": "offre", "filiere": "anacarde", "lot": lt["code"],
                    "quantite_kg": 1000, "prix_fcfa_kg": 400}).json()  # fmt: skip
    c = client.post(
        f"{API}/contrats", headers=ha, json={"annonce_id": a["id"], "mode_paiement": "mobile_money"}
    ).json()
    hx, _ = acteur(client, admin, "+22997400112", "acheteur", "Tiers")
    corps = {"contrat_id": c["id"], "motif": "qualite", "description": "Noix humides à la réception du lot."}
    assert client.post(f"{API}/litiges", headers=hx, json=corps).status_code == 403
    x = client.post(f"{API}/litiges", headers=ha, json=corps).json()
    assert x["statut"] == "ouvert" and x["defendeur_org_id"] == vendeur and x["lot"] == lt["code"]
    assert notifications(client, h)[0]["type"] == "litige"
    assert client.get(f"{API}/litiges/{x['id']}", headers=hx).status_code == 403
    client.post(f"{API}/litiges/{x['id']}/messages", headers=h, json={"texte": "Mesure d'humidité : 9 %."})
    assert client.post(f"{API}/litiges/{x['id']}/decider", headers=admin,
                       json={"decision": "accord", "motivation": "Accord amiable."}).status_code == 409  # fmt: skip
    assert client.post(f"{API}/litiges/{x['id']}/instruire", headers=h).status_code == 403
    assert (
        client.post(f"{API}/litiges/{x['id']}/instruire", headers=admin).json()["statut"] == "en_instruction"
    )
    d = client.post(f"{API}/litiges/{x['id']}/decider", headers=admin,
                    json={"decision": "accord", "motivation": "Réfaction de 5 % acceptée par les deux parties."}).json()  # fmt: skip
    assert d["statut"] == "resolu" and d["decision"] == "accord" and len(d["echanges"]) == 1
    assert (
        client.post(f"{API}/litiges/{x['id']}/messages", headers=h, json={"texte": "Merci"}).status_code
        == 409
    )
    assert notifications(client, ha)[0]["titre"].startswith(f"Décision sur {x['numero']}")
    assert [y["numero"] for y in client.get(f"{API}/litiges", headers=h).json()] == [x["numero"]]
    assert client.get(f"{API}/litiges", headers=hx).json() == []
    # Réclamation sans partie adverse ; litige sans partie adverse refusé
    assert client.post(f"{API}/litiges", headers=hx, json={"type": "reclamation", "motif": "autre",
                       "description": "Application lente au marché."}).status_code == 201  # fmt: skip
    assert client.post(f"{API}/litiges", headers=hx, json={"motif": "autre",
                       "description": "Litige sans adversaire."}).status_code == 422  # fmt: skip


def test_consentements_vue_admin_et_retrait(client, admin):
    h, org, *_ = producteur_avec_lot(client, admin)
    hb, banque = acteur(client, admin, "+22997400121", "banque", "Banque C")
    c = client.post(
        f"{API}/consentements", headers=h, json={"beneficiaire_org_id": banque, "portee": "score_credit"}
    )
    assert c.status_code == 201
    assert client.get(f"{API}/ia/scores/credit/{org}", headers=hb).status_code == 200
    vue = client.get(f"{API}/admin/consentements", headers=admin).json()
    assert vue["actifs"] == 1 and vue["consentements"][0]["producteur"] == "Producteur Test"
    assert client.get(f"{API}/admin/consentements", headers=h).status_code == 403
    cid = vue["consentements"][0]["id"]
    assert client.post(f"{API}/admin/consentements/{cid}/retirer", headers=admin).json()["actif"] is False
    assert client.get(f"{API}/ia/scores/credit/{org}", headers=hb).status_code == 403
    assert client.post(f"{API}/admin/consentements/{cid}/retirer", headers=admin).status_code == 409
    with FabriqueSession() as s:
        assert s.get(Consentement, uuid.UUID(cid)).retire_le is not None


def test_cinquieme_filiere_cacao_par_configuration_seule(client, admin):
    cacao = {"code": "cacao", "nom_i18n": {"fr": "Cacao", "en": "Cocoa"}, "perte_normale_pf": 0.05, "seuil_tau": 0.05,
             "etapes": ["recolte", "fermentation", "sechage", "stockage", "transport", "export"],
             "champs_specifiques": {"fermentation_jours": "int"}, "seuils_grade": {}, "duree_conservation_jours": 365,
             "delais_etapes_h": {"transport": 48}}  # fmt: skip
    assert client.put(f"{API}/admin/filieres/cacao", headers=admin, json=cacao).status_code == 200
    hp, _ = acteur(client, admin, "+22997400131", "producteur", "Planteur Cacao")
    p = parcelle(client, hp, filiere="cacao")
    recolte(client, hp, p["id"], 250)
    lt = lot(client, hp, p["id"], 250, filiere="cacao")
    assert lt["code"].startswith("TB-CAC-") and lt["filiere"] == "cacao"
    filieres = client.get(f"{API}/tableaux/comparaisons", headers=hp, params={"dimension": "filiere"}).json()
    assert [x["groupe"] for x in filieres["lignes"]] == ["cacao"]


def test_label_et_statistiques_admin(client, admin):
    h, org, _, lt = producteur_avec_lot(client, admin)
    lab = client.get(f"{API}/public/label/{lt['code']}").json()
    assert lab["label"] is False and lab["regle"].startswith("C ≥ 0,8")  # chaîne non ancrée (pas de nœud ici)
    # La page de scan publique porte le même résultat, dans sa réponse unique
    assert client.get(f"{API}/scan/{lt['code']}").json()["label"] == {
        k: lab[k] for k in ("label", "score_conformite_min", "chaine_verifiee", "regle")
    }
    stats = client.get(f"{API}/admin/statistiques", headers=admin).json()
    assert stats["utilisateurs"] >= 2 and stats["litiges_ouverts"] == 0
    # Le badge « premier lot » est visible ; pas encore de label : la chaîne n'est pas vérifiée sur la blockchain
    b = client.get(f"{API}/badges", headers=h).json()
    assert b["points"] >= 10 and b["niveau"] in ("debutant", "bronze") and lab["chaine_verifiee"] is False
