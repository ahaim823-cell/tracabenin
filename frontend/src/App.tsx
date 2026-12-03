import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { Navigate, Route, Routes } from "react-router-dom";
import { useAuth } from "./auth/ContexteAuth";
import { Accueil } from "./pages/Accueil";
import { Administration } from "./pages/Administration";
import { Alertes } from "./pages/Alertes";
import { AnalyseQualite } from "./pages/AnalyseQualite";
import { Anomalies } from "./pages/Anomalies";
import { Assistant } from "./pages/Assistant";
import { CarteParcelles } from "./pages/CarteParcelles";
import { Certifications } from "./pages/Certifications";
import { DiffusionDetail, Diffusions, Evenements, FilMessages, Forum, Messagerie, SujetForum } from "./pages/Communication";
import { AgentTerrain, Formation, ModuleFormation } from "./pages/Formation";
import { Gouvernance, LitigeDetail, Litiges } from "./pages/Litiges";
import { Pilotage } from "./pages/Pilotage";
import { ImportExport, Jumeau, MesDonnees, TelephoneBasique } from "./pages/Finition";
import { BandeauHorsLigne } from "./composants/HorsLigne";
import { ContratDetail, Contrats } from "./pages/Contrats";
import { EspaceFinanceur, Financement, Prix, SimulateurValeur } from "./pages/Finance";
import { Connexion } from "./pages/Connexion";
import { Dossier } from "./pages/Dossier";
import { Inscription } from "./pages/Inscription";
import { LotDetail } from "./pages/LotDetail";
import { AnnonceDetail, Marche } from "./pages/Marche";
import { Lots } from "./pages/Lots";
import { NouveauLot } from "./pages/NouveauLot";
import { NonConformites } from "./pages/NonConformites";
import { Notifications } from "./pages/Notifications";
import { NouvelleParcelle } from "./pages/NouvelleParcelle";
import { CertificatPublic, DocumentPublic, Passeport } from "./pages/PagesPubliques";
import { ParcelleDetail } from "./pages/ParcelleDetail";
import { Previsions } from "./pages/Previsions";
import { RappelDetail, Rappels } from "./pages/Rappels";
import { SaisieLabo } from "./pages/SaisieLabo";
import { Scan } from "./pages/Scan";
import { Verifier } from "./pages/Verifier";
import { Parcelles } from "./pages/Parcelles";
import { Stocks } from "./pages/Stocks";
import { TableauDeBord } from "./pages/TableauDeBord";
import { TransportDetail } from "./pages/TransportDetail";
import { Transports } from "./pages/Transports";
import { ValidationKyc } from "./pages/ValidationKyc";
import { ValidationLivraisons } from "./pages/ValidationLivraisons";

// Écrans protégés (P1) : chemin → composant (l'accès fin est contrôlé par l'API)
const ECRANS: [string, () => ReactNode][] = [
  ["/parcelles", () => <Parcelles />],
  ["/parcelles/nouvelle", () => <NouvelleParcelle />],
  ["/parcelles/:id", () => <ParcelleDetail />],
  ["/lots", () => <Lots />],
  ["/lots/nouveau", () => <NouveauLot />],
  ["/lots/:code", () => <LotDetail />],
  ["/transports", () => <Transports />],
  ["/transports/:id", () => <TransportDetail />],
  ["/stocks", () => <Stocks />],
  ["/alertes", () => <Alertes />],
  ["/carte", () => <CarteParcelles />],
  ["/dossier", () => <Dossier />],
  ["/validation", () => <ValidationKyc />],
  ["/ia/qualite", () => <AnalyseQualite />],
  ["/ia/anomalies", () => <Anomalies />],
  ["/ia/previsions", () => <Previsions />],
  ["/certifications", () => <Certifications />],
  ["/non-conformites", () => <NonConformites />],
  ["/rappels", () => <Rappels />],
  ["/rappels/:id", () => <RappelDetail />],
  ["/notifications", () => <Notifications />],
  ["/laboratoire", () => <SaisieLabo />],
  ["/marche", () => <Marche />],
  ["/marche/annonces/:id", () => <AnnonceDetail />],
  ["/contrats", () => <Contrats />],
  ["/contrats/:id", () => <ContratDetail />],
  ["/prix", () => <Prix />],
  ["/financement", () => <Financement />],
  ["/financeur", () => <EspaceFinanceur />],
  ["/validation-livraisons", () => <ValidationLivraisons />],
  // P6 Pilotage
  ["/pilotage", () => <Pilotage />],
  ["/messagerie", () => <Messagerie />],
  ["/messagerie/:id", () => <FilMessages />],
  ["/diffusions", () => <Diffusions />],
  ["/diffusions/:id", () => <DiffusionDetail />],
  ["/evenements", () => <Evenements />],
  ["/forum", () => <Forum />],
  ["/forum/:id", () => <SujetForum />],
  ["/formation", () => <Formation />],
  ["/formation/:code", () => <ModuleFormation />],
  ["/agent", () => <AgentTerrain />],
  ["/litiges", () => <Litiges />],
  ["/litiges/:id", () => <LitigeDetail />],
  ["/gouvernance", () => <Gouvernance />],
  // P7 Finition
  ["/telephone", () => <TelephoneBasique />],
  ["/jumeau", () => <Jumeau />],
  ["/import-export", () => <ImportExport />],
  ["/mes-donnees", () => <MesDonnees />],
];

/** Route protégée : redirige vers la connexion si aucune session n'est ouverte. */
function Protege({ children, roles }: { children: ReactNode; roles?: string[] }) {
  const { utilisateur, chargement } = useAuth();
  const { t } = useTranslation();
  if (chargement) return <p className="p-6 text-center">{t("commun.chargement")}</p>;
  if (!utilisateur) return <Navigate to="/connexion" replace />;
  if (roles && !utilisateur.roles.some((r) => roles.includes(r))) return <Navigate to="/tableau" replace />;
  return <>{children}</>;
}

export function App() {
  return (
    <>
      <BandeauHorsLigne />
      <Routes>
      <Route path="/" element={<Accueil />} />
      <Route path="/connexion" element={<Connexion />} />
      <Route path="/inscription" element={<Inscription />} />
      <Route path="/scan/:code" element={<Scan />} />
      <Route path="/verifier" element={<Verifier />} />
      <Route path="/assistant" element={<Assistant />} />
      <Route path="/document/:id" element={<DocumentPublic />} />
      <Route path="/certificat/:id" element={<CertificatPublic />} />
      <Route path="/passeport/:code" element={<Passeport />} />
      <Route path="/simulateur-valeur" element={<SimulateurValeur />} />
      <Route
        path="/tableau"
        element={
          <Protege>
            <TableauDeBord />
          </Protege>
        }
      />
      <Route
        path="/admin"
        element={
          <Protege roles={["admin", "auditeur"]}>
            <Administration />
          </Protege>
        }
      />
      {ECRANS.map(([chemin, ecran]) => (
        <Route key={chemin} path={chemin} element={<Protege>{ecran()}</Protege>} />
      ))}
      <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </>
  );
}
