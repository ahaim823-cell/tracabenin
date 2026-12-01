"""Intégration P4 : check-list, laboratoire, workflow de certification, expirations, documents d'export,
passeport et EPCIS, non-conformités, rappels (dont 1 000 lots), page de scan enrichie, avis, carbone, environnement."""

import hashlib
import time
import uuid
from datetime import date, timedelta

import pytest
from sqlalchemy import func, select

from app.db import FabriqueSession
from app.formules.chainage import H_0
from app.modeles import (
    Alerte,
    Ancrage,
    Certification,
    Lot,
    LotLien,
    LotParcelle,
    Notification,
    Organisation,
    Parcelle,
    SmsSimule,
)
from tests.integration.aides_p1 import acteur, lot, producteur_avec_lot, recolte

API = "/api/v1"


def laboratoire(client, admin, tel="+22997200001"):
    return acteur(client, admin, tel, "laboratoire", "Labo Test")


def certificateur(client, admin, tel="+22997200002"):
    return acteur(client, admin, tel, "certificateur", "Certif Test")


def auditeur(client, admin, tel="+22997200003"):
    return acteur(client, admin, tel, "institution", "Ministère Test")


def _exigences(cl: dict, norme: str) -> dict:
    return {e["code"]: e["statut"] for n in cl["normes"] if n["code"] == norme for e in n["exigences"]}


def test_referentiel_et_checklist_jusqu_a_la_conformite(client, admin):
    r = client.get(f"{API}/conformite/standards", headers=admin).json()
    assert len(r["standards"]) == 7 and set(r["marches"]) == {"UE", "USA", "ASIE"}  # A8.1
    h, _, _, x = producteur_avec_lot(client, admin)
    cl = client.get(
        f"{API}/conformite/checklist", headers=h, params={"lot": x["code"], "marche": "UE"}
    ).json()
    assert cl["conforme"] is False
    sanitaire = _exigences(cl, "ue_sanitaire")
    assert sanitaire == {
        "tracabilite_complete": "rempli",
        "analyse_residus": "manquant",
        "delai_avant_recolte": "rempli",
        "analyse_aflatoxines": "manquant",
    }
    assert "eudr" in {n["code"] for n in cl["hors_champ"]}  # l'anacarde n'est pas dans le champ de l'EUDR
    assert [d["type"] for d in cl["documents"]] == [
        "certificat_origine",
        "phytosanitaire",
        "fiche_tracabilite",
        "declaration_conformite",
    ]
    # Le laboratoire saisit des résultats conformes → les exigences obligatoires UE sont remplies (A8.2)
    hl, _ = laboratoire(client, admin)
    for type_, valeur in (("residus_pesticides", 0.004), ("aflatoxines", 1.0)):
        r = client.post(
            f"{API}/analyses-labo", headers=hl, json={"lot": x["code"], "type": type_, "resultat": valeur}
        )
        assert r.status_code == 201, r.text
        assert r.json()["conforme"] is True and r.json()["simule"] is False
    cl = client.get(
        f"{API}/conformite/checklist", headers=h, params={"lot": x["code"], "marche": "UE"}
    ).json()
    assert cl["conforme"] is True and cl["manquantes_obligatoires"] == []
    assert "Conforme : 1 µg/kg (limite 4)" in [
        e["detail"] for n in cl["normes"] for e in n["exigences"] if e["code"] == "analyse_aflatoxines"
    ]
    # Marché américain : HACCP obligatoire et absent
    usa = client.get(
        f"{API}/conformite/checklist", headers=h, params={"lot": x["code"], "marche": "USA"}
    ).json()
    assert usa["conforme"] is False and _exigences(usa, "haccp")["certificat_haccp"] == "manquant"
    # Soja vers l'UE : EUDR obligatoire (géolocalisation, zéro déforestation sur imagerie SIMULÉE)
    hs, _, _, soja = producteur_avec_lot(client, admin, tel="+22997100002", filiere="soja", lat=7.5, lon=2.4)
    cl = client.get(
        f"{API}/conformite/checklist", headers=hs, params={"lot": soja["code"], "marche": "UE"}
    ).json()
    eudr = next(n for n in cl["normes"] if n["code"] == "eudr")
    assert eudr["obligatoire"] is True
    assert _exigences(cl, "eudr") == {
        "tracabilite_complete": "rempli",
        "geolocalisation_parcelles": "rempli",
        "zero_deforestation": "rempli",
        "kyc_producteurs": "rempli",
    }
    # Une autre organisation ne voit pas la check-list
    assert client.get(f"{API}/conformite/checklist", headers=hs, params={"lot": x["code"]}).status_code == 403


def test_analyse_hors_limite_ouvre_une_non_conformite(client, admin):
    h, org, _, x = producteur_avec_lot(client, admin)
    hl, _ = laboratoire(client, admin)
    r = client.post(
        f"{API}/analyses-labo", headers=hl, json={"lot": x["code"], "type": "aflatoxines", "resultat": 9}
    )
    assert r.status_code == 201
    a = r.json()
    assert a["conforme"] is False and a["limite"] == 4.0 and "2023/915" in a["reference_limite"]  # A8.3
    ncs = client.get(f"{API}/non-conformites", headers=h).json()
    assert len(ncs) == 1 and ncs[0]["gravite"] == "critique" and ncs[0]["origine"] == "analyse_labo"
    assert ncs[0]["echeance"] == (date.today() + timedelta(days=7)).isoformat()
    notifs = client.get(f"{API}/notifications", headers=h).json()
    assert notifs["non_lues"] >= 1 and any(n["type"] == "non_conformite" for n in notifs["notifications"])
    with FabriqueSession() as s:
        assert s.scalar(select(Alerte).where(Alerte.type == "analyse_non_conforme")) is not None
    # Seul un laboratoire saisit un résultat (un certificateur est validateur mais pas laboratoire)
    hc, _ = certificateur(client, admin)
    corps = {"lot": x["code"], "type": "humidite", "resultat": 5}
    assert client.post(f"{API}/analyses-labo", headers=hc, json=corps).status_code == 403
    assert client.post(f"{API}/analyses-labo", headers=h, json=corps).status_code == 403
    assert client.post(f"{API}/analyses-labo", headers=hl, json={**corps, "resultat": -1}).status_code == 422
    # Laboratoire SIMULÉ demandé par le propriétaire du lot, avec un dépassement voulu sur l'humidité
    r = client.post(
        f"{API}/simulateurs/laboratoire", headers=h, json={"lot": x["code"], "depassement": ["humidite"]}
    ).json()
    assert r["simule"] is True and len(r["analyses"]) == 3
    par_type = {a["type"]: a for a in r["analyses"]}
    assert par_type["humidite"]["conforme"] is False and par_type["aflatoxines"]["conforme"] is True
    assert all(a["simule"] for a in r["analyses"])
    assert len(client.get(f"{API}/analyses-labo", headers=h, params={"lot": x["code"]}).json()) == 4
    assert org  # le titulaire de la non-conformité est le propriétaire du lot


def test_workflow_d_audit_et_emission(client, admin):
    h, org, _, x = producteur_avec_lot(client, admin)
    hc, certif_id = certificateur(client, admin)
    hl, _ = laboratoire(client, admin)
    r = client.post(
        f"{API}/certifications",
        headers=h,
        data={"standard": "bio", "certificateur_id": certif_id},
        files={"fichier": ("ancien_certificat.pdf", b"%PDF-1.4 certificat existant", "application/pdf")},
    )
    assert r.status_code == 201, r.text
    c = r.json()
    assert c["statut"] == "demandee" and c["fichier_id"] and c["actions_possibles"] == ["inspecter"]
    cid = c["id"]
    url = f"{API}/certifications/{cid}/audit"
    # Transitions illégales refusées (A8.6), acteurs non habilités refusés
    r = client.post(url, headers=hc, json={"action": "emettre"})
    assert r.status_code == 409 and r.json()["code"] == "transition_illegale"
    assert (
        client.post(url, headers=hl, json={"action": "inspecter"}).status_code == 403
    )  # pas le certificateur désigné
    assert client.post(url, headers=h, json={"action": "inspecter"}).status_code == 403  # pas validateur
    assert (
        client.post(
            url, headers=hc, json={"action": "inspecter", "rapport": {"visite": "2026-12-01"}}
        ).status_code
        == 200
    )
    r = client.post(url, headers=hc, json={"action": "valider", "rapport": {"conforme": False}})
    assert r.status_code == 422
    assert (
        client.post(url, headers=hc, json={"action": "valider", "rapport": {"conforme": True}}).status_code
        == 200
    )
    r = client.post(url, headers=hc, json={"action": "emettre"})
    assert r.status_code == 200, r.text
    c = r.json()
    aujourd_hui = date.today()
    assert c["statut"] == "emise" and c["numero"].startswith("TB-CERT-BIO-")
    assert c["emise_le"] == aujourd_hui.isoformat()
    assert [a["etape"] for a in c["audits"]] == ["demander", "inspecter", "valider", "emettre"]
    # Certificat PDF non officiel, empreinte ancrée, page publique
    pdf = client.get(c["certificat_pdf"])
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF") and b"NON OFFICIEL" in pdf.content
    pub = client.get(f"{API}/certifications/{cid}/public").json()
    assert pub["valide"] is True and pub["sha256"] == hashlib.sha256(pdf.content).hexdigest()
    with FabriqueSession() as s:
        assert s.scalar(select(Ancrage).where(Ancrage.hash == pub["sha256"])) is not None
    # Le certificat valide compte dans la check-list ; suspendu, il ne compte plus
    cl = client.get(f"{API}/conformite/checklist", headers=h, params={"lot": x["code"]}).json()
    assert _exigences(cl, "bio")["certificat_bio"] == "rempli"
    assert client.post(url, headers=hc, json={"action": "suspendre"}).json()["statut"] == "suspendue"
    cl = client.get(f"{API}/conformite/checklist", headers=h, params={"lot": x["code"]}).json()
    assert _exigences(cl, "bio")["certificat_bio"] == "manquant"
    assert client.get(f"{API}/certifications/{cid}/public").json()["valide"] is False
    # Le demandeur, le certificateur et le contrôle voient la certification ; un tiers non
    assert any(x["id"] == cid for x in client.get(f"{API}/certifications", headers=hc).json())
    assert client.get(f"{API}/certifications/{cid}", headers=hl).status_code == 403
    assert len(client.get(f"{API}/organisations/{org}/certifications", headers=h).json()) == 1
    # Norme inconnue refusée
    r = client.post(
        f"{API}/certifications", headers=h, data={"standard": "xyz", "certificateur_id": certif_id}
    )
    assert r.status_code == 422


def _certificat_emis(client, admin, h, hc, certif_id, standard="haccp") -> str:
    cid = client.post(
        f"{API}/certifications", headers=h, data={"standard": standard, "certificateur_id": certif_id}
    ).json()["id"]
    for action in ("inspecter", "valider", "emettre"):
        assert (
            client.post(f"{API}/certifications/{cid}/audit", headers=hc, json={"action": action}).status_code
            == 200
        )
    return cid


def test_expiration_rappel_j30_puis_expiree(client, admin):
    h, _, _, _ = producteur_avec_lot(client, admin)
    hc, certif_id = certificateur(client, admin)
    cid = _certificat_emis(client, admin, h, hc, certif_id)
    expire = date.fromisoformat(client.get(f"{API}/certifications/{cid}", headers=h).json()["expire_le"])
    assert expire == date(date.today().year + 1, date.today().month, date.today().day) - timedelta(days=1)
    url = f"{API}/certifications/verifier-expirations"
    assert client.post(url, headers=h).status_code == 403
    # J-31 : rien ; J-10 : rappel (une seule fois) ; J+1 : expirée (A8.4)
    assert (
        client.post(
            url, headers=admin, params={"aujourd_hui": (expire - timedelta(days=31)).isoformat()}
        ).json()["rappels_j30"]
        == []
    )
    r = client.post(
        url, headers=admin, params={"aujourd_hui": (expire - timedelta(days=10)).isoformat()}
    ).json()
    assert r == {"expirees": [], "rappels_j30": [cid]}
    assert (
        client.post(
            url, headers=admin, params={"aujourd_hui": (expire - timedelta(days=9)).isoformat()}
        ).json()["rappels_j30"]
        == []
    )
    with FabriqueSession() as s:
        assert s.scalar(select(Alerte).where(Alerte.type == "expiration_certificat")) is not None
        assert (
            s.scalar(
                select(func.count()).select_from(SmsSimule).where(SmsSimule.contenu.contains("à renouveler"))
            )
            >= 1
        )
    assert any(
        n["type"] == "expiration"
        for n in client.get(f"{API}/notifications", headers=h).json()["notifications"]
    )
    r = client.post(
        url, headers=admin, params={"aujourd_hui": (expire + timedelta(days=1)).isoformat()}
    ).json()
    assert r["expirees"] == [cid]
    c = client.get(f"{API}/certifications/{cid}", headers=h).json()
    assert c["statut"] == "expiree" and c["audits"][-1]["etape"] == "expirer"


@pytest.mark.parametrize(
    "type_doc", ["certificat_origine", "phytosanitaire", "fiche_tracabilite", "declaration_conformite"]
)
def test_documents_d_export(client, admin, type_doc):
    h, _, _, x = producteur_avec_lot(client, admin)
    r = client.post(f"{API}/lots/{x['code']}/documents/{type_doc}", headers=h)
    assert r.status_code == 201, r.text
    d = r.json()
    pdf = client.get(d["pdf"].removeprefix(""), headers=h)
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    assert hashlib.sha256(pdf.content).hexdigest() == d["sha256"]
    # Mention non officielle et URL de vérification (codée aussi dans le QR) présentes dans le PDF (A8.5)
    assert b"NON OFFICIEL" in pdf.content and f"/document/{d['id']}".encode() in pdf.content
    assert x["code"].encode() in pdf.content
    v = client.get(f"{API}/documents/{d['id']}/verification").json()  # public
    assert v["integre"] is True and v["sha256"] == d["sha256"] and v["lot"] == x["code"]
    with FabriqueSession() as s:
        a = s.scalar(select(Ancrage).where(Ancrage.objet_type == "fichier", Ancrage.hash == d["sha256"]))
        assert a is not None  # empreinte en file d'ancrage
    assert [y["id"] for y in client.get(f"{API}/lots/{x['code']}/documents", headers=h).json()] == [d["id"]]
    cl = client.get(f"{API}/conformite/checklist", headers=h, params={"lot": x["code"]}).json()
    assert next(y for y in cl["documents"] if y["type"] == type_doc)["genere"] is True
    # Un tiers ne génère pas de document ni ne télécharge le PDF
    ha, _ = acteur(client, admin, "+22997100009", "producteur", "Autre")
    assert client.post(f"{API}/lots/{x['code']}/documents/{type_doc}", headers=ha).status_code == 403
    assert client.get(d["pdf"], headers=ha).status_code == 403
    assert client.post(f"{API}/lots/{x['code']}/documents/inconnu", headers=h).status_code == 422


def test_passeport_jsonld_et_epcis(client, admin):
    h, _, _, x = producteur_avec_lot(client, admin)
    r = client.get(f"{API}/passeport/{x['code'].lower()}")  # public
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/ld+json")
    p = r.json()
    assert p["@context"]["gs1"] == "https://ref.gs1.org/voc/" and "Product" in p["@type"]
    assert p["gs1:batchLotNumber"] == x["code"] and p["countryOfOrigin"]["identifier"] == "BJ"
    assert p["category"] == "SH 0801.31"
    assert p["tb:empreinteCarbone"]["kgCO2e"] >= 0
    diligence = p["tb:diligenceDeforestation"]  # A13.3 : preuve zéro déforestation incluse
    assert diligence["conforme"] is True and diligence["imagerie"].startswith("SIMULÉE")
    assert len(diligence["parcelles"]) == 1 and "position" not in diligence["parcelles"][0]
    assert p["tb:chaine"]["integre"] is True
    assert "+229" not in r.text  # aucune donnée personnelle
    assert client.get(f"{API}/passeport/TB-ACJ-2026-ZZZZZZ").status_code == 404
    # EPCIS 2.0 (authentifié)
    assert client.get(f"{API}/export/epcis/{x['code']}").status_code == 401
    e = client.get(f"{API}/export/epcis/{x['code']}", headers=h).json()
    assert e["type"] == "EPCISDocument" and e["schemaVersion"] == "2.0"
    premier = e["epcisBody"]["eventList"][0]
    assert (
        premier["type"] == "ObjectEvent"
        and premier["action"] == "ADD"
        and premier["bizStep"] == "commissioning"
    )
    assert premier["epcList"] == [f"http://localhost:5173/lot/{x['code']}"]
    assert premier["eventTime"].endswith("Z") and premier["tb:hash"]


def test_non_conformites(client, admin):
    h, org, _, x = producteur_avec_lot(client, admin)
    ha, _ = auditeur(client, admin)
    corps = {"lot": x["code"], "description": "Sacs non étiquetés au magasin", "gravite": "majeure"}
    assert (
        client.post(f"{API}/non-conformites", headers=h, json=corps).status_code == 403
    )  # contrôle seulement
    r = client.post(f"{API}/non-conformites", headers=ha, json={**corps, "echeance": "2020-01-01"})
    assert r.status_code == 422
    r = client.post(f"{API}/non-conformites", headers=ha, json=corps)
    assert r.status_code == 201
    nc = r.json()
    assert nc["statut"] == "ouverte" and nc["organisation_id"] == org and nc["en_retard"] is False  # A8.8
    url = f"{API}/non-conformites/{nc['id']}"
    # Le titulaire décrit l'action corrective (→ en cours) mais ne clôture pas lui-même
    r = client.patch(url, headers=h, json={"action_corrective": "Étiquetage de tous les sacs"}).json()
    assert r["statut"] == "en_cours" and r["action_corrective"]
    assert client.patch(url, headers=h, json={"statut": "cloturee"}).status_code == 403
    assert client.patch(url, headers=h, json={"echeance": "2030-01-01"}).status_code == 403
    assert client.patch(url, headers=ha, json={"statut": "cloturee"}).json()["statut"] == "cloturee"
    assert client.patch(url, headers=ha, json={"statut": "ouverte"}).status_code == 409
    hb, _ = acteur(client, admin, "+22997100008", "producteur", "Tiers")
    assert client.get(f"{API}/non-conformites", headers=hb).json() == []
    assert len(client.get(f"{API}/non-conformites", headers=ha).json()) == 1


def test_rappel_genealogie_et_notifications(client, admin):
    h, org, p, l1 = producteur_avec_lot(client, admin, kg=1000)
    recolte(client, h, p["id"], 1000)
    l2 = lot(client, h, p["id"], 1000)  # même parcelle, même campagne
    enfants = client.post(
        f"{API}/lots/{l1['code']}/division", headers=h, json={"quantites_kg": [400, 600]}
    ).json()
    hb, org_b, _, lb = producteur_avec_lot(client, admin, tel="+22997100003", lat=9.3, lon=2.6)
    hcoop, coop = acteur(client, admin, "+22997100004", "cooperative", "Coop Test")
    with FabriqueSession() as s:  # L2 est détenu par la coopérative (garde) : deux acteurs à prévenir
        s.scalar(select(Lot).where(Lot.code == l2["code"])).detenteur_org_id = uuid.UUID(coop)
        s.commit()
    ha, _ = auditeur(client, admin)
    assert client.get(f"{API}/rappels/apercu", headers=h, params={"lot": l1["code"]}).status_code == 403
    assert client.get(f"{API}/rappels/apercu", headers=hb, params={"lot": l1["code"]}).status_code == 403
    ap = client.get(f"{API}/rappels/apercu", headers=ha, params={"lot": enfants[0]["code"]}).json()
    attendu = {
        enfants[0]["code"]: "lot_origine",
        l1["code"]: "ascendant",
        l2["code"]: "meme_parcelle",
        enfants[1]["code"]: "descendant",
    }
    assert {y["code"]: y["raison"] for y in ap["lots"]} == attendu and lb["code"] not in str(ap)
    r = client.post(
        f"{API}/rappels",
        headers=ha,
        json={"lot": enfants[0]["code"], "motif": "Aflatoxines au-dessus de la limite"},
    )
    assert r.status_code == 201, r.text
    rappel = r.json()
    assert rappel["nombre_lots"] == 4 and rappel["organisations_notifiees"] == 2  # A8.9
    with FabriqueSession() as s:
        statuts = {y.code: y.statut for y in s.scalars(select(Lot).where(Lot.code.in_(list(attendu)))).all()}
        assert statuts[l1["code"]] == "divise"  # lot clos : listé mais sans nouvel événement
        assert {statuts[c] for c in (l2["code"], enfants[0]["code"], enfants[1]["code"])} == {"rappele"}
        assert (
            s.scalar(select(func.count()).select_from(SmsSimule).where(SmsSimule.contenu.contains("RAPPEL")))
            == 2
        )
        assert s.scalar(select(func.count()).select_from(Alerte).where(Alerte.type == "rappel")) == 2
    for hh in (h, hcoop):
        n = client.get(f"{API}/notifications", headers=hh, params={"non_lues": True}).json()
        assert any(x["type"] == "rappel" and "Aflatoxines" in x["contenu"] for x in n["notifications"])
    assert not any(
        x["type"] == "rappel" for x in client.get(f"{API}/notifications", headers=hb).json()["notifications"]
    )
    # Marquer comme lu
    n = client.get(f"{API}/notifications", headers=h).json()
    assert client.post(f"{API}/notifications/{n['notifications'][0]['id']}/lu", headers=h).status_code == 204
    assert client.post(f"{API}/notifications/{n['notifications'][0]['id']}/lu", headers=hb).status_code == 404
    assert client.post(f"{API}/notifications/tout-lu", headers=h).status_code == 204
    assert client.get(f"{API}/notifications", headers=h).json()["non_lues"] == 0
    # Un lot rappelé scanné : avertissement sur la page publique
    scan = client.get(f"{API}/scan/{l2['code']}").json()
    assert scan["alerte_contrefacon"] == "lot rappelé scanné" and scan["rappel"]["motif"].startswith(
        "Aflatoxines"
    )
    detail = client.get(f"{API}/rappels/{rappel['id']}", headers=h).json()
    assert {y["code"] for y in detail["lots"]} == set(attendu)
    assert client.post(f"{API}/rappels/{rappel['id']}/clore", headers=ha).json()["statut"] == "clos"
    assert org and org_b


def test_rappel_1000_lots_en_moins_de_2_secondes(client, admin):
    """A8.9 : arbre de 1 000 lots (1 racine, 9 enfants, 81 petits-enfants, 909 arrière-petits-enfants)."""
    h, org, p, racine = producteur_avec_lot(client, admin)
    with FabriqueSession() as s:
        racine_id = s.scalar(select(Lot.id).where(Lot.code == racine["code"]))
        org_id = uuid.UUID(org)
        niveaux, compteur = [[racine_id]], 0
        for largeur in (9, 81, 909):
            niveau = []
            for i in range(largeur):
                compteur += 1
                parent = niveaux[-1][i % len(niveaux[-1])]
                y = Lot(
                    code=f"TB-ACJ-2026-R{compteur:05d}",
                    filiere="anacarde",
                    quantite_kg_initiale=1,
                    quantite_kg_courante=1,
                    statut="cree",
                    detenteur_org_id=org_id,
                    proprietaire_org_id=org_id,
                    hash_courant=H_0,
                )
                s.add(y)
                s.flush()
                s.add(LotLien(parent_id=parent, enfant_id=y.id, type="division", quantite_kg=1))
                niveau.append(y.id)
            niveaux.append(niveau)
        # Bruit : 500 lots sans lien avec le lot rappelé
        autre = s.scalar(select(Organisation.id).where(Organisation.id != org_id).limit(1))
        for i in range(500):
            s.add(
                Lot(
                    code=f"TB-ACJ-2026-B{i:05d}",
                    filiere="anacarde",
                    quantite_kg_initiale=1,
                    quantite_kg_courante=1,
                    detenteur_org_id=autre,
                    proprietaire_org_id=autre,
                    hash_courant=H_0,
                )
            )
        s.commit()
        assert s.scalar(select(func.count()).select_from(LotParcelle)) == 1
    ha, _ = auditeur(client, admin)
    # Appel de chauffe sur un lot sans lien : le tout premier appel d'une route coûte ≈ 1 s sur la machine de
    # développement (imports, compilation des requêtes). Une API en service est chaude : on mesure ensuite.
    assert (
        client.get(f"{API}/rappels/apercu", headers=ha, params={"lot": "TB-ACJ-2026-B00000"}).json()["nombre"]
        == 1
    )
    debut = time.perf_counter()
    r = client.get(f"{API}/rappels/apercu", headers=ha, params={"lot": racine["code"]})
    duree = time.perf_counter() - debut
    assert r.status_code == 200
    ap = r.json()
    assert ap["nombre"] == 1000 and not any(y["code"].startswith("TB-ACJ-2026-B") for y in ap["lots"])
    assert ap["duree_ms"] < 2000 and duree < 2.0, (ap["duree_ms"], duree)


def test_scan_enrichi_avis_et_pays(client, admin):
    h, _, _, x = producteur_avec_lot(client, admin)
    code = x["code"]
    hc, certif_id = certificateur(client, admin)
    _certificat_emis(client, admin, h, hc, certif_id, standard="fairtrade")
    # Prix déclarés dans les événements → part du producteur (A9.5) : 400 / 800 = 0,5
    for type_, donnees in (
        ("collecte", {"prix_producteur_fcfa_kg": 400}),
        ("pesee", {"prix_fob_fcfa_kg": 800}),
    ):
        r = client.post(f"{API}/lots/{code}/evenements", headers=h, json={"type": type_, "donnees": donnees})
        assert r.status_code == 201, r.text
    s = client.get(f"{API}/scan/{code}").json()
    assert [c["standard"] for c in s["certifications"]] == ["fairtrade"]  # A9.1 / A9.4
    assert s["social"]["part_producteur"] == 0.5 and s["social"]["nb_producteurs"] == 1
    assert "prix_" not in str(s["social"])  # les montants ne sont pas publiés, seulement la part
    env = s["environnement"]
    assert (
        env["carbone_kg_co2e"] >= 0 and env["zero_deforestation"] is True and env["imagerie_simulee"] is True
    )
    assert s["avis"] == {"moyenne": None, "nombre": 0, "commentaires": []}
    assert s["passeport"] == f"/passeport/{code}"
    # Avis : un par appareil et par jour (A9.6)
    url = f"{API}/scan/{code}/avis"
    assert client.post(url, json={"note": 5, "commentaire": "Excellent", "appareil": "a1"}).status_code == 201
    r = client.post(url, json={"note": 1, "appareil": "a1"})
    assert r.status_code == 409 and r.json()["code"] == "avis_deja_donne"
    r = client.post(url, json={"note": 3, "appareil": "a2"}).json()
    assert r["avis"]["moyenne"] == 4.0 and r["avis"]["nombre"] == 2
    assert r["avis"]["commentaires"] == [
        {"note": 5, "commentaire": "Excellent", "jour": date.today().isoformat()}
    ]
    assert client.post(url, json={"note": 6, "appareil": "a3"}).status_code == 422
    # Contrefaçon : lot non exporté scanné hors du Bénin (A9.7)
    assert (
        client.get(f"{API}/scan/{code}", headers={"X-Pays-Client": "BJ"}).json()["alerte_contrefacon"] is None
    )
    s = client.get(f"{API}/scan/{code}", headers={"X-Pays-Client": "FR"}).json()
    assert s["alerte_contrefacon"] == "lot non exporté scanné à l'étranger (FR)"
    with FabriqueSession() as db:
        assert db.scalar(select(Alerte).where(Alerte.type == "contrefacon")) is not None


def test_carbone_et_environnement(client, admin):
    h, _, p, _ = producteur_avec_lot(client, admin)
    # Engrais et traitement saisis avant la récolte, sur la même parcelle
    for intrant in (
        {"nom": "NPK 15-15-15", "categorie": "engrais", "dose": 100, "unite": "kg/ha"},
        {
            "nom": "Lambda-cyhalothrine",
            "categorie": "pesticide",
            "dose": 0.5,
            "unite": "L/ha",
            "delai_avant_recolte_j": 14,
        },
    ):
        r = client.post(
            f"{API}/parcelles/{p['id']}/activites",
            headers=h,
            json={"type": "traitement", "date": "2026-10-01", "intrants": [intrant]},
        )
        assert r.status_code == 201, r.text
    r = client.post(
        f"{API}/parcelles/{p['id']}/activites",
        headers=h,
        json={
            "type": "irrigation",
            "date": "2026-10-05",
            "details": {"volume_m3": 24, "methode": "goutte-à-goutte"},
        },
    )
    assert r.status_code == 201, r.text
    recolte(client, h, p["id"], 500)
    x = lot(client, h, p["id"], 500)
    c = client.get(f"{API}/lots/{x['code']}/carbone", headers=h).json()
    with FabriqueSession() as s:  # superficie exacte (l'API l'arrondit à 4 décimales pour l'affichage)
        ha = s.get(Parcelle, uuid.UUID(p["id"])).superficie_ha
    # Récolte totale 1 500 kg (1 000 + 500), dont 500 dans ce lot : part = 1/3
    # NPK : 100 kg/ha × ha × 1/3 × 0,15 × 4,29 ; insecticide : 0,5 × ha × 1/3 × 18,7
    attendu = ha / 3 * (100 * 0.15 * 4.29 + 0.5 * 18.7)
    assert c["e_intrants"] == pytest.approx(attendu, abs=1e-3)  # A13.1
    assert c["e_transport"] == 0 and c["e_total"] == pytest.approx(attendu, abs=1e-3)
    assert {y["etape"] for y in c["postes"]} == {"production"} and all(y["source"] for y in c["postes"])
    assert any("majorant" in n for n in c["notes"])
    # Agroforesterie et biodiversité (A13.2, A13.5)
    r = client.patch(
        f"{API}/parcelles/{p['id']}", headers=h, json={"arbres_par_ha": 40, "especes_arbres": ["néré"]}
    )
    assert r.status_code == 200 and r.json()["arbres_par_ha"] == 40
    e = client.get(f"{API}/parcelles/{p['id']}/environnement", headers=h).json()
    assert e["eau"]["irrigation_m3"] == 24 and e["eau"]["irrigation_m3_par_ha"] == pytest.approx(
        24 / ha, abs=0.1
    )
    assert e["intrants_chimiques"]["traitements_pesticides"] == 1
    assert e["intrants_chimiques"]["engrais_kg_par_ha"] == pytest.approx(100, abs=1e-3)
    assert e["agroforesterie"] == {"densite_arbres_ha": 40, "classe": "verger_clairseme"}
    assert e["biodiversite"]["especes_arbres"] == ["néré"]
    d = client.get(f"{API}/parcelles/{p['id']}/deforestation", headers=h).json()
    assert (
        d["zero_deforestation"] is True
        and d["simule"] is True
        and "2023/1115" in d["reference_reglementaire"]
    )
    ha2, _ = acteur(client, admin, "+22997100007", "producteur", "Voisin")
    assert client.get(f"{API}/parcelles/{p['id']}/environnement", headers=ha2).status_code == 403
    assert (
        client.patch(f"{API}/parcelles/{p['id']}", headers=h, json={"arbres_par_ha": -1}).status_code == 422
    )


def test_jeton_de_certification(client, admin, noeud_hardhat):
    h, _, _, _ = producteur_avec_lot(client, admin)
    hc, certif_id = certificateur(client, admin)
    cid = _certificat_emis(client, admin, h, hc, certif_id, standard="iso22000")
    r = client.post(f"{API}/certifications/{cid}/jeton", headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["token_id"] >= 0 and r.json()["tx_hash"].startswith("0x")
    assert client.post(f"{API}/certifications/{cid}/jeton", headers=h).status_code == 409
    with FabriqueSession() as s:
        assert s.get(Certification, uuid.UUID(cid)).jeton_id is not None
    assert Notification  # notifications créées au fil du workflow (vérifiées dans les autres tests)
