import { useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useSearchParams } from "react-router-dom";
import { api } from "../api/client";
import { Bouton } from "../composants/Bouton";
import { Champ } from "../composants/Champ";
import { ChoixLangue } from "../composants/ChoixLangue";
import { messageErreur } from "../composants/messageErreur";
import { Page } from "../composants/Page";
import { ScanQr, codeDepuisQr } from "../composants/ScanQr";

interface Express {
  code: string;
  statut: string;
  couleur: "vert" | "orange" | "rouge";
  message: string;
  duree_ms: number;
}

const FEU = { vert: "bg-foret", orange: "bg-soleil", rouge: "bg-alerte" } as const;

/** Vérification express : saisir ou scanner un code → feu vert / orange / rouge en quelques secondes (A19.3). */
export function Verifier() {
  const { t } = useTranslation();
  // « Vérifier la preuve » depuis la page de scan : /verifier?code=… pré-remplit et vérifie aussitôt
  const [params] = useSearchParams();
  const codeInitial = params.get("code") ?? "";
  const [code, setCode] = useState(codeInitial);
  const [resultat, setResultat] = useState<Express | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);

  const verifier = useCallback(
    async (saisi: string) => {
      setErreur(null);
      setResultat(null);
      const propre = codeDepuisQr(saisi) ?? saisi.trim().toUpperCase();
      try {
        setResultat(await api<Express>("GET", `/scan/${encodeURIComponent(propre)}/verification-express`));
      } catch (e) {
        setErreur(messageErreur(e, t));
      }
    },
    [t],
  );
  useEffect(() => {
    if (!codeInitial) return;
    // Lancée hors du rendu (minuterie) : l'état n'est modifié qu'au retour de l'API
    const minuterie = window.setTimeout(() => void verifier(codeInitial), 0);
    return () => window.clearTimeout(minuterie);
  }, [codeInitial, verifier]);

  const surScan = useCallback(
    (c: string) => {
      setCode(c);
      void verifier(c);
    },
    [verifier],
  );

  return (
    <Page titre={t("verifier.titre")} retour="/">
      <ChoixLangue />
      <p>{t("verifier.aide")}</p>
      <form
        className="flex flex-col gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          void verifier(code);
        }}
      >
        <ScanQr onCode={surScan} />
        <Champ libelle={t("lots.code")} value={code} onChange={(e) => setCode(e.target.value)} placeholder="TB-ACJ-2026-…" required />
        <Bouton type="submit" icone="bouclier">
          {t("verifier.verifier")}
        </Bouton>
      </form>
      {erreur && <p role="alert">{erreur}</p>}
      {resultat && (
        <div className="flex flex-col items-center gap-3 text-center" data-testid="feu" data-couleur={resultat.couleur}>
          <div className={`h-32 w-32 rounded-full shadow-lg ${FEU[resultat.couleur]}`} aria-hidden="true" />
          <p className="text-2xl font-extrabold">{t(`scan.statut.${resultat.statut}`)}</p>
          <p>{resultat.message}</p>
          <p className="text-sm text-encre/60">{t("verifier.duree", { n: resultat.duree_ms })}</p>
          {resultat.statut !== "inconnu" && (
            <Link className="font-semibold text-foret underline" to={`/scan/${resultat.code}`}>
              {t("verifier.voir_histoire")}
            </Link>
          )}
        </div>
      )}
    </Page>
  );
}
