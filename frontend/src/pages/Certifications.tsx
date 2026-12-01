import { useState } from "react";
import { useTranslation } from "react-i18next";
import { api, apiBinaire, apiFormulaire } from "../api/client";
import type { Certification } from "../api/typesConformite";
import { useDonnees } from "../api/useDonnees";
import { useAuth } from "../auth/ContexteAuth";
import { BadgeSimule } from "../composants/Alerte";
import { Bouton } from "../composants/Bouton";
import { Champ, Liste } from "../composants/Champ";
import { messageErreur } from "../composants/messageErreur";
import { Page } from "../composants/Page";
import { Etat, Pastille, Section, dateCourte, ouvrirBlob } from "../composants/Ui";

const STANDARDS = ["bio", "fairtrade", "globalgap", "haccp", "iso22000", "eudr", "ue_sanitaire"];
const TEINTE = { emise: "vert", demandee: "jaune", inspection: "jaune", validee: "jaune", suspendue: "rouge", expiree: "rouge", refusee: "rouge" } as const;

/** Certifications : demande (avec certificat existant), suivi du workflow, actions du certificateur désigné. */
export function Certifications() {
  const { t, i18n } = useTranslation();
  const { utilisateur } = useAuth();
  const liste = useDonnees<Certification[]>("/certifications");
  const certificateurs = useDonnees<{ id: string; nom: string; type_acteur: string }[]>("/certificateurs");
  const [standard, setStandard] = useState("bio");
  const [certificateur, setCertificateur] = useState("");
  const [lot, setLot] = useState("");
  const [fichier, setFichier] = useState<File | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const roles = utilisateur?.roles ?? [];
  const peutDemander = roles.some((r) => ["producteur", "gestionnaire_org", "agent_terrain", "admin"].includes(r));
  const estCertificateur = roles.includes("validateur") || roles.includes("admin");

  async function agir(action: () => Promise<unknown>, succes?: string) {
    setErreur(null);
    setMessage(null);
    try {
      await action();
      liste.recharger();
      if (succes) setMessage(succes);
    } catch (e) {
      setErreur(messageErreur(e, t));
    }
  }

  const choixCertificateur = certificateur || certificateurs.donnees?.find((c) => c.type_acteur === "certificateur")?.id || "";

  return (
    <Page titre={t("certifications.titre")} retour="/tableau">
      {erreur && <p className="text-alerte" role="alert">{erreur}</p>}
      {message && <p role="status">{message}</p>}
      {peutDemander && (
        <Section titre={t("certifications.demander")} icone="ajouter" testid="demande-certification">
          <form
            className="flex flex-col gap-3"
            onSubmit={(e) => {
              e.preventDefault();
              const f = new FormData();
              f.append("standard", standard);
              f.append("certificateur_id", choixCertificateur);
              if (lot.trim()) f.append("lot", lot.trim().toUpperCase());
              if (fichier) f.append("fichier", fichier);
              void agir(() => apiFormulaire("/certifications", f), t("certifications.demande_envoyee"));
            }}
          >
            <Liste libelle={t("certifications.norme")} value={standard} onChange={(e) => setStandard(e.target.value)}>
              {STANDARDS.map((s) => (
                <option key={s} value={s}>
                  {t(`certifications.standards.${s}`)}
                </option>
              ))}
            </Liste>
            <Liste libelle={t("certifications.certificateur")} value={choixCertificateur} onChange={(e) => setCertificateur(e.target.value)} required>
              {(certificateurs.donnees ?? []).map((c) => (
                <option key={c.id} value={c.id}>
                  {c.nom}
                </option>
              ))}
            </Liste>
            <Champ libelle={t("certifications.lot_optionnel")} value={lot} onChange={(e) => setLot(e.target.value)} />
            <Champ
              libelle={t("certifications.certificat_existant")}
              type="file"
              accept="application/pdf,image/jpeg,image/png"
              onChange={(e) => setFichier(e.target.files?.[0] ?? null)}
            />
            <Bouton type="submit" disabled={!choixCertificateur}>
              {t("certifications.envoyer")}
            </Bouton>
          </form>
        </Section>
      )}
      <Section titre={t("certifications.liste")} icone="bouclier" testid="liste-certifications">
        <Etat chargement={liste.chargement && !liste.donnees} erreur={liste.erreur}>
          {(liste.donnees ?? []).length === 0 && <p className="text-encre/70">{t("certifications.aucune")}</p>}
          <ul className="flex flex-col gap-3">
            {(liste.donnees ?? []).map((c) => {
              const instruit = estCertificateur && (roles.includes("admin") || c.certificateur_org_id === utilisateur?.organisation?.id);
              return (
                <li key={c.id} className="rounded-xl border-2 border-encre/10 p-3" data-testid="certification" data-statut={c.statut}>
                  <p className="flex flex-wrap items-center gap-2 font-bold">
                    {c.standard_nom}
                    <Pastille teinte={TEINTE[c.statut as keyof typeof TEINTE] ?? "gris"}>{t(`certifications.statuts.${c.statut}`)}</Pastille>
                    {c.etat_validite === "a_renouveler" && <Pastille teinte="jaune">{t("certifications.a_renouveler")}</Pastille>}
                  </p>
                  <p className="text-sm text-encre/70">
                    {c.titulaire ?? c.lot} · {c.certificateur}
                    {c.numero && ` · ${c.numero}`}
                  </p>
                  {c.expire_le && (
                    <p className="text-sm">
                      {dateCourte(c.emise_le, i18n.language)} → {dateCourte(c.expire_le, i18n.language)}
                    </p>
                  )}
                  {c.certificat_pdf && (
                    <button
                      type="button"
                      className="min-h-12 font-semibold text-foret underline"
                      onClick={() => agir(async () => ouvrirBlob(await apiBinaire(c.certificat_pdf!.replace("/api/v1", "")), `${c.numero}.pdf`))}
                    >
                      {t("certifications.telecharger")} <BadgeSimule texte={t("conformite.non_officiel")} />
                    </button>
                  )}
                  {instruit && c.actions_possibles.length > 0 && (
                    <div className="mt-2 flex flex-wrap gap-2">
                      {c.actions_possibles.map((a) => (
                        <Bouton
                          key={a}
                          pleineLargeur={false}
                          variante={a === "refuser" || a === "suspendre" ? "danger" : "principal"}
                          onClick={() =>
                            agir(
                              () =>
                                api("POST", `/certifications/${c.id}/audit`, {
                                  action: a,
                                  rapport: a === "valider" ? { conforme: true } : a === "refuser" ? { conforme: false } : {},
                                }),
                              t(`certifications.actions_ok.${a}`),
                            )
                          }
                        >
                          {t(`certifications.actions.${a}`)}
                        </Bouton>
                      ))}
                    </div>
                  )}
                </li>
              );
            })}
          </ul>
        </Etat>
      </Section>
    </Page>
  );
}
