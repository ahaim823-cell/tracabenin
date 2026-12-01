import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { api } from "../api/client";
import type { Annonce, Contrat, EntreeAnnuaire } from "../api/typesEconomie";
import { useDonnees } from "../api/useDonnees";
import { useAuth } from "../auth/ContexteAuth";
import { Bouton } from "../composants/Bouton";
import { Champ, Liste } from "../composants/Champ";
import { messageErreur } from "../composants/messageErreur";
import { Page } from "../composants/Page";
import { Etat, Pastille, Section, dateHeure, nombre } from "../composants/Ui";

const FILIERES = ["anacarde", "ananas", "soja", "karite"];

export function fcfa(n: number): string {
  return `${nombre(n, 0)} FCFA`;
}

function LigneAnnonce({ a }: { a: Annonce }) {
  const { t } = useTranslation();
  return (
    <li>
      <Link to={`/marche/annonces/${a.id}`} className="block rounded-xl border-2 border-encre/10 bg-white p-3 hover:border-foret" data-testid="annonce">
        <p className="flex flex-wrap items-center gap-2 font-bold">
          <Pastille teinte={a.type === "offre" ? "vert" : "jaune"}>{t(`marche.types.${a.type}`)}</Pastille>
          {t(`filiere.${a.filiere}`)} · {t("lots.kg", { n: nombre(a.quantite_kg, 0) })}
          {a.enchere && <Pastille teinte="rouge">{t("marche.enchere")}</Pastille>}
        </p>
        <p>
          {nombre(a.prix_fcfa_kg, 0)} FCFA/kg{a.grade && ` · ${t("lots.grade")} ${a.grade}`}
          {a.meilleure_offre_fcfa_kg !== null && ` · ${t("marche.meilleure_offre", { n: nombre(a.meilleure_offre_fcfa_kg, 0) })}`}
        </p>
        <p className="text-sm text-encre/70">
          {a.auteur} · {a.commune ?? "—"}
          {a.certifications.length > 0 && ` · ${a.certifications.join(", ")}`}
        </p>
      </Link>
    </li>
  );
}

/** Place de marché : annonces (offres et demandes), publication, annuaire filtrable des vendeurs. */
export function Marche() {
  const { t } = useTranslation();
  const [parametres] = useSearchParams();
  const { utilisateur } = useAuth();
  const naviguer = useNavigate();
  const [onglet, setOnglet] = useState<"annonces" | "annuaire">("annonces");
  const [filiere, setFiliere] = useState(parametres.get("filiere") ?? "");
  const [type, setType] = useState("");
  const [region, setRegion] = useState("");
  const [certification, setCertification] = useState("");
  const [volume, setVolume] = useState("");
  const filtres = new URLSearchParams();
  if (filiere) filtres.set("filiere", filiere);
  if (type) filtres.set("type", type);
  const annonces = useDonnees<Annonce[]>(`/annonces?${filtres}`);
  const fa = new URLSearchParams();
  if (filiere) fa.set("filiere", filiere);
  if (region) fa.set("region", region);
  if (certification) fa.set("certification", certification);
  if (volume) fa.set("volume_min", volume);
  const annuaire = useDonnees<EntreeAnnuaire[]>(onglet === "annuaire" ? `/annuaire?${fa}` : null);
  // Publication
  const [nType, setNType] = useState<"offre" | "demande">(utilisateur?.roles.includes("acheteur") ? "demande" : "offre");
  const [nFiliere, setNFiliere] = useState("anacarde");
  const [nLot, setNLot] = useState("");
  const [nQuantite, setNQuantite] = useState("");
  const [nPrix, setNPrix] = useState("");
  const [nEnchere, setNEnchere] = useState(false);
  const [nFin, setNFin] = useState("");
  const [nReserve, setNReserve] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);

  return (
    <Page titre={t("marche.titre")} retour="/tableau">
      <div className="flex gap-2" role="tablist">
        {(["annonces", "annuaire"] as const).map((o) => (
          <Bouton key={o} role="tab" aria-selected={onglet === o} variante={onglet === o ? "principal" : "secondaire"} onClick={() => setOnglet(o)}>
            {t(`marche.onglets.${o}`)}
          </Bouton>
        ))}
      </div>
      <Liste libelle={t("marche.filiere")} value={filiere} onChange={(e) => setFiliere(e.target.value)}>
        <option value="">{t("marche.toutes")}</option>
        {FILIERES.map((f) => (
          <option key={f} value={f}>
            {t(`filiere.${f}`)}
          </option>
        ))}
      </Liste>
      {onglet === "annonces" ? (
        <>
          <Liste libelle={t("marche.type")} value={type} onChange={(e) => setType(e.target.value)}>
            <option value="">{t("marche.tous")}</option>
            <option value="offre">{t("marche.types.offre")}</option>
            <option value="demande">{t("marche.types.demande")}</option>
          </Liste>
          <Section titre={t("marche.annonces")} icone="liste" testid="liste-annonces">
            <Etat chargement={annonces.chargement && !annonces.donnees} erreur={annonces.erreur}>
              {(annonces.donnees ?? []).length === 0 && <p className="text-encre/70">{t("marche.aucune")}</p>}
              <ul className="flex flex-col gap-2">{(Array.isArray(annonces.donnees) ? annonces.donnees : []).map((a) => <LigneAnnonce key={a.id} a={a} />)}</ul>
            </Etat>
          </Section>
          <Section titre={t("marche.publier")} icone="ajouter" testid="publier-annonce">
            <form
              className="flex flex-col gap-3"
              onSubmit={async (e) => {
                e.preventDefault();
                setErreur(null);
                try {
                  const a = await api<Annonce>("POST", "/annonces", {
                    type: nType,
                    filiere: nFiliere,
                    lot: nLot.trim() ? nLot.trim().toUpperCase() : null,
                    quantite_kg: Number(nQuantite.replace(",", ".")),
                    prix_fcfa_kg: Number(nPrix.replace(",", ".")),
                    enchere: nEnchere,
                    date_fin: nEnchere && nFin ? new Date(nFin).toISOString() : null,
                    prix_reserve: nEnchere && nReserve ? Number(nReserve) : null,
                  });
                  naviguer(`/marche/annonces/${a.id}`);
                } catch (x) {
                  setErreur(messageErreur(x, t));
                }
              }}
            >
              <Liste libelle={t("marche.type")} value={nType} onChange={(e) => setNType(e.target.value as "offre" | "demande")}>
                <option value="offre">{t("marche.types.offre")}</option>
                <option value="demande">{t("marche.types.demande")}</option>
              </Liste>
              <Liste libelle={t("marche.filiere")} value={nFiliere} onChange={(e) => setNFiliere(e.target.value)}>
                {FILIERES.map((f) => (
                  <option key={f} value={f}>
                    {t(`filiere.${f}`)}
                  </option>
                ))}
              </Liste>
              {nType === "offre" && <Champ libelle={t("marche.lot")} value={nLot} onChange={(e) => setNLot(e.target.value)} />}
              <Champ libelle={t("marche.quantite")} inputMode="decimal" value={nQuantite} onChange={(e) => setNQuantite(e.target.value)} required />
              <Champ libelle={t("marche.prix")} inputMode="decimal" value={nPrix} onChange={(e) => setNPrix(e.target.value)} required />
              {nType === "offre" && (
                <label className="flex min-h-12 items-center gap-3 text-lg">
                  <input type="checkbox" className="h-6 w-6" checked={nEnchere} onChange={(e) => setNEnchere(e.target.checked)} />
                  {t("marche.mettre_aux_encheres")}
                </label>
              )}
              {nEnchere && (
                <>
                  <Champ libelle={t("marche.date_fin")} type="datetime-local" value={nFin} onChange={(e) => setNFin(e.target.value)} required />
                  <Champ libelle={t("marche.prix_reserve")} inputMode="decimal" value={nReserve} onChange={(e) => setNReserve(e.target.value)} />
                </>
              )}
              <Bouton type="submit">{t("marche.publier")}</Bouton>
              {erreur && <p className="text-alerte" role="alert">{erreur}</p>}
            </form>
          </Section>
        </>
      ) : (
        <>
          <Champ libelle={t("marche.region")} value={region} onChange={(e) => setRegion(e.target.value)} />
          <Liste libelle={t("marche.certification")} value={certification} onChange={(e) => setCertification(e.target.value)}>
            <option value="">{t("marche.toutes")}</option>
            {["bio", "fairtrade", "globalgap", "haccp", "iso22000"].map((c) => (
              <option key={c} value={c}>
                {t(`certifications.standards.${c}`)}
              </option>
            ))}
          </Liste>
          <Champ libelle={t("marche.volume_min")} inputMode="decimal" value={volume} onChange={(e) => setVolume(e.target.value)} />
          <Section titre={t("marche.onglets.annuaire")} icone="utilisateur" testid="annuaire">
            <Etat chargement={annuaire.chargement && !annuaire.donnees} erreur={annuaire.erreur}>
              {(annuaire.donnees ?? []).length === 0 && <p className="text-encre/70">{t("marche.aucun_vendeur")}</p>}
              <ul className="flex flex-col gap-2">
                {(Array.isArray(annuaire.donnees) ? annuaire.donnees : []).map((o) => (
                  <li key={o.organisation_id} className="rounded-xl border-2 border-encre/10 p-3">
                    <p className="font-bold">
                      {o.nom} {o.kyc_verifie && <Pastille teinte="vert">{t("dossier.statut_kyc.verifie")}</Pastille>}
                    </p>
                    <p>
                      {t("marche.volume", { n: nombre(o.volume_disponible_kg, 0), lots: o.nb_lots })} · {o.filieres.map((f) => t(`filiere.${f}`)).join(", ")}
                    </p>
                    <p className="text-sm text-encre/70">
                      {o.commune} · {o.departement}
                      {o.grades.length > 0 && ` · ${t("lots.grade")} ${o.grades.join("/")}`}
                      {o.certifications.length > 0 && ` · ${o.certifications.join(", ")}`}
                    </p>
                  </li>
                ))}
              </ul>
            </Etat>
          </Section>
        </>
      )}
    </Page>
  );
}

/** Détail d'une annonce : lot, enchères, correspondances et proposition de contrat. */
export function AnnonceDetail() {
  const { id = "" } = useParams();
  const { t, i18n } = useTranslation();
  const { utilisateur } = useAuth();
  const naviguer = useNavigate();
  const annonce = useDonnees<Annonce>(`/annonces/${id}`);
  const [montant, setMontant] = useState("");
  const [quantite, setQuantite] = useState("");
  const [mode, setMode] = useState("mobile_money");
  const [livraison, setLivraison] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);
  const a = annonce.donnees?.id ? annonce.donnees : undefined;
  const estAuteur = !!a && a.auteur_org_id === utilisateur?.organisation?.id;

  async function agir(action: () => Promise<unknown>) {
    setErreur(null);
    try {
      await action();
      annonce.recharger();
    } catch (x) {
      setErreur(messageErreur(x, t));
    }
  }

  return (
    <Page titre={t("marche.annonce")} retour="/marche">
      <Etat chargement={annonce.chargement && !a} erreur={annonce.erreur}>
        {a && (
          <>
            <Section titre={`${t(`marche.types.${a.type}`)} · ${t(`filiere.${a.filiere}`)}`} icone="colis" testid="detail-annonce">
              <p className="text-2xl font-bold">
                {t("lots.kg", { n: nombre(a.quantite_kg, 0) })} · {nombre(a.prix_fcfa_kg, 0)} FCFA/kg
              </p>
              <p>
                {a.auteur} · {a.commune} · <Pastille>{t(`marche.statuts.${a.statut}`)}</Pastille>
              </p>
              {a.lot_detail && (
                <p className="mt-2">
                  {t("marche.lot")} :{" "}
                  <Link className="font-mono text-foret underline" to={`/scan/${a.lot_detail.code}`}>
                    {a.lot_detail.code}
                  </Link>{" "}
                  · {a.lot_detail.communes.join(", ")} · {a.lot_detail.chaine_integre ? t("publiques.integre") : t("publiques.alteree")}
                </p>
              )}
              {a.certifications.length > 0 && <p className="text-sm">{a.certifications.join(", ")}</p>}
              {a.description && <p className="mt-1">{a.description}</p>}
            </Section>
            {erreur && <p className="text-alerte" role="alert">{erreur}</p>}
            {a.enchere && (
              <Section titre={t("marche.enchere")} icone="balance" testid="enchere">
                <p>{a.date_fin && t("marche.fin", { date: dateHeure(a.date_fin, i18n.language) })}</p>
                <p className="text-lg font-bold" data-testid="meilleure-offre">
                  {a.meilleure_offre_fcfa_kg !== null ? t("marche.meilleure_offre", { n: nombre(a.meilleure_offre_fcfa_kg, 0) }) : t("marche.aucune_offre")}
                </p>
                {a.prix_reserve_atteint === false && <p className="text-sm">{t("marche.reserve_non_atteinte")}</p>}
                <ul className="mt-2 text-sm">
                  {(a.offres_enchere ?? []).map((o, i) => (
                    <li key={i}>
                      {o.auteur} · {nombre(o.montant_fcfa_kg, 0)} FCFA/kg
                    </li>
                  ))}
                </ul>
                {a.statut === "ouverte" && !estAuteur && (
                  <form
                    className="mt-2 flex items-end gap-2"
                    onSubmit={(e) => {
                      e.preventDefault();
                      void agir(() => api("POST", `/annonces/${a.id}/encheres`, { montant_fcfa_kg: Number(montant.replace(",", ".")) }));
                    }}
                  >
                    <Champ libelle={t("marche.votre_offre")} inputMode="decimal" value={montant} onChange={(e) => setMontant(e.target.value)} required />
                    <Bouton type="submit" pleineLargeur={false}>
                      {t("marche.encherir")}
                    </Bouton>
                  </form>
                )}
                {a.statut === "ouverte" && estAuteur && (
                  <Bouton
                    variante="secondaire"
                    onClick={() =>
                      agir(async () => {
                        const r = await api<{ contrat_id: string | null }>("POST", `/annonces/${a.id}/cloturer`);
                        if (r.contrat_id) naviguer(`/contrats/${r.contrat_id}`);
                      })
                    }
                  >
                    {t("marche.cloturer")}
                  </Bouton>
                )}
              </Section>
            )}
            {!a.enchere && a.statut === "ouverte" && !estAuteur && (
              <Section titre={t("marche.proposer_contrat")} icone="signature" testid="proposer-contrat">
                <form
                  className="flex flex-col gap-3"
                  onSubmit={(e) => {
                    e.preventDefault();
                    void agir(async () => {
                      const c = await api<Contrat>("POST", "/contrats", {
                        annonce_id: a.id,
                        quantite_kg: quantite ? Number(quantite.replace(",", ".")) : null,
                        mode_paiement: mode,
                        date_livraison: livraison || null,
                      });
                      naviguer(`/contrats/${c.id}`);
                    });
                  }}
                >
                  <Champ libelle={t("marche.quantite")} inputMode="decimal" placeholder={String(a.quantite_kg)} value={quantite} onChange={(e) => setQuantite(e.target.value)} />
                  <Liste libelle={t("contrats.mode_paiement")} value={mode} onChange={(e) => setMode(e.target.value)}>
                    {["mobile_money", "sequestre", "virement"].map((m) => (
                      <option key={m} value={m}>
                        {t(`contrats.modes.${m}`)}
                      </option>
                    ))}
                  </Liste>
                  <Champ libelle={t("contrats.date_livraison")} type="date" value={livraison} onChange={(e) => setLivraison(e.target.value)} />
                  <Bouton type="submit">{t("marche.proposer_contrat")}</Bouton>
                </form>
              </Section>
            )}
            {(a.correspondances ?? []).length > 0 && (
              <Section titre={t("marche.correspondances")} icone="fusion" testid="correspondances">
                <ul className="flex flex-col gap-2">
                  {(a.correspondances ?? []).map((c) => (
                    <li key={c.id}>
                      <Link to={`/marche/annonces/${c.id}`} className="block rounded-xl border-2 border-encre/10 p-2">
                        <b>{nombre(c.score * 100, 0)} %</b> · {c.auteur} · {t("lots.kg", { n: nombre(c.quantite_kg, 0) })} ·{" "}
                        {nombre(c.prix_fcfa_kg, 0)} FCFA/kg
                      </Link>
                    </li>
                  ))}
                </ul>
              </Section>
            )}
          </>
        )}
      </Etat>
    </Page>
  );
}
