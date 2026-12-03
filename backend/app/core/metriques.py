"""Métriques Prometheus (SPEC A18.7), au format texte d'exposition 0.0.4, sans dépendance externe.

- tracabenin_http_requetes_total{methode, route, statut} : compteur de requêtes ;
- tracabenin_http_duree_secondes{methode, route} : histogramme des durées (seaux cumulés `le`) ;
- jauges métier lues en base au moment du relevé (lots, ancrages en attente, alertes ouvertes, utilisateurs).

La route est le gabarit (`/api/v1/lots/{identifiant}`) et non l'URL réelle : le nombre de séries reste borné.
Chaque requête est aussi écrite dans les logs JSON (méthode, route, statut, durée).
"""

import logging
import threading
import time
from collections import defaultdict

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

SEAUX = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0)
journal = logging.getLogger("tracabenin.http")


class Registre:
    """Compteurs en mémoire du processus (remis à zéro au redémarrage, comme tout exportateur Prometheus)."""

    def __init__(self) -> None:
        self._verrou = threading.Lock()
        self.requetes: dict[tuple[str, str, str], int] = defaultdict(int)
        self.seaux: dict[tuple[str, str], list[int]] = defaultdict(lambda: [0] * len(SEAUX))
        self.sommes: dict[tuple[str, str], float] = defaultdict(float)
        self.comptes: dict[tuple[str, str], int] = defaultdict(int)

    def observer(self, methode: str, route: str, statut: int, duree: float) -> None:
        with self._verrou:
            self.requetes[(methode, route, str(statut))] += 1
            cle = (methode, route)
            for i, borne in enumerate(SEAUX):
                if duree <= borne:
                    self.seaux[cle][i] += 1
            self.sommes[cle] += duree
            self.comptes[cle] += 1

    def reinitialiser(self) -> None:
        with self._verrou:
            self.requetes.clear()
            self.seaux.clear()
            self.sommes.clear()
            self.comptes.clear()


registre = Registre()


def _echapper(valeur: str) -> str:
    return valeur.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


def _etiquettes(**valeurs: str) -> str:
    return "{" + ",".join(f'{k}="{_echapper(v)}"' for k, v in valeurs.items()) + "}"


def exposer(jauges: dict[str, tuple[str, float]]) -> str:
    """Texte d'exposition : compteurs HTTP + jauges métier {nom: (aide, valeur)}."""
    lignes = [
        "# HELP tracabenin_http_requetes_total Requêtes HTTP traitées",
        "# TYPE tracabenin_http_requetes_total counter",
    ]
    with registre._verrou:
        for (m, r, s), n in sorted(registre.requetes.items()):
            lignes.append(f"tracabenin_http_requetes_total{_etiquettes(methode=m, route=r, statut=s)} {n}")
        lignes += [
            "# HELP tracabenin_http_duree_secondes Durée de traitement des requêtes HTTP",
            "# TYPE tracabenin_http_duree_secondes histogram",
        ]
        for (m, r), compte in sorted(registre.comptes.items()):
            for borne, n in zip(SEAUX, registre.seaux[(m, r)], strict=True):
                lignes.append(
                    f"tracabenin_http_duree_secondes_bucket{_etiquettes(methode=m, route=r, le=str(borne))} {n}"
                )
            lignes.append(
                f"tracabenin_http_duree_secondes_bucket{_etiquettes(methode=m, route=r, le='+Inf')} {compte}"
            )
            lignes.append(
                f"tracabenin_http_duree_secondes_sum{_etiquettes(methode=m, route=r)} {registre.sommes[(m, r)]:.6f}"
            )
            lignes.append(f"tracabenin_http_duree_secondes_count{_etiquettes(methode=m, route=r)} {compte}")
    for nom, (aide, valeur) in jauges.items():
        lignes += [f"# HELP {nom} {aide}", f"# TYPE {nom} gauge", f"{nom} {valeur:g}"]
    return "\n".join(lignes) + "\n"


def _gabarit(request: Request) -> str:
    """Gabarit complet de la route (« /api/v1/lots/{identifiant} »). Pour un routeur inclus avec un préfixe, le
    gabarit connu de la route peut ne pas contenir ce préfixe : on le reprend dans les premiers segments de l'URL
    réelle (les paramètres de route occupent chacun un seul segment)."""
    route = request.scope.get("route")
    gabarit = getattr(route, "path", None)
    if not gabarit:
        return "hors_route"
    reel = [x for x in request.url.path.split("/") if x]
    modele = [x for x in gabarit.split("/") if x]
    if len(reel) > len(modele):
        return "/" + "/".join(reel[: len(reel) - len(modele)] + modele)
    return gabarit


class MiddlewareMetriques(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        debut = time.perf_counter()
        statut = 500
        try:
            reponse = await call_next(request)
            statut = reponse.status_code
            return reponse
        finally:
            duree = time.perf_counter() - debut
            gabarit = _gabarit(request)
            registre.observer(request.method, gabarit, statut, duree)
            if gabarit != "/metriques":
                journal.info(
                    "requete",
                    extra={
                        "http": {
                            "methode": request.method,
                            "route": gabarit,
                            "statut": statut,
                            "duree_ms": round(duree * 1000, 1),
                        }
                    },
                )
