"""Tâches de fond périodiques (veille YouTube, purges RGPD / anti-saturation)."""

import asyncio
import logging

from src.amis.service import purger_messages_amis_lus_48h
from src.audit.service import purger_audit_logs_expires
from src.config import settings
from src.database import SessionLocal
from src.echanges.service import purger_tchats_expires_sans_signalement
from src.utilisateurs.service import purger_invites_ephemeres_inactifs
from src.utilisateurs.verification import purger_comptes_non_confirmes
from src.youtube import scanner as youtube_scanner
from src.youtube.models import ChaineYoutubeSurveillee

logger = logging.getLogger(__name__)


def executer_maintenance() -> None:
    db = SessionLocal()
    try:
        for tache in (
            purger_tchats_expires_sans_signalement,
            purger_messages_amis_lus_48h,
            purger_invites_ephemeres_inactifs,
            purger_comptes_non_confirmes,
        ):
            try:
                tache(db)
            except Exception:
                db.rollback()
                logger.exception("Échec de la tâche de maintenance %s", tache.__name__)
        purger_audit_logs_expires(db, delai_jours=365)
    finally:
        db.close()


def _executer_passe_youtube() -> None:
    db = SessionLocal()
    try:
        nb_actives = (
            db.query(ChaineYoutubeSurveillee)
            .filter(ChaineYoutubeSurveillee.active == True)  # noqa: E712
            .count()
        )
        if nb_actives > 0:
            youtube_scanner.executer_scan_youtube(db, limite_par_chaine=8)
    except Exception:
        logger.exception("Échec de la passe du scanner YouTube")
    finally:
        db.close()


async def _boucle(nom: str, fonction, intervalle: int, delai_initial: int) -> None:
    await asyncio.sleep(delai_initial)
    while True:
        try:
            await asyncio.to_thread(fonction)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Erreur dans la tâche de fond %s", nom)
        await asyncio.sleep(intervalle)


def demarrer_taches_de_fond() -> list[asyncio.Task]:
    taches = [
        asyncio.create_task(_boucle("maintenance", executer_maintenance, settings.MAINTENANCE_INTERVAL_SECONDS, 5))
    ]
    if settings.YOUTUBE_SCANNER_ENABLED:
        taches.append(
            asyncio.create_task(_boucle("youtube", _executer_passe_youtube, settings.YOUTUBE_SCAN_INTERVAL_SECONDS, 15))
        )
    return taches


async def arreter_taches_de_fond(taches: list[asyncio.Task]) -> None:
    for t in taches:
        t.cancel()
    for t in taches:
        try:
            await t
        except asyncio.CancelledError:
            pass
