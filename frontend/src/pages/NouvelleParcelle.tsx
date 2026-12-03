import { useState } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router-dom";
import { api, ErreurApi } from "../api/client";
import type { Exploitation, FiliereConfig, Parcelle, Position } from "../api/types";
import { useDonnees } from "../api/useDonnees";
import { useAuth } from "../auth/ContexteAuth";
import { Alerte } from "../composants/Alerte";
import { Bouton } from "../composants/Bouton";
import { Carte } from "../composants/Carte";
import { Champ, Liste } from "../composants/Champ";
import { messageErreur } from "../composants/messageErreur";
import { Page } from "../composants/Page";
import { Etat, Section, nombre } from "../composants/Ui";
import { superficieHa } from "../lib/geo";

type Methode = "polygone" | "marche";

interface Verification {
  valide: boolean;
  superficie_ha: number;
  accepte: boolean;
  conflits: { part: number; nom: string }[];
}

/** Création d'une parcelle : contour dessiné sur la carte ou relevé en marchant (GPS du téléphone). */
export function NouvelleParcelle() {
  const { t } = useTranslation();
  const naviguer = useNavigate();
  const { utilisateur } = useAuth();
  const exploitations = useDonnees<Exploitation[]>("/exploitations");
  const filieres = useDonnees<FiliereConfig[]>("/filieres");
  const [methode, setMethode] = useState<Methode>("marche");
  const [points, setPoints] = useState<Position[]>([]);
  const [nom, setNom] = useState("");
  const [filiere, setFiliere] = useState("anacarde");
  const [variete, setVariete] = useState("");
  const [exploitationChoisie, setExploitationChoisie] = useState("");
  const [verification, setVerification] = useState<Verification | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);
  const [envoi, setEnvoi] = useState(false);

  const exploitationId = exploitationChoisie || exploitations.donnees?.[0]?.id || "";
  let apercu: number | null = null;
  try {
    apercu = points.length >= 3 ? superficieHa(points) : null;
  } catch {
    apercu = null;
  }

  function ajouterPoint(p: Position) {
    setPoints((anciens) => [...anciens, p]);
    setVerification(null);
  }

  function relever() {
    if (!navigator.geolocation) {
      setErreur(t("parcelles.gps_indisponible"));
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (pos) => ajouterPoint([pos.coords.latitude, pos.coords.longitude]),
      () => setErreur(t("parcelles.gps_indisponible")),
      { enableHighAccuracy: true, timeout: 15_000 },
    );
  }

  async function creerExploitation() {
    try {
      await api("POST", "/exploitations", { nom: utilisateur?.organisation?.nom ?? "Exploitation", commune: utilisateur?.organisation?.commune });
      exploitations.recharger();
    } catch (e) {
      setErreur(messageErreur(e, t));
    }
  }

  async function verifier() {
    setErreur(null);
    try {
      setVerification(await api<Verification>("POST", "/parcelles/verifier-chevauchement", { points_marche: points }));
    } catch (e) {
      setErreur(messageErreur(e, t));
    }
  }

  async function enregistrer() {
    setErreur(null);
    setEnvoi(true);
    try {
      const p = await api<Parcelle>("POST", "/parcelles", {
        exploitation_id: exploitationId,
        nom,
        filiere,
        varietes: variete ? [variete] : [],
        points_marche: points,
        commune: utilisateur?.organisation?.commune,
      });
      naviguer(`/parcelles/${p.id}`);
    } catch (e) {
      // Le message de chevauchement du serveur est explicite : on l'affiche tel quel
      setErreur(e instanceof ErreurApi && e.code === "chevauchement" ? e.message : messageErreur(e, t));
    } finally {
      setEnvoi(false);
    }
  }

  return (
    <Page titre={t("parcelles.nouvelle")} retour="/parcelles" ecran="nouvelle_parcelle">
      <Etat chargement={exploitations.chargement} erreur={exploitations.erreur}>
        {exploitations.donnees?.length === 0 ? (
          <Bouton icone="ajouter" onClick={creerExploitation}>
            {t("parcelles.nouvelle_exploitation")}
          </Bouton>
        ) : (
          <form
            className="flex flex-col gap-4"
            onSubmit={(e) => {
              e.preventDefault();
              void enregistrer();
            }}
          >
            {(exploitations.donnees?.length ?? 0) > 1 && (
              <Liste libelle={t("parcelles.exploitation")} value={exploitationId} onChange={(e) => setExploitationChoisie(e.target.value)}>
                {exploitations.donnees?.map((x) => (
                  <option key={x.id} value={x.id}>
                    {x.nom}
                  </option>
                ))}
              </Liste>
            )}
            <Champ libelle={t("parcelles.nom")} value={nom} onChange={(e) => setNom(e.target.value)} required minLength={1} />
            <Liste libelle={t("parcelles.filiere")} value={filiere} onChange={(e) => setFiliere(e.target.value)}>
              {(filieres.donnees ?? []).map((f) => (
                <option key={f.code} value={f.code}>
                  {t(`filiere.${f.code}`, { defaultValue: f.nom_i18n.fr })}
                </option>
              ))}
            </Liste>
            <Champ libelle={t("parcelles.variete")} value={variete} onChange={(e) => setVariete(e.target.value)} />

            <Section titre={t("parcelles.superficie")} icone="carte">
              <div className="mb-3 grid grid-cols-2 gap-2" role="radiogroup">
                {(["marche", "polygone"] as Methode[]).map((m) => (
                  <button
                    key={m}
                    type="button"
                    role="radio"
                    aria-checked={methode === m}
                    onClick={() => setMethode(m)}
                    className={`min-h-14 rounded-xl border-2 px-2 font-semibold ${methode === m ? "border-foret bg-foret text-white" : "border-foret/30"}`}
                  >
                    {t(m === "marche" ? "parcelles.methode_marche" : "parcelles.methode_polygone")}
                  </button>
                ))}
              </div>
              {methode === "polygone" && <p className="mb-2 text-encre/80">{t("parcelles.cliquer_carte")}</p>}
              <Carte
                libelle={t("parcelles.superficie")}
                enCours={points}
                onClicCarte={methode === "polygone" ? ajouterPoint : undefined}
              />
              {methode === "marche" && (
                <div className="mt-3">
                  <Bouton type="button" icone="position" variante="secondaire" onClick={relever}>
                    {t("parcelles.ajouter_point")}
                  </Bouton>
                </div>
              )}
              <p className="mt-2" data-testid="nb-points">
                {t("parcelles.points", { n: points.length })}
              </p>
              {apercu !== null && (
                <p className="text-xl font-bold" data-testid="apercu-superficie">
                  {t("parcelles.apercu_superficie", { n: nombre(apercu, 2) })}
                </p>
              )}
              {points.length > 0 && (
                <Bouton type="button" variante="discret" icone="croix" onClick={() => setPoints([])}>
                  {t("parcelles.effacer")}
                </Bouton>
              )}
            </Section>

            {points.length >= 3 && (
              <Bouton type="button" variante="secondaire" icone="coche" onClick={verifier}>
                {t("parcelles.verifier")}
              </Bouton>
            )}
            {verification && (
              <Alerte ton={verification.accepte ? "succes" : "erreur"}>
                {verification.accepte
                  ? t("parcelles.chevauchement_ok")
                  : t("parcelles.chevauchement_ko", {
                      part: Math.round(Math.max(0, ...verification.conflits.map((c) => c.part)) * 100),
                    })}
              </Alerte>
            )}
            {erreur && <Alerte ton="erreur">{erreur}</Alerte>}
            <Bouton type="submit" icone="coche" disabled={envoi || points.length < 3 || !nom}>
              {t("parcelles.enregistrer")}
            </Bouton>
          </form>
        )}
      </Etat>
    </Page>
  );
}
