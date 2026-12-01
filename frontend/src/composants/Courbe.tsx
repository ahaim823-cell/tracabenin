// Courbe SVG légère (aucune bibliothèque) : historique, prévision en pointillés et intervalle optionnel.

export interface Serie {
  nom: string;
  valeurs: (number | null)[];
  couleur: string;
  pointilles?: boolean;
}

export function Courbe({
  etiquettes,
  series,
  bande,
  unite,
  hauteur = 180,
  testid,
}: {
  etiquettes: string[];
  series: Serie[];
  bande?: ([number, number] | null)[];
  unite?: string;
  hauteur?: number;
  testid?: string;
}) {
  const largeur = 440;
  const marge = { g: 44, d: 8, h: 10, b: 24 };
  const toutes = [
    ...series.flatMap((s) => s.valeurs.filter((v): v is number => v !== null)),
    ...(bande ?? []).flatMap((b) => (b ? b : [])),
  ];
  if (toutes.length === 0 || etiquettes.length < 2) return null;
  const min = Math.min(...toutes);
  const max = Math.max(...toutes);
  const ecart = max - min || 1;
  const x = (i: number) => marge.g + (i / (etiquettes.length - 1)) * (largeur - marge.g - marge.d);
  const y = (v: number) => marge.h + (1 - (v - min) / ecart) * (hauteur - marge.h - marge.b);
  const chemin = (valeurs: (number | null)[]) =>
    valeurs
      .map((v, i) => (v === null ? null : `${x(i).toFixed(1)},${y(v).toFixed(1)}`))
      .reduce<string[]>((acc, p, i, tab) => {
        if (p === null) return acc;
        acc.push(`${i === 0 || tab[i - 1] === null ? "M" : "L"}${p}`);
        return acc;
      }, [])
      .join(" ");
  const pas = Math.max(1, Math.ceil(etiquettes.length / 6));
  let aire = "";
  if (bande) {
    const haut = bande.map((b, i) => (b ? `${x(i)},${y(b[1])}` : null)).filter(Boolean);
    const bas = bande
      .map((b, i) => (b ? `${x(i)},${y(b[0])}` : null))
      .filter(Boolean)
      .reverse();
    if (haut.length) aire = `M${haut.join(" L")} L${bas.join(" L")} Z`;
  }
  return (
    <figure className="flex flex-col gap-1" data-testid={testid}>
      <svg viewBox={`0 0 ${largeur} ${hauteur}`} className="w-full" role="img" aria-label={series.map((s) => s.nom).join(", ")}>
        {[min, (min + max) / 2, max].map((v) => (
          <g key={v}>
            <line x1={marge.g} x2={largeur - marge.d} y1={y(v)} y2={y(v)} stroke="#0002" />
            <text x={marge.g - 4} y={y(v) + 4} fontSize="11" textAnchor="end" fill="#555">
              {v.toLocaleString("fr-FR", { maximumFractionDigits: v < 10 ? 2 : 0 })}
            </text>
          </g>
        ))}
        {aire && <path d={aire} fill="#e9b44c55" />}
        {series.map((s) => (
          <path
            key={s.nom}
            d={chemin(s.valeurs)}
            fill="none"
            stroke={s.couleur}
            strokeWidth={2.5}
            strokeDasharray={s.pointilles ? "6 4" : undefined}
          />
        ))}
        {etiquettes.map((e, i) =>
          i % pas === 0 ? (
            <text key={e} x={x(i)} y={hauteur - 6} fontSize="11" textAnchor="middle" fill="#555">
              {e}
            </text>
          ) : null,
        )}
      </svg>
      <figcaption className="flex flex-wrap gap-3 text-sm">
        {series.map((s) => (
          <span key={s.nom} className="inline-flex items-center gap-1">
            <span className="inline-block h-1 w-5" style={{ background: s.couleur }} /> {s.nom}
          </span>
        ))}
        {unite && <span className="text-encre/60">{unite}</span>}
      </figcaption>
    </figure>
  );
}
