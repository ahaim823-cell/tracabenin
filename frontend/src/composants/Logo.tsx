/**
 * Logo TraçaBénin : une feuille dont la nervure centrale se prolonge en maillon de chaîne (l'origine agricole + la
 * chaîne de confiance), et le nom en Fraunces avec le « ç » à l'accent ocre.
 */
export function SymboleLogo({ taille = 40, className = "" }: { taille?: number; className?: string }) {
  return (
    <svg width={taille} height={taille} viewBox="0 0 48 48" aria-hidden="true" className={className}>
      <rect width="48" height="48" rx="13" fill="var(--color-foret)" />
      {/* Feuille */}
      <path d="M24 7c8.5 4.5 12.5 11 12 18.5-.4 5.6-4.6 9.5-12 10.5-7.4-1-11.6-4.9-12-10.5C11.5 18 15.5 11.5 24 7z" fill="#E9B949" />
      {/* Nervure */}
      <path d="M24 12v20M24 19l-4.5-3.5M24 24l5-4M24 29l-4-3" stroke="#0E4D33" strokeWidth="1.8" strokeLinecap="round" fill="none" />
      {/* Maillon de chaîne au pied de la feuille */}
      <rect x="20.2" y="31.5" width="7.6" height="10.5" rx="3.8" stroke="#F7F1E6" strokeWidth="2.2" fill="none" />
      <path d="M24 34v5" stroke="#B8612A" strokeWidth="2.2" strokeLinecap="round" />
    </svg>
  );
}

export function Logo({ taille = 36, avecNom = true, className = "" }: { taille?: number; avecNom?: boolean; className?: string }) {
  return (
    <span className={`inline-flex items-center gap-2.5 ${className}`}>
      <SymboleLogo taille={taille} />
      {avecNom && (
        <span className="titre text-[1.35em] leading-none text-foret" aria-label="TraçaBénin">
          Tra<span className="text-ocre">ç</span>aBénin
        </span>
      )}
    </span>
  );
}
