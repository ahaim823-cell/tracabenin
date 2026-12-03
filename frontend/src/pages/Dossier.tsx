import { useState } from "react";
import { useTranslation } from "react-i18next";
import { api, apiFormulaire } from "../api/client";
import type { Adhesion, KycDocument, OrganisationAnnuaire } from "../api/types";
import { useDonnees } from "../api/useDonnees";
import { useAuth } from "../auth/ContexteAuth";
import { Alerte } from "../composants/Alerte";
import { Bouton } from "../composants/Bouton";
import { Liste } from "../composants/Champ";
import { messageErreur } from "../composants/messageErreur";
import { ScoresOrganisation } from "../composants/Ia";
import { Page } from "../composants/Page";
import { Etat, LigneLien, Pastille, Section, dateCourte } from "../composants/Ui";

interface Did {
  did: string;
  hash_document: string;
  ancre: boolean;
}

const TEINTE = { en_attente: "jaune", verifie: "vert", rejete: "rouge" } as const;

/** Dossier de l'organisation : identité numérique (DID), pièces KYC, adhésion à une coopérative. */
export function Dossier() {
  const { t, i18n } = useTranslation();
  const { utilisateur, recharger } = useAuth();
  const org = utilisateur?.organisation;
  const did = useDonnees<Did>(org ? `/organisations/${org.id}/did` : null);
  const pieces = useDonnees<KycDocument[]>(org ? `/organisations/${org.id}/kyc` : null);
  const adhesions = useDonnees<Adhesion[]>(org ? `/organisations/${org.id}/adhesions` : null);
  const cooperatives = useDonnees<OrganisationAnnuaire[]>(org?.type_acteur === "producteur" ? "/organisations-annuaire?type_acteur=cooperative" : null);
  const [type, setType] = useState("piece_identite");
  const [fichier, setFichier] = useState<File | null>(null);
  const [coop, setCoop] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);

  async function agir(action: () => Promise<unknown>) {
    setErreur(null);
    try {
      await action();
      pieces.recharger();
      adhesions.recharger();
      await recharger();
    } catch (e) {
      setErreur(messageErreur(e, t));
    }
  }

  if (!org) return null;
  const enCours = adhesions.donnees?.find((a) => a.producteur_org_id === org.id && !a.date_fin);
  return (
    <Page titre={t("dossier.titre")} retour="/tableau">
      <Section titre={org.nom} icone="bouclier">
        <Pastille teinte={TEINTE[org.kyc_statut as keyof typeof TEINTE] ?? "gris"}>
          <span data-testid="statut-kyc">{t(`dossier.statut_kyc.${org.kyc_statut}`)}</span>
        </Pastille>
        {org.kyc_statut !== "verifie" && <p className="mt-2">{t("dossier.non_verifie")}</p>}
        <div className="mt-3">
          <LigneLien vers="/mes-donnees">{t("mes_donnees.lien")}</LigneLien>
        </div>
      </Section>
      {org.type_acteur === "producteur" && <ScoresOrganisation organisationId={org.id} credit />}
      <Section titre={t("dossier.did")} icone="cle">
        <p className="text-sm text-encre/70">{t("dossier.did_aide")}</p>
        <p className="mt-2 font-mono text-sm break-all" data-testid="did">
          {did.donnees?.did}
        </p>
      </Section>
      {erreur && <Alerte ton="erreur">{erreur}</Alerte>}
      <Section titre={t("dossier.kyc")} icone="document">
        <Etat chargement={pieces.chargement && !pieces.donnees} erreur={pieces.erreur}>
          <ul className="mb-3 flex flex-col gap-2">
            {pieces.donnees?.map((p) => (
              <li key={p.id} className="flex items-center justify-between gap-2">
                <span>
                  {t(`dossier.types.${p.type}`)} · {dateCourte(p.cree_le, i18n.language)}
                  {p.motif && <span className="block text-sm text-alerte">{p.motif}</span>}
                </span>
                <Pastille teinte={TEINTE[p.statut as keyof typeof TEINTE] ?? "gris"}>{t(`dossier.statut_kyc.${p.statut}`)}</Pastille>
              </li>
            ))}
          </ul>
        </Etat>
        <form
          className="flex flex-col gap-3"
          onSubmit={(e) => {
            e.preventDefault();
            if (!fichier) return;
            const f = new FormData();
            f.append("type", type);
            f.append("fichier", fichier);
            void agir(() => apiFormulaire(`/organisations/${org.id}/kyc`, f));
          }}
        >
          <Liste libelle={t("dossier.type_piece")} value={type} onChange={(e) => setType(e.target.value)}>
            {["piece_identite", "attestation_coop", "telephone"].map((x) => (
              <option key={x} value={x}>
                {t(`dossier.types.${x}`)}
              </option>
            ))}
          </Liste>
          <label className="flex flex-col gap-1 font-semibold">
            {t("dossier.fichier")}
            <input type="file" accept="image/*,application/pdf" required onChange={(e) => setFichier(e.target.files?.[0] ?? null)} />
          </label>
          <Bouton type="submit" icone="document" disabled={!fichier}>
            {t("dossier.deposer")}
          </Bouton>
        </form>
      </Section>
      {org.type_acteur === "producteur" && (
        <Section titre={t("dossier.adhesions")} icone="utilisateur">
          {enCours ? (
            <div className="flex items-center justify-between gap-2">
              <span>
                {enCours.cooperative_nom} · {dateCourte(enCours.date_debut, i18n.language)}
              </span>
              <Bouton variante="discret" pleineLargeur={false} onClick={() => agir(() => api("POST", `/adhesions/${enCours.id}/fin`))}>
                {t("dossier.quitter")}
              </Bouton>
            </div>
          ) : (
            <p>{t("dossier.aucune_adhesion")}</p>
          )}
          <form
            className="mt-3 flex flex-col gap-3"
            onSubmit={(e) => {
              e.preventDefault();
              void agir(() => api("POST", "/adhesions", { producteur_org_id: org.id, cooperative_id: coop }));
            }}
          >
            <Liste libelle={t("dossier.rejoindre")} value={coop} onChange={(e) => setCoop(e.target.value)} required>
              <option value="">—</option>
              {cooperatives.donnees?.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.nom} {c.commune ? `(${c.commune})` : ""}
                </option>
              ))}
            </Liste>
            <Bouton type="submit" variante="secondaire" icone="ajouter" disabled={!coop}>
              {t("dossier.rejoindre")}
            </Bouton>
          </form>
        </Section>
      )}
    </Page>
  );
}
