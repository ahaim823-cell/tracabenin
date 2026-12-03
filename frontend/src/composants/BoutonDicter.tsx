import { useState } from "react";
import { useTranslation } from "react-i18next";
import { quantiteDictee } from "../lib/nombresVocaux";
import { Icone } from "./Icone";

// API Web Speech (Chrome, Edge, Android) : interface non typée par TypeScript, d'où ces déclarations minimales.
interface ResultatReconnaissance {
  results: ArrayLike<ArrayLike<{ transcript: string }>>;
}
interface Reconnaissance {
  lang: string;
  interimResults: boolean;
  maxAlternatives: number;
  onresult: ((e: ResultatReconnaissance) => void) | null;
  onerror: (() => void) | null;
  onend: (() => void) | null;
  start: () => void;
}
type FabriqueReconnaissance = new () => Reconnaissance;

function fabrique(): FabriqueReconnaissance | null {
  const w = window as unknown as Record<string, FabriqueReconnaissance | undefined>;
  return w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null;
}

/**
 * Bouton micro (SPEC A3.7) : dicte une quantité en français et remplit le champ. Le texte entendu est affiché
 * pour que le producteur vérifie avant de valider. Absent si le navigateur n'a pas la reconnaissance vocale.
 */
export function BoutonDicter({ surQuantite }: { surQuantite: (valeur: string) => void }) {
  const { t } = useTranslation();
  const [ecoute, setEcoute] = useState(false);
  const [entendu, setEntendu] = useState<string | null>(null);
  const Fabrique = typeof window === "undefined" ? null : fabrique();
  if (!Fabrique) return null;

  const demarrer = () => {
    const r = new Fabrique();
    r.lang = "fr-FR";
    r.interimResults = false;
    r.maxAlternatives = 1;
    r.onresult = (e) => {
      const phrase = e.results[0][0].transcript;
      const q = quantiteDictee(phrase);
      setEntendu(q === null ? `${phrase} — ${t("voix.non_compris")}` : phrase);
      if (q !== null) surQuantite(String(q));
    };
    r.onerror = () => setEntendu(t("voix.erreur"));
    r.onend = () => setEcoute(false);
    setEcoute(true);
    setEntendu(null);
    r.start();
  };

  return (
    <div className="flex flex-col gap-1">
      <button
        type="button"
        onClick={demarrer}
        disabled={ecoute}
        data-testid="dicter"
        className="inline-flex min-h-12 items-center justify-center gap-2 rounded-xl border-2 border-foret px-3 font-semibold text-foret"
      >
        <Icone nom="micro" />
        {ecoute ? t("voix.ecoute") : t("voix.dicter_quantite")}
      </button>
      {entendu && (
        <span className="text-sm text-encre/70" data-testid="texte-entendu">
          {t("voix.entendu")} : « {entendu} »
        </span>
      )}
    </div>
  );
}
