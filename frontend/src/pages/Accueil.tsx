import { lazy, Suspense, useCallback, useEffect, useRef, useState, type ComponentType } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router-dom";
import { api } from "../api/client";
import { Bouton } from "../composants/Bouton";
import { BoutonEcouter } from "../composants/BoutonEcouter";
import { ChoixLangue } from "../composants/ChoixLangue";
import { BadgeGrade, MentionDemo } from "../composants/Design";
import { Icone, type NomIcone } from "../composants/Icone";
import { Logo } from "../composants/Logo";
import { BoutonTheme } from "../composants/Navigation";
import { useMedia } from "../lib/ecran";
import { choisirVitrine3D, raisonRepli2D, type RaisonRepli } from "../lib/capacites";
import { Vitrine2D } from "../vitrine/Vitrine2D";

// La scène 3D est un morceau séparé (OGL + scène procédurale), chargé APRÈS le premier affichage et seulement si
// l'appareil en est capable. Elle n'est jamais précachée pour le hors ligne (vite.config.ts, public/sw.js).
// Hors ligne (ou réseau coupé pendant le chargement), l'import échoue : on rend un composant qui signale l'échec,
// et la page bascule proprement sur la version 2D au lieu de planter.
function ImportImpossible({ surEchec }: { surEchec: () => void }) {
  useEffect(() => {
    const minuterie = window.setTimeout(surEchec, 0);
    return () => window.clearTimeout(minuterie);
  }, [surEchec]);
  return <></>;
}
type PropsVitrine = { surEchec: () => void };
const Vitrine3D = lazy(
  (): Promise<{ default: ComponentType<PropsVitrine> }> =>
    import("../vitrine/Vitrine3D").catch(() => ({ default: ImportImpossible })),
);

interface Statistiques {
  producteurs: number;
  parcelles: number;
  lots: number;
  filieres: number;
  donnees_demo: boolean;
}

const FILIERES = ["anacarde", "ananas", "soja", "karite"] as const;
const PASTILLE_FILIERE: Record<(typeof FILIERES)[number], string> = {
  anacarde: "bg-anacarde",
  ananas: "bg-ananas",
  soja: "bg-soja",
  karite: "bg-karite",
};

const ETAPES: { cle: string; icone: NomIcone }[] = [
  { cle: "recolte", icone: "graine" },
  { cle: "collecte", icone: "colis" },
  { cle: "transport", icone: "camion" },
  { cle: "export", icone: "bateau" },
];

/** Vitrine (page d'accueil) : récit en 4 temps au défilement, fond 3D (ou 2D), chiffres lus en base. */
export function Accueil() {
  const { t } = useTranslation();
  const naviguer = useNavigate();
  const page = useRef<HTMLDivElement>(null);
  const [mode, setMode] = useState<"2d" | "3d">("2d");
  const [raison, setRaison] = useState<RaisonRepli>(null);
  const [stats, setStats] = useState<Statistiques | null>(null);
  // « Se connecter » n'existe qu'une fois : dans l'en-tête sur écran large, en bas sur mobile
  const large = useMedia("(min-width: 640px)");

  // Progression du récit : variable CSS (version 2D) et état lu par la scène 3D ; aucun nouveau rendu React
  useEffect(() => {
    let image = 0;
    const maj = () => {
      image = 0;
      const max = document.documentElement.scrollHeight - innerHeight;
      const p = max > 0 ? Math.min(1, scrollY / max) : 0;
      page.current?.style.setProperty("--progression", p.toFixed(3));
    };
    const surDefilement = () => {
      if (!image) image = requestAnimationFrame(maj);
    };
    maj();
    addEventListener("scroll", surDefilement, { passive: true });
    return () => {
      removeEventListener("scroll", surDefilement);
      cancelAnimationFrame(image);
    };
  }, []);

  // Choix 3D / 2D après le premier affichage (idle) : la 3D ne retarde jamais l'arrivée du contenu
  useEffect(() => {
    const decider = () => {
      const r = raisonRepli2D();
      setRaison(r);
      if (r === null) setMode("3d");
    };
    // requestIdleCallback absent de certains navigateurs (Safari) : minuterie de repli
    const inactif = "requestIdleCallback" in window;
    const id = inactif ? window.requestIdleCallback(decider, { timeout: 1500 }) : window.setTimeout(decider, 600);
    return () => (inactif ? window.cancelIdleCallback(id) : window.clearTimeout(id));
  }, []);

  // Chiffres de la vitrine : uniquement lus en base (aucune statistique inventée)
  useEffect(() => {
    api<Statistiques>("GET", "/public/statistiques")
      .then(setStats)
      .catch(() => undefined);
  }, []);

  const echec3D = useCallback(() => {
    setMode("2d");
    setRaison("webgl");
  }, []);

  const basculer3D = () => {
    if (mode === "3d") {
      choisirVitrine3D(false);
      setMode("2d");
      setRaison("desactivee");
    } else {
      choisirVitrine3D(true);
      const r = raisonRepli2D();
      setRaison(r);
      if (r === null) setMode("3d");
    }
  };

  const ouvrirExemple = () =>
    api<{ code: string }>("GET", "/public/lot-vedette")
      .then((r) => naviguer(`/scan/${r.code}`))
      .catch(() => undefined);

  const peut3D = raison === null || raison === "desactivee" || mode === "3d";

  return (
    <div ref={page} className="relative min-h-dvh overflow-x-hidden">
      {/* Fond : scène 3D (si capable) au-dessus de la version 2D, fixe derrière le récit */}
      <div aria-hidden="true" className="grain pointer-events-none fixed inset-0 z-0 bg-[radial-gradient(ellipse_at_70%_20%,var(--color-ocre-clair),transparent_60%),radial-gradient(ellipse_at_10%_90%,color-mix(in_srgb,var(--color-foret)_14%,transparent),transparent_55%)]">
        <div className={`absolute inset-y-0 right-0 w-full transition-opacity duration-700 lg:w-[58%] ${mode === "3d" ? "opacity-0" : "opacity-45 lg:opacity-90"}`}>
          <Vitrine2D />
        </div>
        {mode === "3d" && (
          // Mobile : fond atténué derrière le texte ; ordinateur : scène à droite, le récit à gauche
          <div className="absolute inset-0 opacity-55 lg:left-[38%] lg:opacity-100" data-testid="fond-3d">
            <Suspense fallback={null}>
              <Vitrine3D surEchec={echec3D} />
            </Suspense>
          </div>
        )}
      </div>

      <header className="sticky top-0 z-20 border-b border-trait/60 bg-papier/95">
        <div className="mx-auto flex max-w-6xl items-center gap-2 px-4 py-2.5">
          <Logo taille={34} className="mr-auto" />
          <BoutonEcouter texte={`${t("vitrine.titre")}. ${t("vitrine.sous_titre")}`} />
          <BoutonTheme />
          {large && (
            <Bouton icone="entrer" taille="normale" pleineLargeur={false} onClick={() => naviguer("/connexion")}>
              {t("accueil.connexion")}
            </Bouton>
          )}
        </div>
      </header>

      <main className="relative z-10">
        {/* Temps 0 : la promesse */}
        <section className="mx-auto flex min-h-[88dvh] max-w-6xl flex-col justify-center gap-6 px-4 py-10">
          <ChoixLangue />
          <p className="flex items-center gap-2 text-sm font-bold tracking-[0.14em] text-ocre uppercase">
            <span className="h-px w-8 bg-ocre" aria-hidden="true" />
            {t("vitrine.surtitre")}
          </p>
          <h1 className="max-w-3xl text-[2.6rem] leading-[1.05] text-encre sm:text-6xl lg:text-7xl">
            {/* Le nom de la marque fait partie du titre de la page (lecteurs d'écran), le logo l'affiche déjà */}
            <span className="sr-only">{t("app.nom")} : </span>
            {t("vitrine.titre")}
          </h1>
          <p className="max-w-xl text-lg text-encre-doux sm:text-xl">{t("vitrine.sous_titre")}</p>
          <div className="flex max-w-xl flex-col gap-3 sm:flex-row">
            <Bouton icone="scanner" onClick={() => naviguer("/verifier")}>
              {t("vitrine.scanner")}
            </Bouton>
            <Bouton icone="qr" variante="secondaire" onClick={ouvrirExemple}>
              {t("accueil.lot_vedette")}
            </Bouton>
          </div>
          <p className="flex items-center gap-2 text-sm text-encre-doux">
            <Icone nom="fleche" taille={16} className="rotate-90" />
            {t("vitrine.defiler")}
          </p>
        </section>

        {/* Temps 1 : le problème */}
        <section className="mx-auto flex min-h-[80dvh] max-w-6xl items-center px-4 py-10" aria-labelledby="t-probleme">
          <div className="surface max-w-xl bg-carte/95 p-6 sm:p-8">
            <p className="titre text-5xl text-ocre/70" aria-hidden="true">
              01
            </p>
            <h2 id="t-probleme" className="mt-2 text-3xl text-encre sm:text-4xl">
              {t("vitrine.probleme_titre")}
            </h2>
            <p className="mt-3 text-lg text-encre-doux">{t("vitrine.probleme_texte")}</p>
          </div>
        </section>

        {/* Temps 2 : le fil de confiance */}
        <section className="mx-auto flex min-h-[80dvh] max-w-6xl items-center px-4 py-10" aria-labelledby="t-fil">
          <div className="surface max-w-xl bg-carte/95 p-6 sm:p-8">
            <p className="titre text-5xl text-ocre/70" aria-hidden="true">
              02
            </p>
            <h2 id="t-fil" className="mt-2 text-3xl text-encre sm:text-4xl">
              {t("vitrine.fil_titre")}
            </h2>
            <p className="mt-3 text-lg text-encre-doux">{t("vitrine.fil_texte")}</p>
            <ol className="mt-5 grid grid-cols-2 gap-3 sm:grid-cols-4">
              {ETAPES.map((e, i) => (
                <li key={e.cle} className="flex flex-col items-center gap-1.5 rounded-2xl border border-trait bg-papier/70 p-3 text-center">
                  <span className="inline-flex h-10 w-10 items-center justify-center rounded-xl bg-foret text-white">
                    <Icone nom={e.icone} taille={20} />
                  </span>
                  <span className="text-sm font-bold">
                    {i + 1}. {t(`etape.${e.cle}`)}
                  </span>
                  <span className="inline-flex items-center gap-1 text-xs font-bold text-succes">
                    <Icone nom="cadenas" taille={12} />
                    {t("refonte.scelle")}
                  </span>
                </li>
              ))}
            </ol>
            <p className="mt-5 rounded-xl bg-ocre/10 p-3 text-sm text-encre">{t("refonte.nuance_blockchain")}</p>
          </div>
        </section>

        {/* Temps 3 : les filières, le scan, la qualité et la conformité */}
        <section className="mx-auto flex min-h-[80dvh] max-w-6xl items-center px-4 py-10" aria-labelledby="t-filieres">
          <div className="surface max-w-xl bg-carte/95 p-6 sm:p-8">
            <p className="titre text-5xl text-ocre/70" aria-hidden="true">
              03
            </p>
            <h2 id="t-filieres" className="mt-2 text-3xl text-encre sm:text-4xl">
              {t("vitrine.filieres_titre")}
            </h2>
            <ul className="mt-4 flex flex-wrap gap-2" aria-label={t("tableau.filieres")}>
              {FILIERES.map((f) => (
                <li
                  key={f}
                  className={`inline-flex items-center gap-2 rounded-full px-3.5 py-1.5 font-bold text-white shadow-[var(--shadow-doux)] ${PASTILLE_FILIERE[f]}`}
                >
                  <span className="h-2 w-2 rounded-full bg-white/80" aria-hidden="true" />
                  {t(`filiere.${f}`)}
                </li>
              ))}
            </ul>
            <p className="mt-4 text-lg text-encre-doux">{t("vitrine.filieres_texte")}</p>
            <dl className="mt-4 grid gap-3 sm:grid-cols-2">
              <div className="rounded-2xl border border-trait bg-papier/70 p-3">
                <dt className="text-sm font-bold text-encre-doux">{t("refonte.grade")}</dt>
                <dd className="mt-1.5 flex gap-2">
                  <BadgeGrade grade="A" />
                  <BadgeGrade grade="B" />
                  <BadgeGrade grade="C" />
                </dd>
              </div>
              <div className="rounded-2xl border border-trait bg-papier/70 p-3">
                <dt className="text-sm font-bold text-encre-doux">{t("refonte.score_conformite")}</dt>
                <dd className="mt-1 text-sm">{t("vitrine.score_regle")}</dd>
              </div>
            </dl>
          </div>
        </section>

        {/* Chiffres (lus en base) */}
        {stats && (
          <section className="mx-auto max-w-6xl px-4 py-6" aria-label={t("vitrine.chiffres")}>
            <div className="surface flex flex-col gap-4 bg-carte/95 p-5 sm:p-6">
              <dl className="grid grid-cols-2 gap-4 sm:grid-cols-4" data-testid="chiffres-vitrine">
                {(["producteurs", "parcelles", "lots", "filieres"] as const).map((k) => (
                  <div key={k}>
                    <dd className="titre text-4xl text-foret sm:text-5xl">{stats[k].toLocaleString("fr-FR")}</dd>
                    <dt className="text-encre-doux">{t(`vitrine.stat_${k}`)}</dt>
                  </div>
                ))}
              </dl>
              {stats.donnees_demo && <MentionDemo />}
            </div>
          </section>
        )}

        {/* Temps 4 : l'appel à l'action */}
        <section className="mx-auto flex min-h-[70dvh] max-w-6xl flex-col justify-center gap-5 px-4 pt-10 pb-28" aria-labelledby="t-action">
          <h2 id="t-action" className="max-w-2xl text-4xl text-encre sm:text-5xl">
            {t("vitrine.action_titre")}
          </h2>
          <p className="max-w-xl text-lg text-encre-doux">{t("vitrine.action_texte")}</p>
          <div className="grid max-w-2xl gap-3 sm:grid-cols-2">
            <Bouton icone="bouclier" onClick={() => naviguer("/verifier")}>
              {t("accueil.verifier")}
            </Bouton>
            <Bouton icone="etincelle" variante="secondaire" onClick={ouvrirExemple}>
              {t("vitrine.decouvrir_demo")}
            </Bouton>
            {!large && (
              <Bouton icone="entrer" variante="secondaire" onClick={() => naviguer("/connexion")}>
                {t("accueil.connexion")}
              </Bouton>
            )}
            <Bouton icone="ajouter" variante="secondaire" onClick={() => naviguer("/inscription")}>
              {t("accueil.inscription")}
            </Bouton>
            <Bouton icone="graphique" variante="fantome" onClick={() => naviguer("/simulateur-valeur")}>
              {t("accueil.simulateur")}
            </Bouton>
            <Bouton icone="bulle" variante="fantome" onClick={() => naviguer("/assistant")}>
              {t("accueil.assistant")}
            </Bouton>
          </div>
        </section>
      </main>

      {/* Toujours visible : désactiver / réactiver les animations 3D */}
      {peut3D && (
        <button
          type="button"
          onClick={basculer3D}
          className="fixed bottom-4 left-4 z-30 inline-flex min-h-11 items-center gap-2 rounded-full border border-trait bg-carte px-4 text-sm font-bold text-encre shadow-[var(--shadow-doux)]"
        >
          <Icone nom={mode === "3d" ? "croix" : "etincelle"} taille={16} />
          {mode === "3d" ? t("vitrine.desactiver_3d") : t("vitrine.activer_3d")}
        </button>
      )}
    </div>
  );
}
