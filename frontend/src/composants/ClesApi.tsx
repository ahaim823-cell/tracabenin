import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { api } from "../api/client";
import { useDonnees } from "../api/useDonnees";
import { Alerte } from "./Alerte";
import { Bouton } from "./Bouton";
import { Champ } from "./Champ";
import { messageErreur } from "./messageErreur";
import { Pastille, Section, dateCourte } from "./Ui";

interface CleApi {
  id: string;
  nom: string;
  prefixe: string;
  organisation: string | null;
  portees: string[];
  active: boolean;
  cree_le: string;
  derniere_utilisation: string | null;
  nb_appels: number;
}

const PORTEES = ["lots", "passeports", "statistiques"];

/** Clés d'API des partenaires (SPEC A18.3) : création (clé affichée une seule fois), suivi des appels, révocation. */
export function ClesApiAdmin() {
  const { t, i18n } = useTranslation();
  const cles = useDonnees<CleApi[]>("/admin/cles-api");
  const [nom, setNom] = useState("");
  const [portees, setPortees] = useState<string[]>(PORTEES);
  const [nouvelle, setNouvelle] = useState<string | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);

  async function creer(e: FormEvent) {
    e.preventDefault();
    setErreur(null);
    try {
      const r = await api<{ cle: string }>("POST", "/admin/cles-api", { nom, portees });
      setNouvelle(r.cle);
      setNom("");
      cles.recharger();
    } catch (err) {
      setErreur(messageErreur(err, t));
    }
  }

  async function revoquer(id: string) {
    try {
      await api("POST", `/admin/cles-api/${id}/revoquer`);
      cles.recharger();
    } catch (err) {
      setErreur(messageErreur(err, t));
    }
  }

  return (
    <Section titre={t("cles_api.titre")} icone="cle" testid="cles-api">
      <p className="mb-2 text-sm">{t("cles_api.aide")}</p>
      <form onSubmit={creer} className="flex flex-col gap-2">
        <Champ libelle={t("cles_api.nom")} value={nom} onChange={(e) => setNom(e.target.value)} required minLength={2} />
        <fieldset className="flex flex-wrap gap-3">
          <legend className="font-semibold">{t("cles_api.portees")}</legend>
          {PORTEES.map((p) => (
            <label key={p} className="flex min-h-12 items-center gap-2">
              <input
                type="checkbox"
                checked={portees.includes(p)}
                onChange={(e) => setPortees((x) => (e.target.checked ? [...x, p] : x.filter((y) => y !== p)))}
              />
              {t(`cles_api.portee_${p}`)}
            </label>
          ))}
        </fieldset>
        <Bouton type="submit" icone="cle" disabled={portees.length === 0}>
          {t("cles_api.creer")}
        </Bouton>
      </form>
      {nouvelle && (
        <Alerte ton="succes">
          {t("cles_api.une_seule_fois")}
          <code data-testid="nouvelle-cle" className="mt-1 block break-all rounded bg-white p-2 font-mono text-sm">
            {nouvelle}
          </code>
        </Alerte>
      )}
      {erreur && <Alerte ton="erreur">{erreur}</Alerte>}
      <ul className="mt-3 flex flex-col gap-2">
        {cles.donnees?.map((c) => (
          <li key={c.id} className="rounded-xl border border-encre/10 p-2 text-sm">
            <div className="flex items-center justify-between gap-2">
              <strong>{c.nom}</strong>
              <Pastille teinte={c.active ? "vert" : "gris"}>{c.active ? t("cles_api.active") : t("cles_api.revoquee")}</Pastille>
            </div>
            <span className="font-mono">{c.prefixe}…</span> · {c.portees.join(", ")} ·{" "}
            {t("cles_api.appels", { n: c.nb_appels })}
            {c.derniere_utilisation && ` · ${dateCourte(c.derniere_utilisation, i18n.language)}`}
            {c.active && (
              <button type="button" className="ml-2 underline" onClick={() => void revoquer(c.id)}>
                {t("cles_api.revoquer")}
              </button>
            )}
          </li>
        ))}
      </ul>
    </Section>
  );
}
