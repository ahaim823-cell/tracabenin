// Internationalisation : français par défaut, anglais complet, fon et yoruba pour les libellés clés.
// Toute clé absente en fon/yoruba retombe sur le français.
import i18n from "i18next";
import { initReactI18next } from "react-i18next";
import en from "./en.json";
import fon from "./fon.json";
import fr from "./fr.json";
import yo from "./yo.json";

export const LANGUES = ["fr", "en", "fon", "yo"] as const;
export type Langue = (typeof LANGUES)[number];
export const CLE_STOCKAGE_LANGUE = "tracabenin.langue";

export const ressources = { fr, en, fon, yo };

function langueInitiale(): Langue {
  const memorisee = typeof localStorage !== "undefined" ? localStorage.getItem(CLE_STOCKAGE_LANGUE) : null;
  return (LANGUES as readonly string[]).includes(memorisee ?? "") ? (memorisee as Langue) : "fr";
}

void i18n.use(initReactI18next).init({
  resources: {
    fr: { translation: fr },
    en: { translation: en },
    fon: { translation: fon },
    yo: { translation: yo },
  },
  lng: langueInitiale(),
  fallbackLng: "fr",
  interpolation: { escapeValue: false },
});

export function changerLangue(langue: Langue) {
  localStorage.setItem(CLE_STOCKAGE_LANGUE, langue);
  document.documentElement.lang = langue;
  return i18n.changeLanguage(langue);
}

export default i18n;
