"""Check-list automatique d'un lot pour un marché (A8.2) : exigences remplies / manquantes, norme par norme."""

import uuid
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.blockchain.service import integrite_locale
from app.conformite import referentiel as ref
from app.conformite.certifications import certifications_valides
from app.ia import teledetection
from app.modeles import (
    ActiviteCulturale,
    Adhesion,
    Alerte,
    AnalyseLabo,
    DocumentExport,
    Intrant,
    Lot,
    Organisation,
    Parcelle,
    Recolte,
)
from app.services import lots as service_lots

MOTS_PESTICIDE_BIO = ("neem", "bacillus", "bio", "savon noir", "huile")


class _Contexte:
    """Données du lot chargées une seule fois pour toutes les exigences."""

    def __init__(self, session: Session, lot: Lot, aujourd_hui: date):
        self.session, self.lot, self.aujourd_hui = session, lot, aujourd_hui
        self.ascendants = service_lots.ascendants(session, lot)
        self.lots_ids = [lot.id] + [a.id for a in self.ascendants]
        self.origines = service_lots.origine_parcellaire(session, lot)
        ids = {uuid.UUID(o["parcelle_id"]) for o in self.origines}
        self.parcelles = session.scalars(select(Parcelle).where(Parcelle.id.in_(ids))).all() if ids else []
        self.producteurs = {p.organisation_id for p in self.parcelles}
        self.debut_campagne = lot.cree_le.date() - timedelta(days=365)
        self._certifs = None

    @property
    def certifications(self):
        if self._certifs is None:
            self._certifs = certifications_valides(self.session, self.lot, self.aujourd_hui)
        return self._certifs

    def intrants(self, categorie: str) -> list[tuple[Intrant, ActiviteCulturale]]:
        if not self.parcelles:
            return []
        return self.session.execute(
            select(Intrant, ActiviteCulturale)
            .join(ActiviteCulturale, Intrant.activite_id == ActiviteCulturale.id)
            .where(
                ActiviteCulturale.parcelle_id.in_([p.id for p in self.parcelles]),
                ActiviteCulturale.date >= self.debut_campagne,
                ActiviteCulturale.date <= self.lot.cree_le.date(),
                Intrant.categorie == categorie,
            )
        ).all()

    def derniere_analyse(self, type_: str) -> AnalyseLabo | None:
        return self.session.scalar(
            select(AnalyseLabo)
            .where(AnalyseLabo.lot_id.in_(self.lots_ids), AnalyseLabo.type == type_)
            .order_by(AnalyseLabo.cree_le.desc())
            .limit(1)
        )


def _analyse(ctx: _Contexte, type_: str) -> tuple[bool, str]:
    a = ctx.derniere_analyse(type_)
    if a is None:
        return False, "Aucune analyse enregistrée"
    simule = " [SIMULÉ]" if a.simule else ""
    texte = f"{a.resultat:g} {a.unite} (limite {a.limite:g}){simule}"
    return a.conforme, ("Conforme : " if a.conforme else "Dépassement : ") + texte


def _evaluer(ctx: _Contexte, code: str) -> tuple[bool, str]:
    s = ctx.session
    if code == "tracabilite_complete":
        if not ctx.origines:
            return False, "Origine parcellaire inconnue"
        if not integrite_locale(s, ctx.lot):
            return False, "Chaîne d'événements altérée"
        return True, f"{len(ctx.parcelles)} parcelle(s) d'origine, chaîne intègre"
    if code == "geolocalisation_parcelles":
        sans = [p.nom for p in ctx.parcelles if p.geom is None]
        if not ctx.parcelles or sans:
            return False, "Parcelles sans polygone : " + ", ".join(sans) if sans else "Aucune parcelle"
        return True, f"{len(ctx.parcelles)} polygone(s)"
    if code == "zero_deforestation":
        statuts = {
            p.nom: teledetection.analyser_parcelle(s, p, alerter=False)["statut_eudr"] for p in ctx.parcelles
        }
        if not statuts:
            return False, "Aucune parcelle"
        mauvais = {n: st for n, st in statuts.items() if st != "conforme"}
        if mauvais:
            return False, "; ".join(f"{n} : {st}" for n, st in mauvais.items()) + " [imagerie SIMULÉE]"
        return True, "NDVI 2020 et actuel cohérents sur toutes les parcelles [imagerie SIMULÉE]"
    if code == "kyc_producteurs":
        orgs = [s.get(Organisation, o) for o in ctx.producteurs]
        non = [o.nom for o in orgs if o.kyc_statut != "verifie"]
        if not orgs or non:
            return False, "Non vérifiés : " + ", ".join(non) if non else "Aucun producteur"
        return True, f"{len(orgs)} producteur(s) vérifié(s)"
    if code == "analyse_residus":
        return _analyse(ctx, "residus_pesticides")
    if code == "analyse_aflatoxines":
        return _analyse(ctx, "aflatoxines")
    if code == "analyse_humidite":
        return _analyse(ctx, "humidite")
    if code == "delai_avant_recolte":
        violations = []
        for intrant, activite in ctx.intrants("pesticide"):
            if not intrant.delai_avant_recolte_j:
                continue
            fin = activite.date + timedelta(days=intrant.delai_avant_recolte_j)
            trop_tot = s.scalar(
                select(Recolte.date).where(
                    Recolte.parcelle_id == activite.parcelle_id,
                    Recolte.date >= activite.date,
                    Recolte.date < fin,
                )
            )
            if trop_tot:
                violations.append(f"{intrant.nom} le {activite.date:%d/%m} puis récolte le {trop_tot:%d/%m}")
        return (not violations), ("; ".join(violations) if violations else "Aucune récolte pendant un délai")
    if code == "chaine_du_froid":
        n = s.scalar(
            select(Alerte.id).where(Alerte.lot_id.in_(ctx.lots_ids), Alerte.type == "froid").limit(1)
        )
        return n is None, ("Rupture de froid enregistrée" if n else "Aucune rupture de froid")
    if code == "registre_intrants":
        sans = [
            p.nom
            for p in ctx.parcelles
            if s.scalar(
                select(ActiviteCulturale.id)
                .where(ActiviteCulturale.parcelle_id == p.id, ActiviteCulturale.date >= ctx.debut_campagne)
                .limit(1)
            )
            is None
        ]
        return (bool(ctx.parcelles) and not sans), (
            "Sans activité saisie : " + ", ".join(sans) if sans else "Activités saisies sur chaque parcelle"
        )
    if code == "parcelles_bio":
        non = [f"{p.nom} ({p.mode})" for p in ctx.parcelles if p.mode != "bio"]
        return (bool(ctx.parcelles) and not non), ("Non bio : " + ", ".join(non) if non else "Toutes en bio")
    if code == "sans_pesticide_chimique":
        chimiques = [
            i.nom
            for i, _ in ctx.intrants("pesticide")
            if not any(m in i.nom.lower() for m in MOTS_PESTICIDE_BIO)
        ]
        return (not chimiques), (
            "Traitements : " + ", ".join(sorted(set(chimiques))) if chimiques else "Aucun"
        )
    if code == "producteurs_organises":
        non = []
        for o in ctx.producteurs:
            adh = s.scalar(
                select(Adhesion.id)
                .where(Adhesion.producteur_org_id == o, Adhesion.date_fin.is_(None))
                .limit(1)
            )
            if adh is None:
                non.append(s.get(Organisation, o).nom)
        return (bool(ctx.producteurs) and not non), (
            "Sans coopérative : " + ", ".join(non) if non else "Tous membres d'une coopérative"
        )
    if code in ref.CERTIFICAT_REQUIS:
        std = ref.CERTIFICAT_REQUIS[code]
        valides = [c for c in ctx.certifications if c.standard == std]
        if not valides:
            return False, "Aucun certificat valide"
        c = valides[0]
        return True, f"{c.numero}, valide jusqu'au {c.expire_le:%d/%m/%Y}"
    raise ValueError(f"exigence inconnue : {code}")


def checklist(session: Session, lot: Lot, marche: str, aujourd_hui: date | None = None) -> dict:
    aujourd_hui = aujourd_hui or date.today()
    ctx = _Contexte(session, lot, aujourd_hui)
    cache: dict[str, tuple[bool, str]] = {}
    normes = []
    manquantes = []
    for code, regle in ref.standards_applicables(lot.filiere, marche):
        std = ref.STANDARDS[code]
        lignes = []
        for ex in regle["exigences"]:
            if ex not in cache:
                cache[ex] = _evaluer(ctx, ex)
            ok, detail = cache[ex]
            lignes.append(
                {
                    "code": ex,
                    "libelle": ref.EXIGENCES[ex],
                    "statut": "rempli" if ok else "manquant",
                    "detail": detail,
                }
            )
            if not ok and regle["obligatoire"]:
                manquantes.append(f"{std['nom']} : {ref.EXIGENCES[ex]}")
        normes.append(
            {
                "code": code,
                "nom": std["nom"],
                "organisme": std["organisme"],
                "obligatoire": regle["obligatoire"],
                "statut": "conforme" if all(x["statut"] == "rempli" for x in lignes) else "non_conforme",
                "exigences": lignes,
            }
        )
    hors_champ = [
        {"code": c, "nom": s["nom"], "raison": "Filière ou marché hors du champ de cette norme"}
        for c, s in ref.STANDARDS.items()
        if c not in {n["code"] for n in normes}
    ]
    generes = {
        d.type: d
        for d in session.scalars(
            select(DocumentExport).where(DocumentExport.lot_id == lot.id).order_by(DocumentExport.cree_le)
        ).all()
    }
    documents = [
        {
            "type": t,
            "libelle": ref.DOCUMENTS[t],
            "genere": t in generes,
            "document_id": str(generes[t].id) if t in generes else None,
        }
        for t in ref.DOCUMENTS_PAR_MARCHE[marche]
    ]
    # Normes obligatoires remplies ; les documents se génèrent à la demande et ne bloquent pas la conformité
    obligatoires = [n for n in normes if n["obligatoire"]]
    return {
        "lot": lot.code,
        "filiere": lot.filiere,
        "marche": marche,
        "marche_libelle": ref.MARCHES[marche],
        "conforme": all(n["statut"] == "conforme" for n in obligatoires),
        "manquantes_obligatoires": manquantes,
        "normes": normes,
        "hors_champ": hors_champ,
        "documents": documents,
        "avertissement": "Check-list simplifiée calculée par la plateforme : elle ne remplace pas l'avis d'un "
        "organisme officiel.",
    }
