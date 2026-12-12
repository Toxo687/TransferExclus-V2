from types import SimpleNamespace

import pytest

from src import security
from src.config import Settings

_URL_MYSQL = "mysql+pymysql://u:p@127.0.0.1:3306/trackdeck"


def _requete(peer: str, headers: dict):
    return SimpleNamespace(client=SimpleNamespace(host=peer), headers={k.lower(): v for k, v in headers.items()})


def test_ip_client_ignore_xff_hors_proxy():
    req = _requete("203.0.113.9", {"X-Forwarded-For": "1.2.3.4"})
    assert security.extraire_ip_client(req) == "203.0.113.9"


def test_ip_client_xff_falsifie_par_le_client():
    # Le client envoie "1.2.3.4" ; nginx ajoute la vraie IP 198.51.100.7 en fin de chaîne
    req = _requete("127.0.0.1", {"X-Forwarded-For": "1.2.3.4, 198.51.100.7"})
    assert security.extraire_ip_client(req) == "198.51.100.7"


def test_cf_connecting_ip_ignore_par_defaut():
    req = _requete("127.0.0.1", {"CF-Connecting-IP": "1.2.3.4", "X-Forwarded-For": "198.51.100.7"})
    assert security.extraire_ip_client(req) == "198.51.100.7"


def test_ssrf_hotes_prives_refuses():
    for hote in ("localhost", "127.0.0.1", "10.0.0.1", "169.254.169.254", "::1"):
        assert security.est_hote_public_sur(hote) is False


def test_production_exige_secret_jwt():
    with pytest.raises(ValueError):
        Settings(ENVIRONMENT="production", DATABASE_URL=_URL_MYSQL, JWT_SECRET_KEY=None)
    with pytest.raises(ValueError):
        Settings(ENVIRONMENT="production", DATABASE_URL=_URL_MYSQL, JWT_SECRET_KEY="court")
    ok = Settings(ENVIRONMENT="production", DATABASE_URL=_URL_MYSQL, JWT_SECRET_KEY="k" * 48)
    assert ok.is_production


def test_docs_masquees_en_production(monkeypatch):
    from src import config

    prod = Settings(ENVIRONMENT="production", DATABASE_URL=_URL_MYSQL, JWT_SECRET_KEY="k" * 48)
    monkeypatch.setattr(config, "settings", prod)
    assert config.app_configs()["docs_url"] is None


def test_transfert_duree_bornee(client, inscrire):
    u = inscrire()
    r = client.post(
        "/api/transferts/creer",
        json={"piste_id": 1, "duree_heures": 10**9},
        headers={"Authorization": f"Bearer {u['token']}"},
    )
    assert r.status_code == 422


def test_proxy_cidr(monkeypatch):
    import ipaddress

    monkeypatch.setattr(security, "_RESEAUX_PROXIES", [ipaddress.ip_network("172.16.0.0/12")])
    req = _requete("172.18.0.1", {"X-Forwarded-For": "6.6.6.6, 198.51.100.7"})
    assert security.extraire_ip_client(req) == "198.51.100.7"


def test_seul_mysql_est_accepte():
    with pytest.raises(ValueError):
        Settings(DATABASE_URL="sqlite:///trackdeck.db")


# --- Durcissement : limites globales, corps volumineux, codes publics, jetons malformés


def test_ecoute_publique_code_inconnu_est_limitee(client):
    codes = [client.get("/api/transferts/ZZZZZZZZ/ecouter").status_code for _ in range(25)]
    assert codes[0] == 404 and 429 in codes
    codes = [client.get("/api/livraisons/ZZZZZZZZ/ecouter").status_code for _ in range(25)]
    assert 429 in codes


def test_limite_globale_par_ip(client, monkeypatch):
    from src.config import settings

    monkeypatch.setattr(settings, "API_RATE_LIMIT_LECTURE_PAR_MIN", 3)
    codes = [client.get("/api/config-publique").status_code for _ in range(5)]
    assert codes[:3] == [200, 200, 200] and codes[-1] == 429
    assert client.get("/api/health").status_code == 200  # la supervision n'est jamais limitée


def test_corps_json_volumineux_refuse(client):
    r = client.post(
        "/api/utilisateurs/connexion",
        content=b"{" + b'"a":1,' * 60000 + b'"b":2}',
        headers={"Content-Type": "application/json"},
    )
    assert r.status_code == 413


def test_jeton_session_sans_identifiant_numerique_refuse(client):
    import jwt

    from src.config import settings

    jeton = jwt.encode({"sub": "abc", "exp": 4102444800, "iat": 1}, settings.jwt_secret, algorithm="HS256")
    r = client.get("/api/utilisateurs/moi", headers={"Authorization": f"Bearer {jeton}"})
    assert r.status_code == 401


def test_entetes_securite_api(client):
    r = client.get("/api/config-publique")
    assert r.headers["Cross-Origin-Resource-Policy"] == "same-origin"
    assert r.headers["Cache-Control"] == "no-store"
    assert "'unsafe-inline'" not in r.headers["Content-Security-Policy"].split("script-src")[1].split(";")[0]
