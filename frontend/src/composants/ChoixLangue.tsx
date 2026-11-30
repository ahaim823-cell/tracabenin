import { useTranslation } from "react-i18next";
import { changerLangue, LANGUES } from "../i18n";

/** Sélecteur de langue en gros boutons (fr, en, fon, yo). */
export function ChoixLangue() {
  const { t, i18n } = useTranslation();
  return (
    <nav aria-label={t("langue.choisir")} className="grid grid-cols-4 gap-2">
      {LANGUES.map((l) => (
        <button
          key={l}
          type="button"
          lang={l}
          aria-pressed={i18n.language === l}
          onClick={() => void changerLangue(l)}
          className={`min-h-12 rounded-xl border-2 px-2 text-sm font-semibold ${
            i18n.language === l ? "border-foret bg-foret text-white" : "border-foret/30 bg-white text-foret"
          }`}
        >
          {t(`langue.${l}`)}
        </button>
      ))}
    </nav>
  );
}
