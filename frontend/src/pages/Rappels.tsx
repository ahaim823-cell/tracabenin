import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { api } from "../api/client";
import type { ApercuRappel, Rappel } from "../api/typesConformite";
import { useDonnees } from "../api/useDonnees";
import { useAuth } from "../auth/ContexteAuth";
import { Bouton } from "../composants/Bouton";
import { Champ } from "../composants/Champ";
import { messageErreur } from "../composants/messageErreur";
import { Page } from "../composants/Page";
import { Etat, Pastille, Section, dateHeure, nombre } from "../composants/Ui";

/** Rappels : aperçu des lots liés (généalogie, même parcelle), lancement et notifications, historique. */
export function Rappels() {
  const { t, i18n } = useTranslation();
  const [parametres] = useSearchParams();
  const { utilisateur } = useAuth();
  const liste = useDonnees<Rappel[]>("/rappels");
  const [lot, setLot] = useState(parametres.get("lot") ?? "");
  const [motif, setMotif] = useState("");
  const [apercu, setApercu] = useState<ApercuRappel | null>(null);
  const [resultat, setResultat] = useState<Rappel | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);
  const [occupe, setOccupe] = useState(false);
  const peutLancer = (utilisateur?.roles ?? []).some((r) => ["auditeur", "validateur", "gestionnaire_org", "admin"].includes(r));

  async function agir(action: () => Promise<void>) {
    setErreur(null);
    setOccupe(true);
    try {
      await action();
    } catch (e) {
      setErreur(messageErreur(e, t));
    } finally {
      setOccupe(false);
    }
  }

  return (
    <Page titre={t("rappels.titre")} retour="/tableau">
      {erreur && <p className="text-alerte" role="alert">{erreur}</p>}
      {peutLancer && (
        <Section titre={t("rappels.lancer")} icone="alerte" testid="lancer-rappel">
          <form
            className="flex flex-col gap-3"
            onSubmit={(e) => {
              e.preventDefault();
              void agir(async () => {
                setResultat(null);
                setApercu(await api<ApercuRappel>("GET", `/rappels/apercu?lot=${encodeURIComponent(lot.trim().toUpperCase())}`));
              });
            }}
          >
            <Champ libelle={t("rappels.lot")} value={lot} onChange={(e) => setLot(e.target.value)} required />
            <Bouton type="submit" variante="secondaire" disabled={occupe}>
              {t("rappels.apercu")}
            </Bouton>
          </form>
          {apercu && (
            <div className="mt-3 flex flex-col gap-2" data-testid="apercu-rappel">
              <p className="font-bold">{t("rappels.lots_concernes", { n: apercu.nombre, ms: nombre(apercu.duree_ms, 0) })}</p>
              <ul className="max-h-60 overflow-auto text-sm">
                {apercu.lots.map((l) => (
                  <li key={l.code}>
                    <span className="font-mono">{l.code}</span> · {t(`rappels.raisons.${l.raison}`)} · {t(`statut.${l.statut}`)}
                  </li>
                ))}
              </ul>
              <Champ libelle={t("rappels.motif")} value={motif} onChange={(e) => setMotif(e.target.value)} required minLength={5} />
              <Bouton
                variante="danger"
                disabled={occupe || motif.trim().length < 5}
                onClick={() =>
                  agir(async () => {
                    setResultat(await api<Rappel>("POST", "/rappels", { lot: apercu.lot, motif }));
                    setApercu(null);
                    setMotif("");
                    liste.recharger();
                  })
                }
              >
                {t("rappels.confirmer", { n: apercu.nombre })}
              </Bouton>
            </div>
          )}
          {resultat && (
            <p role="status" className="mt-3 rounded-xl bg-foret/10 p-3" data-testid="rappel-lance">
              {t("rappels.lance", { n: resultat.nombre_lots, orgs: resultat.organisations_notifiees ?? 0 })}
            </p>
          )}
        </Section>
      )}
      <Section titre={t("rappels.historique")} icone="liste" testid="liste-rappels">
        <Etat chargement={liste.chargement && !liste.donnees} erreur={liste.erreur}>
          {(liste.donnees ?? []).length === 0 && <p className="text-encre/70">{t("rappels.aucun")}</p>}
          <ul className="flex flex-col gap-2">
            {(liste.donnees ?? []).map((r) => (
              <li key={r.id}>
                <Link to={`/rappels/${r.id}`} className="block rounded-xl border-2 border-encre/10 p-3">
                  <p className="flex flex-wrap items-center gap-2 font-bold">
                    {r.lot_origine} <Pastille teinte={r.statut === "lance" ? "rouge" : "gris"}>{t(`rappels.statuts.${r.statut}`)}</Pastille>
                  </p>
                  <p>{r.motif}</p>
                  <p className="text-sm text-encre/70">
                    {t("rappels.resume", { n: r.nombre_lots })} · {dateHeure(r.cree_le, i18n.language)}
                  </p>
                </Link>
              </li>
            ))}
          </ul>
        </Etat>
      </Section>
    </Page>
  );
}

export function RappelDetail() {
  const { id = "" } = useParams();
  const { t, i18n } = useTranslation();
  const rappel = useDonnees<Rappel>(`/rappels/${id}`);
  const r = rappel.donnees;
  return (
    <Page titre={t("rappels.detail")} retour="/rappels">
      <Etat chargement={rappel.chargement && !r} erreur={rappel.erreur}>
        {r && (
          <Section titre={r.motif} icone="alerte" testid="detail-rappel">
            <p>
              {t("rappels.origine")} : <span className="font-mono">{r.lot_origine}</span>
            </p>
            <p className="text-sm text-encre/70">
              {dateHeure(r.cree_le, i18n.language)} · {t("rappels.notifiees", { n: r.organisations_notifiees ?? 0 })}
            </p>
            <ul className="mt-2 text-sm">
              {(r.lots ?? []).map((l) => (
                <li key={l.code}>
                  <Link className="font-mono text-foret underline" to={`/lots/${l.code}`}>
                    {l.code}
                  </Link>{" "}
                  · {t(`rappels.raisons.${l.raison}`)}
                </li>
              ))}
            </ul>
          </Section>
        )}
      </Etat>
    </Page>
  );
}
