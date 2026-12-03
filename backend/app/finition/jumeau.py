"""Jumeau numérique de la chaîne (SPEC A19.8) : où sont les lots en ce moment, et d'où viennent-ils.

- transports en cours et récents : itinéraire prévu, dernière position GPS, progression sur l'itinéraire
  (ST_LineLocatePoint : fraction 0 → 1 de la ligne prévue la plus proche de la dernière position) ;
- flux agrégés : kg par commune d'origine des parcelles → lieu de stockage ou destination ;
- stocks par entrepôt (Σ entrées − Σ sorties, cf. A4.6) pour dessiner les points de concentration.

L'animation de la carte entre deux positions GPS est une interpolation côté navigateur : elle est affichée
comme « position estimée », la dernière position GPS reçue étant marquée à part.
"""

from sqlalchemy import text
from sqlalchemy.orm import Session


def flux(session: Session, visibles: set | None) -> dict:
    filtre = ""
    params: dict = {}
    if visibles is not None:
        filtre = "AND (t.transporteur_org_id = ANY(:orgs) OR l.detenteur_org_id = ANY(:orgs))"
        params["orgs"] = list(visibles)
    transports = session.execute(
        text(
            f"""
            SELECT t.id, t.statut, t.origine, t.destination, t.vehicule, l.code, l.filiere,
                   l.quantite_kg_courante,
                   ST_AsGeoJSON(t.itineraire_prevu, 5)::json AS ligne,
                   dp.lat, dp.lon, dp.horodatage,
                   CASE WHEN dp.geom IS NOT NULL AND t.itineraire_prevu IS NOT NULL
                        THEN ST_LineLocatePoint(t.itineraire_prevu, dp.geom) END AS progression
            FROM transport t
            JOIN lot l ON l.id = t.lot_id
            LEFT JOIN LATERAL (
                SELECT p.geom, ST_Y(p.geom) AS lat, ST_X(p.geom) AS lon, p.horodatage
                FROM point_gps p WHERE p.transport_id = t.id ORDER BY p.horodatage DESC LIMIT 1
            ) dp ON true
            WHERE t.statut IN ('en_cours', 'planifie', 'livre') {filtre}
            ORDER BY (t.statut = 'en_cours') DESC, t.cree_le DESC
            LIMIT 60
            """
        ),
        params,
    ).mappings()
    liste = []
    for t in transports:
        coords = (t["ligne"] or {}).get("coordinates") or []
        liste.append(
            {
                "id": str(t["id"]),
                "statut": t["statut"],
                "lot": t["code"],
                "filiere": t["filiere"],
                "quantite_kg": t["quantite_kg_courante"],
                "origine": t["origine"],
                "destination": t["destination"],
                "vehicule": t["vehicule"],
                # [lat, lon] pour Leaflet (GeoJSON est en [lon, lat])
                "itineraire": [[c[1], c[0]] for c in coords],
                "derniere_position": [t["lat"], t["lon"]] if t["lat"] is not None else None,
                "derniere_position_le": t["horodatage"].isoformat() if t["horodatage"] else None,
                "progression": round(float(t["progression"]), 4)
                if t["progression"] is not None
                else (1.0 if t["statut"] == "livre" else 0.0),
            }
        )

    filtre_lots = ""
    if visibles is not None:
        filtre_lots = "AND (l.detenteur_org_id = ANY(:orgs) OR l.proprietaire_org_id = ANY(:orgs))"
    agreges = session.execute(
        text(
            f"""
            SELECT p.commune AS origine, l.filiere,
                   COALESCE(e.nom, l.etape_courante, 'producteur') AS vers,
                   count(DISTINCT l.id) AS nb_lots, round(sum(lp.quantite_kg)::numeric, 1) AS kg,
                   avg(ST_Y(ST_Centroid(p.geom))) AS lat, avg(ST_X(ST_Centroid(p.geom))) AS lon,
                   avg(ST_Y(e.geom)) AS lat_vers, avg(ST_X(e.geom)) AS lon_vers
            FROM lot l
            JOIN lot_parcelle lp ON lp.lot_id = l.id
            JOIN parcelle p ON p.id = lp.parcelle_id
            LEFT JOIN entrepot e ON e.organisation_id = l.detenteur_org_id AND e.commune = p.commune
            WHERE l.statut <> 'rappele' {filtre_lots}
            GROUP BY p.commune, l.filiere, COALESCE(e.nom, l.etape_courante, 'producteur')
            ORDER BY kg DESC
            LIMIT 80
            """
        ),
        params,
    ).mappings()
    return {
        "transports": liste,
        "flux": [
            {
                "origine": f["origine"],
                "filiere": f["filiere"],
                "vers": f["vers"],
                "nb_lots": f["nb_lots"],
                "kg": float(f["kg"] or 0),
                "depart": [float(f["lat"]), float(f["lon"])],
                "arrivee": [float(f["lat_vers"]), float(f["lon_vers"])]
                if f["lat_vers"] is not None
                else None,
            }
            for f in agreges
        ],
        "en_transit": sum(1 for t in liste if t["statut"] == "en_cours"),
        "interpolation_simulee": True,
    }
