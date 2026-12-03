import { useId, type InputHTMLAttributes, type ReactNode, type SelectHTMLAttributes } from "react";

interface Commun {
  libelle: string;
  aide?: string;
  erreur?: string | null;
}

/** Champ de saisie grand format, libellé toujours visible (jamais de simple placeholder). */
export function Champ({ libelle, aide, erreur, ...reste }: Commun & InputHTMLAttributes<HTMLInputElement>) {
  const id = useId();
  return (
    <div className="flex flex-col gap-1">
      <label htmlFor={id} className="text-[0.95rem] font-bold text-encre">
        {libelle}
      </label>
      <input
        id={id}
        {...reste}
        aria-invalid={erreur ? true : undefined}
        aria-describedby={aide ? `${id}-aide` : undefined}
        className="min-h-13 rounded-xl border-2 border-trait bg-carte px-4 text-lg text-encre shadow-[inset_0_1px_2px_rgb(0_0_0/0.04)] transition-colors duration-150 placeholder:text-encre-doux/70 hover:border-encre/30 focus:border-foret focus:outline-none focus-visible:ring-4 focus-visible:ring-foret/15 aria-[invalid=true]:border-alerte"
      />
      {aide && (
        <span id={`${id}-aide`} className="text-sm text-encre-doux">
          {aide}
        </span>
      )}
    </div>
  );
}

export function Liste({
  libelle,
  children,
  ...reste
}: Commun & SelectHTMLAttributes<HTMLSelectElement> & { children: ReactNode }) {
  const id = useId();
  return (
    <div className="flex flex-col gap-1">
      <label htmlFor={id} className="text-[0.95rem] font-bold text-encre">
        {libelle}
      </label>
      <select
        id={id}
        {...reste}
        className="min-h-13 rounded-xl border-2 border-trait bg-carte px-4 text-lg text-encre shadow-[inset_0_1px_2px_rgb(0_0_0/0.04)] transition-colors duration-150 placeholder:text-encre-doux/70 hover:border-encre/30 focus:border-foret focus:outline-none focus-visible:ring-4 focus-visible:ring-foret/15 aria-[invalid=true]:border-alerte"
      >
        {children}
      </select>
    </div>
  );
}
