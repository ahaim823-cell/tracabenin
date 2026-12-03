// Écrans P5 : prix de référence, financement du producteur, espace financeur, simulateur de valeur captée.
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { api } from "../api/client";
import type {
  Consentement,
  Credit,
  Paiement,
  Police,
  Prix as DonneesPrix,
  ProfilFinancier,
  Programme,
  SimulationValeur,
  Subvention,
  TableauFinanceur,
} from "../api/typesEconomie";
import { useDonnees } from "../api/useDonnees";
import { useAuth } from "../auth/ContexteAuth";
import { BadgeSimule } from "../composants/Alerte";
import { Bouton } from "../composants/Bouton";
import { Champ, Liste } from "../composants/Champ";
import { Courbe } from "../composants/Courbe";
import { messageErreur } from "../composants/messageErreur";
import { Page } from "../composants/Page";
import { Etat, Pastille, Section, dateCourte, nombre } from "../composants/Ui";
import { ListePaiements } from "./Contrats";
import { fcfa } from "./Marche";

const FILIERES = ["anacarde", "ananas", "soja", "karite"];
const liste = <T,>(x: unknown): T[] => (Array.isArray(x) ? (x as T[]) : []);

export function Prix() {
  const { t } = useTranslation();
  const [filiere, setFiliere] = useState("anacarde");
  const prix = useDonnees<DonneesPrix>(`/prix?filiere=${filiere}`);
  const p = prix.donnees?.reference ? prix.donnees : undefined;
  const mois = p ? p.reference.map((x) => x.mois) : [];
  const parMois = new Map((p?.plateforme ?? []).map((x) => [x.mois, x.prix_fcfa_kg]));
  return (
    <Page titre={t("prix.titre")} retour="/tableau" ecran="prix">
      <Liste libelle={t("marche.filiere")} value={filiere} onChange={(e) => setFiliere(e.target.value)}>
        {FILIERES.map((f) => (
          <option key={f} value={f}>
            {t(`filiere.${f}`)}
          </option>
        ))}
      </Liste>
      <Section titre={t("prix.reference")} icone="graphique" testid="prix" action={<BadgeSimule texte="DÉMO" />}>
        <Etat chargement={prix.chargement && !p} erreur={prix.erreur}>
          {p && (
            <div className="flex flex-col gap-2">
              <p className="text-2xl font-bold" data-testid="dernier-prix">
                {p.dernier_prix !== null ? `${nombre(p.dernier_prix, 0)} FCFA/kg` : "—"}
              </p>
              {p.variation_12_mois_pct !== null && <p>{t("prix.variation", { n: nombre(p.variation_12_mois_pct, 1) })}</p>}
              <Courbe
                etiquettes={mois.map((m) => m.slice(2))}
                series={[
                  { nom: t("prix.bord_champ"), valeurs: p.reference.map((x) => x.prix_fcfa_kg), couleur: "#1f6b3a" },
                  { nom: t("prix.plateforme"), valeurs: mois.map((m) => parMois.get(m) ?? null), couleur: "#c8621b", pointilles: true },
                ]}
              />
              <p className="text-xs text-encre/60">{p.source_reference}</p>
              <p className="text-sm">{t("prix.plateforme_explication", { n: p.plateforme.reduce((s, x) => s + x.contrats, 0) })}</p>
            </div>
          )}
        </Etat>
      </Section>
    </Page>
  );
}

function BlocProfil({ p }: { p: ProfilFinancier }) {
  const { t } = useTranslation();
  return (
    <dl className="grid grid-cols-2 gap-1 text-sm" data-testid="profil-financier">
      <dt>{t("finance.superficie")}</dt>
      <dd>{nombre(p.superficie_ha, 2)} ha</dd>
      <dt>{t("finance.recolte_12m")}</dt>
      <dd>{t("lots.kg", { n: nombre(p.recolte_12_mois_kg, 0) })}</dd>
      <dt>{t("finance.lots")}</dt>
      <dd>{p.lots_crees}</dd>
      <dt>{t("finance.revenus")}</dt>
      <dd>{fcfa(p.revenus_payes_fcfa)}</dd>
      <dt>{t("finance.conformite")}</dt>
      <dd>{nombre(p.conformite, 2)}</dd>
      <dt>{t("finance.encours")}</dt>
      <dd>
        {fcfa(p.credits.encours_fcfa)} {p.credits.en_retard > 0 && <Pastille teinte="rouge">{t("finance.retards", { n: p.credits.en_retard })}</Pastille>}
      </dd>
      {p.score_credit && (
        <>
          <dt>{t("ia.scores.credit")}</dt>
          <dd data-testid="score-financeur">
            {nombre(p.score_credit.valeur * 100, 0)} % <BadgeSimule texte="DÉMO" />
          </dd>
        </>
      )}
    </dl>
  );
}

/** Producteur : profil financier, consentements, crédits, assurance indicielle, subventions. */
export function Financement() {
  const { t, i18n } = useTranslation();
  const { utilisateur } = useAuth();
  const orgId = utilisateur?.organisation?.id;
  const profil = useDonnees<ProfilFinancier>(orgId ? `/finance/profil/${orgId}` : null);
  const financeurs = useDonnees<{ id: string; nom: string }[]>("/financeurs");
  const consentements = useDonnees<Consentement[]>("/consentements");
  const credits = useDonnees<Credit[]>("/credits");
  const polices = useDonnees<Police[]>("/assurances");
  const programmes = useDonnees<Programme[]>("/subventions/programmes");
  const subventions = useDonnees<Subvention[]>("/subventions");
  const paiements = useDonnees<Paiement[]>("/paiements");
  const [financeur, setFinanceur] = useState("");
  const [portee, setPortee] = useState("score_credit");
  const [montant, setMontant] = useState("");
  const [duree, setDuree] = useState("6");
  const [typeCredit, setTypeCredit] = useState("microcredit");
  const [objet, setObjet] = useState("");
  const [remb, setRemb] = useState<Record<string, string>>({});
  const [saisieCommune, setCommune] = useState<string | null>(null);
  const commune = saisieCommune ?? utilisateur?.organisation?.commune ?? "Savalou";
  const [filiereAssurance, setFiliereAssurance] = useState("anacarde");
  const [debut, setDebut] = useState("");
  const [fin, setFin] = useState("");
  const [seuil, setSeuil] = useState("");
  const [indemnite, setIndemnite] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);
  const choixFinanceur = financeur || liste<{ id: string }>(financeurs.donnees)[0]?.id || "";

  async function agir(action: () => Promise<unknown>, ...ressources: { recharger: () => void }[]) {
    setErreur(null);
    try {
      await action();
      for (const r of ressources) r.recharger();
    } catch (x) {
      setErreur(messageErreur(x, t));
    }
  }

  return (
    <Page titre={t("finance.titre")} retour="/tableau">
      {erreur && <p className="text-alerte" role="alert">{erreur}</p>}
      <Section titre={t("finance.profil")} icone="balance">
        <Etat chargement={profil.chargement && !profil.donnees} erreur={profil.erreur}>
          {profil.donnees?.credits && <BlocProfil p={profil.donnees} />}
        </Etat>
        <p className="mt-2 text-xs text-encre/60">{t("finance.profil_source")}</p>
      </Section>

      <Section titre={t("finance.consentements")} icone="bouclier" testid="consentements">
        <p className="text-sm">{t("finance.consentement_explication")}</p>
        <form
          className="mt-2 flex flex-col gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            void agir(() => api("POST", "/consentements", { beneficiaire_org_id: choixFinanceur, portee }), consentements);
          }}
        >
          <Liste libelle={t("finance.financeur")} value={choixFinanceur} onChange={(e) => setFinanceur(e.target.value)}>
            {liste<{ id: string; nom: string }>(financeurs.donnees).map((f) => (
              <option key={f.id} value={f.id}>
                {f.nom}
              </option>
            ))}
          </Liste>
          <Liste libelle={t("finance.portee")} value={portee} onChange={(e) => setPortee(e.target.value)}>
            <option value="score_credit">{t("finance.portees.score_credit")}</option>
            <option value="donnees_production">{t("finance.portees.donnees_production")}</option>
          </Liste>
          <Bouton type="submit" disabled={!choixFinanceur}>
            {t("finance.autoriser")}
          </Bouton>
        </form>
        <ul className="mt-2 flex flex-col gap-1 text-sm">
          {liste<Consentement>(consentements.donnees).map((c) => (
            <li key={c.id} className="flex flex-wrap items-center gap-2" data-actif={c.actif}>
              {c.beneficiaire} · {t(`finance.portees.${c.portee}`)} ·{" "}
              {c.actif ? <Pastille teinte="vert">{t("finance.actif")}</Pastille> : <Pastille>{t("finance.retire")}</Pastille>}
              {c.actif && (
                <Bouton pleineLargeur={false} variante="danger" onClick={() => agir(() => api("POST", `/consentements/${c.id}/retirer`), consentements)}>
                  {t("finance.retirer")}
                </Bouton>
              )}
            </li>
          ))}
        </ul>
      </Section>

      <Section titre={t("finance.credits")} icone="balance" testid="credits">
        <form
          className="flex flex-col gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            void agir(
              () =>
                api("POST", "/credits", {
                  financeur_org_id: choixFinanceur,
                  type: typeCredit,
                  montant_fcfa: Number(montant.replace(/\s/g, "")),
                  duree_mois: Number(duree),
                  objet,
                }),
              credits,
            );
          }}
        >
          <Liste libelle={t("finance.type_credit")} value={typeCredit} onChange={(e) => setTypeCredit(e.target.value)}>
            {["microcredit", "prefinancement"].map((x) => (
              <option key={x} value={x}>
                {t(`finance.types_credit.${x}`)}
              </option>
            ))}
          </Liste>
          <Champ libelle={t("finance.montant")} inputMode="numeric" value={montant} onChange={(e) => setMontant(e.target.value)} required />
          <Champ libelle={t("finance.duree")} inputMode="numeric" value={duree} onChange={(e) => setDuree(e.target.value)} required />
          <Champ libelle={t("finance.objet")} value={objet} onChange={(e) => setObjet(e.target.value)} required minLength={3} />
          <Bouton type="submit" disabled={!choixFinanceur}>
            {t("finance.demander")}
          </Bouton>
        </form>
        <ul className="mt-3 flex flex-col gap-3">
          {liste<Credit>(credits.donnees).map((c) => (
            <li key={c.id} className="rounded-xl border-2 border-encre/10 p-3" data-statut={c.statut}>
              <p className="flex flex-wrap items-center gap-2 font-bold">
                {fcfa(c.montant_fcfa)} · {c.financeur} <Pastille teinte={c.statut === "accorde" ? "vert" : c.statut === "refuse" ? "rouge" : "jaune"}>{t(`finance.statuts_credit.${c.statut}`)}</Pastille>
                {c.en_retard && <Pastille teinte="rouge">{t("finance.en_retard")}</Pastille>}
              </p>
              <p className="text-sm">
                {t(`finance.types_credit.${c.type}`)} · {c.duree_mois} {t("finance.mois")}
                {c.taux_annuel !== null && ` · ${nombre(c.taux_annuel * 100, 1)} %`} · {t("finance.restant", { montant: fcfa(c.restant_du_fcfa) })}
              </p>
              {c.echeances.length > 0 && (
                <details className="text-sm">
                  <summary className="min-h-12 cursor-pointer py-3 font-semibold">{t("finance.echeancier")}</summary>
                  <table className="w-full text-left">
                    <tbody>
                      {c.echeances.map((e) => (
                        <tr key={e.numero} className={e.payee ? "text-foret" : e.en_retard ? "text-alerte" : ""}>
                          <td>{e.numero}</td>
                          <td>{dateCourte(e.date, i18n.language)}</td>
                          <td>{fcfa(e.montant_fcfa)}</td>
                          <td>{e.payee ? "✓" : fcfa(e.paye_fcfa)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </details>
              )}
              {c.statut === "accorde" && (
                <form
                  className="mt-2 flex items-end gap-2"
                  onSubmit={(e) => {
                    e.preventDefault();
                    void agir(
                      () =>
                        api("POST", "/paiements", {
                          objet_type: "remboursement",
                          objet_id: c.id,
                          canal: "mtn",
                          telephone: utilisateur?.telephone,
                          montant_fcfa: Number((remb[c.id] ?? "").replace(/\s/g, "")),
                        }),
                      paiements,
                    );
                  }}
                >
                  <Champ libelle={t("finance.rembourser_montant")} inputMode="numeric" value={remb[c.id] ?? ""} onChange={(e) => setRemb({ ...remb, [c.id]: e.target.value })} required />
                  <Bouton type="submit" pleineLargeur={false}>
                    {t("finance.rembourser")}
                  </Bouton>
                </form>
              )}
            </li>
          ))}
        </ul>
        <ListePaiements
          paiements={liste<Paiement>(paiements.donnees).filter((p) => p.objet_type === "remboursement")}
          surChangement={() => {
            paiements.recharger();
            credits.recharger();
          }}
        />
      </Section>

      <Section titre={t("finance.assurance")} icone="cloche" testid="assurances" action={<BadgeSimule texte="SIMULÉ" />}>
        <p className="text-sm">{t("finance.assurance_explication")}</p>
        <form
          className="mt-2 flex flex-col gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            void agir(
              () =>
                api("POST", "/assurances", {
                  filiere: filiereAssurance,
                  commune,
                  periode_debut: debut,
                  periode_fin: fin,
                  seuil_mm: Number(seuil),
                  indemnite_fcfa: Number(indemnite.replace(/\s/g, "")),
                }),
              polices,
            );
          }}
        >
          <Liste libelle={t("marche.filiere")} value={filiereAssurance} onChange={(e) => setFiliereAssurance(e.target.value)}>
            {FILIERES.map((f) => (
              <option key={f} value={f}>
                {t(`filiere.${f}`)}
              </option>
            ))}
          </Liste>
          <Champ libelle={t("finance.commune")} value={commune} onChange={(e) => setCommune(e.target.value)} required />
          <Champ libelle={t("finance.debut")} type="date" value={debut} onChange={(e) => setDebut(e.target.value)} required />
          <Champ libelle={t("finance.fin")} type="date" value={fin} onChange={(e) => setFin(e.target.value)} required />
          <Champ libelle={t("finance.seuil")} inputMode="decimal" value={seuil} onChange={(e) => setSeuil(e.target.value)} required />
          <Champ libelle={t("finance.indemnite")} inputMode="numeric" value={indemnite} onChange={(e) => setIndemnite(e.target.value)} required />
          <Bouton type="submit">{t("finance.souscrire")}</Bouton>
        </form>
        <ul className="mt-2 flex flex-col gap-2 text-sm">
          {liste<Police>(polices.donnees).map((p) => (
            <li key={p.id} className="rounded-xl border-2 border-encre/10 p-2" data-statut={p.statut}>
              <p className="flex flex-wrap items-center gap-2 font-semibold">
                {p.commune} · {dateCourte(p.periode_debut, i18n.language)} → {dateCourte(p.periode_fin, i18n.language)}
                <Pastille teinte={p.statut === "declenchee" ? "vert" : "gris"}>{t(`finance.statuts_police.${p.statut}`)}</Pastille>
              </p>
              <p>
                {t("finance.pluie", { cumul: nombre(p.pluie_cumulee_mm, 1), seuil: nombre(p.seuil_mm, 0) })} · {t("finance.indemnite")} {fcfa(p.indemnite_fcfa)} · {t("finance.prime")} {fcfa(p.prime_fcfa)}
              </p>
              {p.declenchement && <p className="font-bold text-foret">{t("finance.indemnisee", { montant: fcfa(p.declenchement.montant_fcfa) })}</p>}
            </li>
          ))}
        </ul>
      </Section>

      <Section titre={t("finance.subventions")} icone="document" testid="subventions" action={<BadgeSimule texte="DÉMO" />}>
        <ul className="flex flex-col gap-2 text-sm">
          {liste<Programme>(programmes.donnees).map((p) => (
            <li key={p.code} className="rounded-xl border-2 border-encre/10 p-2">
              <p className="font-semibold">
                {p.nom} · {fcfa(p.montant_fcfa)}
              </p>
              <p>{p.eligibilite?.eligible ? t("finance.eligible") : t("finance.non_eligible")}</p>
              <Bouton pleineLargeur={false} variante="secondaire" onClick={() => agir(() => api("POST", "/subventions", { programme: p.code }), subventions)}>
                {t("finance.candidater")}
              </Bouton>
            </li>
          ))}
        </ul>
        <ul className="mt-2 text-sm">
          {liste<Subvention>(subventions.donnees).map((s) => (
            <li key={s.id}>
              {s.programme_nom} · <Pastille teinte={s.statut === "versee" ? "vert" : s.statut === "refusee" ? "rouge" : "jaune"}>{t(`finance.statuts_subvention.${s.statut}`)}</Pastille>
            </li>
          ))}
        </ul>
      </Section>
    </Page>
  );
}

/** Espace financeur (banque) et institution : portefeuille, demandes de crédit, assurances, subventions. */
export function EspaceFinanceur() {
  const { t } = useTranslation();
  const { utilisateur } = useAuth();
  const estFinanceur = !!utilisateur?.roles.some((r) => r === "financeur" || r === "admin");
  const estInstitution = !!utilisateur?.roles.some((r) => r === "auditeur" || r === "admin");
  const tableau = useDonnees<TableauFinanceur>(estFinanceur ? "/finance/tableau" : null);
  const subventions = useDonnees<Subvention[]>(estInstitution ? "/subventions" : null);
  const [taux, setTaux] = useState<Record<string, string>>({});
  const [resultat, setResultat] = useState<string | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);
  const d = tableau.donnees?.indicateurs ? tableau.donnees : undefined;

  async function agir(action: () => Promise<unknown>, ...r: { recharger: () => void }[]) {
    setErreur(null);
    try {
      await action();
      for (const x of r) x.recharger();
    } catch (x) {
      setErreur(messageErreur(x, t));
    }
  }

  return (
    <Page titre={t("finance.espace_financeur")} retour="/tableau">
      {erreur && <p className="text-alerte" role="alert">{erreur}</p>}
      {estFinanceur && (
        <Etat chargement={tableau.chargement && !d} erreur={tableau.erreur}>
          {d && (
            <>
              <Section titre={d.financeur} icone="graphique" testid="indicateurs-financeur">
                <dl className="grid grid-cols-2 gap-2">
                  {Object.entries(d.indicateurs).map(([k, v]) => (
                    <div key={k}>
                      <dt className="text-sm text-encre/70">{t(`finance.indicateurs.${k}`)}</dt>
                      <dd className="text-xl font-bold">{k.endsWith("fcfa") ? fcfa(v) : v}</dd>
                    </div>
                  ))}
                </dl>
              </Section>
              <Section titre={t("finance.demandes")} icone="liste" testid="demandes-credit">
                {d.credits.filter((c) => c.statut === "demande").length === 0 && <p className="text-encre/70">{t("finance.aucune_demande")}</p>}
                <ul className="flex flex-col gap-3">
                  {d.credits
                    .filter((c) => c.statut === "demande")
                    .map((c) => (
                      <li key={c.id} className="rounded-xl border-2 border-encre/10 p-3">
                        <p className="font-bold">
                          {c.demandeur} · {fcfa(c.montant_fcfa)} · {c.duree_mois} {t("finance.mois")}
                        </p>
                        <p className="text-sm">
                          {t(`finance.types_credit.${c.type}`)} · {c.objet}
                        </p>
                        <Champ libelle={t("finance.taux")} inputMode="decimal" value={taux[c.id] ?? "12"} onChange={(e) => setTaux({ ...taux, [c.id]: e.target.value })} />
                        <div className="mt-2 flex gap-2">
                          <Bouton
                            pleineLargeur={false}
                            onClick={() =>
                              agir(
                                () => api("POST", `/credits/${c.id}/decision`, { accorde: true, taux_annuel: Number((taux[c.id] ?? "12").replace(",", ".")) / 100 }),
                                tableau,
                              )
                            }
                          >
                            {t("finance.accorder")}
                          </Bouton>
                          <Bouton pleineLargeur={false} variante="danger" onClick={() => agir(() => api("POST", `/credits/${c.id}/decision`, { accorde: false }), tableau)}>
                            {t("finance.refuser")}
                          </Bouton>
                        </div>
                      </li>
                    ))}
                </ul>
              </Section>
              <Section titre={t("finance.portefeuille")} icone="utilisateur" testid="portefeuille">
                {d.producteurs_consentants.length === 0 && <p className="text-encre/70">{t("finance.aucun_consentement")}</p>}
                <ul className="flex flex-col gap-3">
                  {d.producteurs_consentants.map((p) => (
                    <li key={p.organisation_id} className="rounded-xl border-2 border-encre/10 p-3">
                      <p className="font-bold">
                        {p.nom} · {p.commune}
                      </p>
                      <BlocProfil p={p} />
                    </li>
                  ))}
                </ul>
              </Section>
            </>
          )}
        </Etat>
      )}
      <Section titre={t("finance.assurance")} icone="cloche" action={<BadgeSimule texte="SIMULÉ" />}>
        <Bouton
          variante="secondaire"
          onClick={() =>
            agir(async () => {
              const r = await api<{ statut: string }[]>("POST", "/assurances/evaluer");
              setResultat(t("finance.evaluation", { n: r.length, declenchees: r.filter((x) => x.statut === "declenchee").length }));
            })
          }
        >
          {t("finance.evaluer_polices")}
        </Bouton>
        {resultat && <p role="status">{resultat}</p>}
      </Section>
      {estInstitution && (
        <Section titre={t("finance.subventions")} icone="document" testid="decisions-subventions">
          <ul className="flex flex-col gap-2 text-sm">
            {liste<Subvention>(subventions.donnees).map((s) => (
              <li key={s.id} className="rounded-xl border-2 border-encre/10 p-2">
                <p>
                  {s.beneficiaire} · {s.programme_nom} · {fcfa(s.montant_fcfa)} · <Pastille>{t(`finance.statuts_subvention.${s.statut}`)}</Pastille>
                </p>
                {s.statut === "demandee" && (
                  <div className="mt-1 flex gap-2">
                    <Bouton pleineLargeur={false} onClick={() => agir(() => api("POST", `/subventions/${s.id}/decision`, { accorde: true }), subventions)}>
                      {t("finance.accorder")}
                    </Bouton>
                    <Bouton pleineLargeur={false} variante="danger" onClick={() => agir(() => api("POST", `/subventions/${s.id}/decision`, { accorde: false }), subventions)}>
                      {t("finance.refuser")}
                    </Bouton>
                  </div>
                )}
              </li>
            ))}
          </ul>
        </Section>
      )}
    </Page>
  );
}

/** Simulateur public de valeur captée par le producteur (A19.2) : hypothèses modifiables et affichées. */
export function SimulateurValeur() {
  const { t } = useTranslation();
  const [v, setV] = useState({ filiere: "anacarde", quantite_kg: "1000", prix_base_fcfa_kg: "", prime_qualite: "8", prime_certification: "5", part_intermediaires_sans: "25", part_intermediaires_avec: "10", cout_tracabilite_fcfa_kg: "5" });
  const [r, setR] = useState<SimulationValeur | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);
  const n = (x: string) => Number(x.replace(",", "."));
  const champs: [keyof typeof v, string][] = [
    ["quantite_kg", "simulateur.quantite"],
    ["prix_base_fcfa_kg", "simulateur.prix_base"],
    ["prime_qualite", "simulateur.prime_qualite"],
    ["prime_certification", "simulateur.prime_certification"],
    ["part_intermediaires_sans", "simulateur.intermediaires_sans"],
    ["part_intermediaires_avec", "simulateur.intermediaires_avec"],
    ["cout_tracabilite_fcfa_kg", "simulateur.cout"],
  ];
  return (
    <Page titre={t("simulateur.titre")} retour="/">
      <Section titre={t("simulateur.hypotheses")} icone="balance" testid="simulateur">
        <form
          className="flex flex-col gap-3"
          onSubmit={async (e) => {
            e.preventDefault();
            setErreur(null);
            try {
              setR(
                await api<SimulationValeur>("POST", "/simulateur-valeur", {
                  filiere: v.filiere,
                  quantite_kg: n(v.quantite_kg),
                  prix_base_fcfa_kg: v.prix_base_fcfa_kg ? n(v.prix_base_fcfa_kg) : null,
                  prime_qualite: n(v.prime_qualite) / 100,
                  prime_certification: n(v.prime_certification) / 100,
                  part_intermediaires_sans: n(v.part_intermediaires_sans) / 100,
                  part_intermediaires_avec: n(v.part_intermediaires_avec) / 100,
                  cout_tracabilite_fcfa_kg: n(v.cout_tracabilite_fcfa_kg),
                }),
              );
            } catch (x) {
              setErreur(messageErreur(x, t));
            }
          }}
        >
          <Liste libelle={t("marche.filiere")} value={v.filiere} onChange={(e) => setV({ ...v, filiere: e.target.value })}>
            {FILIERES.map((f) => (
              <option key={f} value={f}>
                {t(`filiere.${f}`)}
              </option>
            ))}
          </Liste>
          {champs.map(([cle, libelle]) => (
            <Champ key={cle} libelle={t(libelle)} inputMode="decimal" value={v[cle]} onChange={(e) => setV({ ...v, [cle]: e.target.value })} />
          ))}
          <Bouton type="submit">{t("simulateur.calculer")}</Bouton>
          {erreur && <p className="text-alerte">{erreur}</p>}
        </form>
      </Section>
      {r && (
        <Section titre={t("simulateur.resultat")} icone="graphique" testid="resultat-simulateur">
          <dl className="grid grid-cols-2 gap-2">
            <dt>{t("simulateur.sans")}</dt>
            <dd className="text-lg font-bold">{fcfa(r.revenu_sans)}</dd>
            <dt>{t("simulateur.avec")}</dt>
            <dd className="text-lg font-bold text-foret">{fcfa(r.revenu_avec)}</dd>
            <dt>{t("simulateur.gain")}</dt>
            <dd className="text-xl font-extrabold" data-testid="gain">
              {fcfa(r.gain)} {r.gain_pct !== null && `(${nombre(r.gain_pct, 1)} %)`}
            </dd>
          </dl>
          <p className="mt-2 text-sm">{t("simulateur.prix_utilise", { prix: nombre(Number(r.hypotheses.prix_base_fcfa_kg), 0), source: String(r.hypotheses.source_prix) })}</p>
          <p className="mt-1 text-xs text-encre/60">{r.formule}</p>
          <p className="text-xs text-encre/60">{r.avertissement}</p>
        </Section>
      )}
    </Page>
  );
}
