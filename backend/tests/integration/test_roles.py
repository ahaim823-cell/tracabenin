"""Intégration : matrice des rôles (A1.4), multi-utilisateurs (A1.8), isolation (A17.3), profil public (A1.6),
nouvelle filière par configuration (A16.7, socle)."""

import pytest

from tests.integration.conftest import connecter, inscrire

FILIERE_CACAO = {
    "code": "cacao",
    "nom_i18n": {"fr": "Cacao", "en": "Cocoa", "fon": "Kakawó", "yo": "Koko"},
    "perte_normale_pf": 0.06,
    "seuil_tau": 0.05,
    "etapes": ["recolte", "collecte", "sechage", "export"],
    "duree_conservation_jours": 365,
}


@pytest.fixture
def acteurs(client):
    """Un producteur, un autre producteur, une coopérative, un auditeur, un financeur, un acheteur."""
    ids = {}
    for cle, tel, t in [
        ("prod", "+22997000001", "producteur"),
        ("prod2", "+22997000002", "producteur"),
        ("coop", "+22997000003", "cooperative"),
        ("audit", "+22997000004", "institution"),
        ("fin", "+22997000005", "banque"),
        ("ach", "+22997000006", "acheteur"),
    ]:
        u = inscrire(client, tel, t, f"Acteur {cle}")
        ids[cle] = {"org": u["organisation"]["id"], "entetes": connecter(client, tel), "id": u["id"]}
    return ids


# (acteur, méthode, chemin, corps, statut attendu). {prod2}, {coop}... sont remplacés par les id d'organisation.
MATRICE = [
    ("prod", "get", "/admin/utilisateurs", None, 403),
    ("prod", "get", "/admin/journal", None, 403),
    ("audit", "get", "/admin/journal", None, 200),
    ("audit", "get", "/admin/utilisateurs", None, 403),
    ("prod", "post", "/organisations", {"type_acteur": "cooperative", "nom": "Coop pirate"}, 403),
    ("prod", "get", "/organisations/{prod2}", None, 403),
    ("prod", "get", "/organisations/{prod}", None, 200),
    ("audit", "get", "/organisations/{prod2}", None, 200),
    ("prod", "patch", "/organisations/{prod2}", {"nom": "Piratage"}, 403),
    ("prod", "patch", "/organisations/{prod}", {"nom": "Ferme Agossou"}, 200),
    ("coop", "patch", "/organisations/{coop}", {"nom": "Coopérative de Savalou"}, 200),
    ("audit", "patch", "/organisations/{coop}", {"nom": "Nom valide"}, 403),
    ("fin", "put", "/admin/filieres/cacao", FILIERE_CACAO, 403),
    ("ach", "get", "/admin/simulations", None, 403),
    ("audit", "get", "/admin/simulations", None, 200),
    ("prod", "get", "/organisations/{coop}/membres", None, 403),
    ("coop", "get", "/organisations/{coop}/membres", None, 200),
    ("prod", "get", "/admin/sms-simules", None, 403),
    ("prod", "put", "/admin/parametres/deviation_itineraire_km", {"cle": "x", "valeur": 50}, 403),
]


@pytest.mark.parametrize(("acteur", "methode", "chemin", "corps", "attendu"), MATRICE)
def test_matrice_des_roles(client, acteurs, acteur, methode, chemin, corps, attendu):
    chemin = chemin.format(**{k: v["org"] for k, v in acteurs.items()})
    kwargs = {"headers": acteurs[acteur]["entetes"]}
    if corps is not None:
        kwargs["json"] = corps
    r = getattr(client, methode)(f"/api/v1{chemin}", **kwargs)
    assert r.status_code == attendu, r.text


def test_admin_peut_tout(client, admin, acteurs):
    assert client.get("/api/v1/admin/utilisateurs", headers=admin).status_code == 200
    r = client.post(
        "/api/v1/organisations", headers=admin, json={"type_acteur": "laboratoire", "nom": "Labo Cotonou"}
    )
    assert r.status_code == 201
    assert client.get(f"/api/v1/organisations/{acteurs['prod']['org']}", headers=admin).status_code == 200


def test_liste_filtree_par_organisation(client, acteurs):
    vues = client.get("/api/v1/organisations", headers=acteurs["prod"]["entetes"]).json()
    assert [o["id"] for o in vues] == [acteurs["prod"]["org"]]
    toutes = client.get("/api/v1/organisations", headers=acteurs["audit"]["entetes"]).json()
    assert len(toutes) >= 6


def test_multi_utilisateurs_dans_une_organisation(client, acteurs):
    coop = acteurs["coop"]
    r = client.post(
        f"/api/v1/organisations/{coop['org']}/membres",
        headers=coop["entetes"],
        json={"telephone": "+22997000010", "nom": "Agent Dossou", "roles": ["agent_terrain"]},
    )
    assert r.status_code == 201, r.text
    r = client.post(
        f"/api/v1/organisations/{coop['org']}/membres",
        headers=coop["entetes"],
        json={"telephone": "+22997000011", "nom": "Validatrice Hounsa", "roles": ["validateur"]},
    )
    assert r.status_code == 201
    membres = client.get(f"/api/v1/organisations/{coop['org']}/membres", headers=coop["entetes"]).json()
    assert {tuple(m["roles"]) for m in membres} == {
        ("gestionnaire_org",),
        ("agent_terrain",),
        ("validateur",),
    }
    # L'agent se connecte et appartient bien à la coopérative, mais ne peut pas la modifier
    agent = connecter(client, "+22997000010")
    moi = client.get("/api/v1/moi", headers=agent).json()
    assert moi["organisation"]["id"] == coop["org"] and moi["roles"] == ["agent_terrain"]
    assert (
        client.patch(
            f"/api/v1/organisations/{coop['org']}", headers=agent, json={"nom": "Nom valide"}
        ).status_code
        == 403
    )


def test_gestionnaire_ne_peut_pas_creer_d_admin(client, acteurs):
    coop = acteurs["coop"]
    r = client.post(
        f"/api/v1/organisations/{coop['org']}/membres",
        headers=coop["entetes"],
        json={"telephone": "+22997000012", "nom": "Intrus", "roles": ["admin"]},
    )
    assert r.status_code == 403


def test_gestionnaire_ne_peut_pas_ajouter_chez_un_autre(client, acteurs):
    r = client.post(
        f"/api/v1/organisations/{acteurs['prod']['org']}/membres",
        headers=acteurs["coop"]["entetes"],
        json={"telephone": "+22997000013", "nom": "Intrus", "roles": ["producteur"]},
    )
    assert r.status_code == 403


def test_admin_modifie_les_roles(client, admin, acteurs):
    r = client.put(
        f"/api/v1/admin/utilisateurs/{acteurs['prod']['id']}/roles",
        headers=admin,
        json={"roles": ["producteur", "validateur"]},
    )
    assert r.status_code == 200 and r.json()["roles"] == ["producteur", "validateur"]


def test_profil_public_sans_authentification_ni_donnee_privee(client, acteurs):
    org = acteurs["prod"]["org"]
    client.patch(
        f"/api/v1/organisations/{org}",
        headers=acteurs["prod"]["entetes"],
        json={"profil_public": {"histoire": "Producteur d'anacarde depuis 1998", "pratiques": ["compost"]}},
    )
    r = client.get(f"/api/v1/organisations/{org}/profil-public")
    assert r.status_code == 200
    corps = r.json()
    assert corps["profil_public"]["histoire"].startswith("Producteur")
    assert "telephone" not in r.text and "97000001" not in r.text


def test_nouvelle_filiere_par_configuration(client, admin, acteurs):
    assert client.put("/api/v1/admin/filieres/cacao", headers=admin, json=FILIERE_CACAO).status_code == 200
    codes = [f["code"] for f in client.get("/api/v1/filieres", headers=acteurs["prod"]["entetes"]).json()]
    assert codes == ["anacarde", "ananas", "cacao", "karite", "soja"]
