import { lazy, Suspense, type ComponentType, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { Navigate, Route, Routes } from "react-router-dom";
import { useAuth } from "./auth/ContexteAuth";
import { Accueil } from "./pages/Accueil";
import { BandeauHorsLigne } from "./composants/HorsLigne";
import { Connexion } from "./pages/Connexion";

// Écrans chargés à la demande (découpage du bundle, P7 refonte) : le premier chargement reste sous 300 Ko compressés.
// Le service worker précache tous ces morceaux (precache.json) : l'application reste complète hors ligne.
function paresseux<M>(charger: () => Promise<M>, nom: keyof M) {
  return lazy(() => charger().then((m) => ({ default: m[nom] as unknown as ComponentType })));
}
const Administration = paresseux(() => import("./pages/Administration"), "Administration");
const Alertes = paresseux(() => import("./pages/Alertes"), "Alertes");
const AnalyseQualite = paresseux(() => import("./pages/AnalyseQualite"), "AnalyseQualite");
const Anomalies = paresseux(() => import("./pages/Anomalies"), "Anomalies");
const Assistant = paresseux(() => import("./pages/Assistant"), "Assistant");
const CarteParcelles = paresseux(() => import("./pages/CarteParcelles"), "CarteParcelles");
const Certifications = paresseux(() => import("./pages/Certifications"), "Certifications");
const DiffusionDetail = paresseux(() => import("./pages/Communication"), "DiffusionDetail");
const Diffusions = paresseux(() => import("./pages/Communication"), "Diffusions");
const Evenements = paresseux(() => import("./pages/Communication"), "Evenements");
const FilMessages = paresseux(() => import("./pages/Communication"), "FilMessages");
const Forum = paresseux(() => import("./pages/Communication"), "Forum");
const Messagerie = paresseux(() => import("./pages/Communication"), "Messagerie");
const SujetForum = paresseux(() => import("./pages/Communication"), "SujetForum");
const AgentTerrain = paresseux(() => import("./pages/Formation"), "AgentTerrain");
const Formation = paresseux(() => import("./pages/Formation"), "Formation");
const ModuleFormation = paresseux(() => import("./pages/Formation"), "ModuleFormation");
const Gouvernance = paresseux(() => import("./pages/Litiges"), "Gouvernance");
const LitigeDetail = paresseux(() => import("./pages/Litiges"), "LitigeDetail");
const Litiges = paresseux(() => import("./pages/Litiges"), "Litiges");
const Pilotage = paresseux(() => import("./pages/Pilotage"), "Pilotage");
const ImportExport = paresseux(() => import("./pages/Finition"), "ImportExport");
const Jumeau = paresseux(() => import("./pages/Finition"), "Jumeau");
const MesDonnees = paresseux(() => import("./pages/Finition"), "MesDonnees");
const TelephoneBasique = paresseux(() => import("./pages/Finition"), "TelephoneBasique");
const ContratDetail = paresseux(() => import("./pages/Contrats"), "ContratDetail");
const Contrats = paresseux(() => import("./pages/Contrats"), "Contrats");
const EspaceFinanceur = paresseux(() => import("./pages/Finance"), "EspaceFinanceur");
const Financement = paresseux(() => import("./pages/Finance"), "Financement");
const Prix = paresseux(() => import("./pages/Finance"), "Prix");
const SimulateurValeur = paresseux(() => import("./pages/Finance"), "SimulateurValeur");
const Dossier = paresseux(() => import("./pages/Dossier"), "Dossier");
const Inscription = paresseux(() => import("./pages/Inscription"), "Inscription");
const LotDetail = paresseux(() => import("./pages/LotDetail"), "LotDetail");
const AnnonceDetail = paresseux(() => import("./pages/Marche"), "AnnonceDetail");
const Marche = paresseux(() => import("./pages/Marche"), "Marche");
const Lots = paresseux(() => import("./pages/Lots"), "Lots");
const NouveauLot = paresseux(() => import("./pages/NouveauLot"), "NouveauLot");
const NonConformites = paresseux(() => import("./pages/NonConformites"), "NonConformites");
const Notifications = paresseux(() => import("./pages/Notifications"), "Notifications");
const NouvelleParcelle = paresseux(() => import("./pages/NouvelleParcelle"), "NouvelleParcelle");
const CertificatPublic = paresseux(() => import("./pages/PagesPubliques"), "CertificatPublic");
const DocumentPublic = paresseux(() => import("./pages/PagesPubliques"), "DocumentPublic");
const Passeport = paresseux(() => import("./pages/PagesPubliques"), "Passeport");
const ParcelleDetail = paresseux(() => import("./pages/ParcelleDetail"), "ParcelleDetail");
const Previsions = paresseux(() => import("./pages/Previsions"), "Previsions");
const RappelDetail = paresseux(() => import("./pages/Rappels"), "RappelDetail");
const Rappels = paresseux(() => import("./pages/Rappels"), "Rappels");
const SaisieLabo = paresseux(() => import("./pages/SaisieLabo"), "SaisieLabo");
const Scan = paresseux(() => import("./pages/Scan"), "Scan");
const Verifier = paresseux(() => import("./pages/Verifier"), "Verifier");
const Parcelles = paresseux(() => import("./pages/Parcelles"), "Parcelles");
const Stocks = paresseux(() => import("./pages/Stocks"), "Stocks");
const TableauDeBord = paresseux(() => import("./pages/TableauDeBord"), "TableauDeBord");
const TransportDetail = paresseux(() => import("./pages/TransportDetail"), "TransportDetail");
const Transports = paresseux(() => import("./pages/Transports"), "Transports");
const ValidationKyc = paresseux(() => import("./pages/ValidationKyc"), "ValidationKyc");
const ValidationLivraisons = paresseux(() => import("./pages/ValidationLivraisons"), "ValidationLivraisons");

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

/** Écran de chargement d'un module (squelette, sans texte bloquant). */
function ChargementEcran() {
  const { t } = useTranslation();
  return (
    <div className="mx-auto flex w-full max-w-3xl flex-col gap-4 p-5" role="status">
      <span className="sr-only">{t("commun.chargement")}</span>
      <div aria-hidden="true" className="h-9 w-1/2 rounded-xl bg-encre/8 animate-squelette" />
      <div aria-hidden="true" className="h-40 rounded-3xl bg-encre/6 animate-squelette" />
      <div aria-hidden="true" className="h-24 rounded-3xl bg-encre/6 animate-squelette" />
    </div>
  );
}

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
      <Suspense fallback={<ChargementEcran />}>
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
      </Suspense>
    </>
  );
}
