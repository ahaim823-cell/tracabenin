import { useMemo } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router-dom";
import type { Parcelle } from "../api/types";
import { useDonnees } from "../api/useDonnees";
import { Bouton } from "../composants/Bouton";
import { Carte, type PolygoneCarte } from "../composants/Carte";
import { Page } from "../composants/Page";
import { Etat, LigneLien, Pastille, Section, nombre } from "../composants/Ui";
import { COULEUR_FILIERE, anneauGeojson } from "../lib/geo";

interface Carte_ {
  features: { geometry: { coordinates: number[][][] }; properties: { id: string; nom: string; filiere: string } }[];
}

/** Liste et carte des parcelles du producteur (ou des adhérents pour une coopérative). */
export function Parcelles() {
  const { t } = useTranslation();
  const naviguer = useNavigate();
  const liste = useDonnees<Parcelle[]>("/parcelles?taille=200");
  const carte = useDonnees<Carte_>("/parcelles/carte");
  const polygones = useMemo<PolygoneCarte[]>(
    () =>
      (carte.donnees?.features ?? []).map((f) => ({
        id: f.properties.id,
        anneau: anneauGeojson(f.geometry),
        couleur: COULEUR_FILIERE[f.properties.filiere] ?? "#0b6b3a",
        libelle: f.properties.nom,
      })),
    [carte.donnees],
  );

  return (
    <Page titre={t("parcelles.titre")} retour="/tableau" ecran="parcelles">
      <Bouton icone="ajouter" onClick={() => naviguer("/parcelles/nouvelle")}>
        {t("parcelles.nouvelle")}
      </Bouton>
      {polygones.length > 0 && (
        <Carte libelle={t("menu.carte")} polygones={polygones} onClicPolygone={(id) => naviguer(`/parcelles/${id}`)} />
      )}
      <Section titre={t("parcelles.titre")} icone="feuille">
        <Etat chargement={liste.chargement} erreur={liste.erreur}>
          {liste.donnees?.length === 0 && <p>{t("parcelles.aucune")}</p>}
          <ul className="flex flex-col gap-2" data-testid="liste-parcelles">
            {liste.donnees?.map((p) => (
              <li key={p.id}>
                <LigneLien vers={`/parcelles/${p.id}`}>
                  <span className="flex-1">
                    <span className="block font-semibold">{p.nom}</span>
                    <span className="text-sm text-encre/70">
                      {t(`filiere.${p.filiere}`)} · {t("parcelles.ha", { n: nombre(p.superficie_ha, 2) })} · {p.commune}
                    </span>
                  </span>
                  {p.mode !== "conventionnel" && <Pastille teinte="vert">{t(`parcelles.mode.${p.mode}`)}</Pastille>}
                </LigneLien>
              </li>
            ))}
          </ul>
        </Etat>
      </Section>
    </Page>
  );
}
