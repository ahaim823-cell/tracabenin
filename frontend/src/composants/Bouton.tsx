import type { ButtonHTMLAttributes, ReactNode } from "react";
import { Icone, type NomIcone } from "./Icone";

type Variante = "principal" | "secondaire" | "discret" | "fantome" | "danger";

// Désactivé : contraste conservé (texte lisible) et hachures, pas seulement une opacité réduite
const STYLES: Record<Variante, string> = {
  principal:
    "bg-foret text-white shadow-[0_1px_0_rgb(255_255_255/0.15)_inset,0_6px_16px_-6px_rgb(14_77_51/0.55)] hover:bg-foret-fonce active:translate-y-px",
  secondaire: "bg-carte text-foret border-2 border-foret/70 hover:border-foret hover:bg-foret/5 active:translate-y-px",
  discret: "bg-transparent text-foret hover:bg-foret/8 underline-offset-4",
  fantome: "bg-transparent text-foret hover:bg-foret/8",
  danger: "bg-alerte text-white hover:brightness-110 active:translate-y-px",
};

interface Props extends ButtonHTMLAttributes<HTMLButtonElement> {
  variante?: Variante;
  icone?: NomIcone;
  pleineLargeur?: boolean;
  /** Action en cours : spinner + bouton inactif, le libellé reste lisible */
  chargement?: boolean;
  taille?: "normale" | "grande";
  children: ReactNode;
}

/** Bouton du design system : cible tactile ≥ 48 px, icône + texte, états survol / appui / désactivé / chargement. */
export function Bouton({
  variante = "principal",
  icone,
  pleineLargeur = true,
  chargement = false,
  taille = "grande",
  className = "",
  children,
  disabled,
  ...reste
}: Props) {
  return (
    <button
      {...reste}
      disabled={disabled || chargement}
      aria-busy={chargement || undefined}
      className={`inline-flex items-center justify-center gap-2.5 rounded-2xl px-5 font-bold tracking-[0.01em]
        transition-[background-color,border-color,box-shadow,transform] duration-150 ease-[var(--ease-naturel)]
        disabled:cursor-not-allowed disabled:shadow-none disabled:bg-[repeating-linear-gradient(135deg,transparent_0_6px,rgb(0_0_0/0.06)_6px_12px)]
        disabled:border-encre/25 disabled:text-encre-doux disabled:bg-encre/8
        ${taille === "grande" ? "min-h-14 text-[1.05rem]" : "min-h-12 text-base"}
        ${pleineLargeur ? "w-full" : ""} ${STYLES[variante]} ${className}`}
    >
      {chargement ? (
        <span className="h-5 w-5 animate-spin rounded-full border-2 border-current border-t-transparent" aria-hidden="true" />
      ) : (
        icone && <Icone nom={icone} taille={24} />
      )}
      <span>{children}</span>
    </button>
  );
}
