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
      <label htmlFor={id} className="text-base font-semibold">
        {libelle}
      </label>
      <input
        id={id}
        {...reste}
        aria-invalid={erreur ? true : undefined}
        aria-describedby={aide ? `${id}-aide` : undefined}
        className="min-h-14 rounded-xl border-2 border-encre/30 bg-white px-4 text-xl focus:border-foret"
      />
      {aide && (
        <span id={`${id}-aide`} className="text-sm text-encre/70">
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
      <label htmlFor={id} className="text-base font-semibold">
        {libelle}
      </label>
      <select
        id={id}
        {...reste}
        className="min-h-14 rounded-xl border-2 border-encre/30 bg-white px-4 text-xl focus:border-foret"
      >
        {children}
      </select>
    </div>
  );
}
