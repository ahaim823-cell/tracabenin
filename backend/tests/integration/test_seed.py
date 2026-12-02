"""Seed de démonstration : communes imposées, lot vedette complet et intègre, idempotence."""

from sqlalchemy import func, select

from app.db import FabriqueSession
from app.formules.chainage import chainer
from app.modeles import Alerte, Evenement, Lot, Parametre, Parcelle
from app.scripts.seed import COMMUNES, seeder
from tests.integration.conftest import connecter

API = "/api/v1"


def test_seed_reduit_communes_lot_vedette_et_idempotence(client):
    with FabriqueSession() as s:
        # Données propres (sans les fraudes injectées, testées dans test_ia_anomalies.py)
        resultat = seeder(s, nb_producteurs=25, fraudes=False)
        s.commit()
    assert resultat["deja_fait"] is False
    # 24 producteurs génériques × 2 parcelles + 2 parcelles vedettes
    assert resultat["parcelles"] == 50
    with FabriqueSession() as s:
        communes = set(s.scalars(select(Parcelle.commune).distinct()))
        assert communes == {c[0] for c in COMMUNES}
        for commune, _, filiere, *_ in COMMUNES:
            assert set(s.scalars(select(Parcelle.filiere).where(Parcelle.commune == commune).distinct())) == {
                filiere
            }
        code = s.get(Parametre, "lot_vedette").valeur
        vedette = s.scalar(select(Lot).where(Lot.code == code))
        assert (vedette.statut, vedette.grade, vedette.filiere) == ("exporte", "A", "anacarde")
        evts = s.scalars(
            select(Evenement).where(Evenement.lot_id == vedette.id).order_by(Evenement.sequence)
        ).all()
        types = [e.type for e in evts]
        for etape in (
            "recolte",
            "collecte",
            "sechage",
            "stockage",
            "conditionnement",
            "transport",
            "douane",
            "export",
        ):
            assert etape in types
        assert "livraison" in types and types.count("transfert") == 4
        assert chainer([e.contenu_hache for e in evts])[-1] == vedette.hash_courant
        assert [e.horodatage for e in evts] == sorted(e.horodatage for e in evts)
        # Aucune fausse alerte dans les données propres
        assert s.scalar(select(func.count()).select_from(Alerte)) == 0
    # Idempotent
    with FabriqueSession() as s:
        assert seeder(s, nb_producteurs=25) == {"deja_fait": True}
    # Les comptes de démonstration fonctionnent ; l'exportateur voit le lot vedette et son intégrité
    h = connecter(client, "+22997000005")
    integ = client.get(f"{API}/lots/{code}/integrite", headers=h).json()
    assert integ["integre"] is True
    bilan = client.get(f"{API}/lots/{code}/bilan-matiere", headers=h).json()
    assert bilan["anomalie"] is False
    # Le producteur de démonstration voit la carte de ses parcelles, l'admin voit toute la carte
    assert (
        len(
            client.get(f"{API}/parcelles/carte", headers=connecter(client, "+22997000001")).json()["features"]
        )
        == 2
    )
    assert (
        len(
            client.get(f"{API}/parcelles/carte", headers=connecter(client, "+22990000000")).json()["features"]
        )
        == 50
    )
    # P6 : diffusions, événement, forum, attestation et litige de démonstration visibles des comptes
    hk = connecter(client, "+22997000001")
    assert {d["titre"] for d in client.get(f"{API}/diffusions", headers=hk).json()} >= {
        "Collecte des noix samedi"
    }
    assert [e["titre"] for e in client.get(f"{API}/evenements", headers=hk).json()] == [
        "Atelier séchage et stockage"
    ]
    assert len(client.get(f"{API}/forum", headers=hk).json()) == 2
    assert client.get(f"{API}/formation/attestations", headers=hk).json()[0]["numero"] == "ATT-2026-DEMO01"
    assert client.get(f"{API}/messages", headers=hk).json()[0]["non_lus"] == 1
    litiges = client.get(f"{API}/litiges", headers=connecter(client, "+22997000005")).json()
    assert [(x["numero"], x["statut"]) for x in litiges] == [("LIT-2026-DEMO01", "en_instruction")]
