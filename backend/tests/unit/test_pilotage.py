"""Tests unitaires P6 : KPI calculés à la main, badges et niveaux, label, Web Push (vecteur RFC 8291), règles
d'alerte, classeur Excel, correction des quiz."""

import io
import zipfile
from datetime import UTC, datetime, timedelta
from xml.etree import ElementTree

import pytest
from cryptography.hazmat.primitives.asymmetric import ec

from app.formules import gamification, kpi
from app.pilotage import formation_contenu, rapports, webpush
from app.pilotage.alertes_metier import baisse_prix, transport_en_retard

T0 = datetime(2026, 11, 1, 8, 0, tzinfo=UTC)


# --- KPI (A12.6) : jeux calculés à la main -----------------------------------------------------------------


def test_taux_conformite_a_la_main():
    # 5 lots évalués : 3 conformes → 3/5 = 0,6
    assert kpi.taux_conformite([True, False, True, True, False]) == pytest.approx(0.6)
    assert kpi.taux_conformite([]) is None


def test_taux_rejet_ignore_les_transferts_en_attente():
    # 4 conclus (3 effectifs, 1 refusé) ; 2 en attente ignorés → 1/4 = 0,25
    statuts = ["effectif", "refuse", "en_attente", "effectif", "effectif", "en_attente"]
    assert kpi.taux_rejet(statuts) == pytest.approx(0.25)
    assert kpi.taux_rejet(["en_attente"]) is None


def test_temps_moyen_transit_a_la_main():
    # 10 h, 20 h et 6 h 30 → (10 + 20 + 6,5) / 3 = 12,1666… h ; le trajet incomplet est ignoré
    trajets = [
        (T0, T0 + timedelta(hours=10)),
        (T0, T0 + timedelta(hours=20)),
        (T0, T0 + timedelta(hours=6, minutes=30)),
        (T0, None),
    ]
    assert kpi.temps_moyen_transit_h(trajets) == pytest.approx(36.5 / 3)
    assert kpi.temps_moyen_transit_h([]) is None
    with pytest.raises(ValueError):
        kpi.temps_moyen_transit_h([(T0, T0 - timedelta(hours=1))])


def test_part_valeur_producteur_ponderee_a_la_main():
    # Lot 1 : 1 000 kg, 400 / 750 FCFA/kg ; lot 2 : 3 000 kg, 500 / 800 FCFA/kg
    # part = (1000·400 + 3000·500) / (1000·750 + 3000·800) = 1 900 000 / 3 150 000 = 0,603174…
    ventes = [(1000, 400, 750), (3000, 500, 800)]
    assert kpi.part_valeur_producteur(ventes) == pytest.approx(1_900_000 / 3_150_000)
    # Différente de la moyenne simple des parts (0,5333 + 0,625) / 2 = 0,5792 : la pondération compte
    assert kpi.part_valeur_producteur(ventes) != pytest.approx((400 / 750 + 500 / 800) / 2)
    assert kpi.part_valeur_producteur([]) is None
    with pytest.raises(ValueError):
        kpi.part_valeur_producteur([(10, 400, 0)])


def test_variation_entre_saisons():
    assert kpi.variation(120.0, 100.0) == pytest.approx(0.2)
    assert kpi.variation(80.0, 100.0) == pytest.approx(-0.2)
    assert kpi.variation(80.0, 0) is None


# --- Badges, niveaux, label (A19.5, A19.6) -----------------------------------------------------------------


def test_badges_et_niveau_a_la_main():
    stats = {
        "nb_lots": 6,
        "nb_lots_ancres": 5,
        "nb_attestations": 1,
        "nb_parcelles": 2,
        "parcelles_conformes": True,
        "nb_lots_grade_a": 2,
        "score_c": 0.82,
        "nb_contrats_payes": 0,
    }
    obtenus = gamification.badges_obtenus(stats)
    assert obtenus == [
        "premier_lot",
        "tracabilite_complete",
        "producteur_forme",
        "zero_deforestation",
        "conforme",
    ]
    # 10 + 40 + 30 + 50 + 80 = 210 points → niveau argent (≥ 150), or à 300 : 90 points manquants
    assert gamification.points(obtenus) == 210
    assert gamification.niveau(210) == "argent"
    assert gamification.prochain_niveau(210) == ("or", 90)


def test_niveaux_aux_bornes():
    assert gamification.niveau(0) == "debutant"
    assert gamification.niveau(49) == "debutant"
    assert gamification.niveau(50) == "bronze"
    assert gamification.niveau(150) == "argent"
    assert gamification.niveau(300) == "or"
    assert gamification.prochain_niveau(400) is None
    assert gamification.points(list(gamification.BADGES)) == 360


def test_badges_non_obtenus_sans_parcelle():
    # Aucune parcelle : pas de badge « zéro déforestation » même si la liste vide est « toute conforme »
    assert "zero_deforestation" not in gamification.badges_obtenus(
        {"nb_parcelles": 0, "parcelles_conformes": True}
    )


def test_label_made_in_benin():
    assert gamification.label_made_in_benin(0.8, True) is True
    assert gamification.label_made_in_benin(0.79, True) is False
    assert gamification.label_made_in_benin(0.95, False) is False
    assert gamification.label_made_in_benin(None, True) is False


# --- Web Push (RFC 8291, annexe A) -------------------------------------------------------------------------

D = webpush.b64url_decoder
CLE_AS = "yfWPiYE-n46HLnH0KqZOF1fJJU3MYrct3AELtAQ-oRw"
CLE_UA = "q1dXpw3UpT5VOmu_cf_v6ih07Aems3njxI-JWgLcM94"
PUB_UA = "BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcxaOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4"
AUTH = "BTBZMqHH6r4Tts7J_aSIgg"
SEL = "DGv6ra1nlYgDCS1FRnbzlw"
ATTENDU = (
    "DGv6ra1nlYgDCS1FRnbzlwAAEABBBP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6e3vCYLocInmYWAmS6TlzAC8wEqKK6PBru"
    "3jl7A_yl95bQpu6cVPTpK4Mqgkf1CXztLVBSt2Ks3oZwbuwXPXLWyouBWLVWGNWQexSgSxsj_Qulcy4a-fN"
)


def _cle(brut: str) -> ec.EllipticCurvePrivateKey:
    return ec.derive_private_key(int.from_bytes(D(brut), "big"), ec.SECP256R1())


def test_web_push_reproduit_le_vecteur_de_la_rfc_8291():
    corps = webpush.chiffrer_message(
        b"When I grow up, I want to be a watermelon", PUB_UA, AUTH, cle_ephemere=_cle(CLE_AS), sel=D(SEL)
    )
    assert webpush.b64url(corps) == ATTENDU


def test_web_push_aller_retour_et_cle_differente_refusee():
    ua = ec.generate_private_key(ec.SECP256R1())
    pub = webpush.b64url(webpush._publique_brute(ua.public_key()))
    auth = webpush.b64url(b"0123456789abcdef")
    corps = webpush.chiffrer_message("Récolte prête ✓".encode(), pub, auth)
    assert webpush.dechiffrer_message(corps, ua, auth) == "Récolte prête ✓".encode()
    # Un autre navigateur ne peut pas lire le message
    with pytest.raises(Exception):  # noqa: B017  (InvalidTag de cryptography)
        webpush.dechiffrer_message(corps, ec.generate_private_key(ec.SECP256R1()), auth)


def test_web_push_message_trop_long_refuse():
    ua = ec.generate_private_key(ec.SECP256R1())
    pub = webpush.b64url(webpush._publique_brute(ua.public_key()))
    with pytest.raises(ValueError):
        webpush.chiffrer_message(b"x" * 5000, pub, webpush.b64url(b"0123456789abcdef"))


# --- Règles d'alerte (A14.2) ------------------------------------------------------------------------------


def test_baisse_de_prix_au_dela_de_10_pour_cent():
    assert baisse_prix(440, 500) is True  # −12 %
    assert baisse_prix(450, 500) is False  # −10 % exactement : pas d'alerte (strictement supérieur)
    assert baisse_prix(520, 500) is False
    assert baisse_prix(100, 0) is False


def test_transport_en_retard():
    assert transport_en_retard(T0, T0 + timedelta(hours=49), 48) is True
    assert transport_en_retard(T0, T0 + timedelta(hours=48), 48) is False
    assert transport_en_retard(T0, T0 + timedelta(hours=500), None) is False


# --- Rapports Excel (A12.7) --------------------------------------------------------------------------------

NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


def test_classeur_excel_valide_et_lisible():
    tableau = {
        "kpi": {"taux_conformite": 0.6, "taux_rejet": None},
        "indicateurs": {
            "volumes_par_filiere": [{"filiere": "anacarde", "kg": 1200.5}, {"filiere": "karite", "kg": 300}],
            "conformite": {"non_conformites": {"ouverte": 2}, "certifications_valides": 4},
        },
    }
    feuilles = rapports.sections(tableau)
    assert [f[0] for f in feuilles] == ["KPI", "Volumes par filiere", "Conformite"]
    contenu = rapports.xlsx(feuilles)
    with zipfile.ZipFile(io.BytesIO(contenu)) as z:
        assert z.testzip() is None
        classeur = ElementTree.fromstring(z.read("xl/workbook.xml"))
        assert [s.get("name") for s in classeur.find("m:sheets", NS)] == [
            "KPI",
            "Volumes par filiere",
            "Conformite",
        ]
        feuille = ElementTree.fromstring(z.read("xl/worksheets/sheet2.xml"))
        lignes = feuille.find("m:sheetData", NS)
        b2 = lignes[1][1]
        assert b2.get("r") == "B2" and b2.find("m:v", NS).text == "1200.5"  # nombre conservé comme nombre
        a2 = lignes[1][0]
        assert a2.find("m:is/m:t", NS).text == "anacarde"
        conformite = ElementTree.fromstring(z.read("xl/worksheets/sheet3.xml"))
        textes = [t.text for t in conformite.iter(f"{{{NS['m']}}}t")]
        assert "non_conformites / ouverte" in textes


def test_noms_de_colonnes_excel():
    assert [rapports._colonne(i) for i in (0, 25, 26, 27, 51, 52)] == ["A", "Z", "AA", "AB", "AZ", "BA"]


def test_pdf_de_rapport():
    contenu = rapports.pdf({"kpi": {"taux_rejet": 0.25}, "indicateurs": {}}, "Rapport test")
    assert contenu.startswith(b"%PDF")


# --- Formation (A15.1, A15.3) ------------------------------------------------------------------------------


def test_au_moins_quatre_modules_un_par_filiere_avec_audio_local():
    filieres = {m["filiere"] for m in formation_contenu.MODULES}
    assert {"anacarde", "ananas", "soja", "karite"} <= filieres
    for m in formation_contenu.MODULES:
        assert m["resume_local"]["langue"] in ("fon", "yo")
        assert len(m["quiz"]) == 5
        assert all(0 <= q["reponse"] < len(q["choix"]) for q in m["quiz"])


def test_correction_du_quiz_seuil_70_pour_cent():
    m = formation_contenu.module("anacarde-sechage")
    bonnes = [q["reponse"] for q in m["quiz"]]
    assert formation_contenu.corriger(m, bonnes)[0] == 1.0
    # 4 bonnes sur 5 = 80 % → réussi ; 3 sur 5 = 60 % → échoué
    quatre = bonnes[:4] + [(bonnes[4] + 1) % 3]
    score, justes = formation_contenu.corriger(m, quatre)
    assert score == pytest.approx(0.8) and justes == [True, True, True, True, False]
    assert formation_contenu.reussi(score)
    trois = bonnes[:3] + [(bonnes[3] + 1) % 3, (bonnes[4] + 1) % 3]
    assert not formation_contenu.reussi(formation_contenu.corriger(m, trois)[0])
    assert formation_contenu.reussi(0.7)
