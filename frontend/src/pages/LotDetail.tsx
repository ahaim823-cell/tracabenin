import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate, useParams } from "react-router-dom";
import { api, apiBinaire } from "../api/client";
import type {
  Bilan,
  Evenement,
  FiliereConfig,
  Integrite,
  Lot,
  OrganisationAnnuaire,
  Origine,
  PointControle,
} from "../api/types";
import { useDonnees } from "../api/useDonnees";
import { useAuth } from "../auth/ContexteAuth";
import { Alerte } from "../composants/Alerte";
import { BlockchainLot } from "../composants/BlockchainLot";
import { RisqueLot } from "../composants/Ia";
import { ConformiteLot } from "../composants/Conformite";
import { Bouton } from "../composants/Bouton";
import { Champ, Liste } from "../composants/Champ";
import { Icone } from "../composants/Icone";
import { messageErreur } from "../composants/messageErreur";
import { Page } from "../composants/Page";
import { Etat, Pastille, Section, dateCourte, dateHeure, nombre, ouvrirBlob } from "../composants/Ui";
import { TEINTE_STATUT } from "./Lots";

const AUTRES_TYPES = ["pesee", "inspection"];

/** QR du lot chargé avec le jeton (l'image n'est pas publique), affiché via une URL locale. */
function QrLot({ code }: { code: string }) {
  const { t } = useTranslation();
  const [url, setUrl] = useState<string | null>(null);
  useEffect(() => {
    let actif = true;
    let locale: string | null = null;
    apiBinaire(`/lots/${code}/qr.png`)
      .then((b) => {
        locale = URL.createObjectURL(b);
        if (actif) setUrl(locale);
      })
      .catch(() => undefined);
    return () => {
      actif = false;
      if (locale) URL.revokeObjectURL(locale);
    };
  }, [code]);
  return url ? <img src={url} alt={t("lots.qr")} className="mx-auto h-48 w-48" data-testid="qr" /> : null;
}

/** Fiche d'un lot : QR et étiquette, historique chaîné (H_n), intégrité, bilan matière, actions du détenteur. */
export function LotDetail() {
  const { code = "" } = useParams();
  const { t, i18n } = useTranslation();
  const naviguer = useNavigate();
  const { utilisateur } = useAuth();
  const lot = useDonnees<Lot>(`/lots/${code}`);
  const evenements = useDonnees<Evenement[]>(`/lots/${code}/evenements`);
  const integrite = useDonnees<Integrite>(`/lots/${code}/integrite`);
  const bilan = useDonnees<Bilan>(`/lots/${code}/bilan-matiere`);
  const origine = useDonnees<Origine>(`/lots/${code}/origine`);
  const filieres = useDonnees<FiliereConfig[]>("/filieres");
  const points = useDonnees<PointControle[]>("/points-controle");
  const annuaire = useDonnees<OrganisationAnnuaire[]>("/organisations-annuaire");
  const [erreur, setErreur] = useState<string | null>(null);
  const [type, setType] = useState("");
  const [entree, setEntree] = useState("");
  const [sortie, setSortie] = useState("");
  const [pointControle, setPointControle] = useState("");
  const [division, setDivision] = useState("");
  const [destinataire, setDestinataire] = useState("");
  const [typeTransfert, setTypeTransfert] = useState<"propriete" | "garde">("propriete");
  const [message, setMessage] = useState<string | null>(null);

  const l = lot.donnees;
  const estDetenteur = !!l && l.detenteur_org_id === utilisateur?.organisation?.id;
  const estProprietaire = !!l && l.proprietaire_org_id === utilisateur?.organisation?.id;
  const clos = !!l && ["fusionne", "divise", "rappele", "exporte"].includes(l.statut);
  const etapes = filieres.donnees?.find((f) => f.code === l?.filiere)?.etapes ?? [];
  const typesPossibles = [...etapes.slice(Math.max(0, etapes.indexOf(l?.etape_courante ?? ""))), ...AUTRES_TYPES];
  const typeChoisi = type || typesPossibles[0] || "pesee";

  function toutRecharger() {
    for (const r of [lot, evenements, integrite, bilan, origine]) r.recharger();
  }

  async function agir(action: () => Promise<unknown>, succes?: string) {
    setErreur(null);
    setMessage(null);
    try {
      await action();
      toutRecharger();
      if (succes) setMessage(succes);
    } catch (e) {
      setErreur(messageErreur(e, t));
    }
  }

  return (
    <Page titre={code} retour="/lots" ecran="lot">
      <Etat chargement={lot.chargement && !l} erreur={lot.erreur}>
        {l && (
          <>
            <Section titre={t(`filiere.${l.filiere}`)} icone="colis" testid="fiche-lot">
              <div className="flex flex-wrap items-center gap-2">
                <Pastille teinte={TEINTE_STATUT[l.statut] ?? "gris"}>{t(`statut.${l.statut}`)}</Pastille>
                {l.etape_courante && <Pastille>{t(`etape.${l.etape_courante}`)}</Pastille>}
                {l.grade && <Pastille teinte="vert">{t("lots.grade")} {l.grade}</Pastille>}
              </div>
              <p className="mt-2 text-3xl font-bold" data-testid="quantite">
                {t("lots.kg", { n: nombre(l.quantite_kg_courante) })}
              </p>
              <dl className="mt-2 grid grid-cols-2 gap-1 text-sm">
                <dt className="text-encre/70">{t("lots.detenteur")}</dt>
                <dd>{l.detenteur_nom}</dd>
                <dt className="text-encre/70">{t("lots.proprietaire")}</dt>
                <dd>{l.proprietaire_nom}</dd>
                <dt className="text-encre/70">{t("lots.peremption")}</dt>
                <dd>{dateCourte(l.date_peremption, i18n.language)}</dd>
              </dl>
              <QrLot code={l.code} />
              <Bouton
                variante="secondaire"
                icone="imprimante"
                onClick={() => agir(async () => ouvrirBlob(await apiBinaire(`/lots/${l.code}/etiquette.pdf`), `etiquette-${l.code}.pdf`))}
              >
                {t("lots.etiquette")}
              </Bouton>
            </Section>

            {integrite.donnees && (
              <Alerte ton={integrite.donnees.integre ? "succes" : "erreur"}>
                <span className="flex items-center gap-2" data-testid="integrite">
                  <Icone nom={integrite.donnees.integre ? "chaine" : "croix"} />
                  {integrite.donnees.integre
                    ? t("lots.integrite_ok", { n: integrite.donnees.nb_evenements })
                    : t("lots.integrite_ko")}
                </span>
              </Alerte>
            )}
          </>
        )}
      </Etat>
      {erreur && <Alerte ton="erreur">{erreur}</Alerte>}
      {message && <Alerte ton="succes">{message}</Alerte>}
      {l && <RisqueLot code={l.code} />}
      {l && (
        <ConformiteLot
          code={l.code}
          peutAgir={estDetenteur || estProprietaire || !!utilisateur?.roles.includes("admin")}
          peutRappeler={
            !!utilisateur?.roles.some((r) => ["auditeur", "validateur", "admin"].includes(r)) ||
            (estProprietaire && !!utilisateur?.roles.includes("gestionnaire_org"))
          }
        />
      )}
      {l && (
        <BlockchainLot
          code={l.code}
          peutAgir={estDetenteur || estProprietaire || !!utilisateur?.roles.includes("admin")}
          estProprietaire={estProprietaire || !!utilisateur?.roles.includes("admin")}
        />
      )}

      {l && estDetenteur && !clos && (
        <Section titre={t("lots.ajouter_evenement")} icone="ajouter">
          <form
            className="flex flex-col gap-3"
            onSubmit={(e) => {
              e.preventDefault();
              void agir(async () => {
                await api("POST", `/lots/${l.code}/evenements`, {
                  type: typeChoisi,
                  quantite_entree_kg: entree ? Number(entree) : null,
                  quantite_sortie_kg: sortie ? Number(sortie) : null,
                  point_controle_id: pointControle || null,
                });
                setEntree("");
                setSortie("");
              });
            }}
          >
            <Liste libelle={t("lots.type_evenement")} value={typeChoisi} onChange={(e) => setType(e.target.value)}>
              {typesPossibles.map((x) => (
                <option key={x} value={x}>
                  {t(`etape.${x}`)}
                </option>
              ))}
            </Liste>
            <div className="grid grid-cols-2 gap-2">
              <Champ libelle={t("lots.quantite_entree")} type="number" step="0.1" min="0" value={entree} onChange={(e) => setEntree(e.target.value)} />
              <Champ libelle={t("lots.quantite_sortie")} type="number" step="0.1" min="0" value={sortie} onChange={(e) => setSortie(e.target.value)} />
            </div>
            <Liste libelle={t("lots.point_controle")} value={pointControle} onChange={(e) => setPointControle(e.target.value)}>
              <option value="">—</option>
              {points.donnees?.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.nom}
                </option>
              ))}
            </Liste>
            <Bouton type="submit" icone="ajouter">
              {t("lots.ajouter_evenement")}
            </Bouton>
          </form>
        </Section>
      )}

      {l && !clos && (estDetenteur || estProprietaire) && (
        <Section titre={t("lots.transferer")} icone="signature">
          <form
            className="flex flex-col gap-3"
            onSubmit={(e) => {
              e.preventDefault();
              void agir(() => api("POST", "/transferts", { lot: l.code, vers_org_id: destinataire, type: typeTransfert }), t("lots.en_attente"));
            }}
          >
            <Liste libelle={t("lots.vers")} value={destinataire} onChange={(e) => setDestinataire(e.target.value)} required>
              <option value="">—</option>
              {annuaire.donnees
                ?.filter((o) => o.id !== utilisateur?.organisation?.id)
                .map((o) => (
                  <option key={o.id} value={o.id}>
                    {o.nom} ({t(`acteur.${o.type_acteur}`)})
                  </option>
                ))}
            </Liste>
            <Liste libelle={t("lots.type_transfert")} value={typeTransfert} onChange={(e) => setTypeTransfert(e.target.value as "propriete" | "garde")}>
              {estProprietaire && <option value="propriete">{t("lots.propriete")}</option>}
              {estDetenteur && <option value="garde">{t("lots.garde")}</option>}
            </Liste>
            <Bouton type="submit" icone="signature" disabled={!destinataire}>
              {t("lots.proposer")}
            </Bouton>
          </form>
        </Section>
      )}

      {l && estDetenteur && !clos && (
        <div className="flex flex-col gap-3">
          <Bouton variante="secondaire" icone="camion" onClick={() => naviguer(`/transports?lot=${l.code}`)}>
            {t("lots.organiser_transport")}
          </Bouton>
          <Section titre={t("lots.diviser")} icone="fusion">
            <form
              className="flex flex-col gap-3"
              onSubmit={(e) => {
                e.preventDefault();
                const qs = division.split(/[,;\s]+/).filter(Boolean).map(Number);
                void agir(async () => {
                  const enfants = await api<Lot[]>("POST", `/lots/${l.code}/division`, { quantites_kg: qs });
                  naviguer(`/lots/${enfants[0].code}`);
                });
              }}
            >
              <Champ libelle={t("lots.quantites_division")} value={division} onChange={(e) => setDivision(e.target.value)} placeholder="500, 300" required />
              <Bouton type="submit" variante="secondaire" icone="fusion">
                {t("lots.diviser")}
              </Bouton>
            </form>
          </Section>
        </div>
      )}

      {bilan.donnees && (
        <Section titre={t("lots.bilan")} icone="balance" testid="bilan">
          <dl className="grid grid-cols-2 gap-1">
            <dt>{t("lots.entrees")}</dt>
            <dd className="text-right font-semibold">{t("lots.kg", { n: nombre(bilan.donnees.somme_entrees_kg) })}</dd>
            <dt>{t("lots.sorties")}</dt>
            <dd className="text-right font-semibold">{t("lots.kg", { n: nombre(bilan.donnees.somme_sorties_kg) })}</dd>
            <dt>{t("lots.ecart")}</dt>
            <dd className="text-right font-semibold">{nombre(bilan.donnees.ecart * 100, 2)} %</dd>
          </dl>
          <p className="mt-2 text-sm text-encre/70">
            {t("lots.perte_normale", { p: nombre(bilan.donnees.perte_normale_pf * 100, 0), t: nombre(bilan.donnees.seuil_tau * 100, 0) })}
          </p>
          <p className="mt-1 text-xs text-encre/60">{bilan.donnees.formule}</p>
          <div className="mt-2">
            <Pastille teinte={bilan.donnees.anomalie ? "rouge" : "vert"}>{t(bilan.donnees.anomalie ? "lots.anomalie" : "lots.normal")}</Pastille>
          </div>
        </Section>
      )}

      {origine.donnees && (
        <Section titre={t("lots.origine")} icone="feuille">
          <ul>
            {origine.donnees.parcelles.map((o) => (
              <li key={`${o.parcelle_id}-${o.via_lot}`}>
                {o.parcelle} ({o.commune}) · {t("lots.kg", { n: nombre(o.quantite_kg) })}
              </li>
            ))}
          </ul>
          {origine.donnees.parents.length > 0 && (
            <p className="mt-2">
              {t("lots.parents")} :{" "}
              {origine.donnees.parents.map((p) => (
                <button key={p.lot} type="button" className="mr-2 font-mono underline" onClick={() => naviguer(`/lots/${p.lot}`)}>
                  {p.lot}
                </button>
              ))}
            </p>
          )}
          {origine.donnees.enfants.length > 0 && (
            <p className="mt-2">
              {t("lots.enfants")} :{" "}
              {origine.donnees.enfants.map((p) => (
                <button key={p.lot} type="button" className="mr-2 font-mono underline" onClick={() => naviguer(`/lots/${p.lot}`)}>
                  {p.lot}
                </button>
              ))}
            </p>
          )}
        </Section>
      )}

      <Section titre={t("lots.historique")} icone="chaine" testid="historique">
        <ol className="relative flex flex-col gap-4 border-l-4 border-foret/30 pl-4">
          {evenements.donnees?.map((e) => (
            <li key={e.id}>
              <p className="font-bold">
                {e.sequence}. {t(`etape.${e.type}`)}
              </p>
              <p className="text-sm">
                {dateHeure(e.horodatage, i18n.language)} · {e.acteur_nom}
                {e.point_controle && ` · ${e.point_controle}`}
              </p>
              {e.quantite_sortie_kg !== null && <p className="text-sm">{t("lots.kg", { n: nombre(e.quantite_sortie_kg) })}</p>}
              {Object.keys(e.signatures).length > 0 && <Pastille teinte="vert">{t("lots.signe_par_deux")}</Pastille>}
              <p className="truncate font-mono text-xs text-encre/60" title={e.hash}>
                {t("lots.hash")} : {e.hash.slice(0, 16)}…
              </p>
            </li>
          ))}
        </ol>
      </Section>
    </Page>
  );
}
