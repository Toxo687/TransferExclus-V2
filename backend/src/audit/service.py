import json
import os
import threading
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import Request
from sqlalchemy.orm import Session

from src.config import DOSSIER_LOGS
from src.security import extraire_ip_client
from src.utilisateurs.models import Utilisateur
from src.validators import nettoyer_texte_utilisateur

_LOG_FILE_LOCK = threading.Lock()


def enregistrer_log(
    db: Optional[Session],
    categorie: str,
    action: str,
    request: Optional[Request] = None,
    utilisateur: Optional[Utilisateur] = None,
    utilisateur_id: Optional[int] = None,
    utilisateur_pseudo: Optional[str] = None,
    cible: Optional[Utilisateur] = None,
    cible_utilisateur_id: Optional[int] = None,
    cible_pseudo: Optional[str] = None,
    ressource_type: Optional[str] = None,
    ressource_id: Optional[str] = None,
    contenu: Optional[str] = None,
    metadonnees: Optional[dict] = None,
    commit: bool = False,
):
    """
    Écrit un événement d'audit serveur dans un fichier journalier `backend/logs/YYYY-MM-DD.log`.
    Format texte structuré (1 ligne par événement, thread-safe, UTF-8).
    Ne bloque jamais l'action principale et ne journalise jamais de mot de passe ou de jeton secret.
    """
    try:
        maintenant = datetime.now(timezone.utc)
        nom_fichier = f"{maintenant.strftime('%Y-%m-%d')}.log"
        chemin_fichier = os.path.join(DOSSIER_LOGS, nom_fichier)

        uid = utilisateur.id if utilisateur else utilisateur_id
        upseudo = utilisateur.pseudo if utilisateur else utilisateur_pseudo
        cid = cible.id if cible else cible_utilisateur_id
        cpseudo = cible.pseudo if cible else cible_pseudo

        ip = extraire_ip_client(request) if request else None
        ua = None
        if request:
            ua_raw = request.headers.get("user-agent") or ""
            ua = nettoyer_texte_utilisateur(ua_raw, max_len=200) or None

        def _echapper_ligne(val: str, max_len: int = 1500) -> str:
            propre = str(val).replace("\x00", "").replace("\r", " ").replace("\n", "\\n")
            return propre[:max_len]

        parties = [
            f"[{maintenant.strftime('%Y-%m-%d %H:%M:%S')} UTC]",
            f"[{_echapper_ligne(categorie or 'systeme', 40)}]",
            f"[{_echapper_ligne(action or 'evenement', 80)}]",
        ]

        if upseudo or uid is not None:
            parties.append(f"user={_echapper_ligne(upseudo or 'Anonyme', 60)}(id={uid if uid is not None else '-'})")
        else:
            parties.append("user=Anonyme")

        if cpseudo or cid is not None:
            parties.append(f"cible={_echapper_ligne(cpseudo or '-', 60)}(id={cid if cid is not None else '-'})")

        if ip:
            parties.append(f"ip={_echapper_ligne(ip, 64)}")

        if ressource_type or ressource_id is not None:
            parties.append(
                f"res={_echapper_ligne(ressource_type or 'item', 40)}#{_echapper_ligne(ressource_id if ressource_id is not None else '-', 80)}"
            )

        details = []
        if contenu is not None and str(contenu).strip():
            details.append(f'contenu="{_echapper_ligne(contenu, 1500)}"')
        if metadonnees is not None:
            try:
                details.append(f"meta={_echapper_ligne(json.dumps(metadonnees, ensure_ascii=False), 1200)}")
            except Exception:
                pass
        if ua:
            details.append(f'ua="{_echapper_ligne(ua, 200)}"')

        ligne = " ".join(parties)
        if details:
            ligne = f"{ligne} | {' | '.join(details)}"

        os.makedirs(DOSSIER_LOGS, exist_ok=True)
        with _LOG_FILE_LOCK:
            with open(chemin_fichier, "a", encoding="utf-8") as f:
                f.write(ligne + "\n")
    except Exception:
        pass


def purger_audit_logs_expires(db: Session = None, delai_jours: int = 365) -> int:
    """
    Purge les fichiers journaux journaliers (`backend/logs/YYYY-MM-DD.log`) âgés de plus de 1 an (365 jours).
    """
    nb_supprimes = 0
    if not os.path.isdir(DOSSIER_LOGS):
        return 0
    date_seuil = (datetime.now(timezone.utc) - timedelta(days=delai_jours)).date()
    for nom in os.listdir(DOSSIER_LOGS):
        if not nom.endswith(".log") or len(nom) != 14:
            continue
        try:
            date_fichier = datetime.strptime(nom[:10], "%Y-%m-%d").date()
        except ValueError:
            continue
        if date_fichier < date_seuil:
            chemin = os.path.join(DOSSIER_LOGS, nom)
            try:
                os.remove(chemin)
                nb_supprimes += 1
            except OSError:
                pass
    return nb_supprimes
