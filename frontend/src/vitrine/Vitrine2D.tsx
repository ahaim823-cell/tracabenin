import { CONTOUR_BENIN, LIEUX_CLES } from "../lib/benin";

// Version 2D de la vitrine (repli de la 3D) : même récit, en SVG léger. Le fil se dessine au défilement grâce à la
// variable CSS --progression (0 → 1) posée sur la page ; avec prefers-reduced-motion, tout est affiché d'emblée.

const proj = ([lat, lon]: [number, number]) => [(lon - 0.55) * 62, (12.6 - lat) * 62] as const;

const COULEURS: Record<string, string> = {
  anacarde: "var(--color-anacarde)",
  ananas: "var(--color-ananas)",
  soja: "var(--color-soja)",
  karite: "var(--color-karite)",
  port: "var(--color-foret)",
};

const FIL: [number, number][] = [
  [7.93, 1.98],
  [7.62, 2.06],
  [7.0, 2.2],
  [6.37, 2.43],
  [5.7, 2.75],
  [5.1, 3.4],
];

function chemin(points: [number, number][]) {
  return points.map((p, i) => `${i ? "L" : "M"}${proj(p).join(" ")}`).join(" ");
}

export function Vitrine2D() {
  const contour = chemin(CONTOUR_BENIN) + " Z";
  return (
    <svg viewBox="0 0 240 470" className="vitrine-2d h-full w-full" aria-hidden="true" preserveAspectRatio="xMidYMid meet">
      <defs>
        <pattern id="tissage" width="10" height="10" patternUnits="userSpaceOnUse">
          <path d="M5 0 10 5 5 10 0 5z" fill="none" stroke="var(--color-ocre)" strokeWidth=".6" opacity=".35" />
        </pattern>
        <radialGradient id="halo">
          <stop offset="0" stopColor="var(--color-ocre)" stopOpacity=".35" />
          <stop offset="1" stopColor="var(--color-ocre)" stopOpacity="0" />
        </radialGradient>
      </defs>
      <path d={contour} fill="var(--color-ocre-clair)" fillOpacity=".45" stroke="var(--color-ocre)" strokeWidth="1.4" strokeLinejoin="round" />
      <path d={contour} fill="url(#tissage)" />
      {/* Le fil de confiance : se dessine avec la progression du défilement */}
      <path className="vitrine-fil" d={chemin(FIL)} fill="none" stroke="var(--color-ocre)" strokeWidth="3" strokeLinecap="round" pathLength={1} />
      {FIL.slice(0, 4).map((p, i) => {
        const [x, y] = proj(p);
        return (
          <g key={i} className="vitrine-bloc" style={{ ["--seuil" as string]: `${0.3 + i * 0.07}` }}>
            <rect x={x - 6} y={y - 6} width="12" height="12" rx="2.5" fill="var(--color-foret)" stroke="var(--color-carte)" strokeWidth="1.2" />
            <path d={`M${x - 3} ${y}l3-3 3 3-3 3z`} fill="var(--color-ocre)" />
          </g>
        );
      })}
      {LIEUX_CLES.map((l) => {
        const [x, y] = proj(l.position);
        return (
          <g key={l.nom}>
            <circle cx={x} cy={y} r="16" fill="url(#halo)" className="vitrine-halo" />
            <circle cx={x} cy={y} r={l.filiere === "port" ? 6 : 5} fill={COULEURS[l.filiere]} stroke="var(--color-carte)" strokeWidth="1.5" />
            <text x={x + 9} y={y + 4} fontSize="10" fill="var(--color-encre)" fontFamily="var(--font-sans)" fontWeight="700">
              {l.nom}
            </text>
          </g>
        );
      })}
    </svg>
  );
}
