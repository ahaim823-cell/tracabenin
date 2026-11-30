import { useTranslation } from "react-i18next";
import { Icone } from "./Icone";

// Codes de voix de la synthèse vocale du navigateur. Les navigateurs n'ont en général pas de voix fon :
// on lit alors le texte français (les audios préenregistrés en fon/yoruba arrivent en phase P7).
const VOIX: Record<string, string> = { fr: "fr-FR", en: "en-US", yo: "yo-NG", fon: "fr-FR" };

/** Lit un texte à voix haute : aide les producteurs peu lettrés. */
export function BoutonEcouter({ texte }: { texte: string }) {
  const { t, i18n } = useTranslation();
  if (typeof window === "undefined" || !("speechSynthesis" in window)) return null;

  const lire = () => {
    window.speechSynthesis.cancel();
    const enonce = new SpeechSynthesisUtterance(texte);
    enonce.lang = VOIX[i18n.language] ?? "fr-FR";
    window.speechSynthesis.speak(enonce);
  };

  return (
    <button
      type="button"
      onClick={lire}
      aria-label={`${t("commun.ecouter")} : ${texte}`}
      className="inline-flex min-h-12 min-w-12 items-center justify-center rounded-full bg-soleil/40 text-encre hover:bg-soleil"
    >
      <Icone nom="haut_parleur" />
    </button>
  );
}
