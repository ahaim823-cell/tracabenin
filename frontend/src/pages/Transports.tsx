import { useState } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate, useSearchParams } from "react-router-dom";
import { api } from "../api/client";
import type { Position, Transport } from "../api/types";
import { useDonnees } from "../api/useDonnees";
import { Alerte } from "../composants/Alerte";
import { Bouton } from "../composants/Bouton";
import { Champ, Liste } from "../composants/Champ";
import { messageErreur } from "../composants/messageErreur";
import { Page } from "../composants/Page";
import { Etat, LigneLien, Pastille, Section, dateHeure } from "../composants/Ui";

interface Itineraire {
  code: string;
  nom: string;
  points: Position[];
}

/** Liste des transports et organisation d'un nouveau transport (itinéraire prédéfini). */
export function Transports() {
  const { t, i18n } = useTranslation();
  const naviguer = useNavigate();
  const [parametres] = useSearchParams();
  const transports = useDonnees<Transport[]>("/transports");
  const itineraires = useDonnees<Itineraire[]>("/itineraires");
  const [lot, setLot] = useState(parametres.get("lot") ?? "");
  const [vehicule, setVehicule] = useState("");
  const [chauffeur, setChauffeur] = useState("");
  const [itineraire, setItineraire] = useState("savalou-cotonou");
  const [erreur, setErreur] = useState<string | null>(null);

  async function creer() {
    setErreur(null);
    const choisi = itineraires.donnees?.find((i) => i.code === itineraire);
    const [origine, destination] = (choisi?.nom ?? "").split(" → ");
    try {
      const tr = await api<Transport>("POST", "/transports", {
        lot,
        vehicule,
        chauffeur,
        itineraire_predefini: itineraire,
        origine,
        destination,
      });
      naviguer(`/transports/${tr.id}`);
    } catch (e) {
      setErreur(messageErreur(e, t));
    }
  }

  return (
    <Page titre={t("transports.titre")} retour="/tableau">
      <Section titre={t("transports.nouveau")} icone="camion">
        <form
          className="flex flex-col gap-3"
          onSubmit={(e) => {
            e.preventDefault();
            void creer();
          }}
        >
          <Champ libelle={t("lots.code")} value={lot} onChange={(e) => setLot(e.target.value.trim())} required />
          <Champ libelle={t("transports.vehicule")} value={vehicule} onChange={(e) => setVehicule(e.target.value)} required minLength={2} />
          <Champ libelle={t("transports.chauffeur")} value={chauffeur} onChange={(e) => setChauffeur(e.target.value)} required minLength={2} />
          <Liste libelle={t("transports.itineraire")} value={itineraire} onChange={(e) => setItineraire(e.target.value)}>
            {itineraires.donnees?.map((i) => (
              <option key={i.code} value={i.code}>
                {i.nom}
              </option>
            ))}
          </Liste>
          {erreur && <Alerte ton="erreur">{erreur}</Alerte>}
          <Bouton type="submit" icone="camion">
            {t("transports.nouveau")}
          </Bouton>
        </form>
      </Section>
      <Etat chargement={transports.chargement && !transports.donnees} erreur={transports.erreur}>
        {transports.donnees?.length === 0 && <p>{t("transports.aucun")}</p>}
        <ul className="flex flex-col gap-2">
          {transports.donnees?.map((tr) => (
            <li key={tr.id}>
              <LigneLien vers={`/transports/${tr.id}`}>
                <span className="flex-1">
                  <span className="block font-mono font-semibold">{tr.lot_code}</span>
                  <span className="text-sm text-encre/70">
                    {tr.origine} → {tr.destination} · {tr.depart_le && dateHeure(tr.depart_le, i18n.language)}
                  </span>
                </span>
                <Pastille teinte={tr.statut === "livre" ? "vert" : "jaune"}>{t(`statut.${tr.statut}`)}</Pastille>
              </LigneLien>
            </li>
          ))}
        </ul>
      </Etat>
    </Page>
  );
}
