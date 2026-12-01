"""Règles pures de la valeur économique (P5), testées à la main dans tests/unit/test_economie.py.

Formules documentées dans docs/FORMULES.md, section « Valeur économique (P5) »."""

from dataclasses import dataclass
from datetime import date, datetime

# --- Enchères (A10.5) ------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class OffreSimple:
    auteur: str
    montant: float
    instant: datetime


def gagnant_enchere(offres: list[OffreSimple], prix_reserve: float | None) -> OffreSimple | None:
    """Meilleure offre (montant le plus élevé, puis la plus ancienne) si elle atteint le prix de réserve."""
    if not offres:
        return None
    meilleure = sorted(offres, key=lambda o: (-o.montant, o.instant))[0]
    if prix_reserve is not None and meilleure.montant < prix_reserve:
        return None
    return meilleure


def offre_acceptable(
    montant: float, meilleure_actuelle: float | None, prix_depart: float, pas: float = 1.0
) -> bool:
    """Une nouvelle offre doit dépasser la meilleure offre d'au moins `pas` FCFA/kg (ou atteindre le prix de départ)."""
    if meilleure_actuelle is None:
        return montant >= prix_depart
    return montant >= meilleure_actuelle + pas


# --- Mise en relation (A10.3) -----------------------------------------------------------------------------------

ORDRE_GRADE = {"A": 3, "B": 2, "C": 1}


def score_correspondance(offre: dict, demande: dict) -> tuple[float, dict]:
    """Score dans [0, 1] entre une offre de vente et une demande d'achat, avec le détail des critères.

    Filière différente → 0. Sinon moyenne de 5 critères dans [0, 1] :
    quantité = min(1, q_offre / q_demande) ; prix = 1 si prix_offre ≤ prix_demande, sinon
    max(0, 1 − (prix_offre − prix_demande) / prix_demande × 5) (−20 % de score par 4 % d'écart) ;
    grade = 1 si le grade offert atteint le grade minimal demandé (ou pas d'exigence), sinon 0 ;
    certifications = part des certifications demandées que l'offre possède (1 si aucune) ;
    région = 1 si même département, 0,5 sinon (le transport reste possible).
    """
    if offre["filiere"] != demande["filiere"]:
        return 0.0, {"filiere": 0.0}
    qo, qd = offre["quantite_kg"], demande["quantite_kg"]
    po, pd = offre["prix_fcfa_kg"], demande["prix_fcfa_kg"]
    criteres = {
        "quantite": min(1.0, qo / qd) if qd > 0 else 1.0,
        "prix": 1.0 if po <= pd else max(0.0, 1 - (po - pd) / pd * 5),
        "grade": 1.0
        if not demande.get("grade_min")
        else float(ORDRE_GRADE.get(offre.get("grade") or "", 0) >= ORDRE_GRADE[demande["grade_min"]]),
        "certifications": 1.0
        if not demande.get("certifications")
        else len(set(demande["certifications"]) & set(offre.get("certifications") or []))
        / len(set(demande["certifications"])),
        "region": 1.0
        if offre.get("departement") and offre.get("departement") == demande.get("departement")
        else 0.5,
    }
    return sum(criteres.values()) / len(criteres), criteres


# --- Crédit : échéancier et remboursements (A11.3, A11.6) ------------------------------------------------------


def mensualite(capital: float, taux_annuel: float, duree_mois: int) -> float:
    """Annuité constante : M = P · r / (1 − (1 + r)^(−n)), r = taux annuel / 12 ; si r = 0, M = P / n."""
    if duree_mois <= 0 or capital <= 0:
        raise ValueError("capital et durée doivent être positifs")
    r = taux_annuel / 12
    if r == 0:
        return capital / duree_mois
    return capital * r / (1 - (1 + r) ** (-duree_mois))


def _ajouter_mois(d: date, n: int) -> date:
    mois = d.month - 1 + n
    annee, mois = d.year + mois // 12, mois % 12 + 1
    for jour in (d.day, 30, 29, 28):
        try:
            return date(annee, mois, jour)
        except ValueError:
            continue
    raise ValueError("date impossible")


def echeancier(capital: float, taux_annuel: float, duree_mois: int, debut: date) -> list[dict]:
    """Tableau d'amortissement (FCFA entiers) : intérêts = capital restant × r ; la dernière échéance solde le reste."""
    m = mensualite(capital, taux_annuel, duree_mois)
    r = taux_annuel / 12
    restant = capital
    lignes = []
    for k in range(1, duree_mois + 1):
        interets = round(restant * r)
        # La dernière échéance solde exactement le capital restant (écarts d'arrondi)
        capital_k = round(restant) if k == duree_mois else round(m - interets)
        restant -= capital_k
        lignes.append(
            {
                "numero": k,
                "date": _ajouter_mois(debut, k),
                "capital": capital_k,
                "interets": interets,
                "montant": capital_k + interets,
            }
        )
    return lignes


def imputer(echeances: list[dict], montant: float) -> tuple[list[dict], float]:
    """Impute un remboursement sur les échéances non soldées, de la plus ancienne à la plus récente.

    `echeances` : [{numero, montant, paye}] ; renvoie les échéances mises à jour et le reliquat non imputé."""
    if montant <= 0:
        raise ValueError("montant positif attendu")
    reste = montant
    resultat = []
    for e in sorted(echeances, key=lambda x: x["numero"]):
        e = dict(e)
        du = e["montant"] - e["paye"]
        if reste > 0 and du > 0:
            verse = min(du, reste)
            e["paye"] += verse
            reste -= verse
        e["payee"] = e["paye"] >= e["montant"] - 1e-9
        resultat.append(e)
    return resultat, reste


def montant_max_sur_contrat(montant_contrat: float, part: float = 0.7) -> float:
    """Financement sur contrat (A11.4) : au plus 70 % de la valeur du contrat signé."""
    return montant_contrat * part


# --- Assurance indicielle (A11.5) -------------------------------------------------------------------------------


def declenchement_assurance(cumul_pluie_mm: float, seuil_mm: float) -> bool:
    """L'indemnité est due si la pluie cumulée sur la période reste strictement sous le seuil."""
    return cumul_pluie_mm < seuil_mm


# --- Simulateur de valeur captée (A19.2) ------------------------------------------------------------------------


def valeur_captee(
    quantite_kg: float,
    prix_base_fcfa_kg: float,
    prime_qualite: float,
    prime_certification: float,
    part_intermediaires_sans: float,
    part_intermediaires_avec: float,
    cout_tracabilite_fcfa_kg: float,
) -> dict:
    """Revenu du producteur sans et avec traçabilité, sous des hypothèses affichées.

    Sans : quantité × prix de base × (1 − part prélevée par les intermédiaires).
    Avec : quantité × [prix de base × (1 + prime qualité + prime certification) × (1 − part des intermédiaires
           avec vente directe) − coût de la traçabilité par kg]."""
    sans = quantite_kg * prix_base_fcfa_kg * (1 - part_intermediaires_sans)
    prix_avec = prix_base_fcfa_kg * (1 + prime_qualite + prime_certification) * (1 - part_intermediaires_avec)
    avec = quantite_kg * (prix_avec - cout_tracabilite_fcfa_kg)
    return {
        "revenu_sans": round(sans),
        "revenu_avec": round(avec),
        "gain": round(avec - sans),
        "gain_pct": round((avec - sans) / sans * 100, 1) if sans else None,
        "prix_effectif_sans": round(prix_base_fcfa_kg * (1 - part_intermediaires_sans), 1),
        "prix_effectif_avec": round(prix_avec - cout_tracabilite_fcfa_kg, 1),
    }


# --- Séquestre ---------------------------------------------------------------------------------------------------

WEI_PAR_FCFA = 10**9  # monnaie de test du réseau local : 1 FCFA représenté par 1 gwei


def fcfa_en_wei(montant_fcfa: float) -> int:
    return int(round(montant_fcfa)) * WEI_PAR_FCFA
