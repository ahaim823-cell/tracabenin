import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { apiFormulaire } from "../api/client";
import type { AnalyseFeuille, AnalyseProduit } from "../api/typesIa";
import { useDonnees } from "../api/useDonnees";
import { Bouton } from "../composants/Bouton";
import { Champ, Liste } from "../composants/Champ";
import { BadgeDemo, Jauge } from "../composants/Ia";
import { Page } from "../composants/Page";
import { Pastille, Section, dateHeure, nombre } from "../composants/Ui";
import { messageErreur } from "../composants/messageErreur";

const FILIERES = ["anacarde", "ananas", "soja", "karite"] as const;
const TEINTE_GRADE = { A: "vert", B: "jaune", C: "rouge" } as const;

interface Historique {
  id: string;
  filiere: string;
  classe: string;
  grade: string;
  demo: boolean;
  date: string;
}

/** Photo d'un échantillon → classe, défauts, humidité, grade A/B/C ; ou photo d'une feuille → maladie (A7.a, A7.d4). */
export function AnalyseQualite() {
  const { t, i18n } = useTranslation();
  const [mode, setMode] = useState<"produit" | "feuille">("produit");
  const [filiere, setFiliere] = useState<(typeof FILIERES)[number]>("anacarde");
  const [photo, setPhoto] = useState<File | null>(null);
  const [lot, setLot] = useState("");
  const [humidite, setHumidite] = useState("");
  const [calibre, setCalibre] = useState("");
  const [brix, setBrix] = useState("");
  const [grasse, setGrasse] = useState("");
  const [envoi, setEnvoi] = useState(false);
  const [erreur, setErreur] = useState<string | null>(null);
  const [produit, setProduit] = useState<AnalyseProduit | null>(null);
  const [feuille, setFeuille] = useState<AnalyseFeuille | null>(null);
  const historique = useDonnees<Historique[]>("/ia/qualite");

  const analyser = async (e: FormEvent) => {
    e.preventDefault();
    if (!photo) return;
    setEnvoi(true);
    setErreur(null);
    setProduit(null);
    setFeuille(null);
    const f = new FormData();
    f.append("photo", photo);
    try {
      if (mode === "feuille") {
        setFeuille(await apiFormulaire<AnalyseFeuille>("/ia/feuilles", f));
      } else {
        f.append("filiere", filiere);
        if (lot.trim()) f.append("lot", lot.trim().toUpperCase());
        for (const [cle, valeur] of [["humidite", humidite], ["calibre", calibre], ["brix", brix], ["matiere_grasse", grasse]]) {
          if (valeur.trim()) f.append(cle, valeur.replace(",", "."));
        }
        setProduit(await apiFormulaire<AnalyseProduit>("/ia/qualite", f));
        historique.recharger();
      }
    } catch (err) {
      setErreur(messageErreur(err, t));
    } finally {
      setEnvoi(false);
    }
  };

  return (
    <Page titre={t("ia.qualite.titre")} retour="/tableau">
      <div className="grid grid-cols-2 gap-2" role="radiogroup">
        {(["produit", "feuille"] as const).map((m) => (
          <Bouton key={m} type="button" variante={mode === m ? "principal" : "secondaire"} aria-pressed={mode === m} onClick={() => setMode(m)}>
            {t(m === "produit" ? "ia.qualite.mode_produit" : "ia.qualite.mode_feuille")}
          </Bouton>
        ))}
      </div>
      <form onSubmit={analyser} className="flex flex-col gap-4 rounded-2xl bg-white p-4 shadow-sm">
        {mode === "produit" && (
          <Liste libelle={t("ia.qualite.filiere")} value={filiere} onChange={(e) => setFiliere(e.target.value as typeof filiere)}>
            {FILIERES.map((f) => (
              <option key={f} value={f}>
                {t(`filiere.${f}`)}
              </option>
            ))}
          </Liste>
        )}
        <div className="flex flex-col gap-1">
          <label htmlFor="photo-ia" className="font-semibold">
            {t(mode === "produit" ? "ia.qualite.photo" : "ia.qualite.photo_feuille")}
          </label>
          <input
            id="photo-ia"
            type="file"
            accept="image/*"
            capture="environment"
            onChange={(e) => setPhoto(e.target.files?.[0] ?? null)}
            className="min-h-14 rounded-xl border-2 border-dashed border-encre/30 p-3"
          />
          {mode === "produit" && <span className="text-sm text-encre/70">{t("ia.qualite.photo_aide")}</span>}
        </div>
        {mode === "produit" && (
          <>
            <Champ libelle={t("ia.qualite.lot")} value={lot} onChange={(e) => setLot(e.target.value)} />
            <Champ libelle={t("ia.qualite.humidite")} inputMode="decimal" value={humidite} onChange={(e) => setHumidite(e.target.value)} />
            {filiere !== "soja" && filiere !== "karite" && (
              <Champ libelle={t("ia.qualite.calibre")} inputMode="decimal" value={calibre} onChange={(e) => setCalibre(e.target.value)} />
            )}
            {filiere === "ananas" && (
              <Champ libelle={t("ia.qualite.brix")} inputMode="decimal" value={brix} onChange={(e) => setBrix(e.target.value)} />
            )}
            {filiere === "karite" && (
              <Champ libelle={t("ia.qualite.matiere_grasse")} inputMode="decimal" value={grasse} onChange={(e) => setGrasse(e.target.value)} />
            )}
          </>
        )}
        <Bouton type="submit" icone="appareil_photo" disabled={!photo || envoi}>
          {envoi ? t("ia.qualite.analyse_en_cours") : t("ia.qualite.analyser")}
        </Bouton>
        {erreur && <p className="text-alerte" role="alert">{erreur}</p>}
      </form>

      {produit && (
        <Section titre={t("ia.qualite.resultat")} icone="etincelle" testid="resultat-qualite" action={produit.demo ? <BadgeDemo /> : undefined}>
          <div className="flex items-center gap-4">
            <span
              data-testid="grade"
              className={`flex h-20 w-20 items-center justify-center rounded-2xl text-5xl font-black ${
                produit.grade === "A" ? "bg-foret text-white" : produit.grade === "B" ? "bg-soleil" : "bg-alerte text-white"
              }`}
            >
              {produit.grade}
            </span>
            <div>
              <p className="text-sm text-encre/60">{t("ia.qualite.classe")}</p>
              <p className="text-lg font-bold" data-testid="classe">
                {produit.classe_libelle}
              </p>
              <Pastille teinte={TEINTE_GRADE[produit.grade]}>
                {t("ia.qualite.grade")} {produit.grade}
              </Pastille>
            </div>
          </div>
          <ul className="mt-3 flex flex-col gap-1">
            {Object.entries(produit.probabilites).slice(0, 4).map(([c, p]) => (
              <li key={c} className="text-sm">
                <div className="flex justify-between">
                  <span>{c}</span>
                  <span>{nombre(p * 100, 0)} %</span>
                </div>
                <Jauge valeur={p} />
              </li>
            ))}
          </ul>
          <p className="mt-3">
            {t("ia.qualite.defauts")} : <b data-testid="defauts">{nombre(produit.mesures.defauts ?? produit.taux_defauts_pct, 1)} %</b>
            {Object.keys(produit.defauts).length > 0 &&
              ` (${Object.entries(produit.defauts)
                .map(([k, v]) => `${k} ${nombre(v, 1)} %`)
                .join(", ")})`}
          </p>
          {produit.mesures.humidite !== undefined && (
            <p>
              {t(produit.humidite_estimee !== null ? "ia.qualite.humidite_estimee" : "ia.qualite.humidite")} :{" "}
              <b>{nombre(produit.mesures.humidite, 1)} %</b>
            </p>
          )}
          {Object.keys(produit.estimations).length > 0 && (
            <div className="mt-2 rounded-xl bg-soleil/15 p-3 text-sm">
              <p className="font-semibold">{t("ia.qualite.estimations")}</p>
              <ul>
                {Object.entries(produit.estimations).map(([k, v]) => (
                  <li key={k}>
                    {k} : {v}
                  </li>
                ))}
              </ul>
            </div>
          )}
          {produit.criteres_manquants.length > 0 && (
            <p className="mt-2 text-sm text-encre/70">
              {t("ia.qualite.manquants")} : {produit.criteres_manquants.join(", ")}
            </p>
          )}
          <p className="mt-2 text-xs text-encre/60">
            {t("ia.qualite.modele")} : {produit.modele_titre} ({produit.modele})
          </p>
        </Section>
      )}

      {feuille && (
        <Section titre={t("ia.qualite.resultat")} icone="feuille" testid="resultat-feuille" action={feuille.demo ? <BadgeDemo /> : undefined}>
          <p className="text-2xl font-bold" data-testid="maladie">
            {feuille.libelle}
          </p>
          <p>
            {t("ia.qualite.confiance")} : {nombre(feuille.confiance * 100, 0)} %
          </p>
          <p className="mt-2">{feuille.conseil}</p>
          <p className="mt-2 text-sm text-encre/70">{feuille.avertissement}</p>
          <p className="mt-2 text-xs text-encre/60">
            {t("ia.qualite.modele")} : {feuille.modele_titre} ({feuille.modele})
          </p>
        </Section>
      )}

      <Section titre={t("ia.qualite.historique")} icone="liste">
        {historique.donnees?.length === 0 && <p>{t("ia.qualite.aucune")}</p>}
        <ul className="flex flex-col gap-2">
          {historique.donnees?.slice(0, 10).map((h) => (
            <li key={h.id} className="flex items-center justify-between gap-2 text-sm">
              <span>
                {t(`filiere.${h.filiere}`)} · {h.classe} {h.demo && <BadgeDemo />}
              </span>
              <span className="flex items-center gap-2">
                <Pastille teinte={TEINTE_GRADE[h.grade as "A" | "B" | "C"] ?? "gris"}>{h.grade}</Pastille>
                {dateHeure(h.date, i18n.language)}
              </span>
            </li>
          ))}
        </ul>
      </Section>
    </Page>
  );
}
