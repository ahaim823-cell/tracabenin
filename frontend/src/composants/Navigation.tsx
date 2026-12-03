import { useState } from "react";
import { useTranslation } from "react-i18next";
import { NavLink } from "react-router-dom";
import { useAuthOptionnel } from "../auth/ContexteAuth";
import { basculerTheme } from "../lib/ecran";
import { modulesVisibles, SECTIONS } from "../lib/modules";
import { Icone } from "./Icone";
import { Logo } from "./Logo";

/** Bouton clair / sombre (cible 44 px). */
export function BoutonTheme({ className = "" }: { className?: string }) {
  const { t } = useTranslation();
  const [sombre, setSombre] = useState(() => typeof document !== "undefined" && document.documentElement.dataset.theme === "sombre");
  return (
    <button
      type="button"
      onClick={() => setSombre(basculerTheme() === "sombre")}
      aria-label={sombre ? t("refonte.mode_clair") : t("refonte.mode_sombre")}
      title={sombre ? t("refonte.mode_clair") : t("refonte.mode_sombre")}
      className={`inline-flex h-11 w-11 items-center justify-center rounded-full text-encre-doux transition-colors hover:bg-encre/8 hover:text-encre ${className}`}
    >
      <Icone nom={sombre ? "soleil_theme" : "lune"} taille={20} />
    </button>
  );
}

const lienClasse = ({ isActive }: { isActive: boolean }) =>
  `flex min-h-11 items-center gap-3 rounded-xl px-3 text-[0.95rem] font-bold transition-colors duration-150 ${
    isActive ? "bg-foret text-white" : "text-encre-doux hover:bg-encre/6 hover:text-encre"
  }`;

/** Navigation latérale (ordinateur, ≥ 1024 px) : modules visibles regroupés par section. */
export function NavigationLaterale() {
  const { t } = useTranslation();
  const utilisateur = useAuthOptionnel()?.utilisateur ?? null;
  if (!utilisateur) return null;
  const modules = modulesVisibles(utilisateur.roles, utilisateur.organisation?.type_acteur, !!utilisateur.organisation);
  return (
    <aside
      aria-label={t("refonte.navigation")}
      className="sticky top-0 flex h-dvh w-64 shrink-0 flex-col gap-4 overflow-y-auto border-r border-trait bg-carte/70 px-3 py-5 backdrop-blur"
    >
      <NavLink to="/tableau" className="px-2" aria-label={t("refonte.retour_tableau")}>
        <Logo taille={34} />
      </NavLink>
      <NavLink to="/tableau" end className={lienClasse}>
        <Icone nom="maison" taille={20} />
        {t("refonte.accueil_app")}
      </NavLink>
      {SECTIONS.map((s) => {
        const liste = modules.filter((m) => m.section === s);
        if (!liste.length) return null;
        return (
          <nav key={s} aria-label={t(`refonte.section.${s}`)} className="flex flex-col gap-0.5">
            <p className="px-3 pb-1 text-xs font-bold tracking-[0.12em] text-encre-doux uppercase">{t(`refonte.section.${s}`)}</p>
            {liste.map((m) => (
              <NavLink key={m.vers} to={m.vers} className={lienClasse}>
                <Icone nom={m.icone} taille={20} />
                {t(`menu.${m.cle}`)}
              </NavLink>
            ))}
          </nav>
        );
      })}
    </aside>
  );
}

/** Barre d'onglets basse (mobile, < 1024 px), 4 entrées. */
export function BarreOnglets() {
  const { t } = useTranslation();
  const utilisateur = useAuthOptionnel()?.utilisateur ?? null;
  if (!utilisateur) return null;
  const entrees = [
    { vers: "/tableau", icone: "maison" as const, libelle: t("refonte.onglet.accueil") },
    { vers: "/lots", icone: "colis" as const, libelle: t("refonte.onglet.lots") },
    { vers: "/verifier", icone: "scanner" as const, libelle: t("refonte.onglet.scanner") },
    { vers: "/notifications", icone: "cloche" as const, libelle: t("refonte.onglet.notifications") },
  ];
  return (
    <nav
      aria-label={t("refonte.navigation")}
      className="fixed inset-x-0 bottom-0 z-[900] border-t border-trait bg-carte/95 pb-[env(safe-area-inset-bottom)] backdrop-blur"
    >
      <ul className="mx-auto grid max-w-xl grid-cols-4">
        {entrees.map((e) => (
          <li key={e.vers}>
            <NavLink
              to={e.vers}
              end
              className={({ isActive }) =>
                `flex min-h-14 flex-col items-center justify-center gap-0.5 text-xs font-bold transition-colors ${
                  isActive ? "text-foret" : "text-encre-doux"
                }`
              }
            >
              <Icone nom={e.icone} taille={22} />
              {e.libelle}
            </NavLink>
          </li>
        ))}
      </ul>
    </nav>
  );
}
