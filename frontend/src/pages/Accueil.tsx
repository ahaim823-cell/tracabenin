import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router-dom";
import { api } from "../api/client";
import { Bouton } from "../composants/Bouton";
import { BoutonEcouter } from "../composants/BoutonEcouter";
import { ChoixLangue } from "../composants/ChoixLangue";

// Classes écrites en entier : Tailwind ne génère que les classes qu'il trouve littéralement dans le code
const FILIERES = [
  { code: "anacarde", fond: "bg-anacarde" },
  { code: "ananas", fond: "bg-ananas" },
  { code: "soja", fond: "bg-soja" },
  { code: "karite", fond: "bg-karite" },
] as const;

export function Accueil() {
  const { t } = useTranslation();
  const naviguer = useNavigate();
  return (
    <div className="mx-auto flex min-h-dvh w-full max-w-[480px] flex-col gap-6 p-5">
      <ChoixLangue />
      <div className="flex flex-col items-center gap-3 pt-6 text-center">
        <img src="/icone.svg" alt="" width={88} height={88} />
        <h1 className="text-4xl font-extrabold text-foret">{t("app.nom")}</h1>
        <div className="flex items-center gap-2">
          <p className="text-lg">{t("app.slogan")}</p>
          <BoutonEcouter texte={`${t("accueil.titre")}. ${t("app.slogan")}`} />
        </div>
      </div>
      <ul className="grid grid-cols-2 gap-2" aria-label={t("tableau.filieres")}>
        {FILIERES.map((f) => (
          <li key={f.code} className={`rounded-xl px-3 py-3 text-center text-lg font-semibold text-white ${f.fond}`}>
            {t(`filiere.${f.code}`)}
          </li>
        ))}
      </ul>
      <div className="mt-auto flex flex-col gap-3">
        <Bouton icone="bouclier" variante="secondaire" onClick={() => naviguer("/verifier")}>
          {t("accueil.verifier")}
        </Bouton>
        <Bouton icone="graphique" variante="discret" onClick={() => naviguer("/simulateur-valeur")}>
          {t("accueil.simulateur")}
        </Bouton>
        <Bouton
          icone="qr"
          variante="discret"
          onClick={() =>
            api<{ code: string }>("GET", "/public/lot-vedette")
              .then((r) => naviguer(`/scan/${r.code}`))
              .catch(() => undefined)
          }
        >
          {t("accueil.lot_vedette")}
        </Bouton>
        <Bouton icone="bulle" variante="discret" onClick={() => naviguer("/assistant")}>
          {t("accueil.assistant")}
        </Bouton>
        <Bouton icone="entrer" onClick={() => naviguer("/connexion")}>
          {t("accueil.connexion")}
        </Bouton>
        <Bouton icone="ajouter" variante="secondaire" onClick={() => naviguer("/inscription")}>
          {t("accueil.inscription")}
        </Bouton>
      </div>
    </div>
  );
}
