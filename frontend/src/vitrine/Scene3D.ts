// Scène 3D de la vitrine (DESIGN.md, §8) — chargée à la demande, JAMAIS dans le cache hors ligne.
// Géométrie 100 % procédurale (aucun modèle) : carte stylisée du Bénin en points, lieux de production, « fil de
// confiance » qui part d'une parcelle de Savalou, scelle quatre blocs (récolte, collecte, transport, export), atteint
// le port de Cotonou puis file vers le large. La scène est décorative : tout le contenu existe en HTML.
import { Box, Camera, Geometry, Mesh, Program, Renderer, Transform, Vec3 } from "ogl";
import { CONTOUR_BENIN, LIEUX_CLES } from "../lib/benin";

type Pos = [number, number]; // [lat, lon]

const CENTRE: Pos = [9.3, 2.3];
/** [lat, lon] → coordonnées de scène (x vers l'est, z vers le sud). */
function versScene([lat, lon]: Pos, y = 0): [number, number, number] {
  return [(lon - CENTRE[1]) * 1.05, y, -(lat - CENTRE[0]) * 1.05];
}

function dansPolygone([lat, lon]: Pos, poly: Pos[]): boolean {
  let dedans = false;
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const [ai, oi] = poly[i];
    const [aj, oj] = poly[j];
    if (ai > lat !== aj > lat && lon < ((oj - oi) * (lat - ai)) / (aj - ai) + oi) dedans = !dedans;
  }
  return dedans;
}

/** Relief léger : collines de l'Atacora au nord-ouest, ondulation douce ailleurs. */
function relief([lat, lon]: Pos): number {
  const atacora = 0.32 * Math.exp(-((lon - 1.45) ** 2 + (lat - 10.4) ** 2) / 0.45);
  return atacora + 0.035 * Math.sin(lon * 4.1) * Math.cos(lat * 3.3);
}

function aleatoire(graine: number) {
  let s = graine;
  return () => {
    s = (s * 16807) % 2147483647;
    return (s - 1) / 2147483646;
  };
}

const COULEURS: Record<string, [number, number, number]> = {
  anacarde: [0.84, 0.45, 0.2],
  ananas: [0.88, 0.7, 0.18],
  soja: [0.5, 0.72, 0.28],
  karite: [0.62, 0.43, 0.27],
  port: [0.95, 0.9, 0.8],
};

// Points (carte, lieux, fil) : disques doux, taille selon la distance, brume de profondeur (profondeur de champ légère)
const VERTEX_POINTS = /* glsl */ `
attribute vec3 position;
attribute vec3 couleur;
attribute float taille;
attribute float graine;
uniform mat4 modelViewMatrix;
uniform mat4 projectionMatrix;
uniform float uTemps;
uniform float uDpr;
uniform float uRevele;     // fil : fraction révélée (0 → 1)
uniform float uEstFil;
uniform float uEstLieu;    // lieux : pulsation douce (temps 3)
varying vec3 vCouleur;
varying float vAlpha;
void main() {
  vec4 mv = modelViewMatrix * vec4(position, 1.0);
  gl_Position = projectionMatrix * mv;
  float profondeur = clamp((-mv.z - 3.0) / 9.0, 0.0, 1.0);
  float scintille = 0.85 + 0.15 * sin(uTemps * 1.3 + graine * 40.0);
  float visible = 1.0;
  if (uEstFil > 0.5) {
    visible = step(graine, uRevele);
    // Pulsation qui parcourt le fil : la preuve « voyage » avec le produit
    scintille = 0.75 + 0.6 * smoothstep(0.06, 0.0, abs(fract(uTemps * 0.12) * uRevele - graine));
  }
  float pulse = 1.0 + uEstLieu * 0.22 * sin(uTemps * 2.4 + graine * 9.0);
  gl_PointSize = taille * pulse * uDpr * (9.0 / max(-mv.z, 0.5)) * mix(1.0, 0.7, profondeur);
  vCouleur = couleur * scintille;
  vAlpha = visible * mix(1.0, 0.45, profondeur);
}`;

const FRAGMENT_POINTS = /* glsl */ `
precision mediump float;
varying vec3 vCouleur;
varying float vAlpha;
void main() {
  vec2 c = gl_PointCoord - 0.5;
  float d = length(c);
  // Cœur net + halo doux (lisible sur fond crème)
  float coeur = smoothstep(0.26, 0.2, d);
  float halo = smoothstep(0.5, 0.05, d) * 0.35;
  float a = max(coeur, halo);
  if (a * vAlpha < 0.01) discard;
  gl_FragColor = vec4(vCouleur * (0.75 + 0.25 * coeur), a * vAlpha);
}`;

// Blocs scellés : matière mate, éclairage doux, motif géométrique inspiré des tissages (losanges et chevrons)
const VERTEX_BLOC = /* glsl */ `
attribute vec3 position;
attribute vec3 normal;
attribute vec2 uv;
uniform mat4 modelViewMatrix;
uniform mat4 projectionMatrix;
uniform mat3 normalMatrix;
varying vec3 vNormale;
varying vec2 vUv;
void main() {
  vNormale = normalize(normalMatrix * normal);
  vUv = uv;
  gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
}`;

const FRAGMENT_BLOC = /* glsl */ `
precision mediump float;
uniform float uScelle;
uniform float uMotif;
uniform vec3 uFonce;
uniform vec3 uAccent;
varying vec3 vNormale;
varying vec2 vUv;
void main() {
  vec3 lumiere = normalize(vec3(0.4, 0.9, 0.5));
  float diffuse = 0.55 + 0.45 * max(dot(vNormale, lumiere), 0.0);
  // Motif : losanges emboîtés + chevrons, variante selon le bloc
  vec2 g = vUv * (3.0 + uMotif);
  vec2 f = abs(fract(g) - 0.5);
  float losange = step(abs(f.x + f.y - 0.32), 0.06);
  float chevron = step(abs(fract(g.y * 2.0 + abs(f.x) * 2.0) - 0.5), 0.07) * step(1.5, uMotif);
  float motif = max(losange, chevron);
  vec3 vide = mix(uAccent, vec3(0.96, 0.93, 0.86), 0.55);
  vec3 plein = mix(uFonce, uAccent, motif * 0.85);
  vec3 couleur = mix(vide, plein, uScelle) * diffuse;
  float bord = step(0.46, max(abs(vUv.x - 0.5), abs(vUv.y - 0.5)));
  float alpha = mix(0.28 + 0.72 * bord, 1.0, uScelle);
  gl_FragColor = vec4(couleur, alpha);
}`;

interface Bloc {
  mesh: Mesh;
  t: number; // position sur le fil (0 → 1)
}

export interface OptionsScene {
  surEchec: () => void;
  surImagesParSeconde?: (ips: number) => void;
}

/** Courbe de Catmull-Rom centripète simplifiée (uniforme) : points réguliers le long du fil. */
function courbe(points: [number, number, number][], n: number): [number, number, number][] {
  const sortie: [number, number, number][] = [];
  const P = [points[0], ...points, points[points.length - 1]];
  const segments = points.length - 1;
  for (let i = 0; i < n; i++) {
    const u = (i / (n - 1)) * segments;
    const k = Math.min(Math.floor(u), segments - 1);
    const t = u - k;
    const [p0, p1, p2, p3] = [P[k], P[k + 1], P[k + 2], P[k + 3]];
    const t2 = t * t;
    const t3 = t2 * t;
    sortie.push(
      [0, 1, 2].map(
        (a) =>
          0.5 *
          (2 * p1[a] + (-p0[a] + p2[a]) * t + (2 * p0[a] - 5 * p1[a] + 4 * p2[a] - p3[a]) * t2 + (-p0[a] + 3 * p1[a] - 3 * p2[a] + p3[a]) * t3),
      ) as [number, number, number],
    );
  }
  return sortie;
}

// Images clés de la caméra pour les 4 temps du récit (position, cible)
const CLES_CAMERA: { pos: [number, number, number]; cible: [number, number, number] }[] = [
  { pos: [0.4, 6.2, 5.6], cible: [0, 0, 0.3] }, // 1. le problème : vue d'ensemble, points épars
  { pos: [1.6, 2.9, 5.4], cible: [-0.1, 0, 2.2] }, // 2. le fil relie et scelle (sud, Savalou → Cotonou)
  { pos: [-2.4, 5.2, 4.4], cible: [0.1, 0, 0.6] }, // 3. les filières s'allument
  { pos: [2.6, 3.6, 7.6], cible: [0.6, 0, 3.1] }, // 4. vers le large
];

export class Scene3D {
  private renderer: Renderer;
  private gl: Renderer["gl"];
  private camera: Camera;
  private scene = new Transform();
  private carte!: Mesh;
  private programmeCarte: Program;
  private lieux: Mesh;
  private fil: Mesh;
  private blocs: Bloc[] = [];
  private programmeLieux: Program;
  private programmeFil: Program;
  private raf = 0;
  private enPause = false;
  private defilement = 0; // 0 → 1, fourni par la page
  private defilementLisse = 0;
  private souris = { x: 0, y: 0, lx: 0, ly: 0 };
  private qualite: "haute" | "basse" = "haute";
  private lentes = 0;
  private derniereMesure = 0;
  private images = 0;
  private debut = performance.now();
  private sombre = false;
  private lieuxBase: Float32Array;
  private lieuxDisperses: Float32Array;
  private ecouteurs: [EventTarget, string, EventListener][] = [];

  constructor(
    private conteneur: HTMLElement,
    private options: OptionsScene,
  ) {
    this.renderer = new Renderer({ dpr: Math.min(window.devicePixelRatio || 1, 1.5), alpha: true, antialias: true });
    this.gl = this.renderer.gl;
    this.gl.clearColor(0, 0, 0, 0);
    const canvas = this.gl.canvas as HTMLCanvasElement;
    canvas.setAttribute("aria-hidden", "true");
    canvas.style.width = "100%";
    canvas.style.height = "100%";
    canvas.style.display = "block";
    conteneur.appendChild(canvas);
    this.ecouter(canvas, "webglcontextlost", (e) => {
      e.preventDefault();
      this.options.surEchec();
    });
    this.sombre = document.documentElement.dataset.theme === "sombre";

    this.camera = new Camera(this.gl, { fov: 42, near: 0.1, far: 60 });

    const uniformesPoints = (fil: boolean) => ({
      uTemps: { value: 0 },
      uDpr: { value: this.renderer.dpr },
      uRevele: { value: fil ? 0 : 1 },
      uEstFil: { value: fil ? 1 : 0 },
      uEstLieu: { value: 0 },
    });
    const optionsPoints = { vertex: VERTEX_POINTS, fragment: FRAGMENT_POINTS, transparent: true, depthWrite: false };
    this.programmeCarte = new Program(this.gl, { ...optionsPoints, uniforms: uniformesPoints(false) });
    this.programmeLieux = new Program(this.gl, { ...optionsPoints, uniforms: uniformesPoints(false) });
    this.programmeFil = new Program(this.gl, { ...optionsPoints, uniforms: uniformesPoints(true) });

    this.programmeLieux.uniforms.uEstLieu.value = 1;
    this.construireCarte(0.058);

    // Lieux de production + port : positions « éparses » (temps 1) et réelles (temps 2-4)
    const alea = aleatoire(7);
    this.lieuxBase = new Float32Array(LIEUX_CLES.flatMap((l) => versScene(l.position, relief(l.position) + 0.08)));
    this.lieuxDisperses = new Float32Array(this.lieuxBase.map((v, i) => (i % 3 === 1 ? v + 0.6 : v + (alea() - 0.5) * 1.6)));
    const geoLieux = new Geometry(this.gl, {
      position: { size: 3, data: new Float32Array(this.lieuxDisperses) },
      couleur: { size: 3, data: new Float32Array(LIEUX_CLES.length * 3).fill(0.6) },
      taille: { size: 1, data: new Float32Array(LIEUX_CLES.map((l) => (l.filiere === "port" ? 26 : 22))) },
      graine: { size: 1, data: new Float32Array(LIEUX_CLES.map((_, i) => i / LIEUX_CLES.length)) },
    });
    this.lieux = new Mesh(this.gl, { mode: this.gl.POINTS, geometry: geoLieux, program: this.programmeLieux });
    this.lieux.setParent(this.scene);

    // Le fil de confiance : Savalou → collecte → transport → Cotonou → le large
    const etapes: Pos[] = [
      [7.93, 1.98],
      [7.62, 2.06],
      [7.0, 2.2],
      [6.37, 2.43],
      [5.7, 2.75],
      [4.9, 3.5],
    ];
    const controle = etapes.map((p, i) => versScene(p, (i < 4 ? relief(p) : 0) + 0.18 + (i >= 4 ? 0.12 * (i - 3) : 0)));
    const nbFil = 520;
    const points = courbe(controle, nbFil);
    this.fil = new Mesh(this.gl, {
      mode: this.gl.POINTS,
      geometry: new Geometry(this.gl, {
        position: { size: 3, data: new Float32Array(points.flat()) },
        couleur: { size: 3, data: new Float32Array(points.flatMap(() => [0.86, 0.47, 0.2])) },
        taille: { size: 1, data: new Float32Array(points.map(() => 9)) },
        graine: { size: 1, data: new Float32Array(points.map((_, i) => i / (nbFil - 1))) },
      }),
      program: this.programmeFil,
    });
    this.fil.setParent(this.scene);

    // Quatre blocs (récolte, collecte, transport, export), chacun avec sa variante de motif
    const geoBloc = new Box(this.gl, { width: 0.2, height: 0.2, depth: 0.2 });
    [0.0, 0.2, 0.42, 0.6].forEach((t, i) => {
      const p = points[Math.round(t * (nbFil - 1))];
      const programme = new Program(this.gl, {
        vertex: VERTEX_BLOC,
        fragment: FRAGMENT_BLOC,
        transparent: true,
        uniforms: {
          uScelle: { value: 0 },
          uMotif: { value: i },
          uFonce: { value: [0.06, 0.3, 0.2] },
          uAccent: { value: [0.72, 0.38, 0.16] },
        },
      });
      const mesh = new Mesh(this.gl, { geometry: geoBloc, program: programme });
      mesh.position.set(p[0], p[1] + 0.14, p[2]);
      mesh.setParent(this.scene);
      this.blocs.push({ mesh, t });
    });

    this.redimensionner();
    this.ecouter(window, "resize", () => this.redimensionner());
    this.ecouter(window, "pointermove", (e) => {
      const ev = e as PointerEvent;
      this.souris.x = (ev.clientX / innerWidth) * 2 - 1;
      this.souris.y = (ev.clientY / innerHeight) * 2 - 1;
    });
    this.ecouter(window, "deviceorientation", (e) => {
      const ev = e as DeviceOrientationEvent;
      if (ev.gamma === null || ev.beta === null) return;
      this.souris.x = Math.max(-1, Math.min(1, ev.gamma / 30));
      this.souris.y = Math.max(-1, Math.min(1, (ev.beta - 45) / 30));
    });
    this.ecouter(document, "visibilitychange", () => (document.hidden ? this.pause() : this.reprendre()));
    this.boucle = this.boucle.bind(this);
    this.raf = requestAnimationFrame(this.boucle);
  }

  private ecouter(cible: EventTarget, type: string, f: EventListener) {
    cible.addEventListener(type, f, { passive: false });
    this.ecouteurs.push([cible, type, f]);
  }

  /** Carte en points : grille dans le contour, relief léger, contour plus lumineux. */
  private construireCarte(pas: number) {
    this.carte?.setParent(null);
    const alea = aleatoire(2026);
    const pos: number[] = [];
    const coul: number[] = [];
    const taille: number[] = [];
    const graine: number[] = [];
    const [creme, ocre, vert] = this.sombre
      ? [[0.58, 0.54, 0.46], [0.86, 0.55, 0.32], [0.36, 0.62, 0.46]]
      : [[0.46, 0.38, 0.28], [0.7, 0.36, 0.14], [0.08, 0.32, 0.2]];
    for (let lat = 6.15; lat <= 12.45; lat += pas) {
      for (let lon = 0.7; lon <= 3.9; lon += pas) {
        const p: Pos = [lat + (alea() - 0.5) * pas * 0.6, lon + (alea() - 0.5) * pas * 0.6];
        if (!dansPolygone(p, CONTOUR_BENIN)) continue;
        const h = relief(p);
        pos.push(...versScene(p, h));
        const m = Math.min(1, h * 2.5);
        coul.push(...creme.map((c, i) => c * (1 - m) + vert[i] * m));
        taille.push(4.2);
        graine.push(alea());
      }
    }
    // Contour : points serrés le long de la frontière stylisée
    for (let i = 0; i < CONTOUR_BENIN.length; i++) {
      const a = CONTOUR_BENIN[i];
      const b = CONTOUR_BENIN[(i + 1) % CONTOUR_BENIN.length];
      const n = Math.ceil(Math.hypot(a[0] - b[0], a[1] - b[1]) / (pas * 0.35));
      for (let k = 0; k < n; k++) {
        const p: Pos = [a[0] + ((b[0] - a[0]) * k) / n, a[1] + ((b[1] - a[1]) * k) / n];
        pos.push(...versScene(p, relief(p) + 0.01));
        coul.push(...ocre);
        taille.push(5.4);
        graine.push(alea());
      }
    }
    this.carte = new Mesh(this.gl, {
      mode: this.gl.POINTS,
      geometry: new Geometry(this.gl, {
        position: { size: 3, data: new Float32Array(pos) },
        couleur: { size: 3, data: new Float32Array(coul) },
        taille: { size: 1, data: new Float32Array(taille) },
        graine: { size: 1, data: new Float32Array(graine) },
      }),
      program: this.programmeCarte,
    });
    this.carte.setParent(this.scene);
  }

  private redimensionner() {
    const l = this.conteneur.clientWidth || innerWidth;
    const h = this.conteneur.clientHeight || innerHeight;
    this.renderer.setSize(l, h);
    // Écran portrait : champ plus large pour garder tout le pays
    this.camera.perspective({ aspect: l / h, fov: l / h < 0.8 ? 58 : 42 });
  }

  /** Progression du récit au défilement (0 → 1). */
  definirDefilement(p: number) {
    this.defilement = Math.max(0, Math.min(1, p));
  }

  /** Saute à la position finale des amortis (captures en rendu logiciel, où chaque image prend des secondes). */
  stabiliser() {
    this.defilementLisse = this.defilement;
    this.souris.lx = this.souris.x;
    this.souris.ly = this.souris.y;
  }

  pause() {
    this.enPause = true;
    cancelAnimationFrame(this.raf);
  }

  reprendre() {
    if (!this.enPause) return;
    this.enPause = false;
    this.derniereMesure = 0;
    this.raf = requestAnimationFrame(this.boucle);
  }

  private boucle(maintenant: number) {
    if (this.enPause) return;
    this.raf = requestAnimationFrame(this.boucle);
    const temps = (maintenant - this.debut) / 1000;
    // Amortis : défilement et souris
    this.defilementLisse += (this.defilement - this.defilementLisse) * 0.08;
    this.souris.lx += (this.souris.x - this.souris.lx) * 0.05;
    this.souris.ly += (this.souris.y - this.souris.ly) * 0.05;
    const p = this.defilementLisse;

    // Caméra : interpolation entre les 4 images clés, décalage doux selon la souris / l'inclinaison
    const u = p * (CLES_CAMERA.length - 1);
    const k = Math.min(Math.floor(u), CLES_CAMERA.length - 2);
    const f = u - k;
    const lisse = f * f * (3 - 2 * f);
    const mix = (a: number[], b: number[]) => a.map((v, i) => v + (b[i] - v) * lisse);
    const pos = mix(CLES_CAMERA[k].pos, CLES_CAMERA[k + 1].pos);
    const cible = mix(CLES_CAMERA[k].cible, CLES_CAMERA[k + 1].cible);
    this.camera.position.set(pos[0] + this.souris.lx * 0.55, pos[1] - this.souris.ly * 0.35, pos[2]);
    this.camera.lookAt(new Vec3(cible[0], cible[1], cible[2]));

    // Temps 1 → 2 : les lieux épars se rangent à leur place ; temps 3 : ils prennent la couleur de leur filière
    const range = Math.min(1, Math.max(0, (p - 0.12) / 0.2));
    const couleurs = Math.min(1, Math.max(0, (p - 0.5) / 0.15));
    const attrs = this.lieux.geometry.attributes;
    const posL = attrs.position.data as Float32Array;
    const colL = attrs.couleur.data as Float32Array;
    LIEUX_CLES.forEach((l, i) => {
      for (let a = 0; a < 3; a++) {
        posL[i * 3 + a] = this.lieuxDisperses[i * 3 + a] + (this.lieuxBase[i * 3 + a] - this.lieuxDisperses[i * 3 + a]) * range;
        const neutre = [0.5, 0.42, 0.34][a];
        colL[i * 3 + a] = neutre + (COULEURS[l.filiere][a] - neutre) * couleurs;
      }
    });
    attrs.position.needsUpdate = true;
    attrs.couleur.needsUpdate = true;

    // Temps 2 : le fil se déroule jusqu'à Cotonou (≈ 70 % de sa longueur) ; temps 4 : il file vers le large
    const revele = Math.min(1, Math.max(0, (p - 0.25) / 0.25)) * 0.7 + Math.min(1, Math.max(0, (p - 0.72) / 0.22)) * 0.3;
    this.programmeFil.uniforms.uRevele.value = revele;
    for (const b of this.blocs) {
      const apparu = Math.min(1, Math.max(0, (revele - b.t + 0.04) / 0.04));
      const scelle = Math.min(1, Math.max(0, (revele - b.t) / 0.08));
      b.mesh.program.uniforms.uScelle.value = scelle;
      const pop = apparu * (1 + 0.25 * Math.sin(Math.min(1, scelle) * Math.PI));
      b.mesh.scale.set(Math.max(pop, 0.0001));
      b.mesh.rotation.y = temps * 0.25 + b.t * 3;
    }
    for (const prog of [this.programmeCarte, this.programmeLieux, this.programmeFil]) prog.uniforms.uTemps.value = temps;

    this.renderer.render({ scene: this.scene, camera: this.camera });
    this.mesurer(maintenant);
  }

  /** Qualité adaptative : sous 40 images/s pendant 2 s, densité de points divisée et pixel ratio ramené à 1. */
  private mesurer(maintenant: number) {
    this.images++;
    if (!this.derniereMesure) {
      this.derniereMesure = maintenant;
      return;
    }
    const ecoule = maintenant - this.derniereMesure;
    if (ecoule < 1000) return;
    const ips = (this.images * 1000) / ecoule;
    this.images = 0;
    this.derniereMesure = maintenant;
    this.options.surImagesParSeconde?.(Math.round(ips));
    // Échauffement : les 3 premières secondes (compilation des shaders, chargement de la page) ne comptent pas
    if (maintenant - this.debut < 3000) return;
    if (this.qualite === "haute") {
      this.lentes = ips < 40 ? this.lentes + 1 : 0;
      if (this.lentes >= 2) {
        this.qualite = "basse";
        this.renderer.dpr = 1;
        for (const prog of [this.programmeCarte, this.programmeLieux, this.programmeFil]) prog.uniforms.uDpr.value = 1;
        this.construireCarte(0.085);
        this.redimensionner();
      }
    }
  }

  get qualiteActuelle() {
    return this.qualite;
  }

  /** Libération propre : boucle, écouteurs, contexte WebGL. */
  detruire() {
    this.pause();
    for (const [cible, type, f] of this.ecouteurs) cible.removeEventListener(type, f);
    this.ecouteurs = [];
    this.gl.getExtension("WEBGL_lose_context")?.loseContext();
    (this.gl.canvas as HTMLCanvasElement).remove();
  }
}
