import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { Icone, type NomIcone } from "./Icone";

// Composants du design system ajoutés par la refonte (DESIGN.md, §6). Tous accessibles : le sens ne repose jamais
// sur la seule couleur (texte ou icône à côté), et les animations s'arrêtent avec prefers-reduced-motion.

/** Anneau du score de conformité C ∈ [0, 1] : vert au-dessus du seuil du label (0,8), ocre en dessous. */
export function AnneauScore({ valeur, libelle, taille = 92 }: { valeur: number | null; libelle: string; taille?: number }) {
  const r = 40;
  const circonference = 2 * Math.PI * r;
  const v = valeur === null ? 0 : Math.max(0, Math.min(1, valeur));
  const couleur = valeur === null ? "var(--color-trait)" : v >= 0.8 ? "var(--color-succes)" : "var(--color-ocre)";
  return (
    <figure className="inline-flex flex-col items-center gap-1" data-testid="anneau-score">
      <svg width={taille} height={taille} viewBox="0 0 100 100" role="img" aria-label={`${libelle} : ${valeur === null ? "—" : Math.round(v * 100) + " %"}`}>
        <circle cx="50" cy="50" r={r} fill="none" stroke="var(--color-trait)" strokeWidth="9" />
        <circle
          cx="50"
          cy="50"
          r={r}
          fill="none"
          stroke={couleur}
          strokeWidth="9"
          strokeLinecap="round"
          strokeDasharray={`${circonference * v} ${circonference}`}
          transform="rotate(-90 50 50)"
          style={{ transition: "stroke-dasharray 600ms var(--ease-naturel)" }}
        />
        <text x="50" y="56" textAnchor="middle" fontSize="22" fontWeight="700" fill="var(--color-encre)" fontFamily="var(--font-titre)">
          {valeur === null ? "—" : Math.round(v * 100)}
        </text>
      </svg>
      <figcaption className="text-sm font-bold text-encre-doux">{libelle}</figcaption>
    </figure>
  );
}

const GRADES: Record<string, string> = {
  A: "bg-succes text-white",
  B: "bg-soleil text-encre",
  C: "bg-ocre text-white",
};

/** Grade de qualité A / B / C (pastille ronde lisible). */
export function BadgeGrade({ grade, libelle }: { grade: string | null | undefined; libelle?: string }) {
  if (!grade) return null;
  return (
    <span className="inline-flex items-center gap-2 font-bold" data-testid="badge-grade">
      <span className={`inline-flex h-9 w-9 items-center justify-center rounded-full font-[var(--font-titre)] text-lg ${GRADES[grade] ?? "bg-encre/10"}`}>
        {grade}
      </span>
      {libelle && <span className="text-sm text-encre-doux">{libelle}</span>}
    </span>
  );
}

type Statut = "certifie" | "attente" | "non_conforme";
const STATUTS: Record<Statut, { classe: string; icone: NomIcone }> = {
  certifie: { classe: "bg-succes/12 text-foret ring-succes/40", icone: "verifie" },
  attente: { classe: "bg-soleil/20 text-encre ring-soleil/60", icone: "calendrier" },
  non_conforme: { classe: "bg-alerte/10 text-alerte ring-alerte/40", icone: "alerte" },
};

/** Statut d'un lot : certifié / en attente / non conforme (icône + texte). */
export function BadgeStatut({ statut, children }: { statut: Statut; children: ReactNode }) {
  const s = STATUTS[statut];
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-sm font-bold ring-1 ${s.classe}`}>
      <Icone nom={s.icone} taille={16} />
      {children}
    </span>
  );
}

export interface EtapeFrise {
  cle: string;
  titre: string;
  detail?: ReactNode;
  icone: NomIcone;
  scellee?: boolean;
}

/** Frise chronologique du parcours d'un lot : chaque étape scellée porte un sceau. */
export function Frise({ etapes, libelleScelle }: { etapes: EtapeFrise[]; libelleScelle: string }) {
  return (
    <ol className="relative flex flex-col gap-0" data-testid="frise">
      {etapes.map((e, i) => (
        <li key={e.cle} className="relative flex gap-3 pb-5 last:pb-0">
          {i < etapes.length - 1 && (
            <span aria-hidden="true" className="absolute top-10 left-[19px] h-[calc(100%-2.5rem)] w-0.5 bg-gradient-to-b from-ocre/70 to-ocre/20" />
          )}
          <span
            className={`relative z-10 inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-full ring-4 ring-papier ${
              e.scellee ? "bg-foret text-white" : "bg-carte text-encre-doux border border-trait"
            }`}
          >
            <Icone nom={e.icone} taille={20} />
          </span>
          <div className="min-w-0 pt-1.5">
            <p className="flex flex-wrap items-center gap-2 font-bold">
              {e.titre}
              {e.scellee && (
                <span className="inline-flex items-center gap-1 text-xs font-bold text-succes" title={libelleScelle}>
                  <Icone nom="cadenas" taille={13} />
                  {libelleScelle}
                </span>
              )}
            </p>
            {e.detail && <div className="text-sm text-encre-doux">{e.detail}</div>}
          </div>
        </li>
      ))}
    </ol>
  );
}

/** État vide illustré : une petite scène (graine qui pousse) + une phrase + une action. */
export function EtatVide({ message, action }: { message: string; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center gap-3 py-6 text-center" data-testid="etat-vide">
      <svg width="96" height="72" viewBox="0 0 96 72" aria-hidden="true">
        <ellipse cx="48" cy="62" rx="34" ry="6" fill="var(--color-ocre-clair)" />
        <path d="M48 60V34" stroke="var(--color-foret)" strokeWidth="3" strokeLinecap="round" />
        <path d="M48 42c-10 0-16-6-16-15 10 0 16 6 16 15z" fill="var(--color-soja)" opacity=".85" />
        <path d="M48 36c9 0 15-6 15-14-9 0-15 6-15 14z" fill="var(--color-foret)" opacity=".9" />
      </svg>
      <p className="max-w-xs text-encre-doux">{message}</p>
      {action}
    </div>
  );
}

/** Bloc de chargement (squelette). */
export function Squelette({ hauteur = "h-24", className = "" }: { hauteur?: string; className?: string }) {
  return <div aria-hidden="true" className={`${hauteur} rounded-2xl bg-encre/7 animate-squelette ${className}`} />;
}

/** Puce de filtre (active / inactive), cible ≥ 44 px. */
export function Puce({ active, onClick, children }: { active: boolean; onClick: () => void; children: ReactNode }) {
  return (
    <button
      type="button"
      aria-pressed={active}
      onClick={onClick}
      className={`min-h-11 rounded-full border px-4 text-sm font-bold transition-colors duration-150 ${
        active ? "border-foret bg-foret text-white" : "border-trait bg-carte text-encre hover:border-foret/50"
      }`}
    >
      {children}
    </button>
  );
}

/** Onglets à soulignement animé. */
export function Onglets<T extends string>({
  valeur,
  options,
  onChange,
  libelle,
}: {
  valeur: T;
  options: { valeur: T; libelle: string }[];
  onChange: (v: T) => void;
  libelle: string;
}) {
  return (
    <div role="tablist" aria-label={libelle} className="flex gap-1 border-b border-trait">
      {options.map((o) => (
        <button
          key={o.valeur}
          role="tab"
          type="button"
          aria-selected={valeur === o.valeur}
          onClick={() => onChange(o.valeur)}
          className={`relative min-h-12 px-4 font-bold transition-colors duration-200 ${
            valeur === o.valeur ? "text-foret" : "text-encre-doux hover:text-encre"
          }`}
        >
          {o.libelle}
          <span
            aria-hidden="true"
            className={`absolute right-2 bottom-[-1px] left-2 h-[3px] rounded-full bg-ocre transition-transform duration-200 ${
              valeur === o.valeur ? "scale-x-100" : "scale-x-0"
            }`}
          />
        </button>
      ))}
    </div>
  );
}

/** Progression d'un formulaire en étapes. */
export function Progression({ etape, total, libelle }: { etape: number; total: number; libelle: string }) {
  return (
    <div className="flex flex-col gap-1.5">
      <div className="flex justify-between text-sm font-bold text-encre-doux">
        <span>{libelle}</span>
        <span>
          {etape} / {total}
        </span>
      </div>
      <div className="h-2 overflow-hidden rounded-full bg-encre/8" role="progressbar" aria-valuemin={0} aria-valuemax={total} aria-valuenow={etape}>
        <div className="h-full rounded-full bg-gradient-to-r from-foret to-succes transition-[width] duration-300" style={{ width: `${(etape / total) * 100}%` }} />
      </div>
    </div>
  );
}

/** Indicateur clé (chiffre mis en valeur). */
export function Indicateur({ valeur, libelle, icone }: { valeur: ReactNode; libelle: string; icone?: NomIcone }) {
  return (
    <div className="surface flex items-center gap-3 p-4">
      {icone && (
        <span className="inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-2xl bg-ocre/12 text-ocre">
          <Icone nom={icone} taille={22} />
        </span>
      )}
      <div className="min-w-0">
        <p className="titre text-2xl text-encre">{valeur}</p>
        <p className="text-sm text-encre-doux">{libelle}</p>
      </div>
    </div>
  );
}

/** Mention obligatoire sur les chiffres issus du seed (règle d'honnêteté). */
export function MentionDemo() {
  const { t } = useTranslation();
  return (
    <span className="inline-flex items-center gap-1.5 rounded-full border border-soleil bg-soleil/15 px-2.5 py-0.5 text-xs font-bold text-encre" data-testid="mention-demo">
      <Icone nom="etincelle" taille={13} />
      {t("refonte.donnees_demo")}
    </span>
  );
}
