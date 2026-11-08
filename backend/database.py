from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base

# Remplace "root" et "" par tes vrais identifiants si tu as un mot de passe sur ton serveur local
SQLALCHEMY_DATABASE_URL = "mysql+pymysql://root:Weika2021@localhost:3306/transferexclus_v2"

engine = create_engine(SQLALCHEMY_DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

# Fonction magique qui ouvrira et fermera la connexion SQL à chaque requête web
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()