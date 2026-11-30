import type { ButtonHTMLAttributes, ReactNode } from "react";
import { Icone, type NomIcone } from "./Icone";

type Variante = "principal" | "secondaire" | "discret" | "danger";

const STYLES: Record<Variante, string> = {
  principal: "bg-foret text-white hover:bg-foret-fonce",
  secondaire: "bg-white text-foret border-2 border-foret hover:bg-foret/5",
  discret: "bg-transparent text-foret underline-offset-4 hover:underline",
  danger: "bg-alerte text-white hover:brightness-110",
};

interface Props extends ButtonHTMLAttributes<HTMLButtonElement> {
  variante?: Variante;
  icone?: NomIcone;
  pleineLargeur?: boolean;
  children: ReactNode;
}

/** Bouton du design system : hauteur minimale 56 px (cible tactile ≥ 48 px), icône + texte. */
export function Bouton({ variante = "principal", icone, pleineLargeur = true, className = "", children, ...reste }: Props) {
  return (
    <button
      {...reste}
      className={`inline-flex min-h-14 items-center justify-center gap-3 rounded-2xl px-5 text-lg font-semibold
        transition disabled:cursor-not-allowed disabled:opacity-50 ${pleineLargeur ? "w-full" : ""}
        ${STYLES[variante]} ${className}`}
    >
      {icone && <Icone nom={icone} taille={28} />}
      <span>{children}</span>
    </button>
  );
}
