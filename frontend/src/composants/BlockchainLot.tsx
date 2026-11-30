import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import { useDonnees } from "../api/useDonnees";
import { Alerte } from "./Alerte";
import { Bouton } from "./Bouton";
import { messageErreur } from "./messageErreur";
import { Pastille, Section, dateHeure } from "./Ui";

interface Verification {
  statut: string;
  couleur: "vert" | "orange" | "rouge";
  message: string;
  derniere_sequence_ancree: number;
  nb_evenements: number;
  ancrages: { index: number; sequence: number; tx_hash: string | null; bloc: number | null; horodatage_chaine: string; validations: number; conforme: boolean }[];
}

const TEINTE = { vert: "vert", orange: "jaune", rouge: "rouge" } as const;

/** Bloc « blockchain » de la fiche lot : statut de vérification, ancrages, ancrage à la demande, jeton ERC-721. */
export function BlockchainLot({ code, peutAgir, estProprietaire }: { code: string; peutAgir: boolean; estProprietaire: boolean }) {
  const { t, i18n } = useTranslation();
  const v = useDonnees<Verification>(`/verifier/${code}`);
  const [erreur, setErreur] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  async function agir(action: () => Promise<string>) {
    setErreur(null);
    setMessage(null);
    try {
      setMessage(await action());
      v.recharger();
    } catch (e) {
      setErreur(messageErreur(e, t));
    }
  }

  return (
    <Section titre={t("scan.blockchain")} icone="bouclier" testid="blockchain-lot">
      {v.donnees && (
        <>
          <Pastille teinte={TEINTE[v.donnees.couleur]}>{t(`scan.statut.${v.donnees.statut}`)}</Pastille>
          <p className="mt-2 text-sm">{v.donnees.message}</p>
          <ul className="mt-2 flex flex-col gap-1 text-sm">
            {v.donnees.ancrages.map((a) => (
              <li key={a.index} className="flex flex-wrap justify-between gap-1 border-b border-encre/10 py-1">
                <span>{t("scan.ancrage", { n: a.sequence })}</span>
                <span>{dateHeure(a.horodatage_chaine, i18n.language)}</span>
                {a.bloc !== null && <span>{t("scan.bloc", { n: a.bloc })}</span>}
                {!a.conforme && <Pastille teinte="rouge">{t("lots.anomalie")}</Pastille>}
              </li>
            ))}
          </ul>
        </>
      )}
      {erreur && <Alerte ton="erreur">{erreur}</Alerte>}
      {message && <Alerte ton="succes">{message}</Alerte>}
      <div className="mt-3 flex flex-col gap-2">
        {peutAgir && (
          <Bouton
            variante="secondaire"
            icone="chaine"
            onClick={() =>
              agir(async () => {
                const a = await api<{ tx_hash: string }>("POST", `/lots/${code}/ancrer`);
                return t("blockchain.ancre", { tx: a.tx_hash?.slice(0, 18) ?? "" });
              })
            }
          >
            {t("blockchain.ancrer")}
          </Bouton>
        )}
        {estProprietaire && (
          <Bouton
            variante="secondaire"
            icone="cle"
            onClick={() =>
              agir(async () => {
                const j = await api<{ token_id: number }>("POST", `/lots/${code}/jeton`);
                return t("blockchain.jeton_emis", { id: j.token_id });
              })
            }
          >
            {t("blockchain.jeton")}
          </Bouton>
        )}
        <Link to={`/scan/${code}`} className="text-center font-semibold text-foret underline">
          {t("blockchain.page_publique")}
        </Link>
      </div>
    </Section>
  );
}
