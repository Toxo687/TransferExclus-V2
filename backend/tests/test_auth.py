import jwt

from src.config import ALGORITHM, SECRET_KEY


def test_inscription_connexion_profil(client, inscrire):
    u = inscrire()
    r = client.get("/api/utilisateurs/moi", headers={"Authorization": f"Bearer {u['token']}"})
    assert r.status_code == 200
    corps = r.json()
    assert corps["pseudo"] == u["pseudo"]
    assert corps["est_admin"] is False


def test_aucune_elevation_admin_par_pseudo(client, inscrire):
    u = inscrire(pseudo="toxo687")
    r = client.get("/api/utilisateurs/moi", headers={"Authorization": f"Bearer {u['token']}"})
    assert r.json()["est_admin"] is False


def test_mauvais_mot_de_passe(client, inscrire):
    u = inscrire()
    r = client.post("/api/utilisateurs/connexion", json={"email": u["email"], "mot_de_passe": "faux-mdp-123"})
    assert r.status_code == 401
    r = client.post("/api/utilisateurs/connexion", json={"email": "absent@exemple.fr", "mot_de_passe": "x"})
    assert r.status_code == 401


def test_bruteforce_connexion_limite(client, inscrire):
    u = inscrire()
    codes = [
        client.post("/api/utilisateurs/connexion", json={"email": u["email"], "mot_de_passe": "faux"}).status_code
        for _ in range(14)
    ]
    assert codes[-1] == 429


def test_jeton_invalide_ou_media_refuse(client, inscrire):
    assert client.get("/api/utilisateurs/moi", headers={"Authorization": "Bearer abc"}).status_code == 401
    u = inscrire()
    payload = jwt.decode(u["token"], SECRET_KEY, algorithms=[ALGORITHM])
    jeton_media = jwt.encode({**payload, "typ": "media"}, SECRET_KEY, algorithm=ALGORITHM)
    r = client.get("/api/utilisateurs/moi", headers={"Authorization": f"Bearer {jeton_media}"})
    assert r.status_code == 401


def test_jeton_alg_none_refuse(client, inscrire):
    u = inscrire()
    payload = jwt.decode(u["token"], SECRET_KEY, algorithms=[ALGORITHM])
    forge = jwt.encode({**payload, "sub": "1"}, key="", algorithm="none")
    assert client.get("/api/utilisateurs/moi", headers={"Authorization": f"Bearer {forge}"}).status_code == 401


def test_entrees_surdimensionnees_rejetees(client):
    r = client.post("/api/utilisateurs/connexion", json={"email": "a" * 5000, "mot_de_passe": "x"})
    assert r.status_code == 422


def test_reset_mot_de_passe_reponse_neutre(client, inscrire):
    u = inscrire()
    r1 = client.post("/api/utilisateurs/mot-de-passe-oublie/demander", json={"email": u["email"]})
    r2 = client.post("/api/utilisateurs/mot-de-passe-oublie/demander", json={"email": "inconnu@exemple.fr"})
    assert r1.json() == r2.json()
