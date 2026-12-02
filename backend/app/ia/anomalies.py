"""Détection d'anomalies et de fraudes (A7.c1-c5).

Règles (formules de docs/FORMULES.md) :
- rendement : z = (y − μ_(f,r)) / σ_(f,r) sur l'historique de la filière et du département (≥ 10 observations,
  sinon niveau national), anomalie si |z| > 3 ;
- bilan_matiere : écart < 0 (plus de sorties que d'entrées) ou, pour un lot exporté, |écart − p_f| > τ ;
- itineraire : un point GPS à plus de D km de l'itinéraire prévu ;
- delai, chaine_froid, qr_duplique : reprises des alertes de la chaîne (P1, P2) ;
- doublon_producteur : nom quasi identique ET (même téléphone OU parcelles à moins de 100 m) ;
- doublon_lot : mêmes parcelles d'origine, même quantité (± 1 %), créés à moins de 48 h d'intervalle.
Complément modèle : Isolation Forest (scikit-learn) sur les caractéristiques des lots ; son indice d'atypicité
est affiché à côté du score de risque mais ne crée pas d'anomalie à lui seul (pas de fraude sans règle explicable).
L'analyse est rejouable : une anomalie existante est mise à jour, son statut (confirmée/rejetée) est conservé.
"""

import difflib
import unicodedata
import uuid
from collections import defaultdict
from itertools import combinations

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.securite import dechiffrer, empreinte, normaliser_telephone
from app.formules import rendement as f_rendement
from app.formules.risque import score_risque, score_seuil
from app.modeles import Alerte, Anomalie, Filiere, Lot, Organisation, Parcelle, Score, Utilisateur
from app.services.alertes import valeur_parametre

TYPES = (
    "rendement",
    "bilan_matiere",
    "itineraire",
    "delai",
    "doublon_lot",
    "doublon_producteur",
    "qr_duplique",
    "chaine_froid",
)
MIN_OBSERVATIONS = 10
SEUIL_NOM = 0.85  # similarité de nom (difflib) au-delà de laquelle deux producteurs sont comparés
DISTANCE_DOUBLON_M = 100
ECART_QUANTITE_DOUBLON = 0.01
FENETRE_DOUBLON_H = 48
ALERTES_REPRISES = {"delai": "delai", "froid": "chaine_froid", "contrefacon": "qr_duplique"}
SCORE_ALERTE = {"delai": None, "chaine_froid": 0.7, "qr_duplique": 0.8}


def normaliser_nom(nom: str) -> str:
    """Minuscules sans accents ni ponctuation, mots triés : « Agbo Koffi » = « KOFFI AGBO »."""
    sans_accents = unicodedata.normalize("NFKD", nom).encode("ascii", "ignore").decode()
    mots = "".join(c if c.isalnum() else " " for c in sans_accents.lower()).split()
    mots = [m for m in mots if m not in ("exploitation", "de", "la", "le", "du")]
    return " ".join(sorted(mots))


def similarite_nom(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, normaliser_nom(a), normaliser_nom(b)).ratio()


class Detecteur:
    """Accumule les anomalies d'une analyse, puis les enregistre en une fois."""

    def __init__(self, session: Session):
        self.session = session
        self.trouvees: dict[tuple[str, str, str], dict] = {}

    def ajouter(
        self,
        type_: str,
        objet_type: str,
        objet_id,
        score: float,
        message: str,
        details: dict,
        lot_id=None,
        organisation_id=None,
    ) -> None:
        cle = (type_, objet_type, str(objet_id))
        if cle in self.trouvees and self.trouvees[cle]["score"] >= score:
            return
        self.trouvees[cle] = {
            "score": round(max(0.0, min(1.0, score)), 4),
            "message": message[:500],
            "details": details,
            "lot_id": lot_id,
            "organisation_id": organisation_id,
        }

    # --- Règles --------------------------------------------------------------------------------------

    def rendements(self) -> None:
        historique = self.session.execute(
            text(
                "SELECT ch.filiere, p.departement, ch.rendement_t_ha FROM culture_historique ch "
                "JOIN parcelle p ON p.id = ch.parcelle_id WHERE ch.rendement_t_ha IS NOT NULL"
            )
        ).all()
        par_region: dict[tuple[str, str], list[float]] = defaultdict(list)
        par_filiere: dict[str, list[float]] = defaultdict(list)
        for filiere, departement, y in historique:
            par_region[(filiere, departement)].append(y)
            par_filiere[filiere].append(y)
        recoltes = self.session.execute(
            text(
                "SELECT r.id, r.quantite_kg, p.superficie_ha, p.filiere, p.departement, p.nom, p.organisation_id, "
                "p.id FROM recolte r JOIN parcelle p ON p.id = r.parcelle_id WHERE p.superficie_ha > 0"
            )
        ).all()
        for rid, quantite, superficie, filiere, departement, nom, org_id, _pid in recoltes:
            serie = par_region.get((filiere, departement), [])
            niveau = "departement"
            if len(serie) < MIN_OBSERVATIONS:
                serie, niveau = par_filiere.get(filiere, []), "national"
            if len(serie) < MIN_OBSERVATIONS:
                continue
            mu, sigma = f_rendement.moyenne_ecart_type(serie)
            if sigma <= 0:
                continue
            y = f_rendement.rendement(quantite / 1000, superficie)  # t/ha
            z = f_rendement.score_z(y, mu, sigma)
            if f_rendement.est_anomalie_rendement(z):
                self.ajouter(
                    "rendement",
                    "recolte",
                    rid,
                    score_seuil(z, f_rendement.SEUIL_Z),
                    f"Parcelle {nom} : rendement déclaré {y:.2f} t/ha, z = {z:.1f} "
                    f"(moyenne {mu:.2f} ± {sigma:.2f} t/ha, niveau {niveau})",
                    {"y_t_ha": round(y, 4), "mu": round(mu, 4), "sigma": round(sigma, 4), "z": round(z, 2),
                     "niveau": niveau, "observations": len(serie)},
                    organisation_id=org_id,
                )  # fmt: skip

    def bilans(self) -> None:
        filieres = {f.code: f for f in self.session.scalars(select(Filiere))}
        lignes = self.session.execute(
            text(
                "SELECT l.id, l.code, l.filiere, l.quantite_kg_initiale, l.quantite_kg_courante, l.statut, "
                "l.detenteur_org_id, COALESCE((SELECT sum(x.quantite_kg) FROM lot_lien x WHERE x.parent_id = l.id), 0) "
                "FROM lot l WHERE l.quantite_kg_initiale > 0"
            )
        ).all()
        for lot_id, code, filiere, initiale, courante, statut, detenteur, vers_enfants in lignes:
            f = filieres[filiere]
            sorties = courante + vers_enfants
            ecart = (initiale - sorties) / initiale
            negatif = ecart < -1e-9
            hors_norme = statut == "exporte" and abs(ecart - f.perte_normale_pf) > f.seuil_tau
            if not (negatif or hors_norme):
                continue
            score = score_seuil(ecart - f.perte_normale_pf, f.seuil_tau)
            if negatif:
                score = max(0.6, score)
            self.ajouter(
                "bilan_matiere",
                "lot",
                lot_id,
                score,
                f"Lot {code} : bilan matière {ecart * 100:+.1f} % "
                + ("(plus de sorties que d'entrées)" if negatif else f"(perte normale {f.perte_normale_pf * 100:.0f} %)"),
                {"ecart": round(ecart, 5), "entrees_kg": initiale, "sorties_kg": sorties,
                 "p_f": f.perte_normale_pf, "tau": f.seuil_tau},
                lot_id=lot_id,
                organisation_id=detenteur,
            )  # fmt: skip

    def itineraires(self) -> None:
        d_max = float(valeur_parametre(self.session, "deviation_itineraire_km", 5))
        lignes = self.session.execute(
            text(
                "SELECT t.id, t.vehicule, l.id, l.code, t.transporteur_org_id, max(g.distance_itineraire_km) "
                "FROM transport t JOIN lot l ON l.id = t.lot_id JOIN point_gps g ON g.transport_id = t.id "
                "GROUP BY t.id, l.id HAVING max(g.distance_itineraire_km) > :d"
            ),
            {"d": d_max},
        ).all()
        for tid, vehicule, lot_id, code, transporteur, distance in lignes:
            self.ajouter(
                "itineraire",
                "transport",
                tid,
                score_seuil(distance, d_max),
                f"Lot {code} : le véhicule {vehicule} s'est écarté de {distance:.1f} km de l'itinéraire prévu",
                {"distance_max_km": round(distance, 3), "d_max_km": d_max},
                lot_id=lot_id,
                organisation_id=transporteur,
            )

    def alertes(self) -> None:
        for a in self.session.scalars(select(Alerte).where(Alerte.type.in_(ALERTES_REPRISES))):
            type_ = ALERTES_REPRISES[a.type]
            score = SCORE_ALERTE[type_]
            if type_ == "delai":
                duree, maximum = a.details.get("duree_h"), a.details.get("delai_max_h")
                score = score_seuil(duree, maximum) if duree and maximum else 0.6
            self.ajouter(
                type_,
                a.objet_type or "alerte",
                a.objet_id or a.id,
                score,
                a.message,
                {"alerte_id": str(a.id), **a.details},
                lot_id=a.lot_id,
                organisation_id=a.organisation_id,
            )

    def _telephones(self) -> dict[uuid.UUID, set[str]]:
        telephones: dict[uuid.UUID, set[str]] = defaultdict(set)
        for org_id, h in self.session.execute(
            select(Utilisateur.organisation_id, Utilisateur.telephone_hash).where(
                Utilisateur.organisation_id.is_not(None)
            )
        ):
            telephones[org_id].add(h)
        for org_id, chiffre in self.session.execute(
            select(Organisation.id, Organisation.telephone_chiffre).where(
                Organisation.telephone_chiffre.is_not(None)
            )
        ):
            clair = dechiffrer(chiffre)
            if clair:
                telephones[org_id].add(empreinte(normaliser_telephone(clair)))
        return telephones

    def doublons_producteurs(self) -> None:
        producteurs = self.session.execute(
            select(Organisation.id, Organisation.nom, Organisation.commune).where(
                Organisation.type_acteur == "producteur"
            )
        ).all()
        telephones = self._telephones()
        # Toutes les paires sont comparées (≈ 20 000 pour 200 producteurs : quelques dixièmes de seconde) ;
        # la distance entre parcelles n'est calculée par PostGIS que pour les paires de noms proches.
        normes = {p.id: normaliser_nom(p.nom) for p in producteurs}
        candidats = []
        for a, b in combinations(producteurs, 2):
            sim = difflib.SequenceMatcher(None, normes[a.id], normes[b.id]).ratio()
            if sim >= SEUIL_NOM:
                candidats.append((a, b, sim))
        for a, b, sim in candidats:
            meme_tel = bool(telephones.get(a.id, set()) & telephones.get(b.id, set()))
            distance = self.session.scalar(
                text(
                    "SELECT min(ST_Distance(pa.geom::geography, pb.geom::geography)) FROM parcelle pa, parcelle pb "
                    "WHERE pa.organisation_id = :a AND pb.organisation_id = :b"
                ),
                {"a": a.id, "b": b.id},
            )
            proche = distance is not None and distance <= DISTANCE_DOUBLON_M
            if not (meme_tel or proche):
                continue
            # Le doublon signalé est le compte le plus récent (l'autre est présumé être l'original)
            original, doublon = sorted((a, b), key=self._anciennete)
            score = 0.5 * sim + 0.3 * meme_tel + 0.2 * proche
            self.ajouter(
                "doublon_producteur",
                "organisation",
                doublon.id,
                score,
                f"« {doublon.nom} » ressemble à « {original.nom} » ({sim * 100:.0f} %)"
                + (" : même téléphone" if meme_tel else "")
                + (f" ; parcelles à {distance:.0f} m" if proche else ""),
                {"original_id": str(original.id), "similarite_nom": round(sim, 3), "meme_telephone": meme_tel,
                 "distance_parcelles_m": round(distance, 1) if distance is not None else None},
                organisation_id=doublon.id,
            )  # fmt: skip

    def _cree_le(self, org_id):
        return self.session.scalar(select(Organisation.cree_le).where(Organisation.id == org_id))

    def _anciennete(self, o) -> tuple:
        """Clé de tri : le plus ancien compte est l'original. Correction P6 : comptes créés dans la même transaction
        (seed, import en masse) → même date ; on départage alors par l'activité (plus de lots, puis plus de
        parcelles = original), puis par l'identifiant pour un résultat déterministe. Avant, l'égalité laissait
        l'ordre physique des lignes décider, et l'original pouvait être signalé à la place du doublon."""
        lots = self.session.scalar(select(func.count()).where(Lot.proprietaire_org_id == o.id)) or 0
        parcelles = self.session.scalar(select(func.count()).where(Parcelle.organisation_id == o.id)) or 0
        return (self._cree_le(o.id), -lots, -parcelles, str(o.id))

    def doublons_lots(self) -> None:
        lignes = self.session.execute(
            text(
                # Date de déclaration = premier événement du lot (récolte), et non l'heure d'insertion en base
                "SELECT l.id, l.code, l.quantite_kg_initiale, "
                "(SELECT min(e.horodatage) FROM evenement e WHERE e.lot_id = l.id), l.proprietaire_org_id, "
                "string_agg(lp.parcelle_id::text, ',' ORDER BY lp.parcelle_id) "
                "FROM lot l JOIN lot_parcelle lp ON lp.lot_id = l.id GROUP BY l.id"
            )
        ).all()
        par_origine = defaultdict(list)
        for ligne in lignes:
            par_origine[ligne[5]].append(ligne)
        for groupe in par_origine.values():
            if len(groupe) < 2:
                continue
            groupe.sort(key=lambda x: (x[3], x[1]))
            for a, b in combinations(groupe, 2):
                ecart_q = abs(a[2] - b[2]) / max(a[2], b[2])
                ecart_h = abs((b[3] - a[3]).total_seconds()) / 3600
                if ecart_q <= ECART_QUANTITE_DOUBLON and ecart_h <= FENETRE_DOUBLON_H:
                    self.ajouter(
                        "doublon_lot",
                        "lot",
                        b[0],
                        0.9 - 10 * ecart_q,
                        f"Lot {b[1]} : même origine et même quantité ({b[2]:g} kg) que le lot {a[1]}",
                        {"lot_original": a[1], "ecart_quantite": round(ecart_q, 4), "ecart_heures": round(ecart_h, 1)},
                        lot_id=b[0],
                        organisation_id=b[4],
                    )  # fmt: skip

    # --- Enregistrement --------------------------------------------------------------------------------

    def enregistrer(self) -> dict:
        existantes = {(a.type, a.objet_type, a.objet_id): a for a in self.session.scalars(select(Anomalie))}
        nouvelles = 0
        for (type_, objet_type, objet_id), v in self.trouvees.items():
            a = existantes.get((type_, objet_type, objet_id))
            if a is None:
                a = Anomalie(type=type_, objet_type=objet_type, objet_id=objet_id, statut="ouverte")
                self.session.add(a)
                nouvelles += 1
            a.score, a.message, a.details = v["score"], v["message"], v["details"]
            a.lot_id, a.organisation_id = v["lot_id"], v["organisation_id"]
        # Une anomalie ouverte qui n'est plus détectée (donnée corrigée) disparaît ; une anomalie confirmée ou
        # rejetée par un humain est conservée pour l'audit.
        resolues = 0
        for cle, a in existantes.items():
            if cle not in self.trouvees and a.statut == "ouverte":
                self.session.delete(a)
                resolues += 1
        self.session.flush()
        par_type = defaultdict(int)
        for type_, *_ in self.trouvees:
            par_type[type_] += 1
        return {
            "total": len(self.trouvees),
            "nouvelles": nouvelles,
            "resolues": resolues,
            "par_type": dict(par_type),
        }


def analyser(session: Session) -> dict:
    """Lance toutes les règles, enregistre les anomalies puis recalcule les scores de risque."""
    d = Detecteur(session)
    d.rendements()
    d.bilans()
    d.itineraires()
    d.alertes()
    d.doublons_producteurs()
    d.doublons_lots()
    resume = d.enregistrer()
    resume["risques"] = calculer_risques(session)
    return resume


# --- Isolation Forest et scores de risque ----------------------------------------------------------------


def caracteristiques_lots(session: Session) -> tuple[list, list[list[float]]]:
    """Caractéristiques par lot pour l'Isolation Forest : écart de bilan, déviation max, alertes, rendement."""
    lignes = session.execute(
        text(
            """
            SELECT l.id,
                   (l.quantite_kg_initiale - l.quantite_kg_courante) / NULLIF(l.quantite_kg_initiale, 0),
                   COALESCE((SELECT max(g.distance_itineraire_km) FROM transport t
                             JOIN point_gps g ON g.transport_id = t.id WHERE t.lot_id = l.id), 0),
                   (SELECT count(*) FROM alerte a WHERE a.lot_id = l.id),
                   COALESCE((SELECT max(r.quantite_kg / 1000 / NULLIF(p.superficie_ha, 0))
                             FROM lot_parcelle lp JOIN parcelle p ON p.id = lp.parcelle_id
                             JOIN recolte r ON r.parcelle_id = p.id WHERE lp.lot_id = l.id), 0),
                   l.filiere
            FROM lot l
            """
        )
    ).all()
    # Rendement rapporté à la médiane de la filière : les filières n'ont pas la même échelle (t/ha)
    par_filiere = defaultdict(list)
    for ligne in lignes:
        par_filiere[ligne[5]].append(ligne[4] or 0)
    medianes = {f: sorted(v)[len(v) // 2] or 1 for f, v in par_filiere.items()}
    ids = [ligne[0] for ligne in lignes]
    x = [[float(e or 0), float(d), float(n), float((y or 0) / medianes[f])] for _, e, d, n, y, f in lignes]
    return ids, x


def indices_isolation_forest(session: Session) -> dict[uuid.UUID, float]:
    """Indice d'atypicité dans [0, 1] (1 = très atypique) ; vide s'il y a trop peu de lots."""
    ids, x = caracteristiques_lots(session)
    if len(ids) < 20:
        return {}
    from sklearn.ensemble import IsolationForest

    modele = IsolationForest(n_estimators=200, random_state=2026).fit(x)
    brut = -modele.score_samples(x)  # plus grand = plus atypique
    bas, haut = float(min(brut)), float(max(brut))
    return {i: (float(b) - bas) / (haut - bas) if haut > bas else 0.0 for i, b in zip(ids, brut, strict=True)}


def _enregistrer_score(session: Session, objet_type: str, objet_id, type_: str, valeur: float, details: dict):
    s = session.scalar(
        select(Score).where(
            Score.objet_type == objet_type, Score.objet_id == str(objet_id), Score.type == type_
        )
    )
    if s is None:
        s = Score(objet_type=objet_type, objet_id=str(objet_id), type=type_)
        session.add(s)
    s.valeur, s.details, s.calcule_le = round(valeur, 4), details, func.now()


def calculer_risques(session: Session) -> dict:
    """R = 1 − Π(1 − s_k) sur les anomalies ouvertes ou confirmées (les anomalies rejetées sont ignorées)."""
    anomalies = session.scalars(select(Anomalie).where(Anomalie.statut != "rejetee")).all()
    par_lot, par_org = defaultdict(list), defaultdict(list)
    for a in anomalies:
        if a.lot_id:
            par_lot[a.lot_id].append(a)
        if a.organisation_id:
            par_org[a.organisation_id].append(a)
    indices = indices_isolation_forest(session)
    session.execute(text("DELETE FROM score WHERE type = 'risque'"))
    lots_scores = 0
    for lot_id in set(par_lot) | {i for i, v in indices.items() if v >= 0.5}:
        liste = par_lot.get(lot_id, [])
        r = score_risque([a.score for a in liste])
        _enregistrer_score(
            session, "lot", lot_id, "risque", r,
            {"anomalies": [{"type": a.type, "score": a.score} for a in liste],
             "indice_isolation_forest": round(indices.get(lot_id, 0.0), 4),
             "formule": "R = 1 − Π(1 − s_k)"},
        )  # fmt: skip
        lots_scores += 1
    for org_id, liste in par_org.items():
        r = score_risque([a.score for a in liste])
        _enregistrer_score(
            session, "organisation", org_id, "risque", r,
            {"anomalies": [{"type": a.type, "score": a.score} for a in liste], "formule": "R = 1 − Π(1 − s_k)"},
        )  # fmt: skip
    session.flush()
    return {"lots": lots_scores, "acteurs": len(par_org)}


def risque(session: Session, objet_type: str, objet_id: uuid.UUID) -> dict:
    """Score de risque à la demande (lot ou organisation), avec les anomalies qui le composent."""
    colonne = Anomalie.lot_id if objet_type == "lot" else Anomalie.organisation_id
    liste = session.scalars(select(Anomalie).where(colonne == objet_id, Anomalie.statut != "rejetee")).all()
    return {
        "objet_type": objet_type,
        "objet_id": str(objet_id),
        "valeur": round(score_risque([a.score for a in liste]), 4),
        "formule": "R = 1 − Π(1 − s_k)",
        "anomalies": [
            {"id": str(a.id), "type": a.type, "score": a.score, "message": a.message, "statut": a.statut}
            for a in liste
        ],
    }


def lot_de(session: Session, identifiant: str) -> Lot | None:
    return session.scalar(select(Lot).where(Lot.code == identifiant.upper()))
