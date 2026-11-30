import { useState } from "react";
import { useTranslation } from "react-i18next";
import { api, apiBinaire } from "../api/client";
import type { OrganisationAnnuaire } from "../api/types";
import { useDonnees } from "../api/useDonnees";
import { Alerte, BadgeSimule } from "./Alerte";
import { Bouton } from "./Bouton";
import { Liste } from "./Champ";
import { messageErreur } from "./messageErreur";
import { Section, ouvrirBlob } from "./Ui";

interface Etat {
  disponible: boolean;
  reseau: string;
  chain_id: number | null;
  compte_service: string | null;
  contrats: { nom: string; adresse: string }[];
  file: Record<string, number>;
  noeuds: { organisation: string; adresse: string; actif: boolean }[];
  consensus: string;
}

/** Console blockchain : réseau, contrats, file d'ancrage, nœuds validateurs, export du journal d'audit. */
export function BlockchainAdmin({ estAdmin }: { estAdmin: boolean }) {
  const { t } = useTranslation();
  const etat = useDonnees<Etat>("/blockchain/etat");
  const candidats = useDonnees<OrganisationAnnuaire[]>(estAdmin ? "/organisations-annuaire" : null);
  const [org, setOrg] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);

  async function agir(action: () => Promise<unknown>) {
    setErreur(null);
    try {
      await action();
      etat.recharger();
    } catch (e) {
      setErreur(messageErreur(e, t));
    }
  }

  const e = etat.donnees;
  return (
    <Section titre={t("blockchain.titre")} icone="chaine" testid="blockchain-admin">
      {e && (
        <div className="flex flex-col gap-2 text-sm">
          <p>
            {e.disponible ? t("blockchain.connecte", { reseau: e.reseau, id: e.chain_id }) : t("blockchain.injoignable")}
          </p>
          <ul>
            {e.contrats.map((c) => (
              <li key={c.nom} className="font-mono text-xs">
                {c.nom} : {c.adresse}
              </li>
            ))}
          </ul>
          <p>
            {t("blockchain.file")} :{" "}
            {Object.entries(e.file)
              .map(([statut, n]) => `${t(`blockchain.statuts.${statut}`, { defaultValue: statut })} ${n}`)
              .join(" · ")}
          </p>
          <div className="flex items-center gap-2">
            <strong>{t("blockchain.noeuds")}</strong> <BadgeSimule texte={t("commun.simule")} />
          </div>
          <p className="text-xs">{e.consensus}</p>
          <ul>
            {e.noeuds.map((n) => (
              <li key={n.adresse}>
                {n.organisation} <span className="font-mono text-xs">{n.adresse}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
      {erreur && <Alerte ton="erreur">{erreur}</Alerte>}
      {estAdmin && (
        <form
          className="mt-3 flex flex-col gap-2"
          onSubmit={(ev) => {
            ev.preventDefault();
            void agir(() => api("POST", "/admin/noeuds", { organisation_id: org }));
          }}
        >
          <Liste libelle={t("blockchain.ajouter_noeud")} value={org} onChange={(ev) => setOrg(ev.target.value)} required>
            <option value="">—</option>
            {candidats.donnees
              ?.filter((o) => ["cooperative", "institution", "laboratoire", "certificateur"].includes(o.type_acteur))
              .map((o) => (
                <option key={o.id} value={o.id}>
                  {o.nom}
                </option>
              ))}
          </Liste>
          <Bouton type="submit" variante="secondaire" icone="ajouter" disabled={!org}>
            {t("blockchain.ajouter_noeud")}
          </Bouton>
          <Bouton type="button" variante="secondaire" icone="chaine" onClick={() => agir(() => api("POST", "/blockchain/traiter"))}>
            {t("blockchain.traiter")}
          </Bouton>
        </form>
      )}
      <div className="mt-3 grid grid-cols-2 gap-2">
        <Bouton variante="discret" icone="document" onClick={() => agir(async () => ouvrirBlob(await apiBinaire("/audit/export.csv"), "journal.csv"))}>
          {t("blockchain.export_journal")}
        </Bouton>
        <Bouton
          variante="discret"
          icone="document"
          onClick={() => agir(async () => ouvrirBlob(await apiBinaire("/audit/export.csv?type=ancrages"), "ancrages.csv"))}
        >
          {t("blockchain.export_ancrages")}
        </Bouton>
      </div>
    </Section>
  );
}
