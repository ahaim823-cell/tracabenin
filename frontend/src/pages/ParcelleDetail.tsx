import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { useParams } from "react-router-dom";
import { api, apiFormulaire } from "../api/client";
import type { Activite, Parcelle, Recolte } from "../api/types";
import { useDonnees } from "../api/useDonnees";
import { Alerte } from "../composants/Alerte";
import { Bouton } from "../composants/Bouton";
import { Carte } from "../composants/Carte";
import { BoutonDicter } from "../composants/BoutonDicter";
import { Champ, Liste } from "../composants/Champ";
import { estEnLigne } from "../lib/etatReseau";
import { ecrireOuMettreEnFile } from "../lib/horsLigne";
import { messageErreur } from "../composants/messageErreur";
import { NdviParcelle } from "../composants/Ia";
import { EnvironnementParcelleBloc } from "../composants/Conformite";
import { Page } from "../composants/Page";
import { Etat, Pastille, Section, dateCourte, nombre } from "../composants/Ui";
import { COULEUR_FILIERE, anneauGeojson } from "../lib/geo";

const TYPES = ["semis", "entretien", "traitement", "irrigation", "pratique_durable"] as const;
const PRATIQUES = ["compost", "agroforesterie", "rotation", "paillage", "lutte_biologique", "zero_brulis", "haie_vive", "economie_eau"];

interface Photo {
  id: string;
  lat: number | null;
  lon: number | null;
  source_position: string;
  prise_le: string | null;
}

interface Historique {
  id: string;
  campagne: string;
  filiere: string;
  rendement_t_ha: number | null;
}

function aujourdHui() {
  return new Date().toISOString().slice(0, 10);
}

/** Fiche parcelle : contour, mode de culture, calendrier cultural, intrants, récoltes, historique, photos. */
export function ParcelleDetail() {
  const { id } = useParams();
  const { t, i18n } = useTranslation();
  const parcelle = useDonnees<Parcelle>(`/parcelles/${id}`);
  const activites = useDonnees<Activite[]>(`/parcelles/${id}/activites`);
  const recoltes = useDonnees<Recolte[]>(`/parcelles/${id}/recoltes`);
  const historique = useDonnees<Historique[]>(`/parcelles/${id}/historique`);
  const photos = useDonnees<Photo[]>(`/photos?objet_type=parcelle&objet_id=${id}`);
  const [erreur, setErreur] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  // Formulaire d'activité
  const [type, setType] = useState<(typeof TYPES)[number]>("entretien");
  const [date, setDate] = useState(aujourdHui());
  const [volume, setVolume] = useState("");
  const [pratique, setPratique] = useState(PRATIQUES[0]);
  const [produit, setProduit] = useState("");
  const [categorie, setCategorie] = useState("pesticide");
  const [dose, setDose] = useState("");
  const [unite, setUnite] = useState("L/ha");
  const [delai, setDelai] = useState("");
  // Récolte
  const [dateRecolte, setDateRecolte] = useState(aujourdHui());
  const [quantite, setQuantite] = useState("");
  // Historique
  const [campagne, setCampagne] = useState("");
  const [rendement, setRendement] = useState("");

  async function executer(action: () => Promise<unknown>, apres: () => void, succes?: string) {
    setErreur(null);
    setMessage(null);
    try {
      await action();
      apres();
      if (succes) setMessage(succes);
    } catch (e) {
      setErreur(messageErreur(e, t));
    }
  }

  function ajouterActivite(e: FormEvent) {
    e.preventDefault();
    const details: Record<string, unknown> = {};
    if (type === "irrigation") details.volume_m3 = Number(volume);
    if (type === "pratique_durable") details.pratique = pratique;
    const intrants =
      type === "traitement" || (produit && type === "semis")
        ? [{ nom: produit, categorie, dose: Number(dose), unite, delai_avant_recolte_j: delai ? Number(delai) : null }]
        : [];
    void executer(() => api("POST", `/parcelles/${id}/activites`, { type, date, details, intrants }), activites.recharger);
  }

  function declarerRecolte(e: FormEvent) {
    e.preventDefault();
    void executer(
      async () => {
        // Hors ligne (P7) : la récolte part dans la file de synchronisation et sera envoyée à la reconnexion
        // Canal fixé au moment de la saisie (le même corps est rejoué : la clé d'idempotence l'exige)
        const hors = !estEnLigne();
        const r = await ecrireOuMettreEnFile<Recolte>(
          "POST",
          `/parcelles/${id}/recoltes`,
          { date: dateRecolte, quantite_kg: Number(quantite), canal: hors ? "hors_ligne" : "web" },
          t("hors_ligne.libelle_recolte", { kg: quantite, parcelle: p?.nom ?? "" }),
        );
        if (r === null) setMessage(t("hors_ligne.saisie_en_file"));
        else if (r.avertissements.length) setErreur(r.avertissements.join(" "));
      },
      () => {
        recoltes.recharger();
        activites.recharger();
        setQuantite("");
      },
    );
  }

  function changerMode(mode: string, dateConversion: string | null) {
    void executer(() => api("PATCH", `/parcelles/${id}`, { mode, date_conversion: dateConversion }), parcelle.recharger, t("commun.enregistre"));
  }

  function photo(fichier: File) {
    const envoyer = (lat?: number, lon?: number) => {
      const f = new FormData();
      f.append("objet_type", "parcelle");
      f.append("objet_id", String(id));
      if (lat !== undefined && lon !== undefined) {
        f.append("lat", String(lat));
        f.append("lon", String(lon));
      }
      f.append("fichier", fichier);
      void executer(() => apiFormulaire("/photos", f), photos.recharger);
    };
    // Position du navigateur si disponible, sinon le serveur lit l'EXIF de la photo
    if (navigator.geolocation) {
      navigator.geolocation.getCurrentPosition(
        (p) => envoyer(p.coords.latitude, p.coords.longitude),
        () => envoyer(),
        { timeout: 8000 },
      );
    } else envoyer();
  }

  const p = parcelle.donnees;
  return (
    <Page titre={p?.nom ?? t("parcelles.titre")} retour="/parcelles" ecran="parcelle">
      <Etat chargement={parcelle.chargement && !p} erreur={parcelle.erreur}>
        {p && (
          <>
            {p.geojson && (
              <Carte
                libelle={p.nom}
                polygones={[{ id: p.id, anneau: anneauGeojson(p.geojson), couleur: COULEUR_FILIERE[p.filiere] ?? "#0b6b3a" }]}
              />
            )}
            <Section titre={t(`filiere.${p.filiere}`)} icone="feuille">
              <p className="text-2xl font-bold" data-testid="superficie">
                {t("parcelles.ha", { n: nombre(p.superficie_ha, 2) })}
              </p>
              <p className="text-encre/70">
                {p.commune} · {p.varietes.join(", ")} · {p.methode_saisie === "marche" ? t("parcelles.methode_marche") : t("parcelles.methode_polygone")}
              </p>
              <form
                className="mt-3 flex flex-col gap-3"
                onSubmit={(e) => {
                  e.preventDefault();
                  const f = new FormData(e.currentTarget);
                  changerMode(String(f.get("mode")), (f.get("date_conversion") as string) || null);
                }}
              >
                <Liste libelle={t("parcelles.mode_culture")} name="mode" defaultValue={p.mode}>
                  {(["conventionnel", "conversion_bio", "bio"] as const).map((m) => (
                    <option key={m} value={m}>
                      {t(`parcelles.mode.${m}`)}
                    </option>
                  ))}
                </Liste>
                <Champ libelle={t("parcelles.date_conversion")} type="date" name="date_conversion" defaultValue={p.date_conversion ?? ""} />
                <Bouton type="submit" variante="secondaire" icone="coche">
                  {t("parcelles.enregistrer_mode")}
                </Bouton>
              </form>
            </Section>
          </>
        )}
      </Etat>
      {erreur && <Alerte ton="erreur">{erreur}</Alerte>}
      {message && <Alerte ton="succes">{message}</Alerte>}
      {p && <NdviParcelle parcelleId={p.id} />}
      {p && <EnvironnementParcelleBloc parcelleId={p.id} modifiable />}

      <Section titre={t("production.declarer_recolte")} icone="balance" testid="recoltes">
        <form className="flex flex-col gap-3" onSubmit={declarerRecolte}>
          <Champ libelle={t("production.date")} type="date" value={dateRecolte} onChange={(e) => setDateRecolte(e.target.value)} required />
          <Champ libelle={t("production.quantite_kg")} type="number" min="0.1" step="0.1" inputMode="decimal" value={quantite} onChange={(e) => setQuantite(e.target.value)} required />
          <BoutonDicter surQuantite={setQuantite} />
          <Bouton type="submit" icone="ajouter">
            {t("production.declarer_recolte")}
          </Bouton>
        </form>
        <ul className="mt-3 flex flex-col gap-1">
          {recoltes.donnees?.map((r) => (
            <li key={r.id} className="flex justify-between border-b border-encre/10 py-1">
              <span>{dateCourte(r.date, i18n.language)}</span>
              <span className="font-semibold">{t("lots.kg", { n: nombre(r.quantite_kg) })}</span>
              <span className="text-encre/70">{r.rendement_estime !== null && t("production.rendement_estime", { n: nombre(r.rendement_estime, 2) })}</span>
            </li>
          ))}
        </ul>
      </Section>

      <Section titre={t("production.activites")} icone="calendrier">
        <ul className="mb-4 flex flex-col gap-2" data-testid="activites">
          {activites.donnees?.map((a) => (
            <li key={a.id} className="rounded-xl border-2 border-encre/10 p-2">
              <div className="flex items-center justify-between gap-2">
                <span className="font-semibold">{t(`production.types.${a.type}`)}</span>
                <span>{dateCourte(a.date, i18n.language)}</span>
                {a.a_venir && <Pastille teinte="jaune">{t("production.a_venir")}</Pastille>}
              </div>
              {typeof a.details.volume_m3 === "number" && <p>{t("production.volume_m3")} : {a.details.volume_m3}</p>}
              {typeof a.details.pratique === "string" && <p>{t(`production.pratiques.${a.details.pratique}`)}</p>}
              {a.intrants.map((i) => (
                <p key={i.id} className="text-sm">
                  {i.nom} · {i.dose} {i.unite}
                  {i.date_recolte_autorisee && (
                    <span className="block text-alerte">{t("production.recolte_autorisee", { date: dateCourte(i.date_recolte_autorisee, i18n.language) })}</span>
                  )}
                </p>
              ))}
            </li>
          ))}
        </ul>
        <form className="flex flex-col gap-3" onSubmit={ajouterActivite}>
          <Liste libelle={t("production.type")} value={type} onChange={(e) => setType(e.target.value as (typeof TYPES)[number])}>
            {TYPES.map((x) => (
              <option key={x} value={x}>
                {t(`production.types.${x}`)}
              </option>
            ))}
          </Liste>
          <Champ libelle={t("production.date")} type="date" value={date} onChange={(e) => setDate(e.target.value)} required />
          {type === "irrigation" && (
            <Champ libelle={t("production.volume_m3")} type="number" min="0.1" step="0.1" value={volume} onChange={(e) => setVolume(e.target.value)} required />
          )}
          {type === "pratique_durable" && (
            <Liste libelle={t("production.pratique")} value={pratique} onChange={(e) => setPratique(e.target.value)}>
              {PRATIQUES.map((x) => (
                <option key={x} value={x}>
                  {t(`production.pratiques.${x}`)}
                </option>
              ))}
            </Liste>
          )}
          {type === "traitement" && (
            <>
              <Champ libelle={t("production.produit")} value={produit} onChange={(e) => setProduit(e.target.value)} required />
              <Liste libelle={t("production.categorie")} value={categorie} onChange={(e) => setCategorie(e.target.value)}>
                {["pesticide", "engrais", "semence"].map((x) => (
                  <option key={x} value={x}>
                    {t(`production.categories.${x}`)}
                  </option>
                ))}
              </Liste>
              <div className="grid grid-cols-2 gap-2">
                <Champ libelle={t("production.dose")} type="number" min="0.01" step="0.01" value={dose} onChange={(e) => setDose(e.target.value)} required />
                <Champ libelle={t("production.unite")} value={unite} onChange={(e) => setUnite(e.target.value)} required />
              </div>
              {categorie === "pesticide" && (
                <Champ libelle={t("production.delai_recolte")} type="number" min="0" value={delai} onChange={(e) => setDelai(e.target.value)} />
              )}
            </>
          )}
          <Bouton type="submit" variante="secondaire" icone="ajouter">
            {t("production.ajouter_activite")}
          </Bouton>
        </form>
      </Section>

      <Section titre={t("parcelles.historique")} icone="liste">
        <ul className="mb-3">
          {historique.donnees?.map((h) => (
            <li key={h.id} className="flex justify-between border-b border-encre/10 py-1">
              <span>{h.campagne}</span>
              <span>{t(`filiere.${h.filiere}`)}</span>
              <span>{h.rendement_t_ha ?? "—"} t/ha</span>
            </li>
          ))}
        </ul>
        <form
          className="flex flex-col gap-3"
          onSubmit={(e) => {
            e.preventDefault();
            void executer(
              () => api("POST", `/parcelles/${id}/historique`, { campagne, filiere: p?.filiere, rendement_t_ha: rendement ? Number(rendement) : null }),
              () => {
                historique.recharger();
                setCampagne("");
              },
            );
          }}
        >
          <div className="grid grid-cols-2 gap-2">
            <Champ libelle={t("parcelles.campagne")} value={campagne} onChange={(e) => setCampagne(e.target.value)} pattern="\d{4}(-\d{4})?" required />
            <Champ libelle={t("parcelles.rendement")} type="number" step="0.01" min="0" value={rendement} onChange={(e) => setRendement(e.target.value)} />
          </div>
          <Bouton type="submit" variante="secondaire" icone="ajouter">
            {t("parcelles.ajouter")}
          </Bouton>
        </form>
      </Section>

      <Section titre={t("parcelles.photos")} icone="appareil_photo">
        <ul className="mb-3 text-sm">
          {photos.donnees?.map((ph) => (
            <li key={ph.id}>
              {t("parcelles.photo_position", { source: ph.source_position })} {ph.lat !== null && `· ${ph.lat.toFixed(5)}, ${ph.lon?.toFixed(5)}`}
            </li>
          ))}
        </ul>
        <label className="inline-flex min-h-14 w-full cursor-pointer items-center justify-center gap-3 rounded-2xl border-2 border-foret px-5 text-lg font-semibold text-foret">
          {t("parcelles.ajouter_photo")}
          <input type="file" accept="image/*" capture="environment" className="sr-only" onChange={(e) => e.target.files?.[0] && photo(e.target.files[0])} />
        </label>
      </Section>
    </Page>
  );
}
