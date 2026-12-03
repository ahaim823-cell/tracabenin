import { useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router-dom";
import { api } from "../api/client";
import type { Lot, Parcelle, Recolte } from "../api/types";
import { useDonnees } from "../api/useDonnees";
import { useAuth } from "../auth/ContexteAuth";
import { Alerte } from "../composants/Alerte";
import { Bouton } from "../composants/Bouton";
import { Champ, Liste } from "../composants/Champ";
import { messageErreur } from "../composants/messageErreur";
import { ecrireOuMettreEnFile } from "../lib/horsLigne";
import { Page } from "../composants/Page";
import { Etat, Section, nombre } from "../composants/Ui";

/** Création d'un lot à partir d'une ou plusieurs parcelles d'une même filière. */
export function NouveauLot() {
  const { t } = useTranslation();
  const naviguer = useNavigate();
  const { utilisateur } = useAuth();
  const parcelles = useDonnees<Parcelle[]>("/parcelles?taille=200");
  const [filiere, setFiliere] = useState("");
  const [quantites, setQuantites] = useState<Record<string, string>>({});
  const [recoltes, setRecoltes] = useState<Record<string, number>>({});
  const [erreur, setErreur] = useState<string | null>(null);
  const [envoi, setEnvoi] = useState(false);
  const [enFile, setEnFile] = useState(false);

  const filieres = useMemo(() => [...new Set((parcelles.donnees ?? []).map((p) => p.filiere))], [parcelles.donnees]);
  const filiereChoisie = filiere || filieres[0] || "";
  const candidates = (parcelles.donnees ?? []).filter((p) => p.filiere === filiereChoisie);
  const lignes = Object.entries(quantites)
    .filter(([pid, q]) => Number(q) > 0 && candidates.some((p) => p.id === pid))
    .map(([parcelle_id, q]) => ({ parcelle_id, quantite_kg: Number(q) }));

  // Les récoltes déclarées sont chargées à la demande, pour guider la saisie des quantités
  function chargerRecoltes(pid: string) {
    if (pid in recoltes) return;
    api<Recolte[]>("GET", `/parcelles/${pid}/recoltes`)
      .then((r) => setRecoltes((x) => ({ ...x, [pid]: r.reduce((s, y) => s + y.quantite_kg, 0) })))
      .catch(() => undefined);
  }

  async function creer() {
    setErreur(null);
    setEnvoi(true);
    try {
      const total = lignes.reduce((s, l) => s + l.quantite_kg, 0);
      // Hors ligne (P7) : le lot est mis en file et créé à la reconnexion (sans doublon, clé d'idempotence)
      const lot = await ecrireOuMettreEnFile<Lot>(
        "POST",
        "/lots",
        { filiere: filiereChoisie, parcelles: lignes },
        t("hors_ligne.libelle_lot", { kg: total, filiere: t(`filiere.${filiereChoisie}`) }),
      );
      if (lot === null) {
        setEnFile(true);
        setQuantites({});
      } else naviguer(`/lots/${lot.code}`);
    } catch (e) {
      setErreur(messageErreur(e, t));
    } finally {
      setEnvoi(false);
    }
  }

  return (
    <Page titre={t("lots.nouveau")} retour="/lots" ecran="nouveau_lot">
      {utilisateur?.organisation?.kyc_statut !== "verifie" && <Alerte ton="erreur">{t("dossier.non_verifie")}</Alerte>}
      <Etat chargement={parcelles.chargement} erreur={parcelles.erreur}>
        {filieres.length > 1 && (
          <Liste libelle={t("parcelles.filiere")} value={filiereChoisie} onChange={(e) => setFiliere(e.target.value)}>
            {filieres.map((f) => (
              <option key={f} value={f}>
                {t(`filiere.${f}`)}
              </option>
            ))}
          </Liste>
        )}
        <Section titre={t("lots.choisir_parcelles")} icone="feuille">
          {candidates.length === 0 && <p>{t("parcelles.aucune")}</p>}
          <div className="flex flex-col gap-3">
            {candidates.map((p) => (
              <Champ
                key={p.id}
                libelle={`${p.nom} (${t("parcelles.ha", { n: nombre(p.superficie_ha, 2) })})`}
                aide={p.id in recoltes ? t("lots.disponible", { n: nombre(recoltes[p.id]) }) : undefined}
                type="number"
                min="0"
                step="0.1"
                inputMode="decimal"
                value={quantites[p.id] ?? ""}
                onFocus={() => chargerRecoltes(p.id)}
                onChange={(e) => setQuantites((q) => ({ ...q, [p.id]: e.target.value }))}
              />
            ))}
          </div>
          {lignes.length > 0 && (
            <p className="mt-3 text-xl font-bold">{t("lots.kg", { n: nombre(lignes.reduce((s, l) => s + l.quantite_kg, 0)) })}</p>
          )}
        </Section>
      </Etat>
      {erreur && <Alerte ton="erreur">{erreur}</Alerte>}
      {enFile && (
        <Alerte ton="succes">
          <span data-testid="lot-en-file">{t("hors_ligne.saisie_en_file")}</span>
        </Alerte>
      )}
      <Bouton icone="colis" disabled={envoi || lignes.length === 0} onClick={creer}>
        {t("lots.creer")}
      </Bouton>
    </Page>
  );
}
