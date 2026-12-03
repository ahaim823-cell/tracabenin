import { useTranslation } from "react-i18next";
import { Icone } from "./Icone";

// Codes de voix de la synthèse vocale du navigateur. Les navigateurs n'ont en général pas de voix fon : sans
// audio préenregistré, on lit le texte français.
const VOIX: Record<string, string> = { fr: "fr-FR", en: "en-US", yo: "yo-NG", fon: "fr-FR" };

// P7 (SPEC A3.7) : 10 écrans clés ont un message audio préenregistré en fon et en yoruba
// (public/audio/ecrans/<langue>/<écran>.wav, généré par scripts/generer_audio_ecrans.ps1).
// SIMULÉ : en attendant l'enregistrement par des locuteurs natifs, ces fichiers sont une lecture du texte fon /
// yoruba par une voix de synthèse française (page « Modules simulés »).
export const ECRANS_AUDIO = [
  "tableau",
  "parcelles",
  "parcelle",
  "nouvelle_parcelle",
  "lots",
  "nouveau_lot",
  "lot",
  "notifications",
  "prix",
  "formation",
] as const;
export type EcranAudio = (typeof ECRANS_AUDIO)[number];
const LANGUES_AUDIO = ["fon", "yo"];

/** Lit un texte à voix haute (aide les producteurs peu lettrés) ; message préenregistré en fon/yoruba si prévu. */
export function BoutonEcouter({ texte, ecran }: { texte: string; ecran?: EcranAudio }) {
  const { t, i18n } = useTranslation();
  const langue = i18n.language;
  const preenregistre = ecran && LANGUES_AUDIO.includes(langue);
  if (!preenregistre && (typeof window === "undefined" || !("speechSynthesis" in window))) return null;
  // Message d'aide de l'écran (s'il existe) lu après le titre
  const aide = ecran ? t(`audio_ecran.${ecran}`, { defaultValue: "" }) : "";

  const lire = () => {
    if (preenregistre) {
      void new Audio(`/audio/ecrans/${langue}/${ecran}.wav`).play().catch(() => undefined);
      return;
    }
    window.speechSynthesis.cancel();
    const enonce = new SpeechSynthesisUtterance(aide ? `${texte}. ${aide}` : texte);
    enonce.lang = VOIX[langue] ?? "fr-FR";
    window.speechSynthesis.speak(enonce);
  };

  return (
    <button
      type="button"
      onClick={lire}
      data-audio={preenregistre ? `/audio/ecrans/${langue}/${ecran}.wav` : undefined}
      aria-label={`${t("commun.ecouter")} : ${texte}`}
      className="inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-ocre/12 text-ocre transition-colors hover:bg-ocre/20"
    >
      <Icone nom="haut_parleur" />
    </button>
  );
}
