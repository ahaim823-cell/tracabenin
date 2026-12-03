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
    <section className="surface p-4 sm:p-5 animate-apparition" data-testid={testid}>
      <div className="mb-3 flex items-center gap-2.5">
        {icone && (
          <span className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-foret/10 text-foret">
            <Icone nom={icone} taille={20} />
          </span>
        )}
        <h2 className="flex-1 text-[1.2rem] text-encre">{titre}</h2>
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
  if (chargement)
    return (
      <div role="status" aria-live="polite" className="flex flex-col gap-2.5">
        <span className="sr-only">{t("commun.chargement")}</span>
        <div aria-hidden="true" className="h-5 w-2/3 rounded-lg bg-encre/8 animate-squelette" />
        <div aria-hidden="true" className="h-24 rounded-2xl bg-encre/6 animate-squelette" />
        <div aria-hidden="true" className="h-5 w-1/2 rounded-lg bg-encre/8 animate-squelette" />
      </div>
    );
  return <>{children}</>;
}

const TEINTES = {
  vert: "bg-succes/12 text-foret ring-1 ring-succes/30",
  jaune: "bg-soleil/25 text-encre ring-1 ring-soleil/60",
  rouge: "bg-alerte/10 text-alerte ring-1 ring-alerte/30",
  gris: "bg-encre/8 text-encre ring-1 ring-encre/10",
} as const;

export function Pastille({ teinte = "gris", children }: { teinte?: keyof typeof TEINTES; children: ReactNode }) {
  return <span className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-sm font-bold ${TEINTES[teinte]}`}>{children}</span>;
}

/** Grande tuile de menu (icône + texte), cible tactile confortable. */
export function Tuile({ vers, icone, libelle, badge }: { vers: string; icone: NomIcone; libelle: string; badge?: number }) {
  return (
    <Link
      to={vers}
      className="surface inclinable relative flex min-h-16 items-center gap-3 p-3 text-left leading-tight font-bold text-encre hover:text-foret sm:min-h-28 sm:flex-col sm:justify-center sm:gap-2 sm:text-center"
    >
      <span className="inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-2xl bg-foret/10 text-foret sm:h-11 sm:w-11">
        <Icone nom={icone} taille={24} />
      </span>
      <span>{libelle}</span>
      {badge ? (
        <span className="absolute top-2 right-2 rounded-full bg-ocre px-2 text-sm font-bold text-white">{badge}</span>
      ) : null}
    </Link>
  );
}

/** Ligne cliquable d'une liste. */
export function LigneLien({ vers, children }: { vers: string; children: ReactNode }) {
  return (
    <Link
      to={vers}
      className="surface flex min-h-14 items-center gap-3 p-3 transition-colors duration-150 hover:border-foret/60"
    >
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
