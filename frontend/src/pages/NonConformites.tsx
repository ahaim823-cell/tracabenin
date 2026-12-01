import { useState } from "react";
import { useTranslation } from "react-i18next";
import { api } from "../api/client";
import type { NonConformite } from "../api/typesConformite";
import { useDonnees } from "../api/useDonnees";
import { useAuth } from "../auth/ContexteAuth";
import { Bouton } from "../composants/Bouton";
import { Champ, Liste } from "../composants/Champ";
import { messageErreur } from "../composants/messageErreur";
import { Page } from "../composants/Page";
import { Etat, Pastille, Section, dateCourte } from "../composants/Ui";

const TEINTE_GRAVITE = { mineure: "jaune", majeure: "rouge", critique: "rouge" } as const;

/** Non-conformités : ouverture par le contrôle, action corrective par l'organisation, clôture après vérification. */
export function NonConformites() {
  const { t, i18n } = useTranslation();
  const { utilisateur } = useAuth();
  const liste = useDonnees<NonConformite[]>("/non-conformites");
  const controle = (utilisateur?.roles ?? []).some((r) => ["auditeur", "validateur", "admin"].includes(r));
  const [lot, setLot] = useState("");
  const [description, setDescription] = useState("");
  const [gravite, setGravite] = useState("mineure");
  const [actions, setActions] = useState<Record<string, string>>({});
  const [erreur, setErreur] = useState<string | null>(null);

  async function agir(action: () => Promise<unknown>) {
    setErreur(null);
    try {
      await action();
      liste.recharger();
    } catch (e) {
      setErreur(messageErreur(e, t));
    }
  }

  return (
    <Page titre={t("nc.titre")} retour="/tableau">
      {erreur && <p className="text-alerte" role="alert">{erreur}</p>}
      {controle && (
        <Section titre={t("nc.ouvrir")} icone="ajouter" testid="nouvelle-nc">
          <form
            className="flex flex-col gap-3"
            onSubmit={(e) => {
              e.preventDefault();
              void agir(async () => {
                await api("POST", "/non-conformites", { lot: lot.trim().toUpperCase(), description, gravite });
                setLot("");
                setDescription("");
              });
            }}
          >
            <Champ libelle={t("nc.lot")} value={lot} onChange={(e) => setLot(e.target.value)} required />
            <Champ libelle={t("nc.description")} value={description} onChange={(e) => setDescription(e.target.value)} required minLength={5} />
            <Liste libelle={t("nc.gravite")} value={gravite} onChange={(e) => setGravite(e.target.value)}>
              {["mineure", "majeure", "critique"].map((g) => (
                <option key={g} value={g}>
                  {t(`nc.gravites.${g}`)}
                </option>
              ))}
            </Liste>
            <Bouton type="submit">{t("nc.enregistrer")}</Bouton>
          </form>
        </Section>
      )}
      <Section titre={t("nc.liste")} icone="alerte" testid="liste-nc">
        <Etat chargement={liste.chargement && !liste.donnees} erreur={liste.erreur}>
          {(liste.donnees ?? []).length === 0 && <p className="text-encre/70">{t("nc.aucune")}</p>}
          <ul className="flex flex-col gap-3">
            {(liste.donnees ?? []).map((nc) => (
              <li key={nc.id} className="rounded-xl border-2 border-encre/10 p-3" data-statut={nc.statut}>
                <p className="flex flex-wrap items-center gap-2 font-bold">
                  <Pastille teinte={TEINTE_GRAVITE[nc.gravite]}>{t(`nc.gravites.${nc.gravite}`)}</Pastille>
                  <Pastille teinte={nc.statut === "cloturee" ? "vert" : "gris"}>{t(`nc.statuts.${nc.statut}`)}</Pastille>
                  {nc.en_retard && <Pastille teinte="rouge">{t("nc.en_retard")}</Pastille>}
                </p>
                <p className="mt-1">{nc.description}</p>
                <p className="text-sm text-encre/70">
                  {nc.organisation}
                  {nc.lot && ` · ${nc.lot}`} · {t("nc.echeance", { date: dateCourte(nc.echeance, i18n.language) })}
                </p>
                {nc.action_corrective && (
                  <p className="mt-1 text-sm">
                    <b>{t("nc.action")} :</b> {nc.action_corrective}
                  </p>
                )}
                {nc.statut !== "cloturee" && (
                  <div className="mt-2 flex flex-col gap-2">
                    {!controle && (
                      <>
                        <Champ
                          libelle={t("nc.action")}
                          value={actions[nc.id] ?? ""}
                          onChange={(e) => setActions({ ...actions, [nc.id]: e.target.value })}
                        />
                        <Bouton
                          variante="secondaire"
                          disabled={!actions[nc.id]}
                          onClick={() => agir(() => api("PATCH", `/non-conformites/${nc.id}`, { action_corrective: actions[nc.id] }))}
                        >
                          {t("nc.proposer")}
                        </Bouton>
                      </>
                    )}
                    {controle && nc.action_corrective && (
                      <Bouton onClick={() => agir(() => api("PATCH", `/non-conformites/${nc.id}`, { statut: "cloturee" }))}>{t("nc.cloturer")}</Bouton>
                    )}
                  </div>
                )}
              </li>
            ))}
          </ul>
        </Etat>
      </Section>
    </Page>
  );
}
