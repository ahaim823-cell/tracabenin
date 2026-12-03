import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import {
  demarrerSynchroAutomatique,
  ecouterFile,
  retirerDeLaFile,
  synchroniser,
  type ResultatSynchro,
  type SaisieEnAttente,
} from "../lib/horsLigne";
import { ecouterReseau, estEnLigne, signalerReseau } from "../lib/etatReseau";
import { Icone } from "./Icone";

/** État du réseau déduit des requêtes réelles (voir lib/etatReseau.ts) ; l'événement « offline » le met à jour aussi. */
export function useEnLigne(): boolean {
  const [enLigne, setEnLigne] = useState(estEnLigne);
  useEffect(() => {
    const arreter = ecouterReseau(setEnLigne);
    const coupure = () => signalerReseau(false);
    window.addEventListener("offline", coupure);
    return () => {
      arreter();
      window.removeEventListener("offline", coupure);
    };
  }, []);
  return enLigne;
}

/**
 * Bandeau global : « Hors ligne », nombre de saisies en attente, bouton « Synchroniser » et détail de la file.
 * La synchronisation part aussi toute seule au retour du réseau.
 */
export function BandeauHorsLigne() {
  const { t } = useTranslation();
  const enLigne = useEnLigne();
  const [file, setFile] = useState<SaisieEnAttente[]>([]);
  const [resultat, setResultat] = useState<ResultatSynchro | null>(null);
  const [ouvert, setOuvert] = useState(false);

  useEffect(() => {
    if (typeof indexedDB === "undefined") return;
    const arreter = ecouterFile(setFile);
    const arreterSynchro = demarrerSynchroAutomatique(setResultat);
    return () => {
      arreter();
      arreterSynchro();
    };
  }, []);

  if (enLigne && file.length === 0 && !resultat) return null;

  const lancer = async () => setResultat(await synchroniser());

  return (
    <div
      role="status"
      data-testid="bandeau-hors-ligne"
      className={`sticky top-0 z-[1000] mx-auto w-full max-w-[480px] px-4 py-2 text-sm ${
        enLigne ? "bg-soleil/60 text-encre" : "bg-encre text-white"
      }`}
    >
      <div className="flex flex-wrap items-center gap-2">
        <Icone nom={enLigne ? "synchro" : "hors_ligne"} taille={20} />
        <span className="flex-1 font-semibold">
          {enLigne ? t("hors_ligne.en_ligne") : t("hors_ligne.hors_ligne")}
          {file.length > 0 && ` · ${t("hors_ligne.en_attente", { n: file.length })}`}
        </span>
        {file.length > 0 && (
          <button type="button" className="min-h-10 rounded-lg px-2 underline" onClick={() => setOuvert(!ouvert)}>
            {t("hors_ligne.detail")}
          </button>
        )}
        {enLigne && file.length > 0 && (
          <button
            type="button"
            onClick={lancer}
            className="min-h-10 rounded-lg bg-foret px-3 font-semibold text-white"
          >
            {t("hors_ligne.synchroniser")}
          </button>
        )}
      </div>
      {resultat && (
        <p data-testid="resultat-synchro" className="mt-1">
          {t("hors_ligne.resultat", { envoyees: resultat.envoyees, rejetees: resultat.rejetees })}{" "}
          <button type="button" className="underline" onClick={() => setResultat(null)}>
            {t("hors_ligne.fermer")}
          </button>
        </p>
      )}
      {ouvert && (
        <ul data-testid="file-attente" className="mt-2 flex flex-col gap-1">
          {file.map((s) => (
            <li key={s.cle} className="rounded bg-white/90 p-2 text-encre">
              {s.libelle}
              {s.erreur && (
                <span className="block text-alerte">
                  {t("hors_ligne.refusee")} : {s.erreur}{" "}
                  <button type="button" className="underline" onClick={() => void retirerDeLaFile(s.cle)}>
                    {t("hors_ligne.abandonner")}
                  </button>
                </span>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
