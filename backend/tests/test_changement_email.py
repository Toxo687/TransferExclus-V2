"""Changement d'email : la nouvelle adresse doit être prouvée, personne ne peut s'approprier celle d'autrui."""

import uuid

MDP = "MotDePasse!123"


def _h(token):
    return {"Authorization": f"Bearer {token}"}


def _demander(client, u, nouvel_email, mdp=MDP):
    return client.put(
        "/api/utilisateurs/modifier-email",
        json={"nouvel_email": nouvel_email, "mot_de_passe_actuel": mdp},
        headers=_h(u["token"]),
    )


def _nouvel_email():
    return f"nouveau_{uuid.uuid4().hex[:10]}@exemple.fr"


def test_email_inchange_tant_que_code_non_saisi(client, inscrire, codes_email):
    u = inscrire()
    cible = _nouvel_email()
    r = _demander(client, u, cible)
    assert r.status_code == 200, r.text
    assert r.json()["confirmation_requise"] is True and cible in codes_email
    moi = client.get("/api/utilisateurs/moi", headers=_h(u["token"])).json()
    assert moi["email"] == u["email"] and moi["email_en_attente"] == cible
    # L'ancienne adresse fonctionne toujours, la nouvelle pas encore
    assert (
        client.post("/api/utilisateurs/connexion", json={"email": u["email"], "mot_de_passe": MDP}).status_code == 200
    )
    assert client.post("/api/utilisateurs/connexion", json={"email": cible, "mot_de_passe": MDP}).status_code == 401


def test_confirmation_applique_et_revoque_les_sessions(client, inscrire, codes_email):
    u = inscrire()
    cible = _nouvel_email()
    _demander(client, u, cible)
    r = client.post(
        "/api/utilisateurs/modifier-email/confirmer", json={"code": codes_email[cible]}, headers=_h(u["token"])
    )
    assert r.status_code == 200, r.text
    assert r.json()["email"] == cible
    # Ancienne session révoquée, nouvelle session valide
    assert client.get("/api/utilisateurs/moi", headers=_h(u["token"])).status_code == 401
    assert client.get("/api/utilisateurs/moi", headers=_h(r.json()["access_token"])).json()["email"] == cible
    assert client.post("/api/utilisateurs/connexion", json={"email": cible, "mot_de_passe": MDP}).status_code == 200
    assert (
        client.post("/api/utilisateurs/connexion", json={"email": u["email"], "mot_de_passe": MDP}).status_code == 401
    )


def test_mauvais_mot_de_passe_refuse(client, inscrire, codes_email):
    u = inscrire()
    cible = _nouvel_email()
    assert _demander(client, u, cible, mdp="pas-le-bon-1").status_code == 401
    assert cible not in codes_email


def test_impossible_de_prendre_l_email_d_un_compte_confirme(client, inscrire, codes_email):
    victime, attaquant = inscrire(), inscrire()
    code_inscription_victime = codes_email[victime["email"]]
    r = _demander(client, attaquant, victime["email"])
    assert r.status_code == 400
    assert codes_email[victime["email"]] == code_inscription_victime  # aucun code envoyé à la victime
    assert client.get("/api/utilisateurs/moi", headers=_h(victime["token"])).json()["email"] == victime["email"]


def test_code_ne_marche_que_pour_le_compte_demandeur(client, inscrire, codes_email):
    a, b = inscrire(), inscrire()
    cible = _nouvel_email()
    _demander(client, a, cible)
    # B n'a rien demandé : le code de A ne lui sert à rien
    r = client.post(
        "/api/utilisateurs/modifier-email/confirmer", json={"code": codes_email[cible]}, headers=_h(b["token"])
    )
    assert r.status_code == 400


def test_code_detruit_apres_cinq_erreurs(client, inscrire, codes_email):
    u = inscrire()
    cible = _nouvel_email()
    _demander(client, u, cible)
    bon = codes_email[cible]
    faux = "000000" if bon != "000000" else "111111"
    for _ in range(5):
        client.post("/api/utilisateurs/modifier-email/confirmer", json={"code": faux}, headers=_h(u["token"]))
    r = client.post("/api/utilisateurs/modifier-email/confirmer", json={"code": bon}, headers=_h(u["token"]))
    assert r.status_code == 400
    assert client.get("/api/utilisateurs/moi", headers=_h(u["token"])).json()["email"] == u["email"]


def test_adresse_prise_entre_temps_refusee(client, inscrire, codes_email):
    """A demande X ; le vrai propriétaire de X s'inscrit et confirme avant : A ne peut plus valider."""
    a = inscrire()
    cible = _nouvel_email()
    _demander(client, a, cible)
    code_a = codes_email[cible]
    pseudo = f"prop_{uuid.uuid4().hex[:8]}"
    client.post(
        "/api/utilisateurs/inscription",
        json={"pseudo": pseudo, "email": cible, "mot_de_passe": MDP, "accepte_cgu": True},
    )
    assert (
        client.post("/api/utilisateurs/verifier-email", json={"email": cible, "code": codes_email[cible]}).status_code
        == 200
    )
    r = client.post("/api/utilisateurs/modifier-email/confirmer", json={"code": code_a}, headers=_h(a["token"]))
    assert r.status_code == 400


def test_compte_non_confirme_ne_bloque_pas_le_vrai_proprietaire(client, codes_email):
    """Un squatteur inscrit l'email d'autrui sans pouvoir le confirmer : le propriétaire peut quand même s'inscrire."""
    email = f"victime_{uuid.uuid4().hex[:8]}@exemple.fr"
    r = client.post(
        "/api/utilisateurs/inscription",
        json={
            "pseudo": f"squat_{uuid.uuid4().hex[:8]}",
            "email": email,
            "mot_de_passe": "Squatteur!123",
            "accepte_cgu": True,
        },
    )
    assert r.status_code == 200
    code_squatteur = codes_email[email]
    r = client.post(
        "/api/utilisateurs/inscription",
        json={"pseudo": f"vrai_{uuid.uuid4().hex[:8]}", "email": email, "mot_de_passe": MDP, "accepte_cgu": True},
    )
    assert r.status_code == 200, r.text
    code_proprietaire = codes_email[email]
    if code_squatteur != code_proprietaire:
        # Le code du squatteur est mort avec son compte
        r = client.post("/api/utilisateurs/verifier-email", json={"email": email, "code": code_squatteur})
        assert r.status_code == 400
    r = client.post("/api/utilisateurs/verifier-email", json={"email": email, "code": code_proprietaire})
    assert r.status_code == 200
    # Le mot de passe du squatteur ne donne accès à rien
    assert (
        client.post("/api/utilisateurs/connexion", json={"email": email, "mot_de_passe": "Squatteur!123"}).status_code
        == 401
    )
    assert client.post("/api/utilisateurs/connexion", json={"email": email, "mot_de_passe": MDP}).status_code == 200


def test_changement_vers_adresse_squattee_libere_le_squatteur(client, inscrire, codes_email):
    u = inscrire()
    email = f"squatte_{uuid.uuid4().hex[:8]}@exemple.fr"
    client.post(
        "/api/utilisateurs/inscription",
        json={
            "pseudo": f"sq_{uuid.uuid4().hex[:8]}",
            "email": email,
            "mot_de_passe": "Squatteur!123",
            "accepte_cgu": True,
        },
    )
    assert _demander(client, u, email).status_code == 200
    r = client.post(
        "/api/utilisateurs/modifier-email/confirmer", json={"code": codes_email[email]}, headers=_h(u["token"])
    )
    assert r.status_code == 200, r.text
    assert client.post("/api/utilisateurs/connexion", json={"email": email, "mot_de_passe": MDP}).status_code == 200


def test_annulation(client, inscrire, codes_email):
    u = inscrire()
    cible = _nouvel_email()
    _demander(client, u, cible)
    assert client.post("/api/utilisateurs/modifier-email/annuler", headers=_h(u["token"])).status_code == 200
    r = client.post(
        "/api/utilisateurs/modifier-email/confirmer", json={"code": codes_email[cible]}, headers=_h(u["token"])
    )
    assert r.status_code == 400
    assert client.get("/api/utilisateurs/moi", headers=_h(u["token"])).json()["email_en_attente"] is None


def test_anti_harcelement_d_une_adresse(client, inscrire):
    cible = _nouvel_email()
    statuts = [_demander(client, inscrire(), cible).status_code for _ in range(4)]
    assert statuts[:3] == [200, 200, 200] and statuts[3] == 429
