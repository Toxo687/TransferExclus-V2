from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from passlib.context import CryptContext
import jwt
from datetime import datetime, timedelta, timezone
import models
import schemas
from database import engine, get_db
import os
import shutil
from fastapi import UploadFile, File
from fastapi.security import OAuth2PasswordBearer

# Initialisation du moteur de cryptage (hachage bcrypt)
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
SECRET_KEY = "Cle_Secrete_TransferExclus_Super_Securisee" # Le sceau de ton passeport
ALGORITHM = "HS256"
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="api/utilisateurs/connexion")

# Création des tables si elles n'existent pas
models.Base.metadata.create_all(bind=engine)

app = FastAPI(title="TransferExclus API", version="2.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"], 
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/")
def lire_racine():
    return {"message": "Le moteur FastAPI de TransferExclus est en ligne !"}

@app.get("/api/test-route")
def test_connexion():
    return {"statut": "succès", "donnees": "La connexion Vue <-> FastAPI fonctionne !"}

# ==========================================
# ROUTES UTILISATEURS
# ==========================================

@app.post("/api/utilisateurs/inscription", response_model=schemas.UtilisateurResponse)
def inscrire_utilisateur(user: schemas.UtilisateurCreate, db: Session = Depends(get_db)):
    
    # 1. Vérifier si le pseudo ou l'email existe déjà dans la base
    utilisateur_existant = db.query(models.Utilisateur).filter(
        (models.Utilisateur.pseudo == user.pseudo) | (models.Utilisateur.email == user.email)
    ).first()
    
    if utilisateur_existant:
        raise HTTPException(status_code=400, detail="Ce pseudo ou cet email est déjà utilisé.")

    # 2. Crypter le mot de passe
    mot_de_passe_crypte = pwd_context.hash(user.mot_de_passe)

    # 3. Préparer le nouvel utilisateur
    nouvel_utilisateur = models.Utilisateur(
        pseudo=user.pseudo,
        email=user.email,
        mot_de_passe=mot_de_passe_crypte
    )

    # 4. Sauvegarder dans MySQL
    db.add(nouvel_utilisateur)
    db.commit()
    db.refresh(nouvel_utilisateur) # Récupère l'ID généré par MySQL

    return nouvel_utilisateur

@app.post("/api/utilisateurs/connexion")
def connecter_utilisateur(user: schemas.UtilisateurLogin, db: Session = Depends(get_db)):
    
    # 1. Vérifier si l'email existe
    db_user = db.query(models.Utilisateur).filter(models.Utilisateur.email == user.email).first()
    
    # 2. Vérifier si le mot de passe correspond au hash dans la BDD
    if not db_user or not pwd_context.verify(user.mot_de_passe, db_user.mot_de_passe):
        raise HTTPException(status_code=401, detail="Email ou mot de passe incorrect.")
        
    # 3. Créer le Token JWT (Valable 24 heures)
    expiration = datetime.now(timezone.utc) + timedelta(minutes=1440)
    donnees_token = {
        "sub": str(db_user.id), 
        "pseudo": db_user.pseudo, 
        "exp": expiration
    }
    
    # On tamponne le passeport avec notre clé secrète
    token = jwt.encode(donnees_token, SECRET_KEY, algorithm=ALGORITHM)
    
    return {"access_token": token, "token_type": "bearer", "pseudo": db_user.pseudo}

# ==========================================
# SÉCURITÉ : VÉRIFICATION DU TOKEN
# ==========================================
def get_utilisateur_actuel(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)):
    try:
        # On déchiffre le badge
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

# ==========================================
# ROUTES BIBLIOTHÈQUE / UPLOAD
# ==========================================

# On crée le dossier physique s'il n'existe pas
os.makedirs("uploads", exist_ok=True)

@app.post("/api/bibliotheque/upload")
def uploader_piste(
    fichier: UploadFile = File(...), 
    utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel),
    db: Session = Depends(get_db)
):
    # 1. Sécurité : Vérifier l'extension du fichier (optionnel mais recommandé)
    extensions_valides = [".mp3", ".wav", ".flac"]
    ext = os.path.splitext(fichier.filename)[1].lower()
    if ext not in extensions_valides:
        raise HTTPException(status_code=400, detail="Format non autorisé. Seuls MP3, WAV et FLAC sont acceptés.")

    # 2. Nettoyer le nom du fichier et créer le chemin
    # (On ajoute l'ID de l'utilisateur pour éviter que deux fichiers de même nom s'écrasent)
    nom_propre = f"user_{utilisateur_actuel.id}_{fichier.filename.replace(' ', '_')}"
    chemin_complet = os.path.join("uploads", nom_propre)

    # 3. Sauvegarder physiquement le fichier sur ton disque dur
    with open(chemin_complet, "wb+") as buffer:
        shutil.copyfileobj(fichier.file, buffer)

    # 4. Sauvegarder la trace dans la base de données
    nouvelle_piste = models.Piste(
        nom_fichier=fichier.filename,
        chemin_fichier=chemin_complet,
        utilisateur_id=utilisateur_actuel.id
    )
    
    db.add(nouvelle_piste)
    db.commit()
    db.refresh(nouvelle_piste)

    return {"statut": "succès", "message": "Piste sauvegardée !", "id_piste": nouvelle_piste.id}