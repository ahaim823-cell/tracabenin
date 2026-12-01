"""Documents d'export PDF (A8.5), certificat PDF, passeport numérique JSON-LD (A8.7) et export EPCIS 2.0.

Les PDF sont des DOCUMENTS DE DÉMONSTRATION, NON OFFICIELS (mention en en-tête, en filigrane et en pied de
page). Chacun porte un QR de vérification ; son empreinte SHA-256 est ancrée sur la blockchain (A6.6)."""

import hashlib
import io
import secrets
import uuid
from datetime import UTC, date, datetime

import qrcode
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.blockchain.service import integrite_locale, mettre_en_file_fichier
from app.conformite import carbone as service_carbone
from app.conformite.certifications import certifications_valides
from app.conformite.checklist import checklist
from app.conformite.referentiel import DOCUMENTS, STANDARDS
from app.core.config import parametres
from app.core.erreurs import ErreurMetier
from app.ia import teledetection
from app.modeles import (
    ActiviteCulturale,
    AnalyseLabo,
    Certification,
    DocumentExport,
    Evenement,
    Fichier,
    Filiere,
    Intrant,
    Lot,
    LotLien,
    Organisation,
    Parcelle,
    PointControle,
    Utilisateur,
)
from app.services import lots as service_lots

# Préfixe des numéros de documents (distinct des numéros de certificats « TB-CERT-… »)
PREFIXES = {
    "certificat_origine": "CO",
    "phytosanitaire": "PHYTO",
    "fiche_tracabilite": "FT",
    "declaration_conformite": "DC",
}
MENTION = "DOCUMENT DE DÉMONSTRATION — NON OFFICIEL — sans valeur juridique"
# Nomenclature du Système harmonisé (SH) des produits exportés
CODES_SH = {
    "anacarde": ("0801.31", "Noix de cajou en coques"),
    "ananas": ("0804.30", "Ananas frais"),
    "soja": ("1201.90", "Fèves de soja"),
    "karite": ("1207.99", "Amandes de karité"),
}


def url_front(chemin: str) -> str:
    return f"{parametres().frontend_url.rstrip('/')}{chemin}"


def _qr(url: str) -> ImageReader:
    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=6, border=2)
    qr.add_data(url)
    qr.make(fit=True)
    tampon = io.BytesIO()
    qr.make_image(fill_color="black", back_color="white").save(tampon, format="PNG")
    tampon.seek(0)
    return ImageReader(tampon)


def pdf(titre: str, numero: str, sections: list[tuple[str, list[str]]], url_verification: str) -> bytes:
    """PDF A4 simple : en-tête, mention non officielle, sections de lignes, QR de vérification, filigrane.

    Compression des pages désactivée : le texte reste lisible dans le fichier (contrôle par les tests)."""
    tampon = io.BytesIO()
    c = canvas.Canvas(tampon, pagesize=A4, pageCompression=0, invariant=1)
    largeur, hauteur = A4
    c.setTitle(f"{titre} {numero}")
    c.setAuthor("TraçaBénin (démonstration)")

    def entete():
        c.saveState()
        c.setFont("Helvetica-Bold", 44)
        c.setFillGray(0.9)
        c.translate(largeur / 2, hauteur / 2)
        c.rotate(35)
        c.drawCentredString(0, 0, "NON OFFICIEL")
        c.restoreState()
        c.setFont("Helvetica-Bold", 9)
        c.setFillColorRGB(0.7, 0.1, 0.1)
        c.drawString(15 * mm, hauteur - 10 * mm, MENTION)
        c.setFillColorRGB(0, 0, 0)
        c.setFont("Helvetica-Bold", 16)
        c.drawString(15 * mm, hauteur - 22 * mm, "République du Bénin — TraçaBénin")
        c.setFont("Helvetica-Bold", 13)
        c.drawString(15 * mm, hauteur - 31 * mm, titre)
        c.setFont("Helvetica", 9)
        c.drawString(
            15 * mm, hauteur - 38 * mm, f"N° {numero} — émis le {datetime.now(UTC):%d/%m/%Y %H:%M} UTC"
        )
        c.drawImage(_qr(url_verification), largeur - 45 * mm, hauteur - 47 * mm, 32 * mm, 32 * mm)

    def pied():
        c.setFont("Helvetica-Oblique", 7)
        c.drawString(15 * mm, 12 * mm, MENTION)
        c.drawString(
            15 * mm, 8 * mm, f"Vérification : {url_verification} (empreinte SHA-256 ancrée sur la blockchain)"
        )

    entete()
    y = hauteur - 55 * mm
    for titre_section, lignes in sections:
        if y < 40 * mm:
            pied()
            c.showPage()
            entete()
            y = hauteur - 55 * mm
        c.setFont("Helvetica-Bold", 11)
        c.drawString(15 * mm, y, titre_section)
        y -= 6 * mm
        c.setFont("Helvetica", 9)
        for ligne in lignes:
            for morceau in [ligne[i : i + 110] for i in range(0, max(len(ligne), 1), 110)]:
                if y < 25 * mm:
                    pied()
                    c.showPage()
                    entete()
                    y = hauteur - 55 * mm
                    c.setFont("Helvetica", 9)
                c.drawString(18 * mm, y, morceau)
                y -= 4.6 * mm
        y -= 3 * mm
    pied()
    c.showPage()
    c.save()
    return tampon.getvalue()


# --- Données communes ---------------------------------------------------------------------------------------


def _parcelles(session: Session, lot: Lot) -> list[Parcelle]:
    ids = {uuid.UUID(o["parcelle_id"]) for o in service_lots.origine_parcellaire(session, lot)}
    return session.scalars(select(Parcelle).where(Parcelle.id.in_(ids))).all() if ids else []


def _evenements(session: Session, lot: Lot) -> list[Evenement]:
    return session.scalars(
        select(Evenement).where(Evenement.lot_id == lot.id).order_by(Evenement.sequence)
    ).all()


def _export(session: Session, lot: Lot) -> dict:
    e = session.scalar(
        select(Evenement)
        .where(Evenement.lot_id == lot.id, Evenement.type == "export")
        .order_by(Evenement.sequence)
    )
    return (e.donnees or {}) if e else {}


def _produit(session: Session, lot: Lot) -> list[str]:
    sh, libelle = CODES_SH[lot.filiere]
    filiere = session.get(Filiere, lot.filiere)
    return [
        f"Lot : {lot.code} — filière {filiere.nom_i18n.get('fr', lot.filiere)}",
        f"Produit : {libelle} (code SH {sh}) — grade {lot.grade or 'non attribué'}",
        f"Quantité : {lot.quantite_kg_courante:,.1f} kg (initiale {lot.quantite_kg_initiale:,.1f} kg)".replace(
            ",", " "
        ),
        f"Empreinte courante de la chaîne d'événements H_n : {lot.hash_courant}",
    ]


def _sections(session: Session, lot: Lot, type_: str) -> list[tuple[str, list[str]]]:
    proprietaire = session.get(Organisation, lot.proprietaire_org_id)
    parcelles = _parcelles(session, lot)
    producteurs = {session.get(Organisation, p.organisation_id).nom for p in parcelles}
    export = _export(session, lot)
    communes = sorted({p.commune for p in parcelles if p.commune})
    origine = [
        "Pays d'origine : Bénin (BJ)",
        f"Communes de production : {', '.join(communes) or '—'}",
        f"Producteurs : {', '.join(sorted(producteurs)) or '—'}",
        f"Parcelles : {len(parcelles)} ({sum(p.superficie_ha for p in parcelles):.2f} ha)",
    ]
    expedition = [
        f"Exportateur : {proprietaire.nom} ({proprietaire.commune or '—'})",
        f"Destination : {export.get('destination', 'non renseignée')}",
        f"Navire : {export.get('navire', '—')}",
    ]
    if type_ == "certificat_origine":
        return [
            ("Produit", _produit(session, lot)),
            ("Origine", origine),
            ("Expédition", expedition),
            (
                "Déclaration",
                [
                    "Les marchandises ci-dessus sont entièrement obtenues au Bénin (origine vérifiée par la chaîne",
                    "d'événements de la plateforme, chacun horodaté et ancré sur la blockchain).",
                ],
            ),
        ]
    if type_ == "phytosanitaire":
        traitements = session.execute(
            select(Intrant, ActiviteCulturale)
            .join(ActiviteCulturale, Intrant.activite_id == ActiviteCulturale.id)
            .where(
                ActiviteCulturale.parcelle_id.in_([p.id for p in parcelles]), Intrant.categorie == "pesticide"
            )
        ).all()
        analyses = session.scalars(select(AnalyseLabo).where(AnalyseLabo.lot_id == lot.id)).all()
        inspections = [e for e in _evenements(session, lot) if e.type == "inspection"]
        return [
            ("Produit", _produit(session, lot)),
            ("Origine", origine),
            (
                "Traitements déclarés sur les parcelles",
                [f"{a.date:%d/%m/%Y} : {i.nom}, {i.dose:g} {i.unite}" for i, a in traitements] or ["Aucun"],
            ),
            (
                "Analyses de laboratoire",
                [
                    f"{a.type} : {a.resultat:g} {a.unite} (limite {a.limite:g}) — "
                    f"{'conforme' if a.conforme else 'NON CONFORME'}{' [SIMULÉ]' if a.simule else ''}"
                    for a in analyses
                ]
                or ["Aucune"],
            ),
            (
                "Inspections",
                [
                    f"{e.horodatage:%d/%m/%Y} : {', '.join(f'{k} {v}' for k, v in e.donnees.items())}"
                    for e in inspections
                ]
                or ["Aucune"],
            ),
            (
                "Déclaration (démonstration)",
                [
                    "Les produits décrits ont été inspectés selon les procédures appropriées et sont considérés comme",
                    "exempts d'organismes de quarantaine. Seul le service phytosanitaire officiel peut délivrer ce certificat.",
                ],
            ),
        ]
    if type_ == "fiche_tracabilite":
        lignes = []
        for e in _evenements(session, lot):
            acteur = session.get(Organisation, e.acteur_org_id)
            pc = session.get(PointControle, e.point_controle_id) if e.point_controle_id else None
            lignes.append(
                f"{e.sequence}. {e.horodatage:%d/%m/%Y %H:%M} — {e.type} — {acteur.nom}"
                + (f" — {pc.nom}" if pc else "")
                + (f" — sortie {e.quantite_sortie_kg:g} kg" if e.quantite_sortie_kg is not None else "")
                + (" — ancré" if e.ancre else "")
            )
        parents = session.scalars(select(LotLien).where(LotLien.enfant_id == lot.id)).all()
        return [
            ("Produit", _produit(session, lot)),
            (
                "Origine",
                origine + [f"{p.nom} — {p.commune} — {p.superficie_ha:.2f} ha — {p.mode}" for p in parcelles],
            ),
            (
                "Généalogie",
                [
                    f"Issu de {session.get(Lot, x.parent_id).code} ({x.type}, {x.quantite_kg:g} kg)"
                    for x in parents
                ]
                or ["Lot d'origine (aucun lot parent)"],
            ),
            ("Parcours (événements chaînés H_n = SHA-256(JSON canonique ‖ H_(n−1)))", lignes),
            (
                "Intégrité",
                ["Chaîne recalculée : " + ("intègre" if integrite_locale(session, lot) else "ALTÉRÉE")],
            ),
        ]
    if type_ == "declaration_conformite":
        cl = checklist(session, lot, "UE")
        lignes = [
            f"{n['nom']} ({'obligatoire' if n['obligatoire'] else 'volontaire'}) : "
            f"{'conforme' if n['statut'] == 'conforme' else 'non conforme'}"
            for n in cl["normes"]
        ]
        certs = certifications_valides(session, lot)
        return [
            ("Produit", _produit(session, lot)),
            ("Origine", origine),
            (
                "Marché : Union européenne",
                lignes + [f"Exigence manquante : {m}" for m in cl["manquantes_obligatoires"]],
            ),
            (
                "Certificats valides",
                [f"{c.standard.upper()} {c.numero} jusqu'au {c.expire_le:%d/%m/%Y}" for c in certs]
                or ["Aucun"],
            ),
            (
                "Déclaration",
                [
                    f"L'exportateur {proprietaire.nom} déclare le lot "
                    + ("conforme" if cl["conforme"] else "NON conforme")
                    + " aux exigences obligatoires vérifiées par la plateforme (liste simplifiée).",
                ],
            ),
        ]
    raise ErreurMetier(422, "type_document", f"Type de document inconnu : {type_}")


def generer(session: Session, lot: Lot, type_: str, utilisateur: Utilisateur | None) -> DocumentExport:
    if type_ not in DOCUMENTS:
        raise ErreurMetier(422, "type_document", f"Types possibles : {', '.join(DOCUMENTS)}")
    doc_id = uuid.uuid4()
    numero = f"TB-{PREFIXES[type_]}-{date.today().year}-{secrets.token_hex(3).upper()}"
    contenu = pdf(DOCUMENTS[type_], numero, _sections(session, lot, type_), url_front(f"/document/{doc_id}"))
    f = Fichier(
        nom=f"{type_}_{lot.code}.pdf",
        type_mime="application/pdf",
        taille=len(contenu),
        sha256=hashlib.sha256(contenu).hexdigest(),
        contenu=contenu,
        cree_par=utilisateur.id if utilisateur else None,
    )
    session.add(f)
    session.flush()
    mettre_en_file_fichier(session, f)
    d = DocumentExport(
        id=doc_id,
        lot_id=lot.id,
        type=type_,
        fichier_id=f.id,
        hash=f.sha256,
        numero=numero,
        cree_par=utilisateur.id if utilisateur else None,
    )
    session.add(d)
    session.flush()
    return d


def certificat_pdf(session: Session, c: Certification) -> Fichier:
    """Certificat émis (PDF non officiel) : titulaire, norme, dates, certificateur, QR vers la page publique."""
    std = STANDARDS[c.standard]
    titulaire = (
        session.get(Organisation, c.organisation_id).nom
        if c.organisation_id
        else f"Lot {session.get(Lot, c.lot_id).code}"
    )
    certificateur = session.get(Organisation, c.certificateur_org_id)
    contenu = pdf(
        f"Certificat {std['nom']}",
        c.numero,
        [
            ("Titulaire", [titulaire]),
            ("Norme", [std["nom"], std["organisme"]]),
            ("Validité", [f"Émis le {c.emise_le:%d/%m/%Y}, valable jusqu'au {c.expire_le:%d/%m/%Y}"]),
            ("Organisme certificateur", [certificateur.nom]),
        ],
        url_front(f"/certificat/{c.id}"),
    )
    f = Fichier(
        nom=f"certificat_{c.numero}.pdf",
        type_mime="application/pdf",
        taille=len(contenu),
        sha256=hashlib.sha256(contenu).hexdigest(),
        contenu=contenu,
    )
    session.add(f)
    session.flush()
    mettre_en_file_fichier(session, f)
    return f


# --- Passeport numérique (JSON-LD) et EPCIS 2.0 ----------------------------------------------------------------

CONTEXTE_JSONLD = {
    "@vocab": "https://schema.org/",
    "gs1": "https://ref.gs1.org/voc/",
    "tb": "https://tracabenin.bj/voc#",
}


def passeport(session: Session, lot: Lot) -> dict:
    """Passeport numérique du produit : champs alignés sur le futur passeport numérique des produits (DPP) de
    l'UE (règlement (UE) 2024/1781, ESPR) et sur la diligence raisonnée EUDR. Données publiques uniquement."""
    sh, libelle = CODES_SH[lot.filiere]
    parcelles = _parcelles(session, lot)
    proprietaire = session.get(Organisation, lot.proprietaire_org_id)
    carbone = service_carbone.calculer(session, lot)
    deforestation = []
    for p in parcelles:
        r = teledetection.analyser_parcelle(session, p, alerter=False)
        deforestation.append(
            {
                "commune": p.commune,
                "superficie_ha": round(p.superficie_ha, 2),
                "ndvi_2020": r["ndvi_2020"],
                "ndvi_actuel": r["ndvi_actuel"],
                "statut": r["statut_eudr"],
            }
        )
    certs = certifications_valides(session, lot)
    docs = session.scalars(select(DocumentExport).where(DocumentExport.lot_id == lot.id)).all()
    url = url_front(f"/passeport/{lot.code}")
    return {
        "@context": CONTEXTE_JSONLD,
        "@type": ["Product", "gs1:Product"],
        "@id": url,
        "identifier": lot.code,
        "gs1:batchLotNumber": lot.code,
        "gs1:gtin": None,  # pas de GTIN attribué en démonstration
        "name": f"{libelle} — lot {lot.code}",
        "category": f"SH {sh}",
        "tb:filiere": lot.filiere,
        "tb:grade": lot.grade,
        "weight": {"@type": "QuantitativeValue", "value": lot.quantite_kg_courante, "unitCode": "KGM"},
        "countryOfOrigin": {"@type": "Country", "identifier": "BJ", "name": "Bénin"},
        "tb:regionsDeProduction": sorted({p.commune for p in parcelles if p.commune}),
        "manufacturer": {"@type": "Organization", "name": proprietaire.nom, "identifier": proprietaire.did},
        "tb:empreinteCarbone": {
            "kgCO2e": carbone["e_total"],
            "kgCO2eParKg": carbone["kg_co2e_par_kg"],
            "perimetre": carbone["perimetre"],
            "detail": {k: carbone[k] for k in ("e_intrants", "e_transport", "e_transformation")},
        },
        "tb:diligenceDeforestation": {
            "reference": "Règlement (UE) 2023/1115 (EUDR), date butoir 31/12/2020",
            "methode": "NDVI = (NIR − Rouge) / (NIR + Rouge), comparaison 2020 / actuel",
            "imagerie": "SIMULÉE (démonstration)",
            "parcelles": deforestation,
            "geolocalisation": "Polygones disponibles pour les autorités sur demande (non publiés)",
            "conforme": all(d["statut"] == "conforme" for d in deforestation) and bool(deforestation),
        },
        "hasCertification": [
            {
                "@type": "Certification",
                "name": STANDARDS[c.standard]["nom"],
                "identifier": c.numero,
                "validFrom": c.emise_le.isoformat(),
                "expires": c.expire_le.isoformat(),
                "issuedBy": session.get(Organisation, c.certificateur_org_id).nom,
            }
            for c in certs
        ],
        "tb:documents": [
            {
                "type": d.type,
                "numero": d.numero,
                "sha256": d.hash,
                "verification": url_front(f"/document/{d.id}"),
            }
            for d in docs
        ],
        "tb:chaine": {
            "hashCourant": lot.hash_courant,
            "integre": integrite_locale(session, lot),
            "verification": url_front(f"/scan/{lot.code}"),
            "epcis": f"/api/v1/export/epcis/{lot.code}",
        },
        "tb:avertissement": "Passeport de démonstration : données fictives, mention non officielle.",
    }


ETAPES_CBV = {
    "recolte": "commissioning",
    "collecte": "receiving",
    "sechage": "other",
    "stockage": "storing",
    "transformation": "other",
    "conditionnement": "packing",
    "transport": "transporting",
    "douane": "inspecting",
    "export": "shipping",
    "pesee": "other",
    "inspection": "inspecting",
    "transfert": "other",
    "livraison": "receiving",
    "rappel": "holding",
    "correction": "other",
}


def epc(code: str) -> str:
    """Identifiant du lot sous forme d'URI (EPCIS 2.0 accepte les URI de type GS1 Digital Link)."""
    return url_front(f"/lot/{code}")


def epcis(session: Session, lot: Lot) -> dict:
    """Document EPCIS 2.0 (JSON-LD) : un ObjectEvent par événement, TransformationEvent pour fusion/division."""
    evenements = []
    for e in _evenements(session, lot):
        acteur = session.get(Organisation, e.acteur_org_id)
        commun = {
            "eventTime": e.horodatage.astimezone(UTC).isoformat().replace("+00:00", "Z"),
            "eventTimeZoneOffset": "+01:00",
            "bizStep": ETAPES_CBV.get(e.type, "other"),
            "readPoint": {"id": acteur.did or f"urn:tracabenin:org:{acteur.id}"},
            "tb:type": e.type,
            "tb:sequence": e.sequence,
            "tb:hash": e.hash,
        }
        if e.type in ("fusion", "division"):
            parents = session.scalars(select(LotLien).where(LotLien.enfant_id == lot.id)).all()
            evenements.append(
                {
                    "type": "TransformationEvent",
                    **commun,
                    "inputEPCList": [epc(session.get(Lot, p.parent_id).code) for p in parents],
                    "outputEPCList": [epc(lot.code)],
                }
            )
            continue
        evenement = {
            "type": "ObjectEvent",
            **commun,
            "action": "ADD" if e.sequence == 1 else "OBSERVE",
            "epcList": [epc(lot.code)],
        }
        if e.quantite_sortie_kg is not None:
            evenement["tb:quantiteKg"] = e.quantite_sortie_kg
        evenements.append(evenement)
    return {
        "@context": [
            "https://ref.gs1.org/standards/epcis/2.0.0/epcis-context.jsonld",
            {"tb": CONTEXTE_JSONLD["tb"]},
        ],
        "type": "EPCISDocument",
        "schemaVersion": "2.0",
        "creationDate": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "epcisBody": {"eventList": evenements},
    }
