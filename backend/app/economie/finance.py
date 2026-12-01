"""Financement (§11) : consentements, profil financier, crédits et remboursements, assurance indicielle
[SIMULÉ météo], subventions (programmes de démonstration FICTIFS), tableau de bord du financeur."""

import uuid
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.conformite.notifications import notifier_organisations
from app.core.erreurs import ErreurMetier, interdit
from app.economie import paiements
from app.economie.regles import declenchement_assurance, echeancier, imputer, montant_max_sur_contrat
from app.ia import meteo, scores
from app.modeles import (
    Adhesion,
    Consentement,
    Contrat,
    Credit,
    CultureHistorique,
    Declenchement,
    EcheanceCredit,
    Lot,
    Organisation,
    Paiement,
    Parcelle,
    PoliceAssurance,
    Recolte,
    Subvention,
)

PORTEES = ("score_credit", "donnees_production")
TYPES_CREDIT = ("microcredit", "prefinancement", "sur_contrat")
TAUX_PRIME_ASSURANCE = 0.08  # HYPOTHÈSE de démonstration : prime = 8 % de l'indemnité garantie

# Programmes de subvention de DÉMONSTRATION (fictifs) : critères d'éligibilité vérifiés automatiquement
PROGRAMMES = {
    "INTRANTS-DEMO": {
        "nom": "Appui aux intrants des petits producteurs (programme fictif de démonstration)",
        "montant_fcfa": 75_000,
        "criteres": {"kyc_verifie": True, "superficie_max_ha": 5.0},
    },
    "BIO-DEMO": {
        "nom": "Aide à la conversion biologique (programme fictif de démonstration)",
        "montant_fcfa": 150_000,
        "criteres": {"kyc_verifie": True, "parcelle_bio_ou_conversion": True},
    },
}


# --- Consentements (A11.2) -----------------------------------------------------------------------------------------


def consentement_actif(
    session: Session, producteur_id: uuid.UUID, beneficiaire_id: uuid.UUID, portee: str
) -> bool:
    return (
        session.scalar(
            select(Consentement.id).where(
                Consentement.producteur_org_id == producteur_id,
                Consentement.beneficiaire_org_id == beneficiaire_id,
                Consentement.portee == portee,
                Consentement.retire_le.is_(None),
            )
        )
        is not None
    )


def accorder(
    session: Session, producteur: Organisation, beneficiaire: Organisation, portee: str
) -> Consentement:
    if portee not in PORTEES:
        raise ErreurMetier(422, "portee", f"Portées : {', '.join(PORTEES)}")
    if beneficiaire.type_acteur not in ("banque", "institution"):
        raise ErreurMetier(
            422, "beneficiaire", "Le bénéficiaire doit être un financeur (banque, institution)"
        )
    if consentement_actif(session, producteur.id, beneficiaire.id, portee):
        raise ErreurMetier(409, "deja_accorde", "Consentement déjà actif")
    c = Consentement(producteur_org_id=producteur.id, beneficiaire_org_id=beneficiaire.id, portee=portee)
    session.add(c)
    session.flush()
    notifier_organisations(
        session,
        [beneficiaire.id],
        type_="consentement",
        titre="Nouveau consentement",
        contenu=f"{producteur.nom} vous autorise à consulter : {portee.replace('_', ' ')}.",
        lien="/financeur",
        objet_id=str(c.id),
    )
    return c


def retirer(session: Session, c: Consentement, producteur: Organisation) -> Consentement:
    if c.producteur_org_id != producteur.id:
        raise interdit("Seul le producteur retire son consentement")
    if c.retire_le is not None:
        raise ErreurMetier(409, "deja_retire", "Consentement déjà retiré")
    c.retire_le = datetime.now(UTC)
    session.flush()
    return c


def acces_financeur(
    session: Session, viewer_org_id: uuid.UUID | None, producteur_id: uuid.UUID, portee: str
) -> bool:
    return viewer_org_id is not None and consentement_actif(session, producteur_id, viewer_org_id, portee)


# --- Profil financier (A11.1) --------------------------------------------------------------------------------------


def profil(session: Session, org: Organisation, avec_score: bool) -> dict:
    aujourd_hui = date.today()
    il_y_a_un_an = aujourd_hui - timedelta(days=365)
    parcelles = session.scalars(select(Parcelle).where(Parcelle.organisation_id == org.id)).all()
    ids = [p.id for p in parcelles]
    recolte_12m = (
        session.scalar(
            select(func.coalesce(func.sum(Recolte.quantite_kg), 0.0)).where(
                Recolte.parcelle_id.in_(ids), Recolte.date >= il_y_a_un_an
            )
        )
        if ids
        else 0.0
    )
    campagnes = (
        session.scalar(
            select(func.count(func.distinct(CultureHistorique.campagne))).where(
                CultureHistorique.parcelle_id.in_(ids)
            )
        )
        if ids
        else 0
    )
    ventes = session.scalars(
        select(Contrat).where(
            Contrat.vendeur_org_id == org.id, Contrat.statut.in_(("signe", "en_sequestre", "livre", "paye"))
        )
    ).all()
    revenus_payes = sum(c.montant_fcfa for c in ventes if c.statut == "paye")
    lots = session.scalar(select(func.count()).select_from(Lot).where(Lot.proprietaire_org_id == org.id)) or 0
    adhesion = session.scalar(
        select(func.min(Adhesion.date_debut)).where(Adhesion.producteur_org_id == org.id)
    )
    credits = session.scalars(select(Credit).where(Credit.demandeur_org_id == org.id)).all()
    echeances = (
        session.scalars(
            select(EcheanceCredit).where(EcheanceCredit.credit_id.in_([c.id for c in credits]))
        ).all()
        if credits
        else []
    )
    echues = [e for e in echeances if e.date <= aujourd_hui]
    a_jour = sum(1 for e in echues if e.payee)
    p = {
        "organisation_id": str(org.id),
        "nom": org.nom,
        "commune": org.commune,
        "kyc_verifie": org.kyc_statut == "verifie",
        "anciennete_cooperative_ans": round((aujourd_hui - adhesion).days / 365.25, 1) if adhesion else None,
        "superficie_ha": round(sum(x.superficie_ha for x in parcelles), 2),
        "nb_parcelles": len(parcelles),
        "filieres": sorted({x.filiere for x in parcelles}),
        "campagnes_historisees": campagnes,
        "recolte_12_mois_kg": round(recolte_12m, 1),
        "lots_crees": lots,
        "contrats_de_vente": len(ventes),
        "revenus_payes_fcfa": round(revenus_payes),
        "conformite": scores.conformite(session, org)["valeur"],
        "credits": {
            "nombre": len(credits),
            "encours_fcfa": round(sum(e.montant_fcfa - e.paye_fcfa for e in echeances if not e.payee)),
            "echeances_echues": len(echues),
            "echeances_payees_a_temps": a_jour,
            "en_retard": sum(1 for e in echues if not e.payee),
        },
        "source": "Historique vérifié de la plateforme (parcelles, récoltes, lots chaînés, contrats signés)",
    }
    if avec_score:
        s = scores.credit(session, org)
        p["score_credit"] = {
            "valeur": s["valeur"],
            "demo": True,
            "variables_influentes": s["variables_influentes"][:4],
        }
    return p


# --- Crédits (A11.3, A11.4, A11.6) ---------------------------------------------------------------------------------


def demander_credit(
    session: Session,
    demandeur: Organisation,
    financeur: Organisation,
    *,
    type_: str,
    montant: float,
    duree_mois: int,
    objet: str,
    contrat: Contrat | None,
) -> Credit:
    if type_ not in TYPES_CREDIT:
        raise ErreurMetier(422, "type_credit", f"Types : {', '.join(TYPES_CREDIT)}")
    if financeur.type_acteur != "banque":
        raise ErreurMetier(422, "financeur", "Choisissez une banque ou une institution de microfinance")
    if montant <= 0 or not 1 <= duree_mois <= 60:
        raise ErreurMetier(422, "valeurs", "Montant positif et durée de 1 à 60 mois")
    if type_ == "sur_contrat":
        if (
            contrat is None
            or contrat.vendeur_org_id != demandeur.id
            or contrat.statut not in ("signe", "en_sequestre", "livre")
        ):
            raise ErreurMetier(
                422, "contrat_requis", "Le financement sur contrat exige un contrat de vente signé"
            )
        plafond = montant_max_sur_contrat(contrat.montant_fcfa)
        if montant > plafond:
            raise ErreurMetier(
                422, "plafond", f"Au plus 70 % du contrat : {plafond:,.0f} FCFA".replace(",", " ")
            )
    c = Credit(
        demandeur_org_id=demandeur.id,
        financeur_org_id=financeur.id,
        type=type_,
        contrat_id=contrat.id if contrat else None,
        montant_fcfa=round(montant),
        duree_mois=duree_mois,
        objet=objet,
        statut="demande",
    )
    session.add(c)
    session.flush()
    notifier_organisations(
        session,
        [financeur.id],
        type_="credit",
        titre="Nouvelle demande de crédit",
        contenu=f"{demandeur.nom} demande {c.montant_fcfa:,.0f} FCFA ({type_}) sur {duree_mois} mois.".replace(
            ",", " "
        ),
        lien="/financeur",
        objet_id=str(c.id),
    )
    return c


def decider_credit(
    session: Session,
    c: Credit,
    financeur: Organisation,
    accorde: bool,
    taux_annuel: float | None,
    motif: str | None,
) -> Credit:
    if c.financeur_org_id != financeur.id:
        raise interdit("Seul le financeur sollicité décide")
    if c.statut != "demande":
        raise ErreurMetier(409, "deja_decide", f"Crédit déjà {c.statut}")
    c.decide_le = datetime.now(UTC)
    c.motif = motif
    if not accorde:
        c.statut = "refuse"
    else:
        if taux_annuel is None or not 0 <= taux_annuel <= 0.5:
            raise ErreurMetier(422, "taux", "Taux annuel entre 0 et 50 %")
        c.statut = "accorde"
        c.taux_annuel = taux_annuel
        for ligne in echeancier(c.montant_fcfa, taux_annuel, c.duree_mois, date.today()):
            session.add(
                EcheanceCredit(
                    credit_id=c.id,
                    numero=ligne["numero"],
                    date=ligne["date"],
                    montant_fcfa=ligne["montant"],
                    capital_fcfa=ligne["capital"],
                    interets_fcfa=ligne["interets"],
                )
            )
        # Décaissement par virement [SIMULÉ] : enregistré comme abouti
        paiements.creer(
            session,
            objet_type="decaissement",
            objet_id=c.id,
            canal="virement",
            montant_fcfa=c.montant_fcfa,
            payeur_org_id=financeur.id,
            beneficiaire_org_id=c.demandeur_org_id,
            statut="succes",
        )
    session.flush()
    notifier_organisations(
        session,
        [c.demandeur_org_id],
        type_="credit",
        titre=f"Crédit {'accordé' if accorde else 'refusé'}",
        contenu=(
            f"{financeur.nom} accorde {c.montant_fcfa:,.0f} FCFA à {c.taux_annuel * 100:.1f} % sur {c.duree_mois} mois."
            if accorde
            else f"{financeur.nom} refuse la demande. {motif or ''}"
        ).replace(",", " "),
        lien="/financement",
        objet_id=str(c.id),
    )
    return c


def remboursement_recu(session: Session, credit_id: uuid.UUID, montant: float) -> None:
    c = session.get(Credit, credit_id)
    echeances = session.scalars(select(EcheanceCredit).where(EcheanceCredit.credit_id == c.id)).all()
    par_numero = {e.numero: e for e in echeances}
    mises_a_jour, _reliquat = imputer(
        [{"numero": e.numero, "montant": e.montant_fcfa, "paye": e.paye_fcfa} for e in echeances], montant
    )
    for m in mises_a_jour:
        e = par_numero[m["numero"]]
        e.paye_fcfa, e.payee = m["paye"], m["payee"]
    if all(e.payee for e in echeances):
        c.statut = "rembourse"
    session.flush()


def etat_credit(session: Session, c: Credit) -> dict:
    echeances = session.scalars(
        select(EcheanceCredit).where(EcheanceCredit.credit_id == c.id).order_by(EcheanceCredit.numero)
    ).all()
    aujourd_hui = date.today()
    return {
        "id": str(c.id),
        "type": c.type,
        "demandeur": session.get(Organisation, c.demandeur_org_id).nom,
        "demandeur_org_id": str(c.demandeur_org_id),
        "financeur": session.get(Organisation, c.financeur_org_id).nom,
        "financeur_org_id": str(c.financeur_org_id),
        "montant_fcfa": c.montant_fcfa,
        "duree_mois": c.duree_mois,
        "taux_annuel": c.taux_annuel,
        "objet": c.objet,
        "statut": c.statut,
        "motif": c.motif,
        "contrat_id": str(c.contrat_id) if c.contrat_id else None,
        "cree_le": c.cree_le,
        "restant_du_fcfa": round(sum(e.montant_fcfa - e.paye_fcfa for e in echeances)),
        "en_retard": any(not e.payee and e.date < aujourd_hui for e in echeances),
        "echeances": [
            {
                "numero": e.numero,
                "date": e.date,
                "montant_fcfa": e.montant_fcfa,
                "capital_fcfa": e.capital_fcfa,
                "interets_fcfa": e.interets_fcfa,
                "paye_fcfa": e.paye_fcfa,
                "payee": e.payee,
                "en_retard": not e.payee and e.date < aujourd_hui,
            }
            for e in echeances
        ],
    }


# --- Assurance indicielle (A11.5) ----------------------------------------------------------------------------------


def pluie_cumulee(commune: str, debut: date, fin: date) -> float:
    """Somme des pluies quotidiennes SIMULÉES (module météo) sur la période, bornes incluses."""
    total, d = 0.0, debut
    while d <= fin:
        total += meteo.jour(commune, d)["pluie_mm"]
        d += timedelta(days=1)
    return round(total, 1)


def souscrire(
    session: Session,
    producteur: Organisation,
    *,
    filiere: str,
    commune: str,
    debut: date,
    fin: date,
    seuil_mm: float,
    indemnite: float,
) -> PoliceAssurance:
    if fin <= debut or (fin - debut).days > 366:
        raise ErreurMetier(422, "periode", "Période d'un jour à un an")
    if seuil_mm <= 0 or indemnite <= 0:
        raise ErreurMetier(422, "valeurs", "Seuil et indemnité positifs")
    if commune not in meteo.COMMUNES:
        raise ErreurMetier(422, "commune", "Commune sans données météo")
    p = PoliceAssurance(
        producteur_org_id=producteur.id,
        filiere=filiere,
        commune=commune,
        periode_debut=debut,
        periode_fin=fin,
        seuil_mm=seuil_mm,
        indemnite_fcfa=round(indemnite),
        prime_fcfa=round(indemnite * TAUX_PRIME_ASSURANCE),
        statut="active",
    )
    session.add(p)
    session.flush()
    return p


def evaluer_polices(session: Session, aujourd_hui: date | None = None) -> list[dict]:
    """Polices dont la période est terminée : indemnité versée automatiquement si l'indice est sous le seuil."""
    aujourd_hui = aujourd_hui or date.today()
    resultats = []
    for p in session.scalars(
        select(PoliceAssurance).where(
            PoliceAssurance.statut == "active", PoliceAssurance.periode_fin < aujourd_hui
        )
    ).all():
        cumul = pluie_cumulee(p.commune, p.periode_debut, p.periode_fin)
        if declenchement_assurance(cumul, p.seuil_mm):
            paiement = paiements.creer(
                session,
                objet_type="indemnite",
                objet_id=p.id,
                canal="mtn",
                montant_fcfa=p.indemnite_fcfa,
                payeur_org_id=p.assureur_org_id,
                beneficiaire_org_id=p.producteur_org_id,
                telephone="+22900000000",
                statut="succes",
            )
            session.add(
                Declenchement(
                    police_id=p.id,
                    date=aujourd_hui,
                    valeur_indice=cumul,
                    montant_fcfa=p.indemnite_fcfa,
                    paiement_id=paiement.id,
                )
            )
            p.statut = "declenchee"
            notifier_organisations(
                session,
                [p.producteur_org_id],
                type_="assurance",
                titre="Assurance déclenchée",
                contenu=f"Pluie cumulée {cumul:g} mm < seuil {p.seuil_mm:g} mm à {p.commune} : indemnité de "
                f"{p.indemnite_fcfa:,.0f} FCFA versée (SIMULÉ).".replace(",", " "),
                lien="/financement",
                objet_id=str(p.id),
                sms=True,
            )
        else:
            p.statut = "expiree"
        resultats.append(
            {"police": str(p.id), "pluie_cumulee_mm": cumul, "seuil_mm": p.seuil_mm, "statut": p.statut}
        )
    session.flush()
    return resultats


# --- Subventions (A11.8) -------------------------------------------------------------------------------------------


def eligibilite(session: Session, org: Organisation, programme: str) -> dict:
    criteres = PROGRAMMES[programme]["criteres"]
    parcelles = session.scalars(select(Parcelle).where(Parcelle.organisation_id == org.id)).all()
    resultat = {}
    if criteres.get("kyc_verifie"):
        resultat["kyc_verifie"] = org.kyc_statut == "verifie"
    if "superficie_max_ha" in criteres:
        resultat["superficie_max_ha"] = (
            bool(parcelles) and sum(p.superficie_ha for p in parcelles) <= criteres["superficie_max_ha"]
        )
    if criteres.get("parcelle_bio_ou_conversion"):
        resultat["parcelle_bio_ou_conversion"] = any(p.mode in ("bio", "conversion_bio") for p in parcelles)
    return {"criteres": resultat, "eligible": all(resultat.values())}


def candidater(session: Session, org: Organisation, programme: str) -> Subvention:
    if programme not in PROGRAMMES:
        raise ErreurMetier(422, "programme", "Programme inconnu")
    if session.scalar(
        select(Subvention.id).where(
            Subvention.programme == programme,
            Subvention.beneficiaire_org_id == org.id,
            Subvention.statut.in_(("demandee", "accordee", "versee")),
        )
    ):
        raise ErreurMetier(409, "deja_candidat", "Candidature déjà déposée pour ce programme")
    e = eligibilite(session, org, programme)
    s = Subvention(
        programme=programme,
        beneficiaire_org_id=org.id,
        montant_fcfa=PROGRAMMES[programme]["montant_fcfa"],
        statut="demandee" if e["eligible"] else "refusee",
        criteres=e,
    )
    session.add(s)
    session.flush()
    return s


def decider_subvention(
    session: Session, s: Subvention, accorde: bool, utilisateur, telephone: str | None
) -> Subvention:
    if s.statut != "demandee":
        raise ErreurMetier(409, "deja_decide", f"Subvention {s.statut}")
    s.decide_par = utilisateur.id
    if not accorde:
        s.statut = "refusee"
        session.flush()
        return s
    s.statut = "accordee"
    p = paiements.creer(
        session,
        objet_type="subvention",
        objet_id=s.id,
        canal="mtn" if telephone else "virement",
        montant_fcfa=s.montant_fcfa,
        payeur_org_id=utilisateur.organisation_id,
        beneficiaire_org_id=s.beneficiaire_org_id,
        telephone=telephone,
    )
    paiements.simuler_operateur(session, p.reference, "succes")
    return s


def subvention_versee(session: Session, subvention_id: uuid.UUID) -> None:
    s = session.get(Subvention, subvention_id)
    if s is not None and s.statut == "accordee":
        s.statut = "versee"
        session.flush()


# --- Tableau de bord du financeur (A11.7) ---------------------------------------------------------------------------


def tableau_financeur(session: Session, financeur: Organisation) -> dict:
    consentements = session.scalars(
        select(Consentement).where(
            Consentement.beneficiaire_org_id == financeur.id, Consentement.retire_le.is_(None)
        )
    ).all()
    producteurs: dict[uuid.UUID, set[str]] = {}
    for c in consentements:
        producteurs.setdefault(c.producteur_org_id, set()).add(c.portee)
    portefeuille = []
    for org_id, portees in producteurs.items():
        org = session.get(Organisation, org_id)
        portefeuille.append({**profil(session, org, "score_credit" in portees), "portees": sorted(portees)})
    credits = [
        etat_credit(session, c)
        for c in session.scalars(
            select(Credit).where(Credit.financeur_org_id == financeur.id).order_by(Credit.cree_le.desc())
        ).all()
    ]
    actifs = [c for c in credits if c["statut"] == "accorde"]
    paiements_recus = session.scalar(
        select(func.coalesce(func.sum(Paiement.montant_fcfa), 0.0)).where(
            Paiement.objet_type == "remboursement",
            Paiement.statut == "succes",
            Paiement.beneficiaire_org_id == financeur.id,
        )
    )
    return {
        "financeur": financeur.nom,
        "producteurs_consentants": portefeuille,
        "credits": credits,
        "indicateurs": {
            "demandes_en_attente": sum(1 for c in credits if c["statut"] == "demande"),
            "credits_actifs": len(actifs),
            "encours_fcfa": sum(c["restant_du_fcfa"] for c in actifs),
            "credits_en_retard": sum(1 for c in actifs if c["en_retard"]),
            "rembourse_fcfa": round(paiements_recus),
            "montant_accorde_fcfa": sum(
                c["montant_fcfa"] for c in credits if c["statut"] in ("accorde", "rembourse")
            ),
        },
    }
