import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router-dom";
import { useAuthOptionnel } from "../auth/ContexteAuth";
import { BUREAU, MOBILE, useMedia } from "../lib/ecran";
import { BoutonEcouter, type EcranAudio } from "./BoutonEcouter";
import { Icone } from "./Icone";
import { BarreOnglets, BoutonTheme, NavigationLaterale } from "./Navigation";

/**
 * Gabarit de page. Mobile : en-tête compact (retour, titre lisible à voix haute, thème) et barre d'onglets basse.
 * Ordinateur : navigation latérale et contenu large (`large` : tableaux de bord, fiches en deux colonnes).
 * `ecran` relie la page à son message audio préenregistré (fon / yoruba) et à son message d'aide.
 */
export function Page({
  titre,
  retour,
  ecran,
  large = false,
  children,
}: {
  titre: string;
  retour?: string;
  ecran?: EcranAudio;
  large?: boolean;
  children: ReactNode;
}) {
  const { t } = useTranslation();
  const naviguer = useNavigate();
  const utilisateur = useAuthOptionnel()?.utilisateur ?? null;
  const bureau = useMedia(BUREAU);
  const mobile = useMedia(MOBILE);
  return (
    <div className="flex min-h-dvh w-full">
      {bureau && utilisateur && <NavigationLaterale />}
      <div className={`flex min-w-0 flex-1 flex-col ${mobile && utilisateur ? "pb-20" : ""}`}>
        <header className="sticky top-0 z-[800] border-b border-trait bg-papier/85 backdrop-blur">
          <div className={`mx-auto flex w-full items-center gap-2 px-3 py-2.5 sm:px-5 ${large ? "max-w-6xl" : "max-w-3xl"}`}>
            {retour && (
              <button
                type="button"
                onClick={() => naviguer(retour)}
                aria-label={t("commun.retour")}
                className="inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-full text-encre transition-colors hover:bg-encre/8"
              >
                <Icone nom="retour" taille={24} />
              </button>
            )}
            <h1 className="min-w-0 flex-1 text-[1.45rem] text-encre sm:text-[1.75rem]">{titre}</h1>
            <BoutonEcouter texte={titre} ecran={ecran} />
            <BoutonTheme />
          </div>
        </header>
        <main className={`mx-auto flex w-full flex-1 flex-col gap-5 px-4 py-5 sm:px-5 ${large ? "max-w-6xl" : "max-w-3xl"}`}>{children}</main>
      </div>
      {mobile && utilisateur && <BarreOnglets />}
    </div>
  );
}
