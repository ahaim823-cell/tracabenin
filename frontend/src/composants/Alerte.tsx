import type { ReactNode } from "react";

type Ton = "info" | "succes" | "erreur" | "simule";

const TONS: Record<Ton, string> = {
  info: "bg-white border-foret/40",
  succes: "bg-foret/10 border-foret",
  erreur: "bg-alerte/10 border-alerte text-alerte",
  simule: "bg-soleil/25 border-soleil",
};

export function Alerte({ ton = "info", children }: { ton?: Ton; children: ReactNode }) {
  return (
    <div role={ton === "erreur" ? "alert" : "status"} className={`rounded-xl border-2 p-4 text-base ${TONS[ton]}`}>
      {children}
    </div>
  );
}

/** Étiquette visible des fonctionnalités SIMULÉES / DÉMO (CLAUDE.md, règle n° 4). */
export function BadgeSimule({ texte }: { texte: string }) {
  return (
    <span className="inline-block rounded-md bg-soleil px-2 py-0.5 text-xs font-bold tracking-wide text-encre">
      {texte}
    </span>
  );
}
