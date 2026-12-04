import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router-dom";
import { api, ErreurApi, type Jetons } from "../api/client";
import { useAuth } from "../auth/ContexteAuth";
import { Alerte, BadgeSimule } from "../composants/Alerte";
import { Bouton } from "../composants/Bouton";
import { Champ } from "../composants/Champ";
import { messageErreur } from "../composants/messageErreur";
import { SymboleLogo } from "../composants/Logo";
import { Page } from "../composants/Page";

interface ReponseOtp {
  message: string;
  expire_dans_s: number;
  code_demo: string | null;
  simule: boolean;
}

/** Connexion en deux étapes : numéro de téléphone, puis code OTP reçu par SMS (SIMULÉ en démo). */
export function Connexion() {
  const { t } = useTranslation();
  const { ouvrirSession } = useAuth();
  const naviguer = useNavigate();
  const [telephone, setTelephone] = useState("");
  const [code, setCode] = useState("");
  const [otp, setOtp] = useState<ReponseOtp | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);
  const [envoi, setEnvoi] = useState(false);

  async function demanderCode(e: FormEvent) {
    e.preventDefault();
    setErreur(null);
    setEnvoi(true);
    try {
      setOtp(await api<ReponseOtp>("POST", "/auth/otp/demande", { telephone }));
    } catch (err) {
      setErreur(messageErreur(err, t));
    } finally {
      setEnvoi(false);
    }
  }

  async function verifierCode(e: FormEvent) {
    e.preventDefault();
    setErreur(null);
    setEnvoi(true);
    try {
      const jetons = await api<Jetons>("POST", "/auth/otp/verifie", { telephone, code });
      await ouvrirSession(jetons);
      naviguer("/tableau");
    } catch (err) {
      let message = messageErreur(err, t);
      if (err instanceof ErreurApi && typeof err.details.essais_restants === "number") {
        message += ` ${t("connexion.essais_restants", { n: err.details.essais_restants })}`;
      }
      setErreur(message);
    } finally {
      setEnvoi(false);
    }
  }

  return (
    <Page titre={t("connexion.titre")} retour="/">
      <div className="surface relative overflow-hidden p-5">
        <div aria-hidden="true" className="motif-textile pointer-events-none absolute inset-y-0 right-0 w-1/2 opacity-50 [mask-image:linear-gradient(to_left,black,transparent)]" />
        <div className="relative flex items-center gap-4">
          <SymboleLogo taille={52} />
          <div>
            <p className="titre text-xl text-encre">{t("connexion.bienvenue")}</p>
            <p className="text-encre-doux">{t("connexion.explication")}</p>
          </div>
        </div>
      </div>
      {erreur && <Alerte ton="erreur">{erreur}</Alerte>}
      {!otp ? (
        <form onSubmit={demanderCode} className="flex flex-col gap-5">
          <Champ
            libelle={t("connexion.telephone")}
            aide={t("connexion.aide_telephone")}
            type="tel"
            inputMode="tel"
            autoComplete="tel"
            required
            value={telephone}
            onChange={(e) => setTelephone(e.target.value)}
          />
          <Bouton type="submit" icone="telephone" disabled={envoi || telephone.length < 8}>
            {t("connexion.envoyer_code")}
          </Bouton>
        </form>
      ) : (
        <form onSubmit={verifierCode} className="flex flex-col gap-5">
          {otp.simule && otp.code_demo && (
            <Alerte ton="simule">
              <BadgeSimule texte={t("commun.simule")} /> {t("connexion.code_simule")}{" "}
              <strong data-testid="code-demo" className="text-2xl tracking-widest">
                {otp.code_demo}
              </strong>
            </Alerte>
          )}
          <Champ
            libelle={t("connexion.code")}
            aide={t("connexion.aide_code")}
            inputMode="numeric"
            autoComplete="one-time-code"
            pattern="\d{6}"
            maxLength={6}
            required
            value={code}
            onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))}
          />
          <Bouton type="submit" icone="cle" disabled={envoi || code.length !== 6}>
            {t("connexion.valider")}
          </Bouton>
          <Bouton
            type="button"
            variante="discret"
            onClick={() => {
              setOtp(null);
              setCode("");
            }}
          >
            {t("connexion.changer_numero")}
          </Bouton>
        </form>
      )}
    </Page>
  );
}
