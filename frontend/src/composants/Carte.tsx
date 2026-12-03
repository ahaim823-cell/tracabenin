import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { useEffect, useRef } from "react";
import type { Position } from "../api/types";
import { CONTOUR_BENIN } from "../lib/benin";

export interface PolygoneCarte {
  id: string;
  anneau: Position[];
  couleur: string;
  libelle?: string;
}

export interface LigneCarte {
  points: Position[];
  couleur: string;
  pointillee?: boolean;
}

export interface MarqueurCarte {
  position: Position;
  couleur: string;
  libelle?: string;
  rayon?: number;
}

interface Props {
  polygones?: PolygoneCarte[];
  lignes?: LigneCarte[];
  marqueurs?: MarqueurCarte[];
  /** Contour en cours de saisie (clics ou marche GPS) */
  enCours?: Position[];
  onClicCarte?: (p: Position) => void;
  onClicPolygone?: (id: string) => void;
  hauteur?: string;
  libelle: string;
}

// Centre du Bénin : vue par défaut quand rien n'est affiché
const CENTRE_BENIN: Position = [9.3, 2.3];

/**
 * Carte Leaflet (fond OpenStreetMap). Le rendu passe par Canvas : 400 parcelles s'affichent sans ralentir
 * un téléphone d'entrée de gamme. Les couches sont reconstruites quand les données changent.
 */
export function Carte({
  polygones = [],
  lignes = [],
  marqueurs = [],
  enCours = [],
  onClicCarte,
  onClicPolygone,
  hauteur = "h-72",
  libelle,
}: Props) {
  const conteneur = useRef<HTMLDivElement>(null);
  const carte = useRef<L.Map | null>(null);
  const couches = useRef<L.LayerGroup | null>(null);
  const rappels = useRef({ onClicCarte, onClicPolygone });
  const dejaAjustee = useRef(false);

  useEffect(() => {
    rappels.current = { onClicCarte, onClicPolygone };
  }, [onClicCarte, onClicPolygone]);

  useEffect(() => {
    if (!conteneur.current || carte.current) return;
    const m = L.map(conteneur.current, { preferCanvas: true, zoomControl: true }).setView(CENTRE_BENIN, 6);
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19,
      attribution: "&copy; contributeurs OpenStreetMap",
    }).addTo(m);
    m.on("click", (e: L.LeafletMouseEvent) => rappels.current.onClicCarte?.([e.latlng.lat, e.latlng.lng]));
    // Fond stylisé du pays (sous les données, hors cadrage) : la carte reste lisible sans tuiles (hors ligne)
    L.polygon(CONTOUR_BENIN, {
      color: "#b8612a",
      weight: 1.5,
      opacity: 0.55,
      fillColor: "#f2d9b8",
      fillOpacity: 0.28,
      interactive: false,
    }).addTo(m);
    couches.current = L.layerGroup().addTo(m);
    carte.current = m;
    return () => {
      m.remove();
      carte.current = null;
      dejaAjustee.current = false;
    };
  }, []);

  useEffect(() => {
    const m = carte.current;
    const groupe = couches.current;
    if (!m || !groupe) return;
    groupe.clearLayers();
    const limites = L.latLngBounds([]);
    for (const p of polygones) {
      const poly = L.polygon(p.anneau, { color: p.couleur, weight: 2, fillOpacity: 0.35 });
      if (p.libelle) poly.bindTooltip(p.libelle);
      poly.on("click", (e) => {
        L.DomEvent.stopPropagation(e);
        rappels.current.onClicPolygone?.(p.id);
      });
      poly.addTo(groupe);
      limites.extend(poly.getBounds());
    }
    for (const l of lignes) {
      const ligne = L.polyline(l.points, { color: l.couleur, weight: 4, dashArray: l.pointillee ? "8 8" : undefined });
      ligne.addTo(groupe);
      if (l.points.length) limites.extend(ligne.getBounds());
    }
    for (const mq of marqueurs) {
      const cercle = L.circleMarker(mq.position, {
        radius: mq.rayon ?? 6,
        color: "#ffffff",
        weight: 2,
        fillColor: mq.couleur,
        fillOpacity: 1,
      });
      if (mq.libelle) cercle.bindTooltip(mq.libelle);
      cercle.addTo(groupe);
      limites.extend(mq.position);
    }
    if (enCours.length) {
      L.polyline(enCours.length > 2 ? [...enCours, enCours[0]] : enCours, { color: "#f4c430", weight: 3 }).addTo(groupe);
      for (const p of enCours) L.circleMarker(p, { radius: 5, color: "#1d1b16", fillColor: "#f4c430", fillOpacity: 1 }).addTo(groupe);
    }
    // On cadre la carte au premier affichage du contenu, pas à chaque point ajouté pendant une saisie
    if (limites.isValid() && !dejaAjustee.current) {
      m.fitBounds(limites, { padding: [20, 20], maxZoom: 17 });
      dejaAjustee.current = true;
    }
  }, [polygones, lignes, marqueurs, enCours]);

  return (
    <div
      ref={conteneur}
      role="region"
      aria-label={libelle}
      data-testid="carte"
      className={`carte-fond z-0 w-full overflow-hidden rounded-2xl border border-trait ${hauteur}`}
    />
  );
}
