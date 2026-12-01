import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import { useDonnees } from "../api/useDonnees";
import { Bouton } from "../composants/Bouton";
import { messageErreur } from "../composants/messageErreur";
import { Page } from "../composants/Page";
import { Etat, Pastille, Section, dateHeure } from "../composants/Ui";

interface LivraisonAValider {
  ancrage_id: string;
  lot: string;
  sequence: number;
  horodatage_chaine: string | null;
  validations: number;
  valide_par_moi: boolean;
  livre: boolean;
}

/** Nœud validateur du consortium : valider les livraisons ancrées (débloque les séquestres, A6.7, A10.6). */
export function ValidationLivraisons() {
  const { t, i18n } = useTranslation();
  const liste = useDonnees<LivraisonAValider[]>("/ancrages/livraisons");
  const [message, setMessage] = useState<string | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);
  const donnees = Array.isArray(liste.donnees) ? liste.donnees : [];
  return (
    <Page titre={t("validation_livraisons.titre")} retour="/tableau">
      <p>{t("validation_livraisons.explication")}</p>
      {erreur && <p className="text-alerte" role="alert">{erreur}</p>}
      {message && <p role="status" className="rounded-xl bg-foret/10 p-3" data-testid="message-validation">{message}</p>}
      <Section titre={t("validation_livraisons.liste")} icone="chaine" testid="livraisons-a-valider">
        <Etat chargement={liste.chargement && !liste.donnees} erreur={liste.erreur}>
          {donnees.length === 0 && <p className="text-encre/70">{t("validation_livraisons.aucune")}</p>}
          <ul className="flex flex-col gap-2">
            {donnees.map((l) => (
              <li key={l.ancrage_id} className="rounded-xl border-2 border-encre/10 p-3" data-lot={l.lot}>
                <p className="flex flex-wrap items-center gap-2 font-bold">
                  <Link className="font-mono text-foret underline" to={`/lots/${l.lot}`}>
                    {l.lot}
                  </Link>
                  {l.livre ? <Pastille teinte="vert">{t("validation_livraisons.livre")}</Pastille> : <Pastille teinte="jaune">{t("validation_livraisons.en_attente")}</Pastille>}
                </p>
                <p className="text-sm text-encre/70">
                  {t("validation_livraisons.evenement", { n: l.sequence })} · {l.horodatage_chaine && dateHeure(l.horodatage_chaine, i18n.language)} ·{" "}
                  {t("validation_livraisons.validations", { n: l.validations })}
                </p>
                {!l.valide_par_moi && (
                  <Bouton
                    variante="secondaire"
                    icone="coche"
                    onClick={async () => {
                      setErreur(null);
                      try {
                        const r = await api<{ sequestres_liberes?: string[] }>("POST", `/ancrages/${l.ancrage_id}/valider`);
                        setMessage(
                          r.sequestres_liberes?.length
                            ? t("validation_livraisons.liberes", { contrats: r.sequestres_liberes.join(", ") })
                            : t("validation_livraisons.validee"),
                        );
                        liste.recharger();
                      } catch (x) {
                        setErreur(messageErreur(x, t));
                      }
                    }}
                  >
                    {t("validation_livraisons.valider")}
                  </Bouton>
                )}
              </li>
            ))}
          </ul>
        </Etat>
      </Section>
    </Page>
  );
}
