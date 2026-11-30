import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { Navigate, Route, Routes } from "react-router-dom";
import { useAuth } from "./auth/ContexteAuth";
import { Accueil } from "./pages/Accueil";
import { Administration } from "./pages/Administration";
import { Connexion } from "./pages/Connexion";
import { Inscription } from "./pages/Inscription";
import { TableauDeBord } from "./pages/TableauDeBord";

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
    <Routes>
      <Route path="/" element={<Accueil />} />
      <Route path="/connexion" element={<Connexion />} />
      <Route path="/inscription" element={<Inscription />} />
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
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
