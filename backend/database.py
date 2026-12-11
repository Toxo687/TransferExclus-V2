import os

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

# Charge les variables sensibles depuis backend/.env (non suivi par Git)
load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))

SQLALCHEMY_DATABASE_URL = (os.getenv("DATABASE_URL") or "").strip()
if not SQLALCHEMY_DATABASE_URL:
    raise RuntimeError(
        "Variable d'environnement DATABASE_URL manquante. "
        "Renseignez DATABASE_URL dans backend/.env (voir backend/.env.example)."
    )

engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    pool_pre_ping=True,
    pool_recycle=1800,
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
