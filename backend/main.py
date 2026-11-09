import os
import shutil
import string
import random
import jwt
from datetime import datetime, timedelta, timezone
from typing import List

from fastapi import FastAPI, Depends, HTTPException, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordBearer
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from passlib.context import CryptContext

import models
import schemas
from database import engine, get_db

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
SECRET_KEY = "Cle_Secrete_TransferExclus_Super_Securisee"
ALGORITHM = "HS256"
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="api/utilisateurs/connexion")

models.Base.metadata.create_all(bind=engine)
os.makedirs("uploads", exist_ok=True)

app = FastAPI(title="TransferExclus API", version="2.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"], 
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

def get_utilisateur_actuel(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)):
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id: str = payload.get("sub")
        if user_id is None:
            raise HTTPException(status_code=401, detail="Passeport invalide.")
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail="Passeport expiré ou corrompu.")
        
    user = db.query(models.Utilisateur).filter(models.Utilisateur.id == int(user_id)).first()
    if user is None:
        raise HTTPException(status_code=401, detail="Utilisateur introuvable.")
    return user

@app.get("/")
def lire_racine():
    return {"message": "Le moteur FastAPI de TransferExclus est en ligne !"}

# --- UTILISATEURS ---
@app.post("/api/utilisateurs/inscription", response_model=schemas.UtilisateurResponse)
def inscrire_utilisateur(user: schemas.UtilisateurCreate, db: Session = Depends(get_db)):
    utilisateur_existant = db.query(models.Utilisateur).filter(
        (models.Utilisateur.pseudo == user.pseudo) | (models.Utilisateur.email == user.email)
    ).first()
    if utilisateur_existant:
        raise HTTPException(status_code=400, detail="Ce pseudo ou cet email est déjà utilisé.")

    mot_de_passe_crypte = pwd_context.hash(user.mot_de_passe)
    nouvel_utilisateur = models.Utilisateur(pseudo=user.pseudo, email=user.email, mot_de_passe=mot_de_passe_crypte)
    db.add(nouvel_utilisateur)
    db.commit()
    db.refresh(nouvel_utilisateur)
    return nouvel_utilisateur

@app.post("/api/utilisateurs/connexion")
def connecter_utilisateur(user: schemas.UtilisateurLogin, db: Session = Depends(get_db)):
    db_user = db.query(models.Utilisateur).filter(models.Utilisateur.email == user.email).first()
    if not db_user or not pwd_context.verify(user.mot_de_passe, db_user.mot_de_passe):
        raise HTTPException(status_code=401, detail="Email ou mot de passe incorrect.")
        
    expiration = datetime.now(timezone.utc) + timedelta(minutes=1440)
    donnees_token = {"sub": str(db_user.id), "pseudo": db_user.pseudo, "exp": expiration}
    token = jwt.encode(donnees_token, SECRET_KEY, algorithm=ALGORITHM)
    return {"access_token": token, "token_type": "bearer", "pseudo": db_user.pseudo}

# --- BIBLIOTHEQUE ---
@app.post("/api/bibliotheque/upload")
def uploader_piste(fichier: UploadFile = File(...), utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel), db: Session = Depends(get_db)):
    extensions_valides = [".mp3", ".wav", ".flac"]
    ext = os.path.splitext(fichier.filename)[1].lower()
    if ext not in extensions_valides:
        raise HTTPException(status_code=400, detail="Format non autorisé.")

    nom_propre = f"user_{utilisateur_actuel.id}_{fichier.filename.replace(' ', '_')}"
    chemin_complet = os.path.join("uploads", nom_propre)

    with open(chemin_complet, "wb+") as buffer:
        shutil.copyfileobj(fichier.file, buffer)

    nouvelle_piste = models.Piste(nom_fichier=fichier.filename, chemin_fichier=chemin_complet, utilisateur_id=utilisateur_actuel.id)
    db.add(nouvelle_piste)
    db.commit()
    db.refresh(nouvelle_piste)
    return {"statut": "succès", "message": "Piste sauvegardée !", "id_piste": nouvelle_piste.id}

@app.get("/api/bibliotheque/mes-pistes", response_model=List[schemas.PisteResponse])
def recuperer_mes_pistes(utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel), db: Session = Depends(get_db)):
    return db.query(models.Piste).filter(models.Piste.utilisateur_id == utilisateur_actuel.id).order_by(models.Piste.date_ajout.desc()).all()

@app.get("/api/bibliotheque/telecharger/{piste_id}")
def telecharger_piste(piste_id: int, utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel), db: Session = Depends(get_db)):
    piste = db.query(models.Piste).filter(models.Piste.id == piste_id, models.Piste.utilisateur_id == utilisateur_actuel.id).first()
    if not piste or not os.path.exists(piste.chemin_fichier):
        raise HTTPException(status_code=404, detail="Piste introuvable.")
    return FileResponse(path=piste.chemin_fichier, filename=piste.nom_fichier, media_type="application/octet-stream")

# --- SALLE D'ÉCHANGE ---
@app.post("/api/echanges/creer", response_model=schemas.EchangeResponse)
def creer_echange(utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel), db: Session = Depends(get_db)):
    lettres_chiffres = string.ascii_uppercase + string.digits
    code_unique = ''.join(random.choice(lettres_chiffres) for i in range(6))
    
    nouvel_echange = models.Echange(code=code_unique, createur_id=utilisateur_actuel.id)
    db.add(nouvel_echange)
    db.commit()
    db.refresh(nouvel_echange)
    return nouvel_echange

@app.get("/api/echanges/historique/mes-salles")
def recuperer_historique(utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel), db: Session = Depends(get_db)):
    echanges = db.query(models.Echange).filter(
        (models.Echange.createur_id == utilisateur_actuel.id) | 
        (models.Echange.invite_id == utilisateur_actuel.id)
    ).order_by(models.Echange.date_creation.desc()).all()

    resultat = []
    for e in echanges:
        mon_role = "Créateur" if e.createur_id == utilisateur_actuel.id else "Invité"
        autre_id = e.invite_id if mon_role == "Créateur" else e.createur_id
        autre_dj = "En attente..."
        if autre_id:
            autre_user = db.query(models.Utilisateur).filter(models.Utilisateur.id == autre_id).first()
            if autre_user:
                autre_dj = autre_user.pseudo
        resultat.append({
            "id": e.id, "code": e.code, "statut": e.statut,
            "date": str(e.date_creation).split()[0] if e.date_creation else "Récente",
            "mon_role": mon_role, "autre_dj": autre_dj
        })
    return resultat

@app.get("/api/echanges/{code}")
def obtenir_echange(code: str, utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel), db: Session = Depends(get_db)):
    echange = db.query(models.Echange).filter(models.Echange.code == code).first()
    if not echange:
        raise HTTPException(status_code=404, detail="Cette salle n'existe pas.")

    if echange.createur_id != utilisateur_actuel.id:
        if echange.invite_id is None:
            echange.invite_id = utilisateur_actuel.id
            db.commit()
        elif echange.invite_id != utilisateur_actuel.id:
            raise HTTPException(status_code=403, detail="Cette salle est déjà pleine.")

    createur = db.query(models.Utilisateur).filter(models.Utilisateur.id == echange.createur_id).first()
    invite = db.query(models.Utilisateur).filter(models.Utilisateur.id == echange.invite_id).first() if echange.invite_id else None
    piste_c = db.query(models.Piste).filter(models.Piste.id == echange.piste_createur_id).first() if echange.piste_createur_id else None
    piste_i = db.query(models.Piste).filter(models.Piste.id == echange.piste_invite_id).first() if echange.piste_invite_id else None

    return {
        "id": echange.id,
        "code": echange.code,
        "statut": echange.statut,
        "createur_pseudo": createur.pseudo if createur else "Inconnu",
        "invite_pseudo": invite.pseudo if invite else None,
        "mon_role": "createur" if echange.createur_id == utilisateur_actuel.id else "invite",
        "piste_createur_nom": piste_c.nom_fichier if piste_c else None,
        "piste_invite_nom": piste_i.nom_fichier if piste_i else None,
        "validation_createur": echange.validation_createur,
        "validation_invite": echange.validation_invite
    }

@app.put("/api/echanges/{code}/choisir-piste")
def choisir_piste_echange(code: str, choix: schemas.ChoixPiste, utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel), db: Session = Depends(get_db)):
    echange = db.query(models.Echange).filter(models.Echange.code == code).first()
    if not echange:
        raise HTTPException(status_code=404, detail="Salle introuvable.")
    if echange.createur_id == utilisateur_actuel.id:
        echange.piste_createur_id = choix.piste_id
    elif echange.invite_id == utilisateur_actuel.id:
        echange.piste_invite_id = choix.piste_id
    else:
        raise HTTPException(status_code=403, detail="Vous n'êtes pas dans cette salle.")
    db.commit()
    return {"statut": "succès"}

@app.put("/api/echanges/{code}/valider")
def valider_echange(code: str, utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel), db: Session = Depends(get_db)):
    echange = db.query(models.Echange).filter(models.Echange.code == code).first()
    if not echange:
        raise HTTPException(status_code=404, detail="Salle introuvable.")
    if echange.createur_id == utilisateur_actuel.id:
        echange.validation_createur = True
    elif echange.invite_id == utilisateur_actuel.id:
        echange.validation_invite = True
    else:
        raise HTTPException(status_code=403, detail="Non autorisé.")
    if echange.validation_createur and echange.validation_invite:
        echange.statut = "termine"
    db.commit()
    return {"statut": "succès"}

@app.get("/api/echanges/{code}/telecharger")
def telecharger_piste_echange(code: str, utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel), db: Session = Depends(get_db)):
    echange = db.query(models.Echange).filter(models.Echange.code == code).first()
    if not echange or echange.statut != "termine":
        raise HTTPException(status_code=403, detail="Échange non terminé.")
    
    if echange.createur_id == utilisateur_actuel.id:
        piste_id = echange.piste_invite_id
    elif echange.invite_id == utilisateur_actuel.id:
        piste_id = echange.piste_createur_id
    else:
        raise HTTPException(status_code=403, detail="Non autorisé.")
        
    piste = db.query(models.Piste).filter(models.Piste.id == piste_id).first()
    if not piste or not os.path.exists(piste.chemin_fichier):
        raise HTTPException(status_code=404, detail="La musique n'existe plus dans la base de données.")
        
    nom_propre = f"EXCLU_{piste.nom_fichier}"
    return FileResponse(path=piste.chemin_fichier, filename=nom_propre, media_type="application/octet-stream")

@app.get("/api/echanges/{code}/ecouter/{role}")
def ecouter_piste_echange(code: str, role: str, token: str, db: Session = Depends(get_db)):
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id = int(payload.get("sub"))
    except Exception:
        raise HTTPException(status_code=401, detail="Token invalide")

    echange = db.query(models.Echange).filter(models.Echange.code == code).first()
    if not echange:
        raise HTTPException(status_code=404, detail="Salle introuvable.")

    if user_id not in [echange.createur_id, echange.invite_id]:
        raise HTTPException(status_code=403, detail="Non autorisé.")

    piste_id = echange.piste_createur_id if role == "createur" else echange.piste_invite_id
    if not piste_id:
        raise HTTPException(status_code=404, detail="Piste non choisie.")

    piste = db.query(models.Piste).filter(models.Piste.id == piste_id).first()
    if not piste or not os.path.exists(piste.chemin_fichier):
        raise HTTPException(status_code=404, detail="Fichier introuvable.")

    return FileResponse(path=piste.chemin_fichier, media_type="audio/mpeg")

# ==========================================
# NOUVEAU : TRANSFERTS CLASSIQUES (ENVOI DIRECT)
# ==========================================
@app.post("/api/transferts/creer", response_model=schemas.TransfertResponse)
def creer_transfert(
    donnees: schemas.TransfertCreate,
    utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel),
    db: Session = Depends(get_db)
):
    piste = db.query(models.Piste).filter(
        models.Piste.id == donnees.piste_id,
        models.Piste.utilisateur_id == utilisateur_actuel.id
    ).first()
    if not piste:
        raise HTTPException(status_code=404, detail="Piste introuvable dans votre bibliothèque.")

    lettres_chiffres = string.ascii_uppercase + string.digits
    code_unique = ''.join(random.choice(lettres_chiffres) for i in range(6))

    nouveau_transfert = models.Transfert(
        code=code_unique,
        createur_id=utilisateur_actuel.id,
        piste_id=piste.id
    )
    db.add(nouveau_transfert)
    db.commit()
    db.refresh(nouveau_transfert)
    return nouveau_transfert

@app.get("/api/transferts/{code}")
def obtenir_transfert(code: str, db: Session = Depends(get_db)):
    transfert = db.query(models.Transfert).filter(models.Transfert.code == code).first()
    if not transfert:
        raise HTTPException(status_code=404, detail="Ce transfert n'existe pas ou a expiré.")

    createur = db.query(models.Utilisateur).filter(models.Utilisateur.id == transfert.createur_id).first()
    piste = db.query(models.Piste).filter(models.Piste.id == transfert.piste_id).first()

    if not piste or not os.path.exists(piste.chemin_fichier):
        raise HTTPException(status_code=404, detail="Le fichier audio n'est plus disponible sur le serveur.")

    return {
        "id": transfert.id,
        "code": transfert.code,
        "createur_pseudo": createur.pseudo if createur else "DJ Anonyme",
        "nom_fichier": piste.nom_fichier,
        "telechargements": transfert.telechargements,
        "date_creation": str(transfert.date_creation).split()[0] if transfert.date_creation else "Récente"
    }

@app.get("/api/transferts/{code}/ecouter")
def ecouter_transfert(code: str, db: Session = Depends(get_db)):
    transfert = db.query(models.Transfert).filter(models.Transfert.code == code).first()
    if not transfert:
        raise HTTPException(status_code=404, detail="Transfert introuvable.")
    piste = db.query(models.Piste).filter(models.Piste.id == transfert.piste_id).first()
    if not piste or not os.path.exists(piste.chemin_fichier):
        raise HTTPException(status_code=404, detail="Fichier introuvable.")
    return FileResponse(path=piste.chemin_fichier, media_type="audio/mpeg")

@app.get("/api/transferts/{code}/telecharger")
def telecharger_transfert(code: str, db: Session = Depends(get_db)):
    transfert = db.query(models.Transfert).filter(models.Transfert.code == code).first()
    if not transfert:
        raise HTTPException(status_code=404, detail="Transfert introuvable.")
    piste = db.query(models.Piste).filter(models.Piste.id == transfert.piste_id).first()
    if not piste or not os.path.exists(piste.chemin_fichier):
        raise HTTPException(status_code=404, detail="Fichier introuvable.")

    transfert.telechargements += 1
    db.commit()

    return FileResponse(path=piste.chemin_fichier, filename=piste.nom_fichier, media_type="application/octet-stream")