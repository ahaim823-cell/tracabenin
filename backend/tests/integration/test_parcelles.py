"""§2 Exploitations et parcelles : A2.1 à A2.6 (PostGIS réel)."""

import io
import time

import pytest
from PIL import Image

from tests.integration.aides_p1 import API, acteur, carre, exploitation, geojson_carre, image_png, parcelle

# Carré de 0,001° × 0,001° à Savalou (7,93° N). Référence calculée à la main sur l'ellipsoïde WGS84 :
# 1° de latitude à 7,93° ≈ 110 603 m, 1° de longitude ≈ 111 320 × cos(7,9305°) = 110 256 m
# → 110,603 m × 110,256 m = 12 194,6 m² = 1,21946 ha
REFERENCE_HA = 1.21946


def test_fiche_exploitation_complete(client, admin):
    h, org = acteur(client, admin, "+22997000201", "producteur", "Kpèvi")
    e = exploitation(client, h, "Ferme Kpèvi")
    parcelle(client, h, exploitation_id=e["id"], nom="Nord")
    parcelle(client, h, exploitation_id=e["id"], lat=7.95, nom="Sud")
    r = client.patch(
        f"{API}/exploitations/{e['id']}",
        headers=h,
        json={
            "nom": "Ferme Kpèvi",
            "cultures": ["anacarde"],
            "historique": {"creation": 2012, "maïs": "2010-2015"},
        },
    )
    assert r.status_code == 200, r.text
    fiche = client.get(f"{API}/exploitations/{e['id']}", headers=h).json()
    assert fiche["nb_parcelles"] == 2
    assert fiche["superficie_mesuree_ha"] == pytest.approx(2 * REFERENCE_HA, rel=0.01)
    assert (
        fiche["superficie_ha"] == 5 and fiche["cultures"] == ["anacarde"] and fiche["varietes"] == ["Locale"]
    )
    assert fiche["historique"]["creation"] == 2012


def test_superficie_polygone_a_1_pourcent_de_la_reference(client, admin):
    h, _ = acteur(client, admin, "+22997000211", "producteur", "Superficie")
    p = parcelle(client, h)
    assert p["superficie_ha"] == pytest.approx(REFERENCE_HA, rel=0.01)
    assert p["methode_saisie"] == "polygone"
    assert p["geojson"]["type"] == "Polygon"


def test_parcelle_par_marche_gps(client, admin):
    h, _ = acteur(client, admin, "+22997000221", "producteur", "Marcheur")
    e = exploitation(client, h)
    # Points relevés en marchant, avec un doublon et sans refermer la boucle
    points = carre(7.93, 1.97)
    points.insert(1, points[0])
    r = client.post(
        f"{API}/parcelles",
        headers=h,
        json={"exploitation_id": e["id"], "nom": "Marche", "filiere": "anacarde", "points_marche": points},
    )
    assert r.status_code == 201, r.text
    assert r.json()["methode_saisie"] == "marche"
    assert r.json()["superficie_ha"] == pytest.approx(REFERENCE_HA, rel=0.01)


@pytest.mark.parametrize(
    ("corps", "code"),
    [
        ({"points_marche": [[7.93, 1.97], [7.931, 1.97]]}, "polygone_invalide"),  # 2 points
        (
            {"points_marche": [[7.93, 1.97], [7.931, 1.971], [7.931, 1.97], [7.93, 1.971]]},
            "polygone_invalide",
        ),  # contour en « nœud papillon »
        ({"geojson": {"type": "Point", "coordinates": [1.97, 7.93]}}, "geojson_invalide"),
    ],
)
def test_contours_invalides_refuses(client, admin, corps, code):
    h, _ = acteur(client, admin, "+22997000231", "producteur", "Invalide")
    e = exploitation(client, h)
    r = client.post(
        f"{API}/parcelles",
        headers=h,
        json={"exploitation_id": e["id"], "nom": "X", "filiere": "anacarde", **corps},
    )
    assert r.status_code == 422 and r.json()["code"] == code


def test_geojson_et_marche_exclusifs(client, admin):
    h, _ = acteur(client, admin, "+22997000232", "producteur", "Exclusif")
    e = exploitation(client, h)
    r = client.post(
        f"{API}/parcelles",
        headers=h,
        json={
            "exploitation_id": e["id"],
            "nom": "X",
            "filiere": "anacarde",
            "geojson": geojson_carre(7.93, 1.97),
            "points_marche": carre(7.93, 1.97),
        },
    )
    assert r.status_code == 422


def test_chevauchement_superieur_a_5_pourcent_refuse(client, admin):
    h1, _ = acteur(client, admin, "+22997000241", "producteur", "Premier")
    h2, org2 = acteur(client, admin, "+22997000242", "producteur", "Second")
    parcelle(client, h1, lat=7.93, lon=1.97, nom="Parcelle du premier")
    e2 = exploitation(client, h2)
    # Décalage de 0,0005° : la moitié de la nouvelle parcelle recouvre l'ancienne (50 % > 5 %)
    corps = {
        "exploitation_id": e2["id"],
        "nom": "Empiète",
        "filiere": "anacarde",
        "geojson": geojson_carre(7.93, 1.9705),
    }
    r = client.post(f"{API}/parcelles", headers=h2, json=corps)
    assert r.status_code == 409
    erreur = r.json()
    assert erreur["code"] == "chevauchement"
    assert "Parcelle du premier" in erreur["message"] and "5 %" in erreur["message"]
    assert erreur["details"]["conflits"][0]["part"] == pytest.approx(0.5, abs=0.01)
    # Le contrôle préalable donne la même réponse sans rien enregistrer
    v = client.post(
        f"{API}/parcelles/verifier-chevauchement", headers=h2, json={"geojson": corps["geojson"]}
    ).json()
    assert v["accepte"] is False and v["conflits"][0]["part"] == pytest.approx(0.5, abs=0.01)
    # Recouvrement de 3 % (décalage de 0,00097°) : accepté
    corps["geojson"] = geojson_carre(7.93, 1.97097)
    assert client.post(f"{API}/parcelles", headers=h2, json=corps).status_code == 201
    # Un producteur peut redessiner ses propres parcelles qui se touchent
    assert parcelle(client, h1, lat=7.9305, lon=1.97, nom="Voisine à moi")["id"]


def test_carte_geojson_rapide_et_filtree(client, admin):
    h1, _ = acteur(client, admin, "+22997000251", "producteur", "Carte Un")
    h2, _ = acteur(client, admin, "+22997000252", "producteur", "Carte Deux")
    e = exploitation(client, h1)
    for i in range(20):
        parcelle(client, h1, exploitation_id=e["id"], lat=7.90 + i * 0.002, lon=1.95, nom=f"P{i}")
    parcelle(client, h2, filiere="ananas", lat=6.66, lon=2.15)
    debut = time.perf_counter()
    carte = client.get(f"{API}/parcelles/carte", headers=admin).json()
    assert time.perf_counter() - debut < 2
    assert carte["type"] == "FeatureCollection" and len(carte["features"]) == 21
    f = carte["features"][0]
    assert f["geometry"]["type"] == "Polygon" and {"nom", "filiere", "producteur", "superficie_ha"} <= set(
        f["properties"]
    )
    assert len(client.get(f"{API}/parcelles/carte?filiere=ananas", headers=admin).json()["features"]) == 1
    # bbox autour de Savalou uniquement
    sav = client.get(f"{API}/parcelles/carte?bbox=1.9,7.8,2.0,8.0", headers=admin).json()
    assert len(sav["features"]) == 20
    # Un producteur ne voit que ses parcelles
    assert len(client.get(f"{API}/parcelles/carte", headers=h2).json()["features"]) == 1
    assert client.get(f"{API}/parcelles/carte?bbox=a,b", headers=admin).status_code == 422
    # Liste paginée
    r = client.get(f"{API}/parcelles?taille=5&page=2", headers=h1)
    assert r.headers["X-Total"] == "20" and len(r.json()) == 5


def test_parcelle_d_un_autre_invisible_et_non_modifiable(client, admin):
    h1, _ = acteur(client, admin, "+22997000261", "producteur", "Propriétaire")
    h2, _ = acteur(client, admin, "+22997000262", "producteur", "Intrus")
    p = parcelle(client, h1)
    assert client.get(f"{API}/parcelles/{p['id']}", headers=h2).status_code == 403
    assert client.patch(f"{API}/parcelles/{p['id']}", headers=h2, json={"nom": "Volée"}).status_code == 403
    e1 = client.get(f"{API}/exploitations", headers=h1).json()[0]
    r = client.post(
        f"{API}/parcelles",
        headers=h2,
        json={
            "exploitation_id": e1["id"],
            "nom": "X",
            "filiere": "anacarde",
            "geojson": geojson_carre(8.5, 2.5),
        },
    )
    assert r.status_code == 403


def test_agent_de_cooperative_saisit_pour_un_adherent(client, admin):
    hp, prod = acteur(client, admin, "+22997000271", "producteur", "Adhérent")
    hc, coop = acteur(client, admin, "+22997000272", "cooperative", "Coop Terrain")
    client.post(f"{API}/adhesions", headers=hp, json={"producteur_org_id": prod, "cooperative_id": coop})
    r = client.post(
        f"{API}/organisations/{coop}/membres",
        headers=hc,
        json={"telephone": "+22997000273", "nom": "Agent", "roles": ["agent_terrain"]},
    )
    assert r.status_code == 201
    from tests.integration.conftest import connecter

    agent = connecter(client, "+22997000273")
    r = client.post(
        f"{API}/exploitations", headers=agent, json={"organisation_id": prod, "nom": "Ferme relevée"}
    )
    assert r.status_code == 201
    p = parcelle(client, agent, exploitation_id=r.json()["id"])
    assert p["organisation_id"] == prod
    # Le producteur voit la parcelle relevée pour lui
    assert client.get(f"{API}/parcelles/{p['id']}", headers=hp).status_code == 200


def test_statut_foncier_historique_et_conversion_bio(client, admin):
    h, _ = acteur(client, admin, "+22997000281", "producteur", "Bio")
    p = parcelle(client, h)
    assert p["mode"] == "conventionnel" and p["statut_foncier"] is None
    r = client.patch(f"{API}/parcelles/{p['id']}", headers=h, json={"mode": "conversion_bio"})
    assert r.status_code == 422 and r.json()["code"] == "date_conversion_requise"
    r = client.patch(
        f"{API}/parcelles/{p['id']}",
        headers=h,
        json={"mode": "conversion_bio", "date_conversion": "2025-03-01", "statut_foncier": "titre_foncier"},
    )
    assert r.status_code == 200
    assert (r.json()["mode"], r.json()["date_conversion"], r.json()["statut_foncier"]) == (
        "conversion_bio",
        "2025-03-01",
        "titre_foncier",
    )
    for campagne, rdt in (("2023-2024", 0.45), ("2024-2025", 0.52)):
        r = client.post(
            f"{API}/parcelles/{p['id']}/historique",
            headers=h,
            json={"campagne": campagne, "filiere": "anacarde", "rendement_t_ha": rdt},
        )
        assert r.status_code == 201
    hist = client.get(f"{API}/parcelles/{p['id']}/historique", headers=h).json()
    assert [x["campagne"] for x in hist] == ["2023-2024", "2024-2025"]
    assert (
        client.post(
            f"{API}/parcelles/{p['id']}/historique", headers=h, json={"campagne": "hier", "filiere": "soja"}
        ).status_code
        == 422
    )


def test_modifier_contour_recalcule_la_superficie(client, admin):
    h, _ = acteur(client, admin, "+22997000291", "producteur", "Redessine")
    p = parcelle(client, h)
    r = client.patch(
        f"{API}/parcelles/{p['id']}", headers=h, json={"geojson": geojson_carre(7.93, 1.97, 0.002)}
    )
    assert r.status_code == 200
    assert r.json()["superficie_ha"] == pytest.approx(4 * REFERENCE_HA, rel=0.01)


def test_suppression_parcelle_sans_lot(client, admin):
    h, _ = acteur(client, admin, "+22997000292", "producteur", "Supprime")
    p = parcelle(client, h)
    client.post(
        f"{API}/parcelles/{p['id']}/recoltes", headers=h, json={"date": "2026-11-01", "quantite_kg": 10}
    )
    assert client.delete(f"{API}/parcelles/{p['id']}", headers=h).status_code == 204
    assert client.get(f"{API}/parcelles/{p['id']}", headers=h).status_code == 404


def _jpeg_avec_gps() -> bytes:
    image = Image.new("RGB", (8, 8), (200, 150, 50))
    exif = Image.Exif()
    exif[0x8825] = {1: "N", 2: (7.0, 55.0, 48.0), 3: "E", 4: (1.0, 58.0, 12.0)}
    exif[306] = "2026:11:15 09:30:00"
    tampon = io.BytesIO()
    image.save(tampon, format="JPEG", exif=exif)
    return tampon.getvalue()


def test_photos_geolocalisees_navigateur_et_exif(client, admin):
    h, _ = acteur(client, admin, "+22997000301", "producteur", "Photographe")
    p = parcelle(client, h)
    r = client.post(
        f"{API}/photos",
        headers=h,
        data={
            "objet_type": "parcelle",
            "objet_id": p["id"],
            "lat": "7.9301",
            "lon": "1.9702",
            "prise_le": "2026-11-20T08:00:00Z",
        },
        files={"fichier": ("p.png", image_png(), "image/png")},
    )
    assert r.status_code == 201, r.text
    assert (r.json()["lat"], r.json()["lon"], r.json()["source_position"]) == (7.9301, 1.9702, "navigateur")
    # Sans position fournie : lecture des métadonnées EXIF (7°55'48" N = 7,93 ; 1°58'12" E = 1,97)
    r = client.post(
        f"{API}/photos",
        headers=h,
        data={"objet_type": "parcelle", "objet_id": p["id"]},
        files={"fichier": ("p.jpg", _jpeg_avec_gps(), "image/jpeg")},
    )
    assert r.status_code == 201, r.text
    assert r.json()["source_position"] == "exif"
    assert r.json()["lat"] == pytest.approx(7.93) and r.json()["lon"] == pytest.approx(1.97)
    assert r.json()["prise_le"].startswith("2026-11-15T09:30")
    photos = client.get(f"{API}/photos?objet_type=parcelle&objet_id={p['id']}", headers=h).json()
    assert len(photos) == 2
    assert (
        client.get(f"{API}/fichiers/{photos[0]['fichier_id']}", headers=h).headers["content-type"]
        == "image/png"
    )
    # Un PDF n'est pas une photo
    r = client.post(
        f"{API}/photos",
        headers=h,
        data={"objet_type": "parcelle", "objet_id": p["id"]},
        files={"fichier": ("doc.pdf", b"%PDF-1.4 test", "application/pdf")},
    )
    assert r.status_code == 415
