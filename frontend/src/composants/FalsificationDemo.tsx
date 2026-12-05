import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import { useDonnees } from "../api/useDonnees";
import { Alerte, BadgeSimule } from "./Alerte";
import { Bouton } from "./Bouton";
import { Champ } from "./Champ";
import { messageErreur } from "./messageErreur";
import { Section } from "./Ui";

interface Etat {
  en_cours: boolean;
  code: string | null;
}

/** DÉMO (administrateur) : falsifier un lot directement en base puis le restaurer, pour montrer en ligne que la
 * vérification passe au rouge, sans accès au serveur. Le lot vedette est proposé par défaut. */
export function FalsificationDemo() {
  const { t } = useTranslation();
  const etat = useDonnees<Etat>("/admin/demo/falsification");
  const [code, setCode] = useState("");
  const [enCours, setEnCours] = useState(false);
  const [erreur, setErreur] = useState<string | null>(null);

  useEffect(() => {
    api<{ code: string }>("GET", "/public/lot-vedette")
      .then((r) => setCode((actuel) => actuel || r.code))
      .catch(() => undefined);
  }, []);

  async function agir(action: () => Promise<unknown>) {
    setErreur(null);
    setEnCours(true);
    try {
      await action();
      etat.recharger();
    } catch (e) {
      setErreur(messageErreur(e, t));
    } finally {
      setEnCours(false);
    }
  }

  const e = etat.donnees;
  return (
    <Section titre={t("falsification.titre")} icone="chaine" testid="falsification-demo">
      <div className="flex flex-col gap-3">
        <BadgeSimule texte={t("commun.simule")} />
        <p className="text-sm">{t("falsification.explication")}</p>
        {e?.en_cours && e.code ? (
          <>
            <Alerte ton="erreur">{t("falsification.en_cours", { code: e.code })}</Alerte>
            <Link className="font-bold underline" to={`/scan/${e.code}`}>
              {t("falsification.voir")}
            </Link>
            <Bouton variante="secondaire" chargement={enCours} onClick={() => agir(() => api("POST", "/admin/demo/falsification/restaurer"))}>
              {t("falsification.restaurer")}
            </Bouton>
          </>
        ) : (
          <form
            className="flex flex-col gap-2"
            onSubmit={(ev) => {
              ev.preventDefault();
              void agir(() => api("POST", "/admin/demo/falsification", { code }));
            }}
          >
            <Champ libelle={t("falsification.code")} value={code} onChange={(ev) => setCode(ev.target.value)} required />
            <Bouton type="submit" variante="danger" chargement={enCours} disabled={!code}>
              {t("falsification.falsifier")}
            </Bouton>
            {e && <p className="text-xs">{t("falsification.aucune")}</p>}
          </form>
        )}
        {erreur && <Alerte ton="erreur">{erreur}</Alerte>}
      </div>
    </Section>
  );
}
