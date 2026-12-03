import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router-dom";
import { BoutonEcouter, type EcranAudio } from "./BoutonEcouter";
import { Icone } from "./Icone";

/** Gabarit de page mobile : en-tête avec titre lisible à voix haute, contenu centré (max 480 px). `ecran` relie la
 * page à son message audio préenregistré (fon / yoruba) et à son message d'aide. */
export function Page({
  titre,
  retour,
  ecran,
  children,
}: {
  titre: string;
  retour?: string;
  ecran?: EcranAudio;
  children: ReactNode;
}) {
  const { t } = useTranslation();
  const naviguer = useNavigate();
  return (
    <div className="mx-auto flex min-h-dvh w-full max-w-[480px] flex-col">
      <header className="flex items-center gap-3 bg-foret px-4 py-3 text-white">
        {retour && (
          <button
            type="button"
            onClick={() => naviguer(retour)}
            aria-label={t("commun.retour")}
            className="inline-flex min-h-12 min-w-12 items-center justify-center rounded-full hover:bg-white/10"
          >
            <Icone nom="retour" taille={28} />
          </button>
        )}
        <h1 className="flex-1 text-2xl font-bold">{titre}</h1>
        <BoutonEcouter texte={titre} ecran={ecran} />
      </header>
      <main className="flex flex-1 flex-col gap-5 p-4">{children}</main>
    </div>
  );
}
