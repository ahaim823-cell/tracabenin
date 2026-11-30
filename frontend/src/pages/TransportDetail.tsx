import { useCallback, useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { useParams } from "react-router-dom";
import { api, apiFormulaire } from "../api/client";
import type { TransportDetail as Detail } from "../api/types";
import { useDonnees } from "../api/useDonnees";
import { Alerte, BadgeSimule } from "../composants/Alerte";
import { Bouton } from "../composants/Bouton";
import { Carte, type LigneCarte, type MarqueurCarte } from "../composants/Carte";
import { Champ } from "../composants/Champ";
import { messageErreur } from "../composants/messageErreur";
import { Page } from "../composants/Page";
import { ScanQr } from "../composants/ScanQr";
import { Signature } from "../composants/Signature";
import { Etat, Pastille, Section, dateHeure, nombre } from "../composants/Ui";

/** Suivi d'un transport : itinéraire prévu, trace GPS, capteurs, alertes, simulateur et preuve de livraison. */
export function TransportDetail() {
  const { id } = useParams();
  const { t, i18n } = useTranslation();
  const transport = useDonnees<Detail>(`/transports/${id}`);
  const [deviation, setDeviation] = useState("0");
  const [froid, setFroid] = useState(false);
  const [code, setCode] = useState("");
  const [nom, setNom] = useState("");
  const [signature, setSignature] = useState<string | null>(null);
  const [photo, setPhoto] = useState<File | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);
  const [resume, setResume] = useState<string | null>(null);
  const surCode = useCallback((c: string) => setCode(c), []);

  const d = transport.donnees;
  const lignes = useMemo<LigneCarte[]>(
    () =>
      d
        ? [
            { points: d.itineraire, couleur: "#0b6b3a", pointillee: true },
            { points: d.trace.map((p) => p.position), couleur: "#c8621b" },
          ]
        : [],
    [d],
  );
  const marqueurs = useMemo<MarqueurCarte[]>(
    () =>
      d?.trace
        .filter((p) => p.distance_km > 5)
        .map((p) => ({ position: p.position, couleur: "#b3261e", libelle: `${nombre(p.distance_km)} km` })) ?? [],
    [d],
  );

  async function agir(action: () => Promise<unknown>) {
    setErreur(null);
    try {
      await action();
      transport.recharger();
    } catch (e) {
      setErreur(messageErreur(e, t));
    }
  }

  async function simuler() {
    const r = await api<{ gps: { points: number; distance_max_km: number }; iot: { alertes: string[] } }>(
      "POST",
      `/simulateurs/transports/${id}/trajet`,
      { nb_points: 30, deviation_km: Number(deviation) || 0, rupture_froid: froid },
    );
    setResume(`${t("transports.trace", { n: r.gps.points })} · ${t("transports.distance_max", { n: nombre(r.gps.distance_max_km, 2) })}`);
  }

  async function livrer() {
    let photoId: string | null = null;
    if (photo) {
      const f = new FormData();
      f.append("fichier", photo);
      photoId = (await apiFormulaire<{ id: string }>("/fichiers", f)).id;
    }
    const position = await new Promise<GeolocationPosition | null>((ok) =>
      navigator.geolocation ? navigator.geolocation.getCurrentPosition(ok, () => ok(null), { timeout: 5000 }) : ok(null),
    );
    await api("POST", `/transports/${id}/livraison`, {
      code_scanne: code,
      signature_nom: nom,
      signature_image: signature,
      photo_fichier_id: photoId,
      lat: position?.coords.latitude ?? null,
      lon: position?.coords.longitude ?? null,
    });
  }

  return (
    <Page titre={d?.lot_code ?? t("transports.titre")} retour="/transports">
      <Etat chargement={transport.chargement && !d} erreur={transport.erreur}>
        {d && (
          <>
            <Carte libelle={t("transports.itineraire")} lignes={lignes} marqueurs={marqueurs} hauteur="h-80" />
            <p className="text-sm text-encre/70">
              — — {t("transports.prevu")} · ━ {t("transports.reel")}
            </p>
            <Section titre={`${d.origine ?? ""} → ${d.destination ?? ""}`} icone="camion">
              <p>
                {d.vehicule} · {d.chauffeur}
              </p>
              <Pastille teinte={d.statut === "livre" ? "vert" : "jaune"}>{t(`statut.${d.statut}`)}</Pastille>
              <p className="mt-2" data-testid="nb-points-gps">
                {t("transports.trace", { n: d.trace.length })}
              </p>
              {d.arrivee_le && <p>{t("transports.livre_le", { date: dateHeure(d.arrivee_le, i18n.language) })}</p>}
            </Section>
            {d.alertes.length > 0 && (
              <Section titre={t("alertes.titre")} icone="cloche" testid="alertes-transport">
                <ul className="flex flex-col gap-2">
                  {d.alertes.map((a) => (
                    <li key={a.id}>
                      <Alerte ton="erreur">{a.message}</Alerte>
                    </li>
                  ))}
                </ul>
              </Section>
            )}
            {d.mesures.length > 0 && (
              <Section titre={t("transports.mesures")} icone="liste" action={<BadgeSimule texte={t("commun.simule")} />}>
                <p>
                  {["temperature", "humidite"].map((type) => {
                    const valeurs = d.mesures.filter((m) => m.type === type).map((m) => m.valeur);
                    if (!valeurs.length) return null;
                    return (
                      <span key={type} className="block">
                        {type === "temperature" ? "°C" : "% HR"} : {nombre(Math.min(...valeurs))} – {nombre(Math.max(...valeurs))}
                      </span>
                    );
                  })}
                </p>
              </Section>
            )}
            {d.statut !== "livre" && (
              <>
                <Section titre={t("transports.simuler")} icone="position" action={<BadgeSimule texte={t("commun.simule")} />}>
                  <p className="mb-3 text-sm">{t("transports.simulation_aide")}</p>
                  <Champ libelle={t("transports.deviation_km")} type="number" min="0" max="100" value={deviation} onChange={(e) => setDeviation(e.target.value)} />
                  <label className="my-3 flex min-h-12 items-center gap-3">
                    <input type="checkbox" className="h-7 w-7 accent-foret" checked={froid} onChange={(e) => setFroid(e.target.checked)} />
                    {t("transports.rupture_froid")}
                  </label>
                  <Bouton icone="camion" onClick={() => agir(simuler)}>
                    {t("transports.simuler")}
                  </Bouton>
                  {resume && <p className="mt-2" data-testid="resume-simulation">{resume}</p>}
                </Section>
                <Section titre={t("transports.livrer")} icone="coche">
                  <form
                    className="flex flex-col gap-3"
                    onSubmit={(e) => {
                      e.preventDefault();
                      void agir(livrer);
                    }}
                  >
                    <ScanQr onCode={surCode} />
                    <Champ libelle={t("transports.code_scanne")} value={code} onChange={(e) => setCode(e.target.value)} required />
                    <Champ libelle={t("transports.signature_nom")} value={nom} onChange={(e) => setNom(e.target.value)} required minLength={2} />
                    <Signature onChange={setSignature} />
                    <label className="flex flex-col gap-1 font-semibold">
                      {t("transports.photo_livraison")}
                      <input type="file" accept="image/*" capture="environment" required onChange={(e) => setPhoto(e.target.files?.[0] ?? null)} />
                    </label>
                    <Bouton type="submit" icone="coche">
                      {t("transports.livrer")}
                    </Bouton>
                  </form>
                </Section>
              </>
            )}
          </>
        )}
      </Etat>
      {erreur && <Alerte ton="erreur">{erreur}</Alerte>}
    </Page>
  );
}
