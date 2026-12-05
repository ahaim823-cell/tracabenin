"""Pays du visiteur d'un scan de QR selon les en-têtes du serveur frontal (règle « pays incohérent », §5.14)."""

from starlette.datastructures import Headers

from app.services.scan import pays_visiteur


def entetes(**valeurs: str) -> Headers:
    return Headers({k.replace("_", "-"): v for k, v in valeurs.items()})


def test_frontal_maison_prioritaire():
    assert pays_visiteur(entetes(x_pays_client="BJ", x_vercel_ip_country="FR", cf_ipcountry="GB")) == "BJ"


def test_pays_reel_du_visiteur_donne_par_vercel():
    assert (
        pays_visiteur(entetes(x_vercel_ip_country="BJ", x_vercel_id="cdg1::abc", cf_ipcountry="GB")) == "BJ"
    )


def test_derriere_vercel_le_pays_de_cloudflare_est_celui_du_relais_donc_ignore():
    """Cas réel en ligne : sans ce garde-fou, tout visiteur passait pour « GB » et déclenchait l'alerte."""
    assert pays_visiteur(entetes(x_vercel_id="lhr1::abc", cf_ipcountry="GB")) is None
    assert pays_visiteur(entetes(x_vercel_forwarded_for="41.85.1.1", cf_ipcountry="GB")) is None


def test_acces_direct_par_cloudflare():
    assert pays_visiteur(entetes(cf_ipcountry="NL")) == "NL"


def test_aucun_entete():
    assert pays_visiteur(entetes()) is None
