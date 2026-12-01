"""Intégration P5 : annuaire et annonces, enchères, contrat payé par mobile money (webhook signé), séquestre sur un
vrai nœud Hardhat, consentements, profil financier, crédit et remboursements, assurance indicielle, subventions,
prix de référence, simulateur de valeur captée, bouton « commander » de la page de scan."""

import json
import uuid
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select

from app.blockchain import service as bc
from app.db import FabriqueSession
from app.economie import paiements
from app.economie.contrats import identifiant_contrat
from app.economie.regles import WEI_PAR_FCFA
from app.modeles import Ancrage, Annonce, Lot, SmsSimule
from tests.integration.aides_p1 import acteur, producteur_avec_lot

API = "/api/v1"


def acheteur(client, admin, tel="+22997300001", nom="Acheteur Test"):
    return acteur(client, admin, tel, "acheteur", nom)


def banque(client, admin, tel="+22997300002"):
    return acteur(client, admin, tel, "banque", "Banque Test")


def offre_du_lot(client, h, code, prix=400, **extra):
    corps = {
        "type": "offre",
        "filiere": "anacarde",
        "lot": code,
        "quantite_kg": 1000,
        "prix_fcfa_kg": prix,
        **extra,
    }
    r = client.post(f"{API}/annonces", headers=h, json=corps)
    assert r.status_code == 201, r.text
    return r.json()


def test_annuaire_annonces_et_mise_en_relation(client, admin):
    h, org, _, lot = producteur_avec_lot(client, admin)
    ha, _ = acheteur(client, admin)
    # Annuaire (A10.1) : le producteur détient 1 000 kg disponibles
    r = client.get(f"{API}/annuaire", headers=ha, params={"filiere": "anacarde", "region": "Savalou"}).json()
    assert [(x["organisation_id"], x["volume_disponible_kg"]) for x in r] == [(org, 1000.0)]
    assert client.get(f"{API}/annuaire", headers=ha, params={"volume_min": 5000}).json() == []
    assert client.get(f"{API}/annuaire", headers=ha, params={"certification": "bio"}).json() == []
    # Offre (A10.2) : seul le propriétaire met son lot en vente, une seule annonce ouverte par lot
    assert client.post(f"{API}/annonces", headers=ha, json={"type": "offre", "filiere": "anacarde", "lot": lot["code"],
                                                             "quantite_kg": 10, "prix_fcfa_kg": 1}).status_code == 403  # fmt: skip
    a = offre_du_lot(client, h, lot["code"])
    assert a["lot"] == lot["code"] and a["lot_detail"]["chaine_integre"] is True
    r = client.post(f"{API}/annonces", headers=h, json={"type": "offre", "filiere": "anacarde", "lot": lot["code"],
                                                         "quantite_kg": 10, "prix_fcfa_kg": 1})  # fmt: skip
    assert r.status_code == 409
    r = client.post(f"{API}/annonces", headers=h, json={"type": "offre", "filiere": "anacarde", "lot": lot["code"],
                                                         "quantite_kg": 5000, "prix_fcfa_kg": 1})  # fmt: skip
    assert r.status_code in (409, 422)
    # Demande (A10.2) et correspondance (A10.3) : score détaillé
    r = client.post(f"{API}/annonces", headers=ha, json={"type": "demande", "filiere": "anacarde", "quantite_kg": 800,
                                                          "prix_fcfa_kg": 420, "grade_min": None})  # fmt: skip
    assert r.status_code == 201
    demande = r.json()
    corr = client.get(f"{API}/annonces/{demande['id']}", headers=ha).json()["correspondances"]
    assert (
        corr[0]["id"] == a["id"] and corr[0]["score"] == 0.9
    )  # quantité, prix, grade, certifs 1 ; région 0,5
    assert corr[0]["criteres"]["region"] == 0.5
    assert [x["id"] for x in client.get(f"{API}/annonces", headers=ha, params={"type": "offre"}).json()] == [
        a["id"]
    ]
    assert client.post(f"{API}/annonces/{a['id']}/fermer", headers=ha).status_code == 403
    assert client.post(f"{API}/annonces/{a['id']}/fermer", headers=h).json()["statut"] == "close"


def test_enchere_meilleure_offre_gagne_a_l_echeance(client, admin):
    h, _, _, lot = producteur_avec_lot(client, admin)
    ha1, org1 = acheteur(client, admin)
    ha2, org2 = acheteur(client, admin, "+22997300003", "Acheteur Deux")
    fin = (datetime.now(UTC) + timedelta(hours=1)).isoformat()
    a = offre_du_lot(client, h, lot["code"], prix=400, enchere=True, date_fin=fin, prix_reserve=430)
    url = f"{API}/annonces/{a['id']}/encheres"
    assert (
        client.post(url, headers=ha1, json={"montant_fcfa_kg": 399}).status_code == 422
    )  # sous le prix de départ
    assert client.post(url, headers=ha1, json={"montant_fcfa_kg": 420}).status_code == 201
    assert client.post(url, headers=ha2, json={"montant_fcfa_kg": 423}).status_code == 422  # pas minimal de 5
    assert client.post(url, headers=ha2, json={"montant_fcfa_kg": 440}).status_code == 201
    assert (
        client.post(url, headers=h, json={"montant_fcfa_kg": 500}).status_code == 403
    )  # le vendeur ne s'achète pas
    d = client.get(f"{API}/annonces/{a['id']}", headers=h).json()
    assert d["meilleure_offre_fcfa_kg"] == 440 and d["prix_reserve_atteint"] is True
    # L'acheteur dépassé est prévenu
    assert any(
        n["type"] == "enchere"
        for n in client.get(f"{API}/notifications", headers=ha1).json()["notifications"]
    )
    # Pas de clôture avant l'échéance
    assert client.post(f"{API}/annonces/{a['id']}/cloturer", headers=h).status_code == 409
    with FabriqueSession() as s:
        s.get(Annonce, uuid.UUID(a["id"])).date_fin = datetime.now(UTC) - timedelta(minutes=1)
        s.commit()
    assert client.post(url, headers=ha1, json={"montant_fcfa_kg": 500}).status_code == 409  # terminée
    r = client.post(f"{API}/annonces/{a['id']}/cloturer", headers=h).json()
    assert r["annonce"]["statut"] == "attribuee"
    c = client.get(f"{API}/contrats/{r['contrat_id']}", headers=ha2).json()
    assert c["acheteur_org_id"] == org2 and c["prix_fcfa_kg"] == 440 and c["montant_fcfa"] == 440_000
    assert c["signe_vendeur"] is True and c["statut"] == "propose"
    assert client.get(f"{API}/contrats/{r['contrat_id']}", headers=ha1).status_code == 403
    assert org1


def test_contrat_mobile_money_avec_webhook_signe(client, admin):
    h, vendeur, _, lot = producteur_avec_lot(client, admin)
    ha, org_a = acheteur(client, admin)
    a = offre_du_lot(client, h, lot["code"], prix=410)
    r = client.post(f"{API}/contrats", headers=ha, json={"annonce_id": a["id"], "quantite_kg": 1000,
                                                          "mode_paiement": "mobile_money", "date_livraison": "2026-12-20"})  # fmt: skip
    assert r.status_code == 201, r.text
    c = r.json()
    assert c["signe_acheteur"] and not c["signe_vendeur"] and c["montant_fcfa"] == 410_000
    assert c["message_signe"]["hash_lot"] and c["signatures_valides"] is False
    url = f"{API}/contrats/{c['id']}"
    assert client.post(f"{url}/signer", headers=ha).status_code == 409  # déjà signé par l'acheteur
    c = client.post(f"{url}/signer", headers=h).json()  # A10.4
    assert c["statut"] == "signe" and c["signatures_valides"] is True
    assert c["commande"]["statut"] == "en_cours" and c["facture"]["montant_fcfa"] == 410_000
    assert c["facture"]["echeance"] == "2027-01-19"  # livraison + 30 jours
    pdf = client.get(c["facture"]["pdf"].removeprefix(""), headers=ha)
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF") and b"Facture" in pdf.content  # A10.8
    # Livraison : déclarée par le vendeur, réceptionnée par l'acheteur → propriété et garde transférées
    assert client.post(f"{url}/reception", headers=ha).status_code == 409
    assert client.post(f"{url}/livraison", headers=ha).status_code == 403
    assert client.post(f"{url}/livraison", headers=h).json()["livraison_en_attente"] is True
    c = client.post(f"{url}/reception", headers=ha).json()
    assert c["statut"] == "livre" and c["commande"]["statut"] == "livree"
    with FabriqueSession() as s:
        x = s.scalar(select(Lot).where(Lot.code == lot["code"]))
        assert str(x.proprietaire_org_id) == org_a and str(x.detenteur_org_id) == org_a
    evts = client.get(f"{API}/lots/{lot['code']}/evenements", headers=ha).json()
    assert [e["type"] for e in evts][-3:] == ["transfert", "transfert", "livraison"]
    # Paiement MTN SIMULÉ (A10.7) : en attente, puis échec, puis succès
    corps = {
        "objet_type": "facture",
        "objet_id": c["facture"]["id"],
        "canal": "mtn",
        "telephone": "+22997300001",
    }
    assert client.post(f"{API}/paiements", headers=h, json=corps).status_code == 403  # le vendeur ne paie pas
    assert client.post(f"{API}/paiements", headers=ha, json={**corps, "telephone": None}).status_code == 422
    p1 = client.post(f"{API}/paiements", headers=ha, json=corps).json()
    assert p1["statut"] == "en_attente" and p1["telephone"] == "+22997****01"
    r = client.post(
        f"{API}/simulateurs/paiements/{p1['reference']}", headers=ha, json={"issue": "echec"}
    ).json()
    assert r["paiement"]["statut"] == "echec" and r["paiement"]["motif_echec"] == "Solde insuffisant"
    assert client.get(url, headers=ha).json()["facture"]["statut"] == "emise"
    p2 = client.post(f"{API}/paiements", headers=ha, json={**corps, "canal": "moov"}).json()
    # Webhook : signature fausse refusée ; vraie signature acceptée ; notification rejouée sans effet
    brut = json.dumps({"reference": p2["reference"], "statut": "succes"}).encode()
    r = client.post(f"{API}/paiements/webhook-simule", content=brut, headers={"X-Signature": "0" * 64})
    assert r.status_code == 401
    r = client.post(
        f"{API}/paiements/webhook-simule", content=brut, headers={"X-Signature": paiements.signature(brut)}
    )
    assert r.json() == {"reference": p2["reference"], "statut": "succes", "deja_traite": False}
    r = client.post(
        f"{API}/paiements/webhook-simule", content=brut, headers={"X-Signature": paiements.signature(brut)}
    )
    assert r.json()["deja_traite"] is True
    c = client.get(url, headers=h).json()
    assert c["statut"] == "paye" and c["facture"]["statut"] == "payee" and c["commande"]["statut"] == "payee"
    assert [p["statut"] for p in c["paiements"]] == ["echec", "succes"]
    assert any(
        n["type"] == "paiement" for n in client.get(f"{API}/notifications", headers=h).json()["notifications"]
    )
    assert len(client.get(f"{API}/paiements", headers=h).json()) == 2
    assert client.post(f"{API}/paiements", headers=ha, json=corps).status_code == 409  # déjà payée
    # Prix observés sur la plateforme (A10.9) : le contrat signé compte
    prix = client.get(f"{API}/prix", headers=h, params={"filiere": "anacarde"}).json()
    assert prix["demo"] is True and len(prix["reference"]) == 36
    assert prix["plateforme"][-1]["prix_fcfa_kg"] == 410 and prix["plateforme"][-1]["contrats"] == 1
    assert vendeur


def test_sequestre_libere_a_la_livraison_validee(client, admin, noeud_hardhat):
    """A10.6 : fonds bloqués dans le contrat Sequestre, libérés quand la livraison ancrée est validée."""
    h, vendeur, _, lot = producteur_avec_lot(client, admin)
    ha, _ = acheteur(client, admin)
    hc, coop = acteur(client, admin, "+22997300009", "cooperative", "Coop Validatrice")
    assert (
        client.post(f"{API}/admin/noeuds", headers=admin, json={"organisation_id": coop}).status_code == 201
    )
    a = offre_du_lot(client, h, lot["code"], prix=400)
    c = client.post(
        f"{API}/contrats", headers=ha, json={"annonce_id": a["id"], "mode_paiement": "sequestre"}
    ).json()
    url = f"{API}/contrats/{c['id']}"
    assert client.post(f"{url}/sequestre", headers=ha).status_code == 409  # pas encore signé
    client.post(f"{url}/signer", headers=h)
    assert client.post(f"{url}/livraison", headers=h).status_code == 409  # attendre le dépôt
    r = client.post(f"{url}/sequestre", headers=ha)
    assert r.status_code == 200, r.text
    c = r.json()
    assert c["statut"] == "en_sequestre" and c["escrow_tx"].startswith("0x")
    assert c["sequestre"] == {
        **c["sequestre"],
        "etat": "depose",
        "montant_fcfa": 400_000,
        "livraison_confirmee": False,
    }
    # Paiement par mobile money refusé : ce contrat est payé par séquestre
    corps = {
        "objet_type": "facture",
        "objet_id": c["facture"]["id"],
        "canal": "mtn",
        "telephone": "+22997300001",
    }
    assert client.post(f"{API}/paiements", headers=ha, json=corps).status_code == 409
    r = client.post(f"{url}/liberer", headers=h)
    assert r.status_code == 409 and r.json()["code"] == "livraison_non_confirmee"
    client.post(f"{url}/livraison", headers=h)
    assert client.post(f"{url}/reception", headers=ha).json()["statut"] == "livre"
    with FabriqueSession() as s:
        bc.traiter_file(s, noeud_hardhat, limite=1000)
        s.commit()
        livraison = s.scalar(
            select(Ancrage)
            .where(Ancrage.objet_id == lot["code"], Ancrage.livraison.is_(True))
            .order_by(Ancrage.cree_le.desc())
        )
        adresse_vendeur = bc.adresse_organisation(
            s, s.get(__import__("app.modeles", fromlist=["Organisation"]).Organisation, uuid.UUID(vendeur))
        )
        s.commit()
    solde_avant = noeud_hardhat.w3.eth.get_balance(adresse_vendeur)
    # Liste des livraisons à valider par le nœud (écran des validateurs)
    assert client.get(f"{API}/ancrages/livraisons", headers=h).status_code == 403  # pas un nœud
    a_valider = {x["lot"]: x for x in client.get(f"{API}/ancrages/livraisons", headers=hc).json()}
    assert a_valider[lot["code"]]["valide_par_moi"] is False and a_valider[lot["code"]]["livre"] is False
    r = client.post(f"{API}/ancrages/{livraison.id}/valider", headers=hc).json()
    assert r["livre"] is True and r["sequestres_liberes"] == [c["numero"]]
    apres = {x["lot"]: x for x in client.get(f"{API}/ancrages/livraisons", headers=hc).json()}[lot["code"]]
    assert apres["valide_par_moi"] is True and apres["livre"] is True and apres["validations"] == 1
    c = client.get(url, headers=ha).json()
    assert c["statut"] == "paye" and c["escrow_etat"] == "libere" and c["liberation_tx"].startswith("0x")
    assert c["facture"]["statut"] == "payee" and c["paiements"][0]["canal"] == "sequestre"
    assert c["paiements"][0]["statut"] == "succes" and c["sequestre"]["etat"] == "libere"
    assert noeud_hardhat.w3.eth.get_balance(adresse_vendeur) - solde_avant == 400_000 * WEI_PAR_FCFA
    with FabriqueSession() as s:
        adresses = bc.assurer_deploiement(s, noeud_hardhat)
    depot = (
        noeud_hardhat.contrat("Sequestre", adresses["Sequestre"])
        .functions.depots(identifiant_contrat(c["numero"]))
        .call()
    )
    assert depot[5] == 2  # Etat.Libere sur la chaîne
    # Un lot déjà marqué livré ne peut plus servir de condition de séquestre
    hb, _ = acheteur(client, admin, "+22997300004", "Acheteur Trois")
    c2 = client.post(f"{API}/contrats", headers=ha, json={"lot": lot["code"], "role": "vendeur", "contrepartie_org_id":
                     client.get(f"{API}/moi", headers=hb).json()["organisation"]["id"], "quantite_kg": 100,
                     "prix_fcfa_kg": 500, "mode_paiement": "sequestre"}).json()  # fmt: skip
    client.post(f"{API}/contrats/{c2['id']}/signer", headers=hb)
    r = client.post(f"{API}/contrats/{c2['id']}/sequestre", headers=hb)
    assert r.status_code == 409 and r.json()["code"] == "lot_deja_livre"


def test_consentement_profil_et_score_revoques_immediatement(client, admin):
    h, org, _, _ = producteur_avec_lot(client, admin)
    hb, banque_id = banque(client, admin)
    profil = f"{API}/finance/profil/{org}"
    assert client.get(profil, headers=hb).status_code == 403
    assert client.get(f"{API}/ia/scores/credit/{org}", headers=hb).status_code == 403
    p = client.get(profil, headers=h).json()  # le producteur voit son propre profil (A11.1)
    assert (
        p["superficie_ha"] > 0
        and p["lots_crees"] == 1
        and p["recolte_12_mois_kg"] == 1000
        and "score_credit" in p
    )
    # Données de production seulement : profil sans score
    c1 = client.post(
        f"{API}/consentements",
        headers=h,
        json={"beneficiaire_org_id": banque_id, "portee": "donnees_production"},
    ).json()
    assert "score_credit" not in client.get(profil, headers=hb).json()
    assert client.get(f"{API}/ia/scores/credit/{org}", headers=hb).status_code == 403
    c2 = client.post(
        f"{API}/consentements", headers=h, json={"beneficiaire_org_id": banque_id, "portee": "score_credit"}
    ).json()
    assert (
        client.post(
            f"{API}/consentements",
            headers=h,
            json={"beneficiaire_org_id": banque_id, "portee": "score_credit"},
        ).status_code
        == 409
    )
    assert 0 <= client.get(profil, headers=hb).json()["score_credit"]["valeur"] <= 1
    assert client.get(f"{API}/ia/scores/credit/{org}", headers=hb).status_code == 200  # A11.2
    # Retrait → 403 immédiatement pour le financeur ; le financeur ne retire pas à la place du producteur
    assert client.post(f"{API}/consentements/{c2['id']}/retirer", headers=hb).status_code == 403
    assert client.post(f"{API}/consentements/{c2['id']}/retirer", headers=h).json()["actif"] is False
    assert client.get(f"{API}/ia/scores/credit/{org}", headers=hb).status_code == 403
    assert "score_credit" not in client.get(profil, headers=hb).json()
    client.post(f"{API}/consentements/{c1['id']}/retirer", headers=h)
    assert client.get(profil, headers=hb).status_code == 403
    assert [x["actif"] for x in client.get(f"{API}/consentements", headers=hb).json()] == [False, False]
    # Un producteur ne donne pas son consentement à un autre producteur
    _, autre = acteur(client, admin, "+22997300005", "producteur", "Autre")
    assert (
        client.post(
            f"{API}/consentements", headers=h, json={"beneficiaire_org_id": autre, "portee": "score_credit"}
        ).status_code
        == 422
    )


def test_credit_echeancier_remboursements_et_tableau_financeur(client, admin):
    h, org, _, lot = producteur_avec_lot(client, admin)
    hb, banque_id = banque(client, admin)
    r = client.post(f"{API}/credits", headers=h, json={"financeur_org_id": banque_id, "type": "microcredit",
                                                        "montant_fcfa": 600_000, "duree_mois": 6, "objet": "Intrants"})  # fmt: skip
    assert r.status_code == 201
    cid = r.json()["id"]
    assert (
        client.post(
            f"{API}/credits/{cid}/decision", headers=h, json={"accorde": True, "taux_annuel": 0.12}
        ).status_code
        == 403
    )
    c = client.post(
        f"{API}/credits/{cid}/decision", headers=hb, json={"accorde": True, "taux_annuel": 0}
    ).json()
    assert c["statut"] == "accorde" and [e["montant_fcfa"] for e in c["echeances"]] == [100_000] * 6  # A11.6
    assert (
        client.post(f"{API}/credits/{cid}/decision", headers=hb, json={"accorde": False}).status_code == 409
    )
    # Remboursement de 250 000 FCFA par Celtiis SIMULÉ : imputé sur les échéances les plus anciennes
    p = client.post(f"{API}/paiements", headers=h, json={"objet_type": "remboursement", "objet_id": cid, "canal": "celtiis",
                                                          "telephone": "+22997100001", "montant_fcfa": 250_000}).json()  # fmt: skip
    client.post(f"{API}/simulateurs/paiements/{p['reference']}", headers=h, json={"issue": "succes"})
    c = client.get(f"{API}/credits/{cid}", headers=h).json()
    assert [(e["paye_fcfa"], e["payee"]) for e in c["echeances"][:3]] == [
        (100_000, True),
        (100_000, True),
        (50_000, False),
    ]
    assert c["restant_du_fcfa"] == 350_000
    # Financement sur contrat (A11.4) : 70 % au plus d'un contrat signé
    ha, _ = acheteur(client, admin)
    a = offre_du_lot(client, h, lot["code"], prix=500)
    ct = client.post(f"{API}/contrats", headers=ha, json={"annonce_id": a["id"]}).json()
    corps = {"financeur_org_id": banque_id, "type": "sur_contrat", "montant_fcfa": 300_000, "duree_mois": 3,
             "objet": "Préfinancement de la récolte vendue", "contrat_id": ct["id"]}  # fmt: skip
    assert client.post(f"{API}/credits", headers=h, json=corps).status_code == 422  # contrat pas encore signé
    client.post(f"{API}/contrats/{ct['id']}/signer", headers=h)
    assert (
        client.post(f"{API}/credits", headers=h, json={**corps, "montant_fcfa": 400_000}).status_code == 422
    )  # > 350 000
    assert client.post(f"{API}/credits", headers=h, json=corps).status_code == 201
    # Tableau du financeur (A11.7)
    t = client.get(f"{API}/finance/tableau", headers=hb).json()
    assert t["indicateurs"] == {
        "demandes_en_attente": 1,
        "credits_actifs": 1,
        "encours_fcfa": 350_000,
        "credits_en_retard": 0,
        "rembourse_fcfa": 250_000,
        "montant_accorde_fcfa": 600_000,
    }
    assert client.get(f"{API}/finance/tableau", headers=h).status_code == 403
    assert org


def test_assurance_indicielle_declenchement_automatique(client, admin):
    h, _, _, _ = producteur_avec_lot(client, admin)
    hb, _ = banque(client, admin)
    debut, fin = date(2026, 7, 1), date(2026, 7, 31)
    corps = {"filiere": "anacarde", "commune": "Savalou", "periode_debut": debut.isoformat(),
             "periode_fin": fin.isoformat(), "indemnite_fcfa": 200_000}  # fmt: skip
    seche = client.post(
        f"{API}/assurances", headers=h, json={**corps, "seuil_mm": 10_000}
    ).json()  # seuil jamais atteint
    humide = client.post(
        f"{API}/assurances", headers=h, json={**corps, "seuil_mm": 0.1}
    ).json()  # seuil toujours atteint
    assert seche["prime_fcfa"] == 16_000 and seche["simule"] is True  # 8 % de l'indemnité
    assert (
        client.post(
            f"{API}/assurances", headers=h, json={**corps, "commune": "Paris", "seuil_mm": 5}
        ).status_code
        == 422
    )
    assert client.post(f"{API}/assurances/evaluer", headers=h).status_code == 403
    r = client.post(
        f"{API}/assurances/evaluer", headers=hb, params={"aujourd_hui": "2026-08-05"}
    ).json()  # A11.5
    statuts = {x["police"]: x["statut"] for x in r}
    assert statuts == {seche["id"]: "declenchee", humide["id"]: "expiree"}
    polices = {p["id"]: p for p in client.get(f"{API}/assurances", headers=h).json()}
    d = polices[seche["id"]]["declenchement"]
    assert d["montant_fcfa"] == 200_000 and d["valeur_indice"] == polices[seche["id"]]["pluie_cumulee_mm"]
    assert any(
        n["type"] == "assurance"
        for n in client.get(f"{API}/notifications", headers=h).json()["notifications"]
    )
    with FabriqueSession() as s:
        assert (
            s.scalar(select(SmsSimule).where(SmsSimule.contenu.contains("Assurance déclenchée"))) is not None
        )
    assert (
        client.post(f"{API}/assurances/evaluer", headers=hb, params={"aujourd_hui": "2026-08-06"}).json()
        == []
    )


def test_subventions_eligibilite_et_versement(client, admin):
    h, _, _, _ = producteur_avec_lot(client, admin)  # 1 parcelle de ≈ 1,2 ha, conventionnelle, KYC vérifié
    hi, _ = acteur(client, admin, "+22997300006", "institution", "Ministère Test")
    prog = {p["code"]: p for p in client.get(f"{API}/subventions/programmes", headers=h).json()}
    assert prog["INTRANTS-DEMO"]["eligibilite"]["eligible"] is True and prog["INTRANTS-DEMO"]["demo"] is True
    assert prog["BIO-DEMO"]["eligibilite"]["criteres"]["parcelle_bio_ou_conversion"] is False
    s1 = client.post(f"{API}/subventions", headers=h, json={"programme": "INTRANTS-DEMO"}).json()
    s2 = client.post(f"{API}/subventions", headers=h, json={"programme": "BIO-DEMO"}).json()
    assert s1["statut"] == "demandee" and s2["statut"] == "refusee"  # A11.8 : non éligible → refusée
    assert (
        client.post(f"{API}/subventions", headers=h, json={"programme": "INTRANTS-DEMO"}).status_code == 409
    )
    assert (
        client.post(f"{API}/subventions/{s1['id']}/decision", headers=h, json={"accorde": True}).status_code
        == 403
    )
    r = client.post(
        f"{API}/subventions/{s1['id']}/decision",
        headers=hi,
        json={"accorde": True, "telephone": "+22997100001"},
    )
    assert r.json()["statut"] == "versee"
    paie = client.get(f"{API}/paiements", headers=h).json()
    assert (
        paie[0]["objet_type"] == "subvention"
        and paie[0]["statut"] == "succes"
        and paie[0]["montant_fcfa"] == 75_000
    )


def test_simulateur_public_et_bouton_commander(client, admin):
    r = client.post(
        f"{API}/simulateur-valeur", json={"quantite_kg": 1000, "prix_base_fcfa_kg": 400}
    ).json()  # A19.2
    assert (r["revenu_sans"], r["revenu_avec"], r["gain"]) == (300_000, 401_800, 101_800)
    assert r["hypotheses"]["part_intermediaires_sans"] == 0.25 and r["avertissement"]
    r = client.post(f"{API}/simulateur-valeur", json={"filiere": "soja"}).json()
    assert r["hypotheses"]["source_prix"].startswith("dernier prix de référence") and r["revenu_sans"] > 0
    h, _, _, lot = producteur_avec_lot(client, admin)
    s = client.get(f"{API}/scan/{lot['code']}").json()
    assert s["commander"] == {"annonce_id": None, "lien": "/marche?filiere=anacarde"}
    a = offre_du_lot(client, h, lot["code"])
    s = client.get(f"{API}/scan/{lot['code']}").json()  # A9.8
    assert s["commander"] == {"annonce_id": a["id"], "lien": f"/marche/annonces/{a['id']}"}
