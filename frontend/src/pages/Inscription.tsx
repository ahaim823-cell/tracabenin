import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router-dom";
import { api } from "../api/client";
import { Alerte } from "../composants/Alerte";
import { Bouton } from "../composants/Bouton";
import { Champ, Liste } from "../composants/Champ";
import { messageErreur } from "../composants/messageErreur";
import { Page } from "../composants/Page";

export const TYPES_ACTEUR = [
  "producteur",
  "cooperative",
  "transformateur",
  "transporteur",
  "exportateur",
  "laboratoire",
  "certificateur",
  "acheteur",
  "banque",
  "institution",
] as const;

export function Inscription() {
  const { t, i18n } = useTranslation();
  const naviguer = useNavigate();
  const [form, setForm] = useState({
    telephone: "",
    nom: "",
    type_acteur: "producteur",
    nom_organisation: "",
    commune: "",
  });
  const [erreur, setErreur] = useState<string | null>(null);
  const [succes, setSucces] = useState(false);

  const maj = (champ: keyof typeof form) => (e: { target: { value: string } }) =>
    setForm({ ...form, [champ]: e.target.value });

  async function soumettre(e: FormEvent) {
    e.preventDefault();
    setErreur(null);
    try {
      await api("POST", "/auth/inscription", {
        ...form,
        nom_organisation: form.nom_organisation || null,
        commune: form.commune || null,
        langue: i18n.language,
      });
      setSucces(true);
    } catch (err) {
      setErreur(messageErreur(err, t));
    }
  }

  return (
    <Page titre={t("inscription.titre")} retour="/">
      {erreur && <Alerte ton="erreur">{erreur}</Alerte>}
      {succes ? (
        <>
          <Alerte ton="succes">{t("inscription.succes")}</Alerte>
          <Bouton icone="entrer" onClick={() => naviguer("/connexion")}>
            {t("accueil.connexion")}
          </Bouton>
        </>
      ) : (
        <form onSubmit={soumettre} className="flex flex-col gap-4">
          <Champ libelle={t("inscription.nom")} required minLength={2} value={form.nom} onChange={maj("nom")} />
          <Champ
            libelle={t("connexion.telephone")}
            aide={t("connexion.aide_telephone")}
            type="tel"
            inputMode="tel"
            required
            value={form.telephone}
            onChange={maj("telephone")}
          />
          <Liste libelle={t("inscription.type_acteur")} value={form.type_acteur} onChange={maj("type_acteur")}>
            {TYPES_ACTEUR.map((ty) => (
              <option key={ty} value={ty}>
                {t(`acteur.${ty}`)}
              </option>
            ))}
          </Liste>
          {form.type_acteur !== "producteur" && (
            <Champ
              libelle={t("inscription.organisation")}
              value={form.nom_organisation}
              onChange={maj("nom_organisation")}
            />
          )}
          <Champ libelle={t("inscription.commune")} value={form.commune} onChange={maj("commune")} />
          <Bouton type="submit" icone="ajouter">
            {t("inscription.creer")}
          </Bouton>
        </form>
      )}
    </Page>
  );
}
