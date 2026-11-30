import type { TFunction } from "i18next";
import { ErreurApi } from "../api/client";

/** Traduit une erreur d'API en message compréhensible dans la langue de l'utilisateur. */
export function messageErreur(e: unknown, t: TFunction): string {
  if (e instanceof ErreurApi) {
    const cle = `erreur.${e.code}`;
    const traduit = t(cle);
    return traduit === cle ? e.message : traduit;
  }
  return t("commun.erreur");
}
