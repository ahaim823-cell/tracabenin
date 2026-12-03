import type { ReactNode } from "react";
import { Icone, type NomIcone } from "./Icone";

type Ton = "info" | "succes" | "erreur" | "simule";

const TONS: Record<Ton, { classe: string; icone: NomIcone }> = {
  info: { classe: "bg-carte border-trait text-encre", icone: "bulle" },
  succes: { classe: "bg-succes/10 border-succes/50 text-encre", icone: "coche" },
  erreur: { classe: "bg-alerte/10 border-alerte/60 text-alerte", icone: "alerte" },
  simule: { classe: "bg-soleil/20 border-soleil text-encre", icone: "etincelle" },
};

export function Alerte({ ton = "info", children }: { ton?: Ton; children: ReactNode }) {
  const { classe, icone } = TONS[ton];
  return (
    <div
      role={ton === "erreur" ? "alert" : "status"}
      className={`flex gap-3 rounded-2xl border p-4 text-base animate-apparition ${classe}`}
    >
      <Icone nom={icone} taille={22} className="mt-0.5 shrink-0" />
      <div className="min-w-0 flex-1">{children}</div>
    </div>
  );
}

/** Étiquette visible des fonctionnalités SIMULÉES / DÉMO (CLAUDE.md, règle n° 4). */
export function BadgeSimule({ texte }: { texte: string }) {
  return (
    <span className="inline-flex items-center rounded-md border border-soleil bg-soleil/25 px-2 py-0.5 text-xs font-bold tracking-wider text-encre">
      {texte}
    </span>
  );
}
