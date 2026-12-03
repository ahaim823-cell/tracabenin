import { useState } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router-dom";
import { api } from "../api/client";
import type { Lot, Transfert } from "../api/types";
import { useDonnees } from "../api/useDonnees";
import { useAuth } from "../auth/ContexteAuth";
import { Alerte } from "../composants/Alerte";
import { Bouton } from "../composants/Bouton";
import { Champ } from "../composants/Champ";
import { messageErreur } from "../composants/messageErreur";
import { Page } from "../composants/Page";
import { Etat, Pastille, Section, nombre } from "../composants/Ui";

export const TEINTE_STATUT: Record<string, "vert" | "jaune" | "rouge" | "gris"> = {
  cree: "vert",
  stocke: "vert",
  en_transit: "jaune",
  transforme: "vert",
  exporte: "gris",
  rappele: "rouge",
  fusionne: "gris",
  divise: "gris",
};

/** Liste des lots, recherche par code, fusion, et transferts reçus à contresigner. */
export function Lots() {
  const { t } = useTranslation();
  const naviguer = useNavigate();
  const { utilisateur } = useAuth();
  const [recherche, setRecherche] = useState("");
  const [coches, setCoches] = useState<string[]>([]);
  const [erreur, setErreur] = useState<string | null>(null);
  const lots = useDonnees<Lot[]>(`/lots?taille=100${recherche ? `&recherche=${encodeURIComponent(recherche)}` : ""}`);
  const transferts = useDonnees<Transfert[]>("/transferts?statut=en_attente");
  const aSigner = (transferts.donnees ?? []).filter((x) => x.vers_org_id === utilisateur?.organisation?.id);

  async function agir(action: () => Promise<unknown>) {
    setErreur(null);
    try {
      await action();
      lots.recharger();
      transferts.recharger();
    } catch (e) {
      setErreur(messageErreur(e, t));
    }
  }

  return (
    <Page titre={t("lots.titre")} retour="/tableau" ecran="lots">
      <Bouton icone="ajouter" onClick={() => naviguer("/lots/nouveau")}>
        {t("lots.nouveau")}
      </Bouton>
      {erreur && <Alerte ton="erreur">{erreur}</Alerte>}
      {aSigner.length > 0 && (
        <Section titre={t("lots.a_signer")} icone="signature" testid="transferts-a-signer">
          <ul className="flex flex-col gap-3">
            {aSigner.map((x) => (
              <li key={x.id} className="rounded-xl border-2 border-soleil p-3">
                <p className="font-semibold">{x.lot_code}</p>
                <p>
                  {x.de_nom} → {x.vers_nom} · {t(x.type === "garde" ? "lots.garde" : "lots.propriete")}
                </p>
                <div className="mt-2 grid grid-cols-2 gap-2">
                  <Bouton icone="signature" onClick={() => agir(() => api("POST", `/transferts/${x.id}/signer`))}>
                    {t("lots.signer")}
                  </Bouton>
                  <Bouton variante="secondaire" icone="croix" onClick={() => agir(() => api("POST", `/transferts/${x.id}/refuser`))}>
                    {t("lots.refuser")}
                  </Bouton>
                </div>
              </li>
            ))}
          </ul>
        </Section>
      )}
      <Champ libelle={t("lots.rechercher")} value={recherche} onChange={(e) => setRecherche(e.target.value.trim())} placeholder="TB-ACJ-2026-…" />
      <Etat chargement={lots.chargement && !lots.donnees} erreur={lots.erreur}>
        {lots.donnees?.length === 0 && <p>{t("lots.aucun")}</p>}
        <ul className="flex flex-col gap-2" data-testid="liste-lots">
          {lots.donnees?.map((l) => (
            <li key={l.id} className="flex items-center gap-2 rounded-xl border-2 border-encre/10 bg-white p-2">
              <input
                type="checkbox"
                aria-label={l.code}
                className="h-7 w-7 accent-foret"
                checked={coches.includes(l.code)}
                onChange={(e) => setCoches((c) => (e.target.checked ? [...c, l.code] : c.filter((x) => x !== l.code)))}
              />
              <button type="button" className="flex flex-1 flex-col items-start text-left" onClick={() => naviguer(`/lots/${l.code}`)}>
                <span className="font-mono font-semibold">{l.code}</span>
                <span className="text-sm text-encre/70">
                  {t(`filiere.${l.filiere}`)} · {t("lots.kg", { n: nombre(l.quantite_kg_courante) })}
                  {l.etape_courante && ` · ${t(`etape.${l.etape_courante}`)}`}
                </span>
              </button>
              <Pastille teinte={TEINTE_STATUT[l.statut] ?? "gris"}>{t(`statut.${l.statut}`)}</Pastille>
            </li>
          ))}
        </ul>
      </Etat>
      {coches.length > 0 && (
        <div className="sticky bottom-2 flex flex-col gap-1">
          <p className="text-sm">{t("lots.fusion_aide")}</p>
          <Bouton
            icone="fusion"
            disabled={coches.length < 2}
            onClick={() =>
              agir(async () => {
                const enfant = await api<Lot>("POST", "/lots/fusion", { lots: coches });
                setCoches([]);
                naviguer(`/lots/${enfant.code}`);
              })
            }
          >
            {t("lots.fusionner")}
          </Bouton>
        </div>
      )}
    </Page>
  );
}
