import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import { api } from "../api/client";
import { useDonnees } from "../api/useDonnees";
import { useAuth } from "../auth/ContexteAuth";
import { Alerte } from "../composants/Alerte";
import { Bouton } from "../composants/Bouton";
import { Champ, Liste } from "../composants/Champ";
import { messageErreur } from "../composants/messageErreur";
import { Page } from "../composants/Page";
import { Etat, LigneLien, Pastille, Section, dateCourte, dateHeure } from "../composants/Ui";

interface Litige {
  id: string;
  numero: string;
  type: string;
  statut: string;
  motif: string;
  plaignant: string;
  defendeur: string | null;
  contrat: { id: string; numero: string; escrow_etat: string | null } | null;
  lot: string | null;
  decision: string | null;
  cree_le: string;
  description?: string;
  motivation?: string | null;
  echanges?: { auteur: string; organisation: string | null; arbitre: boolean; texte: string; le: string }[];
  peut_arbitrer?: boolean;
  suite_sequestre?: string | null;
}

const TEINTE: Record<string, "vert" | "jaune" | "rouge" | "gris"> = {
  ouvert: "jaune",
  en_instruction: "jaune",
  resolu: "vert",
  rejete: "rouge",
};

const MOTIFS = ["qualite", "quantite", "retard", "paiement", "document", "autre"];

/** Litiges et réclamations (A16.4) : ouverture, échanges, instruction et décision motivée par l'arbitre. */
export function Litiges() {
  const { t, i18n } = useTranslation();
  const naviguer = useNavigate();
  const [params] = useSearchParams();
  const liste = useDonnees<Litige[]>("/litiges");
  const [type, setType] = useState(params.get("contrat") ? "litige" : "reclamation");
  const [motif, setMotif] = useState("qualite");
  const [lot, setLot] = useState("");
  const [description, setDescription] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);
  const contrat = params.get("contrat");
  const ouvrir = async (e: FormEvent) => {
    e.preventDefault();
    setErreur(null);
    try {
      const r = await api<Litige>("POST", "/litiges", { type, motif, description, contrat_id: contrat, lot: lot || null });
      naviguer(`/litiges/${r.id}`);
    } catch (x) {
      setErreur(messageErreur(x, t));
    }
  };
  const litiges = Array.isArray(liste.donnees) ? liste.donnees : [];
  return (
    <Page titre={t("litiges.titre")} retour="/tableau">
      <Section titre={t("litiges.nouveau")} icone="balance" testid="form-litige">
        <form onSubmit={ouvrir} className="flex flex-col gap-3">
          {contrat && <p className="font-semibold">{t("litiges.sur_contrat")}</p>}
          <Liste libelle={t("litiges.type")} value={type} onChange={(e) => setType(e.target.value)}>
            <option value="litige">{t("litiges.types.litige")}</option>
            <option value="reclamation">{t("litiges.types.reclamation")}</option>
          </Liste>
          <Liste libelle={t("litiges.motif")} value={motif} onChange={(e) => setMotif(e.target.value)}>
            {MOTIFS.map((m) => (
              <option key={m} value={m}>
                {t(`litiges.motifs.${m}`)}
              </option>
            ))}
          </Liste>
          {!contrat && <Champ libelle={t("litiges.lot")} value={lot} onChange={(e) => setLot(e.target.value)} />}
          <label htmlFor="description-litige" className="font-semibold">
            {t("litiges.description")}
          </label>
          <textarea
            id="description-litige"
            className="min-h-24 rounded-xl border-2 border-encre/30 p-3 text-lg"
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            required
            minLength={10}
          />
          {erreur && <Alerte ton="erreur">{erreur}</Alerte>}
          <Bouton type="submit" icone="balance">
            {t("litiges.ouvrir")}
          </Bouton>
        </form>
      </Section>
      <Section titre={t("litiges.liste")} icone="liste" testid="litiges">
        <Etat chargement={liste.chargement && !liste.donnees} erreur={liste.erreur}>
          {litiges.length === 0 && <p className="text-encre/70">{t("litiges.aucun")}</p>}
          <div className="flex flex-col gap-2">
            {litiges.map((x) => (
              <LigneLien key={x.id} vers={`/litiges/${x.id}`}>
                <span className="flex-1">
                  <strong>{x.numero}</strong> · {t(`litiges.motifs.${x.motif}`)}
                  <span className="block text-sm text-encre/70">
                    {x.plaignant} → {x.defendeur ?? "—"} · {dateCourte(x.cree_le, i18n.language)}
                  </span>
                </span>
                <Pastille teinte={TEINTE[x.statut] ?? "gris"}>{t(`litiges.statuts.${x.statut}`)}</Pastille>
              </LigneLien>
            ))}
          </div>
        </Etat>
      </Section>
    </Page>
  );
}

export function LitigeDetail() {
  const { id } = useParams();
  const { t, i18n } = useTranslation();
  const d = useDonnees<Litige>(`/litiges/${id}`);
  const [texte, setTexte] = useState("");
  const [decision, setDecision] = useState("accord");
  const [motivation, setMotivation] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);
  const [suite, setSuite] = useState<string | null>(null);
  const x = d.donnees && d.donnees.numero ? d.donnees : undefined;
  const agir = async (methode: string, chemin: string, corps?: unknown) => {
    setErreur(null);
    try {
      const r = await api<Litige>(methode, chemin, corps);
      if (r.suite_sequestre) setSuite(r.suite_sequestre);
      d.recharger();
    } catch (e) {
      setErreur(messageErreur(e, t));
    }
  };
  const clos = x?.statut === "resolu" || x?.statut === "rejete";
  return (
    <Page titre={x?.numero ?? t("litiges.titre")} retour="/litiges">
      <Etat chargement={d.chargement && !x} erreur={d.erreur}>
        {x && (
          <>
            <Section titre={t(`litiges.types.${x.type}`)} icone="balance" testid="litige">
              <p className="flex flex-wrap gap-2">
                <Pastille teinte={TEINTE[x.statut] ?? "gris"}>{t(`litiges.statuts.${x.statut}`)}</Pastille>
                <Pastille>{t(`litiges.motifs.${x.motif}`)}</Pastille>
              </p>
              <p className="mt-2">
                {x.plaignant} → {x.defendeur ?? "—"}
                {x.contrat && ` · ${x.contrat.numero}`}
                {x.lot && ` · ${x.lot}`}
              </p>
              <p className="mt-2 text-lg">{x.description}</p>
              {x.decision && (
                <p className="mt-2 rounded-xl bg-foret/10 p-3" data-testid="decision">
                  <strong>{t(`litiges.decisions.${x.decision}`)}</strong> — {x.motivation}
                </p>
              )}
              {suite && <Alerte ton="info">{suite}</Alerte>}
            </Section>
            <Section titre={t("litiges.echanges")} icone="bulle" testid="echanges">
              <ul className="flex flex-col gap-2">
                {(x.echanges ?? []).map((e, i) => (
                  <li key={i} className={`rounded-xl p-3 ${e.arbitre ? "bg-soleil/20" : "bg-encre/5"}`}>
                    <p className="font-semibold">
                      {e.auteur} {e.organisation && `· ${e.organisation}`} {e.arbitre && <Pastille teinte="jaune">{t("litiges.arbitre")}</Pastille>}
                    </p>
                    <p>{e.texte}</p>
                    <p className="text-xs text-encre/70">{dateHeure(e.le, i18n.language)}</p>
                  </li>
                ))}
              </ul>
              {!clos && (
                <form
                  className="mt-2 flex flex-col gap-2"
                  onSubmit={async (e) => {
                    e.preventDefault();
                    await agir("POST", `/litiges/${id}/messages`, { texte });
                    setTexte("");
                  }}
                >
                  <Champ libelle={t("litiges.votre_message")} value={texte} onChange={(e) => setTexte(e.target.value)} required />
                  <Bouton type="submit" variante="secondaire" icone="bulle">
                    {t("litiges.envoyer")}
                  </Bouton>
                </form>
              )}
            </Section>
            {erreur && <Alerte ton="erreur">{erreur}</Alerte>}
            {x.peut_arbitrer && x.statut === "ouvert" && (
              <Bouton icone="balance" onClick={() => agir("POST", `/litiges/${id}/instruire`)}>
                {t("litiges.instruire")}
              </Bouton>
            )}
            {x.peut_arbitrer && x.statut === "en_instruction" && (
              <Section titre={t("litiges.trancher")} icone="balance" testid="arbitrage">
                <Liste libelle={t("litiges.decision")} value={decision} onChange={(e) => setDecision(e.target.value)}>
                  {["accord", "en_faveur_plaignant", "en_faveur_defendeur", "rejete"].map((v) => (
                    <option key={v} value={v}>
                      {t(`litiges.decisions.${v}`)}
                    </option>
                  ))}
                </Liste>
                <Champ libelle={t("litiges.motivation")} value={motivation} onChange={(e) => setMotivation(e.target.value)} />
                <Bouton icone="coche" disabled={motivation.length < 5} onClick={() => agir("POST", `/litiges/${id}/decider`, { decision, motivation })}>
                  {t("litiges.rendre")}
                </Bouton>
              </Section>
            )}
          </>
        )}
      </Etat>
    </Page>
  );
}

interface EtatGouvernance {
  quorum: number;
  nombre_validateurs: number;
  contrat: string;
  noeuds: { id: string; organisation_id: string; organisation: string; adresse: string; actif: boolean; validateur_sur_la_chaine: boolean }[];
  propositions: { id: number; organisation: string; ajout: boolean; votes: number; votants: string[]; executee: boolean }[];
  regles: { regle: string; valeur: string }[];
}

/** Gouvernance du consortium (A16.2, A16.5) : nœuds, règles, propositions et votes appliqués par le contrat. */
export function Gouvernance() {
  const { t } = useTranslation();
  const { utilisateur } = useAuth();
  const g = useDonnees<EtatGouvernance>("/gouvernance");
  const orgs = useDonnees<{ id: string; nom: string; type_acteur: string }[]>("/gouvernance/candidats");
  const [cible, setCible] = useState("");
  const [ajout, setAjout] = useState(true);
  const [quorum, setQuorum] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);
  const estAdmin = utilisateur?.roles.includes("admin") ?? false;
  const d = g.donnees && Array.isArray(g.donnees.noeuds) ? g.donnees : undefined;
  const agir = async (methode: string, chemin: string, corps: unknown, ok: (r: Record<string, unknown>) => string) => {
    setErreur(null);
    setMessage(null);
    try {
      setMessage(ok(await api<Record<string, unknown>>(methode, chemin, corps)));
      g.recharger();
    } catch (x) {
      setErreur(messageErreur(x, t));
    }
  };
  const candidates = Array.isArray(orgs.donnees) ? orgs.donnees : [];
  return (
    <Page titre={t("gouvernance.titre")} retour="/tableau">
      {erreur && <Alerte ton="erreur">{erreur}</Alerte>}
      {message && (
        <p role="status" className="rounded-xl bg-foret/10 p-3" data-testid="message-gouvernance">
          {message}
        </p>
      )}
      <Etat chargement={g.chargement && !d} erreur={g.erreur}>
        {d && (
          <>
            <Section titre={t("gouvernance.etat", { quorum: d.quorum, n: d.nombre_validateurs })} icone="bouclier" testid="noeuds">
              <ul className="flex flex-col gap-2">
                {d.noeuds.map((n) => (
                  <li key={n.id} className="rounded-xl border-2 border-encre/10 p-3">
                    <p className="flex flex-wrap items-center gap-2 font-bold">
                      {n.organisation}
                      <Pastille teinte={n.actif ? "vert" : "gris"}>{n.actif ? t("gouvernance.actif") : t("gouvernance.inactif")}</Pastille>
                      {n.validateur_sur_la_chaine && <Pastille teinte="vert">{t("gouvernance.sur_chaine")}</Pastille>}
                    </p>
                    <p className="font-mono text-xs break-all">{n.adresse}</p>
                    {estAdmin && n.actif && (
                      <Bouton variante="discret" pleineLargeur={false} icone="croix" onClick={() => agir("POST", `/admin/noeuds/${n.id}/retirer`, undefined, () => t("gouvernance.retire"))}>
                        {t("gouvernance.retirer")}
                      </Bouton>
                    )}
                  </li>
                ))}
              </ul>
            </Section>
            <Section titre={t("gouvernance.propositions")} icone="liste" testid="propositions">
              {d.propositions.length === 0 && <p className="text-encre/70">{t("gouvernance.aucune")}</p>}
              <ul className="flex flex-col gap-2">
                {d.propositions.map((p) => (
                  <li key={p.id} className="rounded-xl border-2 border-encre/10 p-3" data-proposition={p.id}>
                    <p className="font-bold">
                      {p.ajout ? t("gouvernance.ajout", { org: p.organisation }) : t("gouvernance.sortie", { org: p.organisation })}
                    </p>
                    <p className="text-sm">
                      {t("gouvernance.votes", { n: p.votes, quorum: d.quorum })} · {p.votants.join(", ")}
                    </p>
                    {p.executee ? (
                      <Pastille teinte="vert">{t("gouvernance.executee")}</Pastille>
                    ) : (
                      <Bouton variante="secondaire" icone="coche" onClick={() => agir("POST", `/gouvernance/propositions/${p.id}/voter`, undefined, (r) => (r.executee ? t("gouvernance.executee") : t("gouvernance.vote_enregistre")))}>
                        {t("gouvernance.voter")}
                      </Bouton>
                    )}
                  </li>
                ))}
              </ul>
            </Section>
            <Section titre={t("gouvernance.proposer")} icone="ajouter">
              <Liste libelle={t("gouvernance.organisation")} value={cible} onChange={(e) => setCible(e.target.value)}>
                <option value="">—</option>
                {candidates.map((o) => (
                  <option key={o.id} value={o.id}>
                    {o.nom}
                  </option>
                ))}
              </Liste>
              <Liste libelle={t("gouvernance.sens")} value={ajout ? "ajout" : "sortie"} onChange={(e) => setAjout(e.target.value === "ajout")}>
                <option value="ajout">{t("gouvernance.entree")}</option>
                <option value="sortie">{t("gouvernance.sortie_court")}</option>
              </Liste>
              <Bouton icone="ajouter" disabled={!cible} onClick={() => agir("POST", "/gouvernance/propositions", { organisation_id: cible, ajout }, () => t("gouvernance.proposee"))}>
                {t("gouvernance.proposer")}
              </Bouton>
            </Section>
            {estAdmin && (
              <Section titre={t("gouvernance.quorum")} icone="balance">
                <Champ libelle={t("gouvernance.nouveau_quorum")} type="number" min={1} value={quorum} onChange={(e) => setQuorum(e.target.value)} />
                <Bouton variante="secondaire" disabled={!quorum} onClick={() => agir("PUT", "/admin/gouvernance/quorum", { quorum: Number(quorum) }, () => t("gouvernance.quorum_modifie"))}>
                  {t("gouvernance.modifier_quorum")}
                </Bouton>
              </Section>
            )}
            <Section titre={t("gouvernance.regles")} icone="document" testid="regles">
              <dl className="flex flex-col gap-2">
                {d.regles.map((r) => (
                  <div key={r.regle}>
                    <dt className="font-semibold">{r.regle}</dt>
                    <dd className="text-sm">{r.valeur}</dd>
                  </div>
                ))}
              </dl>
            </Section>
          </>
        )}
      </Etat>
    </Page>
  );
}
