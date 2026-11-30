import { useState } from "react";
import { useTranslation } from "react-i18next";
import { api, apiBinaire } from "../api/client";
import type { KycDocument } from "../api/types";
import { useDonnees } from "../api/useDonnees";
import { Alerte } from "../composants/Alerte";
import { Bouton } from "../composants/Bouton";
import { Champ } from "../composants/Champ";
import { messageErreur } from "../composants/messageErreur";
import { Page } from "../composants/Page";
import { Etat, dateCourte, ouvrirBlob } from "../composants/Ui";

/** File de vérification des pièces KYC (validateurs : certificateurs, laboratoires, admin). */
export function ValidationKyc() {
  const { t, i18n } = useTranslation();
  const file = useDonnees<KycDocument[]>("/kyc");
  const [motifs, setMotifs] = useState<Record<string, string>>({});
  const [erreur, setErreur] = useState<string | null>(null);

  async function decider(id: string, decision: "verifie" | "rejete") {
    setErreur(null);
    try {
      await api("POST", `/kyc/${id}/valider`, { decision, motif: motifs[id] || null });
      file.recharger();
    } catch (e) {
      setErreur(messageErreur(e, t));
    }
  }

  return (
    <Page titre={t("validation.titre")} retour="/tableau">
      {erreur && <Alerte ton="erreur">{erreur}</Alerte>}
      <Etat chargement={file.chargement && !file.donnees} erreur={file.erreur}>
        {file.donnees?.length === 0 && <p>{t("validation.aucune")}</p>}
        <ul className="flex flex-col gap-3">
          {file.donnees?.map((d) => (
            <li key={d.id} className="flex flex-col gap-2 rounded-2xl bg-white p-4 shadow-sm">
              <p className="font-bold">{d.organisation_nom}</p>
              <p>
                {t(`dossier.types.${d.type}`)} · {dateCourte(d.cree_le, i18n.language)}
              </p>
              <Bouton variante="discret" icone="document" onClick={async () => ouvrirBlob(await apiBinaire(`/fichiers/${d.fichier_id}`))}>
                {t("validation.voir_piece")}
              </Bouton>
              <Champ libelle={t("validation.motif")} value={motifs[d.id] ?? ""} onChange={(e) => setMotifs((m) => ({ ...m, [d.id]: e.target.value }))} />
              <div className="grid grid-cols-2 gap-2">
                <Bouton icone="coche" onClick={() => decider(d.id, "verifie")}>
                  {t("validation.valider")}
                </Bouton>
                <Bouton variante="danger" icone="croix" onClick={() => decider(d.id, "rejete")}>
                  {t("validation.rejeter")}
                </Bouton>
              </div>
            </li>
          ))}
        </ul>
      </Etat>
    </Page>
  );
}
