"""Géométrie : conversion GeoJSON / points (lat, lon) ↔ WKT, superficie et chevauchement via PostGIS."""

import json
import uuid

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.erreurs import ErreurMetier
from app.services.regles import fermer_polygone


def wkt_point(lat: float, lon: float) -> str:
    # Attention : WKT et GeoJSON utilisent l'ordre (longitude, latitude)
    return f"SRID=4326;POINT({lon} {lat})"


def wkt_ligne(points: list[tuple[float, float]]) -> str:
    if len(points) < 2:
        raise ErreurMetier(422, "itineraire_invalide", "Un itinéraire demande au moins 2 points")
    return "SRID=4326;LINESTRING(" + ", ".join(f"{lon} {lat}" for lat, lon in points) + ")"


def anneau_depuis_geojson(geojson: dict) -> list[tuple[float, float]]:
    """Accepte une géométrie Polygon, une Feature ou un FeatureCollection à un élément ; renvoie (lat, lon)."""
    g = geojson
    if g.get("type") == "FeatureCollection":
        if len(g.get("features", [])) != 1:
            raise ErreurMetier(422, "geojson_invalide", "Une seule parcelle par FeatureCollection")
        g = g["features"][0]
    if g.get("type") == "Feature":
        g = g.get("geometry") or {}
    if g.get("type") != "Polygon" or not g.get("coordinates"):
        raise ErreurMetier(422, "geojson_invalide", "Géométrie attendue : Polygon")
    return [(float(lat), float(lon)) for lon, lat, *_ in g["coordinates"][0]]


def wkt_polygone(points: list[tuple[float, float]]) -> str:
    try:
        anneau = fermer_polygone(points)
    except ValueError as e:
        raise ErreurMetier(422, "polygone_invalide", str(e)) from e
    for lat, lon in anneau:
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise ErreurMetier(422, "polygone_invalide", "Coordonnées hors limites")
    return "SRID=4326;POLYGON((" + ", ".join(f"{lon} {lat}" for lat, lon in anneau) + "))"


def mesurer(session: Session, wkt: str) -> tuple[bool, float]:
    """(géométrie valide ?, superficie en ha sur l'ellipsoïde WGS84)."""
    ligne = session.execute(
        text(
            "SELECT ST_IsValid(g), ST_Area(g::geography) / 10000 FROM (SELECT ST_GeomFromEWKT(:w) AS g) AS t"
        ),
        {"w": wkt},
    ).one()
    return bool(ligne[0]), float(ligne[1])


def chevauchements(
    session: Session, wkt: str, organisation_id: uuid.UUID, exclure_parcelle: uuid.UUID | None = None
) -> list[dict]:
    """Parcelles d'AUTRES producteurs qui recouvrent la nouvelle géométrie, avec la part recouverte.

    part = ST_Area(ST_Intersection) / ST_Area(nouvelle), calculée sur l'ellipsoïde (geography).
    """
    lignes = session.execute(
        text(
            """
            WITH n AS (SELECT ST_GeomFromEWKT(:w) AS g)
            SELECT p.id, p.nom, p.organisation_id,
                   ST_Area(ST_Intersection(p.geom, n.g)::geography) / NULLIF(ST_Area(n.g::geography), 0)
            FROM parcelle p, n
            WHERE p.organisation_id <> :org
              AND (CAST(:exclure AS uuid) IS NULL OR p.id <> CAST(:exclure AS uuid))
              AND ST_Intersects(p.geom, n.g)
            """
        ),
        {"w": wkt, "org": organisation_id, "exclure": exclure_parcelle},
    ).all()
    return [
        {"parcelle_id": str(i), "nom": nom, "organisation_id": str(o), "part": round(float(part or 0), 4)}
        for i, nom, o, part in lignes
    ]


def geojson(session: Session, colonne_geom) -> dict | None:
    if colonne_geom is None:
        return None
    valeur = session.scalar(text("SELECT ST_AsGeoJSON(CAST(:g AS geometry), 7)"), {"g": str(colonne_geom)})
    return json.loads(valeur) if valeur else None


def lat_lon(session: Session, point) -> tuple[float, float] | None:
    if point is None:
        return None
    lat, lon = session.execute(
        text("SELECT ST_Y(CAST(:g AS geometry)), ST_X(CAST(:g AS geometry))"), {"g": str(point)}
    ).one()
    return float(lat), float(lon)


def points_ligne(session: Session, ligne) -> list[tuple[float, float]]:
    g = geojson(session, ligne)
    return [(float(lat), float(lon)) for lon, lat, *_ in (g or {}).get("coordinates", [])]
