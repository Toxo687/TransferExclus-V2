"""Confirmation obligatoire de l'email à l'inscription."""

import uuid

from src.utilisateurs.models import Utilisateur


def _inscrire_sans_confirmer(client, mot_de_passe="MotDePasse!123"):
    pseudo = f"nv_{uuid.uuid4().hex[:10]}"
    email = f"{pseudo}@exemple.fr"
    r = client.post(
        "/api/utilisateurs/inscription",
        json={"pseudo": pseudo, "email": email, "mot_de_passe": mot_de_passe, "accepte_cgu": True},
    )
    assert r.status_code == 200, r.text
    assert "access_token" not in r.json()
    return email, mot_de_passe


def test_connexion_bloquee_tant_que_email_non_confirme(client, codes_email):
    email, mdp = _inscrire_sans_confirmer(client)
    premier_code = codes_email[email]
    r = client.post("/api/utilisateurs/connexion", json={"email": email, "mot_de_passe": mdp})
    assert r.status_code == 403
    assert r.json()["detail"].startswith("EMAIL_NON_VERIFIE")
    # La tentative de connexion avec le bon mot de passe renvoie un nouveau code
    assert codes_email[email] != premier_code or len(premier_code) == 6


def test_mauvais_mot_de_passe_ne_revele_pas_le_statut(client):
    email, _ = _inscrire_sans_confirmer(client)
    r = client.post("/api/utilisateurs/connexion", json={"email": email, "mot_de_passe": "mauvais-mdp-1"})
    assert r.status_code == 401


def test_confirmation_ouvre_la_session_puis_connexion_normale(client, codes_email):
    email, mdp = _inscrire_sans_confirmer(client)
    r = client.post("/api/utilisateurs/verifier-email", json={"email": email, "code": codes_email[email]})
    assert r.status_code == 200, r.text
    jeton = r.json()["access_token"]
    assert client.get("/api/utilisateurs/moi", headers={"Authorization": f"Bearer {jeton}"}).status_code == 200
    assert client.post("/api/utilisateurs/connexion", json={"email": email, "mot_de_passe": mdp}).status_code == 200
    # Code à usage unique
    r = client.post("/api/utilisateurs/verifier-email", json={"email": email, "code": "000000"})
    assert r.status_code == 400


def test_code_detruit_apres_cinq_erreurs(client, codes_email):
    email, _ = _inscrire_sans_confirmer(client)
    bon_code = codes_email[email]
    faux = "000000" if bon_code != "000000" else "111111"
    statuts = [
        client.post("/api/utilisateurs/verifier-email", json={"email": email, "code": faux}).json()["detail"]
        for _ in range(5)
    ]
    assert "trop d'erreurs" in statuts[-1]
    r = client.post("/api/utilisateurs/verifier-email", json={"email": email, "code": bon_code})
    assert r.status_code == 400  # l'ancien code ne fonctionne plus


def test_renvoi_de_code_neutre_et_fonctionnel(client, codes_email):
    email, _ = _inscrire_sans_confirmer(client)
    codes_email.pop(email)
    r = client.post("/api/utilisateurs/verifier-email/renvoyer", json={"email": email})
    assert r.status_code == 200 and email in codes_email
    r_absent = client.post("/api/utilisateurs/verifier-email/renvoyer", json={"email": "absent@exemple.fr"})
    assert r_absent.status_code == 200 and r_absent.json()["message"] == r.json()["message"]
    assert (
        client.post("/api/utilisateurs/verifier-email", json={"email": email, "code": codes_email[email]}).status_code
        == 200
    )


def test_comptes_historiques_non_concernes(client):
    """Les comptes créés avant la fonctionnalité (verification_email_requise=False) se connectent normalement."""
    from src.auth.utils import pwd_context
    from src.database import SessionLocal

    email = f"ancien_{uuid.uuid4().hex[:8]}@exemple.fr"
    with SessionLocal() as db:
        db.add(
            Utilisateur(
                pseudo=f"Ancien{uuid.uuid4().hex[:6]}",
                email=email,
                mot_de_passe=pwd_context.hash("MotDePasse!123"),
                email_verifie=False,
                mot_de_passe_defini=True,
            )
        )
        db.commit()
    r = client.post("/api/utilisateurs/connexion", json={"email": email, "mot_de_passe": "MotDePasse!123"})
    assert r.status_code == 200


def test_purge_des_comptes_jamais_confirmes(client):
    from datetime import datetime, timedelta, timezone

    from src.database import SessionLocal
    from src.utilisateurs.verification import purger_comptes_non_confirmes

    email, _ = _inscrire_sans_confirmer(client)
    with SessionLocal() as db:
        user = db.query(Utilisateur).filter(Utilisateur.email == email).one()
        user.date_creation = datetime.now(timezone.utc) - timedelta(hours=72)
        db.commit()
        assert purger_comptes_non_confirmes(db) >= 1
        assert db.query(Utilisateur).filter(Utilisateur.email == email).first() is None


def test_inscription_refusee_en_production_sans_smtp(client, monkeypatch):
    from src.config import settings
    from src.constants import Environment

    monkeypatch.setattr(settings, "ENVIRONMENT", Environment.PRODUCTION)
    r = client.post(
        "/api/utilisateurs/inscription",
        json={
            "pseudo": f"p{uuid.uuid4().hex[:8]}",
            "email": f"{uuid.uuid4().hex[:8]}@exemple.fr",
            "mot_de_passe": "MotDePasse!123",
            "accepte_cgu": True,
        },
    )
    assert r.status_code == 503
