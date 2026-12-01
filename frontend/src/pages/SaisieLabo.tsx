import { useState } from "react";
import { useTranslation } from "react-i18next";
import { api } from "../api/client";
import type { AnalyseLabo } from "../api/typesConformite";
import { Bouton } from "../composants/Bouton";
import { Champ, Liste } from "../composants/Champ";
import { messageErreur } from "../composants/messageErreur";
import { Page } from "../composants/Page";
import { Pastille, Section, nombre } from "../composants/Ui";

const TYPES = ["aflatoxines", "residus_pesticides", "humidite"] as const;

/** Laboratoire : saisie d'un résultat d'analyse pour un lot (comparaison automatique à la limite UE). */
export function SaisieLabo() {
  const { t } = useTranslation();
  const [lot, setLot] = useState("");
  const [type, setType] = useState<AnalyseLabo["type"]>("aflatoxines");
  const [resultat, setResultat] = useState("");
  const [enregistree, setEnregistree] = useState<AnalyseLabo | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);
  return (
    <Page titre={t("conformite.laboratoire")} retour="/tableau">
      <Section titre={t("conformite.enregistrer_resultat")} icone="balance" testid="saisie-labo">
        <form
          className="flex flex-col gap-3"
          onSubmit={async (e) => {
            e.preventDefault();
            setErreur(null);
            setEnregistree(null);
            try {
              setEnregistree(
                await api<AnalyseLabo>("POST", "/analyses-labo", {
                  lot: lot.trim().toUpperCase(),
                  type,
                  resultat: Number(resultat.replace(",", ".")),
                }),
              );
              setResultat("");
            } catch (x) {
              setErreur(messageErreur(x, t));
            }
          }}
        >
          <Champ libelle={t("nc.lot")} value={lot} onChange={(e) => setLot(e.target.value)} required />
          <Liste libelle={t("conformite.type_analyse")} value={type} onChange={(e) => setType(e.target.value as AnalyseLabo["type"])}>
            {TYPES.map((x) => (
              <option key={x} value={x}>
                {t(`conformite.types_analyse.${x}`)}
              </option>
            ))}
          </Liste>
          <Champ libelle={t("conformite.resultat")} inputMode="decimal" value={resultat} onChange={(e) => setResultat(e.target.value)} required />
          <Bouton type="submit">{t("conformite.enregistrer_resultat")}</Bouton>
        </form>
        {erreur && <p className="mt-2 text-alerte" role="alert">{erreur}</p>}
        {enregistree && (
          <p role="status" className="mt-3 flex flex-wrap items-center gap-2" data-testid="resultat-labo" data-conforme={enregistree.conforme}>
            <Pastille teinte={enregistree.conforme ? "vert" : "rouge"}>
              {enregistree.conforme ? t("conformite.conforme") : t("conformite.depassement")}
            </Pastille>
            {nombre(enregistree.resultat, 3)} {enregistree.unite} ({t("conformite.limite")} {nombre(enregistree.limite, 3)}) ·{" "}
            {enregistree.reference_limite}
          </p>
        )}
      </Section>
    </Page>
  );
}
