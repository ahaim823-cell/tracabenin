"""QR code (PNG) et étiquette PDF imprimable d'un lot (A4.2). Le QR pointe vers la page publique /scan/{code}."""

import io

import qrcode
from reportlab.lib.pagesizes import A6, landscape
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from app.core.config import parametres


def url_scan(code: str) -> str:
    return f"{parametres().frontend_url.rstrip('/')}/scan/{code}"


def qr_png(code: str, taille_module: int = 10) -> bytes:
    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=taille_module, border=2)
    qr.add_data(url_scan(code))
    qr.make(fit=True)
    tampon = io.BytesIO()
    qr.make_image(fill_color="black", back_color="white").save(tampon, format="PNG")
    return tampon.getvalue()


def etiquette_pdf(
    code: str, filiere: str, quantite_kg: float, origine: str, date_peremption: str | None, detenteur: str
) -> bytes:
    """Étiquette A6 paysage : QR à gauche, informations lisibles à droite (impression sur imprimante de bureau)."""
    tampon = io.BytesIO()
    largeur, hauteur = landscape(A6)
    c = canvas.Canvas(tampon, pagesize=(largeur, hauteur))
    c.setTitle(f"Étiquette {code}")
    c.drawImage(ImageReader(io.BytesIO(qr_png(code))), 6 * mm, 18 * mm, 60 * mm, 60 * mm)
    x = 72 * mm
    c.setFont("Helvetica-Bold", 16)
    c.drawString(x, hauteur - 18 * mm, "TraçaBénin")
    c.setFont("Helvetica-Bold", 12)
    c.drawString(x, hauteur - 28 * mm, code)
    c.setFont("Helvetica", 10)
    lignes = [
        f"Filière : {filiere}",
        f"Quantité : {quantite_kg:,.1f} kg".replace(",", " "),
        f"Origine : {origine}"[:48],
        f"Détenteur : {detenteur}"[:48],
        f"À consommer avant : {date_peremption or '—'}",
    ]
    for i, ligne in enumerate(lignes):
        c.drawString(x, hauteur - (40 + 7 * i) * mm, ligne)
    c.setFont("Helvetica-Oblique", 7)
    c.drawString(6 * mm, 10 * mm, f"Scannez pour vérifier l'origine : {url_scan(code)}")
    c.showPage()
    c.save()
    return tampon.getvalue()
