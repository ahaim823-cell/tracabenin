import { useTranslation } from "react-i18next";
import { changerLangue, LANGUES } from "../i18n";

/** Sélecteur de langue en gros boutons (fr, en, fon, yo). */
export function ChoixLangue() {
  const { t, i18n } = useTranslation();
  return (
    <nav aria-label={t("langue.choisir")} className="grid grid-cols-4 gap-1.5 sm:flex sm:flex-wrap">
      {LANGUES.map((l) => (
        <button
          key={l}
          type="button"
          lang={l}
          aria-pressed={i18n.language === l}
          onClick={() => void changerLangue(l)}
          className={`min-h-11 rounded-full border px-3 text-sm font-bold transition-colors duration-150 sm:px-4 ${
            i18n.language === l ? "border-foret bg-foret text-white" : "border-trait bg-carte text-encre hover:border-foret/50"
          }`}
        >
          {t(`langue.${l}`)}
        </button>
      ))}
    </nav>
  );
}
