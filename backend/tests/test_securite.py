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
