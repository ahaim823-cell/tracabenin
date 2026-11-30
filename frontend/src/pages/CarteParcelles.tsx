import { useEffect, useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router-dom";
import { api } from "../api/client";
import { Carte, type PolygoneCarte } from "../composants/Carte";
import { Liste } from "../composants/Champ";
import { Page } from "../composants/Page";
import { COULEUR_FILIERE, anneauGeojson } from "../lib/geo";

interface Collection {
  features: {
    geometry: { coordinates: number[][][] };
    properties: { id: string; nom: string; filiere: string; commune: string; producteur: string; superficie_ha: number };
  }[];
}

/** Carte de toutes les parcelles visibles (400 en démo pour l'admin), colorées par filière (A2.4). */
export function CarteParcelles() {
  const { t } = useTranslation();
  const naviguer = useNavigate();
  const [filiere, setFiliere] = useState("");
  const [resultat, setResultat] = useState<{ cle: string; donnees: Collection; ms: number } | null>(null);
  const cle = filiere;

  useEffect(() => {
    let actif = true;
    const debut = performance.now();
    api<Collection>("GET", `/parcelles/carte${cle ? `?filiere=${cle}` : ""}`)
      .then((donnees) => actif && setResultat({ cle, donnees, ms: Math.round(performance.now() - debut) }))
      .catch(() => undefined);
    return () => {
      actif = false;
    };
  }, [cle]);

  const polygones = useMemo<PolygoneCarte[]>(
    () =>
      (resultat?.donnees.features ?? []).map((f) => ({
        id: f.properties.id,
        anneau: anneauGeojson(f.geometry),
        couleur: COULEUR_FILIERE[f.properties.filiere] ?? "#0b6b3a",
        libelle: `${f.properties.nom} · ${f.properties.producteur} · ${f.properties.superficie_ha} ha`,
      })),
    [resultat],
  );

  return (
    <Page titre={t("carte.titre")} retour="/tableau">
      <Liste libelle={t("parcelles.filiere")} value={filiere} onChange={(e) => setFiliere(e.target.value)}>
        <option value="">{t("carte.toutes")}</option>
        {Object.keys(COULEUR_FILIERE).map((f) => (
          <option key={f} value={f}>
            {t(`filiere.${f}`)}
          </option>
        ))}
      </Liste>
      {resultat && (
        <p data-testid="nb-parcelles-carte">
          {t("carte.parcelles_affichees", { n: polygones.length })} · {t("carte.charge_en", { n: resultat.ms })}
        </p>
      )}
      <Carte key={resultat?.cle ?? "vide"} libelle={t("carte.titre")} polygones={polygones} hauteur="h-[65dvh]" onClicPolygone={(id) => naviguer(`/parcelles/${id}`)} />
      <ul className="flex flex-wrap gap-3">
        {Object.entries(COULEUR_FILIERE).map(([f, couleur]) => (
          <li key={f} className="flex items-center gap-2">
            <span className="inline-block h-4 w-4 rounded" style={{ backgroundColor: couleur }} />
            {t(`filiere.${f}`)}
          </li>
        ))}
      </ul>
    </Page>
  );
}
