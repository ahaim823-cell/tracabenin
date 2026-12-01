// Pages publiques ouvertes par les QR des documents (P4) : vérification d'un document d'export, validité d'un
// certificat, passeport numérique du produit. Aucune connexion requise.
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useParams } from "react-router-dom";
import { useDonnees } from "../api/useDonnees";
import { BadgeSimule } from "../composants/Alerte";
import { Champ } from "../composants/Champ";
import { Page } from "../composants/Page";
import { Etat, Pastille, Section, dateCourte, dateHeure, nombre } from "../composants/Ui";

/** Empreinte SHA-256 d'un fichier calculée dans le navigateur (le fichier n'est pas envoyé). */
export async function sha256Fichier(fichier: Blob): Promise<string> {
  // Blob.arrayBuffer() manque sur d'anciens navigateurs mobiles : repli sur FileReader
  const tampon =
    typeof fichier.arrayBuffer === "function"
      ? await fichier.arrayBuffer()
      : await new Promise<ArrayBuffer>((resoudre, rejeter) => {
          const lecteur = new FileReader();
          lecteur.onload = () => resoudre(lecteur.result as ArrayBuffer);
          lecteur.onerror = () => rejeter(lecteur.error);
          lecteur.readAsArrayBuffer(fichier);
        });
  const empreinte = await crypto.subtle.digest("SHA-256", tampon);
  return Array.from(new Uint8Array(empreinte), (o) => o.toString(16).padStart(2, "0")).join("");
}

interface VerificationDocument {
  libelle: string;
  numero: string;
  lot: string;
  cree_le: string;
  sha256: string;
  integre: boolean;
  horodatage_chaine: string | null;
  mention: string;
}

export function DocumentPublic() {
  const { id = "" } = useParams();
  const { t, i18n } = useTranslation();
  const doc = useDonnees<VerificationDocument>(`/documents/${id}/verification`);
  const [resultat, setResultat] = useState<boolean | null>(null);
  const d = doc.donnees;
  return (
    <Page titre={t("publiques.document")} retour="/">
      <Etat chargement={doc.chargement && !d} erreur={doc.erreur}>
        {d && (
          <Section titre={`${d.libelle} · ${d.numero}`} icone="document" testid="verification-document">
            <BadgeSimule texte={d.mention} />
            <p className="mt-2">
              {t("publiques.lot")} :{" "}
              <Link className="font-mono text-foret underline" to={`/scan/${d.lot}`}>
                {d.lot}
              </Link>
            </p>
            <p className="text-sm">{dateHeure(d.cree_le, i18n.language)}</p>
            <p className="mt-2 break-all font-mono text-xs">SHA-256 {d.sha256}</p>
            <p className="mt-1">
              {d.horodatage_chaine
                ? t("publiques.ancre_le", { date: dateHeure(d.horodatage_chaine, i18n.language) })
                : t("publiques.pas_encore_ancre")}
            </p>
            <div className="mt-3">
              <Champ
                libelle={t("publiques.deposer")}
                type="file"
                accept="application/pdf"
                onChange={async (e) => {
                  const f = e.target.files?.[0];
                  if (f) setResultat((await sha256Fichier(f)) === d.sha256);
                }}
              />
            </div>
            {resultat !== null && (
              <p role="status" className={`mt-2 rounded-xl p-3 font-bold ${resultat ? "bg-foret text-white" : "bg-alerte text-white"}`} data-testid="resultat-document">
                {resultat ? t("publiques.identique") : t("publiques.different")}
              </p>
            )}
          </Section>
        )}
      </Etat>
    </Page>
  );
}

interface CertificatPublicDonnees {
  standard_nom: string;
  statut: string;
  numero: string | null;
  titulaire: string | null;
  lot: string | null;
  certificateur: string;
  emise_le: string | null;
  expire_le: string | null;
  valide: boolean;
  sha256: string | null;
  horodatage_chaine: string | null;
  mention: string;
}

export function CertificatPublic() {
  const { id = "" } = useParams();
  const { t, i18n } = useTranslation();
  const certif = useDonnees<CertificatPublicDonnees>(`/certifications/${id}/public`);
  const c = certif.donnees;
  return (
    <Page titre={t("publiques.certificat")} retour="/">
      <Etat chargement={certif.chargement && !c} erreur={certif.erreur}>
        {c && (
          <Section titre={c.standard_nom} icone="bouclier" testid="certificat-public">
            <p className={`rounded-xl p-3 text-xl font-extrabold ${c.valide ? "bg-foret text-white" : "bg-alerte text-white"}`} data-valide={c.valide}>
              {c.valide ? t("publiques.valide") : t("publiques.invalide", { statut: t(`certifications.statuts.${c.statut}`) })}
            </p>
            <dl className="mt-2 grid grid-cols-2 gap-1 text-sm">
              <dt>{t("publiques.titulaire")}</dt>
              <dd>{c.titulaire ?? c.lot}</dd>
              <dt>{t("certifications.certificateur")}</dt>
              <dd>{c.certificateur}</dd>
              <dt>{t("publiques.numero")}</dt>
              <dd className="font-mono">{c.numero}</dd>
              <dt>{t("publiques.validite")}</dt>
              <dd>
                {dateCourte(c.emise_le, i18n.language)} → {dateCourte(c.expire_le, i18n.language)}
              </dd>
            </dl>
            {c.sha256 && <p className="mt-2 break-all font-mono text-xs">SHA-256 {c.sha256}</p>}
            <p className="mt-2">
              <BadgeSimule texte={c.mention} />
            </p>
          </Section>
        )}
      </Etat>
    </Page>
  );
}

interface PasseportDonnees {
  name: string;
  identifier: string;
  category: string;
  "tb:grade": string | null;
  weight: { value: number };
  countryOfOrigin: { name: string };
  "tb:regionsDeProduction": string[];
  manufacturer: { name: string };
  "tb:empreinteCarbone": { kgCO2e: number; kgCO2eParKg: number | null; perimetre: string };
  "tb:diligenceDeforestation": { reference: string; imagerie: string; conforme: boolean; parcelles: { commune: string; statut: string }[] };
  hasCertification: { name: string; identifier: string; expires: string }[];
  "tb:documents": { type: string; numero: string; verification: string }[];
  "tb:chaine": { hashCourant: string; integre: boolean };
  "tb:avertissement": string;
}

export function Passeport() {
  const { code = "" } = useParams();
  const { t, i18n } = useTranslation();
  const passeport = useDonnees<PasseportDonnees>(`/passeport/${encodeURIComponent(code)}`);
  const p = passeport.donnees;
  return (
    <Page titre={t("publiques.passeport")} retour={`/scan/${code}`}>
      <Etat chargement={passeport.chargement && !p} erreur={passeport.erreur}>
        {p && (
          <>
            <Section titre={p.name} icone="globe" testid="passeport">
              <BadgeSimule texte={p["tb:avertissement"]} />
              <dl className="mt-2 grid grid-cols-2 gap-1 text-sm">
                <dt>{t("publiques.origine")}</dt>
                <dd>
                  {p.countryOfOrigin.name} · {p["tb:regionsDeProduction"].join(", ")}
                </dd>
                <dt>{t("publiques.categorie")}</dt>
                <dd>{p.category}</dd>
                <dt>{t("lots.quantite")}</dt>
                <dd>{t("lots.kg", { n: nombre(p.weight.value) })}</dd>
                <dt>{t("publiques.exportateur")}</dt>
                <dd>{p.manufacturer.name}</dd>
                <dt>{t("conformite.carbone")}</dt>
                <dd data-testid="passeport-carbone">{nombre(p["tb:empreinteCarbone"].kgCO2e, 1)} kg CO₂e</dd>
                <dt>{t("conformite.zero_deforestation")}</dt>
                <dd>
                  <Pastille teinte={p["tb:diligenceDeforestation"].conforme ? "vert" : "rouge"}>
                    {p["tb:diligenceDeforestation"].conforme ? t("ia.ndvi.oui") : t("ia.ndvi.non")}
                  </Pastille>{" "}
                  <BadgeSimule texte={t("ia.simule")} />
                </dd>
                <dt>{t("publiques.chaine")}</dt>
                <dd>{p["tb:chaine"].integre ? t("publiques.integre") : t("publiques.alteree")}</dd>
              </dl>
              <p className="mt-2 text-xs text-encre/60">{p["tb:diligenceDeforestation"].reference}</p>
            </Section>
            <Section titre={t("scan.certifications")} icone="bouclier">
              {p.hasCertification.length === 0 && <p className="text-encre/70">{t("scan.aucune_certification")}</p>}
              <ul className="text-sm">
                {p.hasCertification.map((c) => (
                  <li key={c.identifier}>
                    {c.name} · {c.identifier} · {t("scan.jusqu_au", { date: dateCourte(c.expires, i18n.language) })}
                  </li>
                ))}
              </ul>
            </Section>
            {p["tb:documents"].length > 0 && (
              <Section titre={t("conformite.documents")} icone="document">
                <ul className="text-sm">
                  {p["tb:documents"].map((d) => (
                    <li key={d.numero}>
                      <a className="text-foret underline" href={d.verification}>
                        {t(`conformite.types_documents.${d.type}`)} · {d.numero}
                      </a>
                    </li>
                  ))}
                </ul>
              </Section>
            )}
            <a
              className="text-center font-semibold text-foret underline"
              href={`/api/v1/passeport/${encodeURIComponent(code)}`}
              download={`passeport-${code}.jsonld`}
            >
              {t("publiques.telecharger_jsonld")}
            </a>
          </>
        )}
      </Etat>
    </Page>
  );
}
