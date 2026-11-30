import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import { Alerte } from "./Alerte";
import { Icone, type NomIcone } from "./Icone";
import { messageErreur } from "./messageErreur";

/** Carte blanche avec un titre et une icône : bloc de base des écrans métier. */
export function Section({
  titre,
  icone,
  action,
  children,
  testid,
}: {
  titre: string;
  icone?: NomIcone;
  action?: ReactNode;
  children: ReactNode;
  testid?: string;
}) {
  return (
    <section className="rounded-2xl bg-white p-4 shadow-sm" data-testid={testid}>
      <div className="mb-3 flex items-center gap-2">
        {icone && <Icone nom={icone} />}
        <h2 className="flex-1 text-lg font-bold">{titre}</h2>
        {action}
      </div>
      {children}
    </section>
  );
}

/** Affiche le chargement ou l'erreur d'une ressource, sinon le contenu. */
export function Etat({ chargement, erreur, children }: { chargement: boolean; erreur?: unknown; children: ReactNode }) {
  const { t } = useTranslation();
  if (erreur) return <Alerte ton="erreur">{messageErreur(erreur, t)}</Alerte>;
  if (chargement) return <p className="text-encre/70">{t("commun.chargement")}</p>;
  return <>{children}</>;
}

const TEINTES = {
  vert: "bg-foret/10 text-foret",
  jaune: "bg-soleil/30 text-encre",
  rouge: "bg-alerte/10 text-alerte",
  gris: "bg-encre/10 text-encre",
} as const;

export function Pastille({ teinte = "gris", children }: { teinte?: keyof typeof TEINTES; children: ReactNode }) {
  return <span className={`inline-block rounded-full px-3 py-0.5 text-sm font-semibold ${TEINTES[teinte]}`}>{children}</span>;
}

/** Grande tuile de menu (icône + texte), cible tactile confortable. */
export function Tuile({ vers, icone, libelle, badge }: { vers: string; icone: NomIcone; libelle: string; badge?: number }) {
  return (
    <Link
      to={vers}
      className="relative flex min-h-24 flex-col items-center justify-center gap-2 rounded-2xl bg-white p-3 text-center font-semibold text-foret shadow-sm hover:bg-foret/5"
    >
      <Icone nom={icone} taille={32} />
      <span>{libelle}</span>
      {badge ? (
        <span className="absolute top-2 right-2 rounded-full bg-alerte px-2 text-sm font-bold text-white">{badge}</span>
      ) : null}
    </Link>
  );
}

/** Ligne cliquable d'une liste. */
export function LigneLien({ vers, children }: { vers: string; children: ReactNode }) {
  return (
    <Link to={vers} className="flex min-h-14 items-center gap-3 rounded-xl border-2 border-encre/10 bg-white p-3 hover:border-foret">
      {children}
      <Icone nom="retour" className="rotate-180 text-encre/40" />
    </Link>
  );
}

export function dateCourte(iso: string | null | undefined, langue = "fr"): string {
  if (!iso) return "—";
  return new Date(iso).toLocaleDateString(langue === "en" ? "en-GB" : "fr-FR");
}

export function dateHeure(iso: string, langue = "fr"): string {
  return new Date(iso).toLocaleString(langue === "en" ? "en-GB" : "fr-FR", { dateStyle: "short", timeStyle: "short" });
}

export function nombre(n: number, decimales = 1): string {
  return n.toLocaleString("fr-FR", { maximumFractionDigits: decimales });
}

/** Lien de téléchargement / affichage d'un fichier protégé (le jeton n'est pas dans l'URL). */
export function ouvrirBlob(blob: Blob, nom?: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.target = "_blank";
  if (nom) a.download = nom;
  a.rel = "noopener";
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 60_000);
}
