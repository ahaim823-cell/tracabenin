import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useParams } from "react-router-dom";
import { api, apiBinaire } from "../api/client";
import type { Contrat, Paiement } from "../api/typesEconomie";
import { useDonnees } from "../api/useDonnees";
import { useAuth } from "../auth/ContexteAuth";
import { BadgeSimule } from "../composants/Alerte";
import { Bouton } from "../composants/Bouton";
import { Champ, Liste } from "../composants/Champ";
import { messageErreur } from "../composants/messageErreur";
import { Page } from "../composants/Page";
import { Etat, Pastille, Section, dateCourte, nombre, ouvrirBlob } from "../composants/Ui";
import { fcfa } from "./Marche";

const TEINTE = { propose: "jaune", signe: "gris", en_sequestre: "jaune", livre: "gris", paye: "vert", annule: "rouge" } as const;
const ETAPES = ["propose", "signe", "en_sequestre", "livre", "paye"] as const;

export function Contrats() {
  const { t } = useTranslation();
  const liste = useDonnees<Contrat[]>("/contrats");
  return (
    <Page titre={t("contrats.titre")} retour="/tableau">
      <Section titre={t("contrats.mes_contrats")} icone="signature" testid="liste-contrats">
        <Etat chargement={liste.chargement && !liste.donnees} erreur={liste.erreur}>
          {(liste.donnees ?? []).length === 0 && <p className="text-encre/70">{t("contrats.aucun")}</p>}
          <ul className="flex flex-col gap-2">
            {(Array.isArray(liste.donnees) ? liste.donnees : []).map((c) => (
              <li key={c.id}>
                <Link to={`/contrats/${c.id}`} className="block rounded-xl border-2 border-encre/10 bg-white p-3">
                  <p className="flex flex-wrap items-center gap-2 font-bold">
                    {c.numero} <Pastille teinte={TEINTE[c.statut]}>{t(`contrats.statuts.${c.statut}`)}</Pastille>
                  </p>
                  <p>
                    {c.vendeur} → {c.acheteur}
                  </p>
                  <p className="text-sm text-encre/70">
                    {t(`filiere.${c.filiere}`)} · {t("lots.kg", { n: nombre(c.quantite_kg, 0) })} · {fcfa(c.montant_fcfa)}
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

/** Paiements d'un objet : statut, et bouton de l'opérateur SIMULÉ pour les paiements en attente. */
export function ListePaiements({ paiements, surChangement }: { paiements: Paiement[]; surChangement: () => void }) {
  const { t, i18n } = useTranslation();
  const [erreur, setErreur] = useState<string | null>(null);
  return (
    <div data-testid="paiements">
      {erreur && <p className="text-alerte">{erreur}</p>}
      <ul className="flex flex-col gap-2 text-sm">
        {paiements.map((p) => (
          <li key={p.id} className="rounded-xl border-2 border-encre/10 p-2" data-statut={p.statut}>
            <p className="flex flex-wrap items-center gap-2">
              <b>{p.canal_libelle}</b> · {fcfa(p.montant_fcfa)}
              <Pastille teinte={p.statut === "succes" ? "vert" : p.statut === "echec" ? "rouge" : "jaune"}>{t(`paiements.statuts.${p.statut}`)}</Pastille>
              {p.simule && <BadgeSimule texte="SIMULÉ" />}
            </p>
            <p className="font-mono text-xs">
              {p.reference} {p.telephone && `· ${p.telephone}`} · {dateCourte(p.cree_le, i18n.language)}
            </p>
            {p.motif_echec && <p className="text-alerte">{p.motif_echec}</p>}
            {p.statut === "en_attente" && p.canal !== "sequestre" && (
              <div className="mt-1 flex flex-wrap gap-2">
                {(["succes", "echec"] as const).map((issue) => (
                  <Bouton
                    key={issue}
                    pleineLargeur={false}
                    variante={issue === "succes" ? "secondaire" : "danger"}
                    onClick={async () => {
                      setErreur(null);
                      try {
                        await api("POST", `/simulateurs/paiements/${p.reference}`, { issue });
                        surChangement();
                      } catch (x) {
                        setErreur(messageErreur(x, t));
                      }
                    }}
                  >
                    {t(`paiements.simuler_${issue}`)}
                  </Bouton>
                ))}
              </div>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}

export function ContratDetail() {
  const { id = "" } = useParams();
  const { t, i18n } = useTranslation();
  const { utilisateur } = useAuth();
  const contrat = useDonnees<Contrat>(`/contrats/${id}`);
  const [canal, setCanal] = useState("mtn");
  // null = numéro de l'utilisateur connecté (connu seulement après le chargement du profil)
  const [saisieTelephone, setTelephone] = useState<string | null>(null);
  const telephone = saisieTelephone ?? utilisateur?.telephone ?? "";
  const [erreur, setErreur] = useState<string | null>(null);
  const [occupe, setOccupe] = useState(false);
  const c = contrat.donnees?.numero ? contrat.donnees : undefined;
  const org = utilisateur?.organisation?.id;
  const estVendeur = !!c && c.vendeur_org_id === org;
  const estAcheteur = !!c && c.acheteur_org_id === org;
  const sequestre = c?.conditions.mode_paiement === "sequestre";

  async function agir(chemin: string, corps?: unknown) {
    setErreur(null);
    setOccupe(true);
    try {
      await api("POST", chemin, corps);
      contrat.recharger();
    } catch (x) {
      setErreur(messageErreur(x, t));
    } finally {
      setOccupe(false);
    }
  }

  const aSigner = !!c && c.statut === "propose" && ((estVendeur && !c.signe_vendeur) || (estAcheteur && !c.signe_acheteur));

  return (
    <Page titre={c?.numero ?? t("contrats.titre")} retour="/contrats">
      <Etat chargement={contrat.chargement && !c} erreur={contrat.erreur}>
        {c && (
          <>
            <Section titre={`${t(`filiere.${c.filiere}`)} · ${fcfa(c.montant_fcfa)}`} icone="signature" testid="contrat">
              <p className="flex flex-wrap items-center gap-2">
                <Pastille teinte={TEINTE[c.statut]}>{t(`contrats.statuts.${c.statut}`)}</Pastille>
                {c.signatures_valides && <Pastille teinte="vert">{t("contrats.signatures_valides")}</Pastille>}
              </p>
              <ol className="mt-2 flex flex-wrap gap-1 text-xs" aria-label={t("contrats.etapes")}>
                {ETAPES.filter((e) => sequestre || e !== "en_sequestre").map((e) => (
                  <li key={e} className={`rounded-full px-2 py-1 ${ETAPES.indexOf(e) <= ETAPES.indexOf(c.statut as (typeof ETAPES)[number]) ? "bg-foret text-white" : "bg-encre/10"}`}>
                    {t(`contrats.statuts.${e}`)}
                  </li>
                ))}
              </ol>
              <dl className="mt-3 grid grid-cols-2 gap-1 text-sm">
                <dt>{t("contrats.vendeur")}</dt>
                <dd>
                  {c.vendeur} {c.signe_vendeur && "✓"}
                </dd>
                <dt>{t("contrats.acheteur")}</dt>
                <dd>
                  {c.acheteur} {c.signe_acheteur && "✓"}
                </dd>
                <dt>{t("marche.lot")}</dt>
                <dd>{c.lot ? <Link className="font-mono text-foret underline" to={`/lots/${c.lot}`}>{c.lot}</Link> : "—"}</dd>
                <dt>{t("marche.quantite")}</dt>
                <dd>{t("lots.kg", { n: nombre(c.quantite_kg, 0) })}</dd>
                <dt>{t("marche.prix")}</dt>
                <dd>{nombre(c.prix_fcfa_kg, 0)} FCFA/kg</dd>
                <dt>{t("contrats.mode_paiement")}</dt>
                <dd>{t(`contrats.modes.${c.conditions.mode_paiement ?? "mobile_money"}`)}</dd>
                <dt>{t("contrats.date_livraison")}</dt>
                <dd>{dateCourte(c.conditions.date_livraison, i18n.language)}</dd>
              </dl>
            </Section>
            {erreur && <p className="text-alerte" role="alert">{erreur}</p>}
            <Section titre={t("contrats.actions")} icone="coche" testid="actions-contrat">
              <div className="flex flex-col gap-2">
                {aSigner && <Bouton disabled={occupe} onClick={() => agir(`/contrats/${c.id}/signer`)}>{t("contrats.signer")}</Bouton>}
                {c.statut === "propose" && (estVendeur || estAcheteur) && (
                  <Bouton variante="discret" disabled={occupe} onClick={() => agir(`/contrats/${c.id}/annuler`)}>
                    {t("contrats.annuler")}
                  </Bouton>
                )}
                {estAcheteur && sequestre && c.statut === "signe" && (
                  <Bouton disabled={occupe} onClick={() => agir(`/contrats/${c.id}/sequestre`)}>
                    {t("contrats.deposer_sequestre")}
                  </Bouton>
                )}
                {estVendeur && ((sequestre && c.statut === "en_sequestre") || (!sequestre && c.statut === "signe")) && !c.livraison_en_attente && (
                  <Bouton disabled={occupe} onClick={() => agir(`/contrats/${c.id}/livraison`)}>
                    {t("contrats.declarer_livraison")}
                  </Bouton>
                )}
                {estAcheteur && c.livraison_en_attente && (
                  <Bouton disabled={occupe} onClick={() => agir(`/contrats/${c.id}/reception`)}>
                    {t("contrats.confirmer_reception")}
                  </Bouton>
                )}
                {c.escrow_etat === "depose" && c.statut === "livre" && (
                  <Bouton variante="secondaire" disabled={occupe} onClick={() => agir(`/contrats/${c.id}/liberer`)}>
                    {t("contrats.liberer")}
                  </Bouton>
                )}
                {estAcheteur && c.escrow_etat === "depose" && c.statut !== "livre" && (
                  <Bouton variante="discret" disabled={occupe} onClick={() => agir(`/contrats/${c.id}/rembourser`)}>
                    {t("contrats.rembourser")}
                  </Bouton>
                )}
                {c.statut === "paye" && <p className="font-bold text-foret">{t("contrats.termine")}</p>}
                {c.statut === "annule" && c.escrow_etat === "rembourse" && <p className="font-bold">{t("contrats.rembourse")}</p>}
                {(estVendeur || estAcheteur) && c.statut !== "propose" && (
                  <Link to={`/litiges?contrat=${c.id}`} className="min-h-12 py-3 font-semibold text-foret underline">
                    {t("contrats.signaler_litige")}
                  </Link>
                )}
              </div>
            </Section>
            {sequestre && (
              <Section titre={t("contrats.sequestre")} icone="chaine" testid="sequestre">
                <p>
                  {t("contrats.etat_sequestre")} : <b>{t(`contrats.etats_sequestre.${c.sequestre?.etat ?? c.escrow_etat ?? "aucun"}`)}</b>
                </p>
                {c.sequestre && <p>{t("contrats.livraison_chaine", { etat: c.sequestre.livraison_confirmee ? t("ia.ndvi.oui") : t("ia.ndvi.non") })}</p>}
                {c.escrow_tx && <p className="truncate font-mono text-xs">dépôt {c.escrow_tx}</p>}
                {c.liberation_tx && <p className="truncate font-mono text-xs">libération {c.liberation_tx}</p>}
                <p className="mt-1 text-xs text-encre/60">{t("contrats.explication_sequestre")}</p>
              </Section>
            )}
            {c.facture && (
              <Section titre={t("contrats.facture")} icone="document" testid="facture">
                <p>
                  {c.facture.numero} · {fcfa(c.facture.montant_fcfa)} ·{" "}
                  <Pastille teinte={c.facture.statut === "payee" ? "vert" : "jaune"}>{t(`contrats.statuts_facture.${c.facture.statut}`)}</Pastille>
                </p>
                <p className="text-sm">{t("contrats.echeance", { date: dateCourte(c.facture.echeance, i18n.language) })}</p>
                <button
                  type="button"
                  className="min-h-12 font-semibold text-foret underline"
                  onClick={async () => ouvrirBlob(await apiBinaire(c.facture!.pdf.replace("/api/v1", "")), `${c.facture!.numero}.pdf`)}
                >
                  {t("contrats.facture_pdf")}
                </button>
                {estAcheteur && !sequestre && c.facture.statut !== "payee" && ["signe", "livre"].includes(c.statut) && (
                  <form
                    className="mt-2 flex flex-col gap-2"
                    onSubmit={(e) => {
                      e.preventDefault();
                      void agir("/paiements", {
                        objet_type: "facture",
                        objet_id: c.facture!.id,
                        canal,
                        telephone: canal === "virement" ? null : telephone,
                      });
                    }}
                  >
                    <Liste libelle={t("paiements.canal")} value={canal} onChange={(e) => setCanal(e.target.value)}>
                      {["mtn", "moov", "celtiis", "virement"].map((x) => (
                        <option key={x} value={x}>
                          {t(`paiements.canaux.${x}`)}
                        </option>
                      ))}
                    </Liste>
                    {canal !== "virement" && <Champ libelle={t("paiements.telephone")} value={telephone} onChange={(e) => setTelephone(e.target.value)} required />}
                    <Bouton type="submit" disabled={occupe}>
                      {t("paiements.payer", { montant: fcfa(c.facture.montant_fcfa) })}
                    </Bouton>
                  </form>
                )}
                {(c.paiements ?? []).length > 0 && <ListePaiements paiements={c.paiements ?? []} surChangement={contrat.recharger} />}
              </Section>
            )}
          </>
        )}
      </Etat>
    </Page>
  );
}
