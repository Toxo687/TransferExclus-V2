import os
import tempfile
import uuid
from pathlib import Path

from mysql_test_utils import recreer_base, supprimer_base, url_test  # noqa: E402

# Base MySQL jetable : recréée à vide à chaque session de tests
_URL_TEST = url_test()
try:
    recreer_base(_URL_TEST)
except Exception as exc:  # noqa: BLE001
    raise SystemExit(
        f"MySQL de test injoignable ({_URL_TEST.render_as_string(hide_password=True)}) : {exc}\n"
        "Lancez `docker compose -f docker-compose.dev.yml up -d` ou définissez TEST_DATABASE_URL."
    ) from exc

# Configuration isolée AVANT tout import de `src` (les réglages sont lus à l'import)
_TMP = Path(tempfile.mkdtemp(prefix="trackdeck-tests-"))
os.environ.update(
    {
        "ENVIRONMENT": "testing",
        "DATABASE_URL": _URL_TEST.render_as_string(hide_password=False),
        "JWT_SECRET_KEY": "x" * 64,
        "UPLOADS_DIR": str(_TMP / "uploads"),
        "LOGS_DIR": str(_TMP / "logs"),
        "GOOGLE_CLIENT_ID": "",
        "SMTP_HOST": "",
    }
)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from src import rate_limit  # noqa: E402
from src.main import app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:  # déclenche le lifespan : migrations Alembic sur la base MySQL de test
        yield c
    from src.database import engine

    engine.dispose()
    supprimer_base(_URL_TEST)


@pytest.fixture(autouse=True)
def _reinitialiser_rate_limit():
    rate_limit._RATE_LIMIT_BUCKETS.clear()
    yield


@pytest.fixture(autouse=True)
def codes_email(monkeypatch):
    """Capture les codes de confirmation « envoyés » par email : {email: dernier_code}."""
    codes: dict[str, str] = {}

    def _capturer(destinataire, pseudo, code, validite_minutes):
        codes[destinataire.lower()] = code
        return True

    monkeypatch.setattr("src.utilisateurs.router.envoyer_email_verification_si_configure", _capturer)
    monkeypatch.setattr("src.utilisateurs.router.envoyer_email_changement_si_configure", _capturer)
    monkeypatch.setattr("src.utilisateurs.router.envoyer_avis_email_modifie", lambda *a, **k: True)
    return codes


@pytest.fixture
def inscrire(client, codes_email):
    """Crée un compte email + mot de passe et confirme son adresse : retourne la session ouverte."""

    def _inscrire(pseudo: str | None = None, mot_de_passe: str = "MotDePasse!123"):
        pseudo = pseudo or f"dj_{uuid.uuid4().hex[:12]}"
        email = f"{pseudo.lower()}@exemple.fr"
        r = client.post(
            "/api/utilisateurs/inscription",
            json={"pseudo": pseudo, "email": email, "mot_de_passe": mot_de_passe, "accepte_cgu": True},
        )
        assert r.status_code == 200, r.text
        assert r.json()["verification_requise"] is True
        r = client.post("/api/utilisateurs/verifier-email", json={"email": email, "code": codes_email[email]})
        assert r.status_code == 200, r.text
        return {"pseudo": pseudo, "email": email, "token": r.json()["access_token"]}

    return _inscrire
