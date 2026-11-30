import { useState } from "react";
import { useTranslation } from "react-i18next";
import { api } from "../api/client";
import type { Entrepot } from "../api/types";
import { useDonnees } from "../api/useDonnees";
import { Alerte } from "../composants/Alerte";
import { Bouton } from "../composants/Bouton";
import { Champ, Liste } from "../composants/Champ";
import { messageErreur } from "../composants/messageErreur";
import { Page } from "../composants/Page";
import { Etat, Section, nombre } from "../composants/Ui";

interface Stock {
  stock_kg: number;
  taux_remplissage: number | null;
  lots: { code: string; filiere: string; quantite_kg: number }[];
}

function DetailStock({ id }: { id: string }) {
  const { t } = useTranslation();
  const stock = useDonnees<Stock>(`/entrepots/${id}/stock`);
  return (
    <Etat chargement={stock.chargement && !stock.donnees} erreur={stock.erreur}>
      {stock.donnees && (
        <ul className="mt-2 text-sm">
          {stock.donnees.taux_remplissage !== null && <li>{t("stocks.remplissage", { n: nombre(stock.donnees.taux_remplissage * 100, 0) })}</li>}
          {stock.donnees.lots.map((l) => (
            <li key={l.code} className="flex justify-between font-mono">
              <span>{l.code}</span>
              <span>{t("lots.kg", { n: nombre(l.quantite_kg) })}</span>
            </li>
          ))}
        </ul>
      )}
    </Etat>
  );
}

/** Entrepôts de l'organisation, stock par lot (Σ entrées − Σ sorties) et saisie des mouvements. */
export function Stocks() {
  const { t } = useTranslation();
  const entrepots = useDonnees<Entrepot[]>("/entrepots");
  const [nom, setNom] = useState("");
  const [capacite, setCapacite] = useState("");
  const [entrepot, setEntrepot] = useState("");
  const [lot, setLot] = useState("");
  const [sens, setSens] = useState<"entree" | "sortie">("entree");
  const [quantite, setQuantite] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);
  const [version, setVersion] = useState(0);

  async function agir(action: () => Promise<unknown>) {
    setErreur(null);
    try {
      await action();
      entrepots.recharger();
      setVersion((v) => v + 1);
    } catch (e) {
      setErreur(messageErreur(e, t));
    }
  }

  const choisi = entrepot || entrepots.donnees?.[0]?.id || "";
  return (
    <Page titre={t("stocks.titre")} retour="/tableau">
      {erreur && <Alerte ton="erreur">{erreur}</Alerte>}
      <Etat chargement={entrepots.chargement && !entrepots.donnees} erreur={entrepots.erreur}>
        {entrepots.donnees?.length === 0 && <p>{t("stocks.aucun")}</p>}
        {entrepots.donnees?.map((e) => (
          <Section key={e.id} titre={e.nom} icone="entrepot">
            <p className="text-xl font-bold">{t("stocks.stock", { n: nombre(e.stock_kg) })}</p>
            <DetailStock key={version} id={e.id} />
          </Section>
        ))}
      </Etat>
      {(entrepots.donnees?.length ?? 0) > 0 && (
        <Section titre={t("stocks.mouvement")} icone="balance">
          <form
            className="flex flex-col gap-3"
            onSubmit={(e) => {
              e.preventDefault();
              void agir(() => api("POST", "/mouvements", { entrepot_id: choisi, lot, sens, quantite_kg: Number(quantite) }));
            }}
          >
            <Liste libelle={t("stocks.nom")} value={choisi} onChange={(e) => setEntrepot(e.target.value)}>
              {entrepots.donnees?.map((x) => (
                <option key={x.id} value={x.id}>
                  {x.nom}
                </option>
              ))}
            </Liste>
            <Champ libelle={t("lots.code")} value={lot} onChange={(e) => setLot(e.target.value.trim())} required />
            <Liste libelle={t("stocks.sens")} value={sens} onChange={(e) => setSens(e.target.value as "entree" | "sortie")}>
              <option value="entree">{t("stocks.entree")}</option>
              <option value="sortie">{t("stocks.sortie")}</option>
            </Liste>
            <Champ libelle={t("production.quantite_kg")} type="number" min="0.1" step="0.1" value={quantite} onChange={(e) => setQuantite(e.target.value)} required />
            <Bouton type="submit" icone="balance">
              {t("stocks.mouvement")}
            </Bouton>
          </form>
        </Section>
      )}
      <Section titre={t("stocks.nouvel_entrepot")} icone="ajouter">
        <form
          className="flex flex-col gap-3"
          onSubmit={(e) => {
            e.preventDefault();
            void agir(async () => {
              await api("POST", "/entrepots", { nom, capacite_kg: capacite ? Number(capacite) : null });
              setNom("");
            });
          }}
        >
          <Champ libelle={t("stocks.nom")} value={nom} onChange={(e) => setNom(e.target.value)} required minLength={2} />
          <Champ libelle={t("stocks.capacite")} type="number" min="1" value={capacite} onChange={(e) => setCapacite(e.target.value)} />
          <Bouton type="submit" variante="secondaire" icone="ajouter">
            {t("stocks.nouvel_entrepot")}
          </Bouton>
        </form>
      </Section>
    </Page>
  );
}
