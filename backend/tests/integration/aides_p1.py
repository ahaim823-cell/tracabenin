"""Aides des tests P1 : acteurs vérifiés (KYC), parcelles carrées, récoltes, lots."""

import io

from fastapi.testclient import TestClient
from PIL import Image

from tests.integration.conftest import connecter, inscrire

API = "/api/v1"


def image_png(couleur=(30, 120, 60)) -> bytes:
    tampon = io.BytesIO()
    Image.new("RGB", (8, 8), couleur).save(tampon, format="PNG")
    return tampon.getvalue()


def acteur(client: TestClient, admin: dict, tel: str, type_acteur: str, nom: str, verifie: bool = True):
    """Inscrit un acteur, le connecte et (par défaut) fait valider sa pièce d'identité par l'admin."""
    inscrire(client, tel, type_acteur, nom)
    h = connecter(client, tel)
    org = client.get(f"{API}/moi", headers=h).json()["organisation"]
    if verifie:
        r = client.post(
            f"{API}/organisations/{org['id']}/kyc",
            headers=h,
            data={"type": "piece_identite"},
            files={"fichier": ("cni.png", image_png(), "image/png")},
        )
        assert r.status_code == 201, r.text
        r = client.post(f"{API}/kyc/{r.json()['id']}/valider", headers=admin, json={"decision": "verifie"})
        assert r.status_code == 200, r.text
    return h, org["id"]


def carre(lat: float, lon: float, cote: float = 0.001) -> list[list[float]]:
    """Carré (lat, lon) de `cote` degrés dont le coin sud-ouest est (lat, lon)."""
    return [[lat, lon], [lat, lon + cote], [lat + cote, lon + cote], [lat + cote, lon]]


def geojson_carre(lat: float, lon: float, cote: float = 0.001) -> dict:
    pts = carre(lat, lon, cote)
    anneau = [[x, y] for y, x in pts] + [[pts[0][1], pts[0][0]]]
    return {"type": "Polygon", "coordinates": [anneau]}


def exploitation(client: TestClient, h: dict, nom: str = "Ferme test", commune: str = "Savalou") -> dict:
    r = client.post(
        f"{API}/exploitations", headers=h, json={"nom": nom, "commune": commune, "superficie_ha": 5}
    )
    assert r.status_code == 201, r.text
    return r.json()


def parcelle(
    client: TestClient,
    h: dict,
    filiere: str = "anacarde",
    lat: float = 7.93,
    lon: float = 1.97,
    cote: float = 0.001,
    exploitation_id: str | None = None,
    nom: str = "Parcelle A",
) -> dict:
    exp_id = exploitation_id or exploitation(client, h)["id"]
    r = client.post(
        f"{API}/parcelles",
        headers=h,
        json={
            "exploitation_id": exp_id,
            "nom": nom,
            "filiere": filiere,
            "varietes": ["Locale"],
            "geojson": geojson_carre(lat, lon, cote),
        },
    )
    assert r.status_code == 201, r.text
    return r.json()


def recolte(client: TestClient, h: dict, parcelle_id: str, kg: float, jour: str = "2026-11-20") -> dict:
    r = client.post(
        f"{API}/parcelles/{parcelle_id}/recoltes", headers=h, json={"date": jour, "quantite_kg": kg}
    )
    assert r.status_code == 201, r.text
    return r.json()


def lot(client: TestClient, h: dict, parcelle_id: str, kg: float, filiere: str = "anacarde", **extra) -> dict:
    r = client.post(
        f"{API}/lots",
        headers=h,
        json={"filiere": filiere, "parcelles": [{"parcelle_id": parcelle_id, "quantite_kg": kg}], **extra},
    )
    assert r.status_code == 201, r.text
    return r.json()


def producteur_avec_lot(
    client, admin, tel="+22997100001", kg=1000.0, filiere="anacarde", lat=7.93, lon=1.97, horodatage=None
):
    """Producteur vérifié + parcelle + récolte + lot : la situation de départ de nombreux tests."""
    h, org = acteur(client, admin, tel, "producteur", "Producteur Test")
    p = parcelle(client, h, filiere=filiere, lat=lat, lon=lon)
    recolte(client, h, p["id"], kg)
    extra = {"horodatage": horodatage} if horodatage else {}
    return h, org, p, lot(client, h, p["id"], kg, filiere=filiere, **extra)
