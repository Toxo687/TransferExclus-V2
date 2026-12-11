import os
import re
import tempfile
import threading
import urllib.parse
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

import audio_matcher
import core
import database
import models

SCAN_LOCK = threading.Lock()

ETAT_SCANNER: Dict[str, Any] = {
    "en_cours": False,
    "intervalle_minutes": 15,
    "dernier_scan": None,
    "dernier_bilan": None,
}

REGEX_VIDEO_ID_YT_STRICT = re.compile(r"^[A-Za-z0-9_-]{11}$")
YT_ALLOWED_EXTRACTORS = [
    "youtube",
    "youtube:tab",
    "youtube:playlist",
    "youtube:user",
    "youtube:consent",
]


def chemin_empreinte_youtube(video_id: str) -> str:
    os.makedirs(core.DOSSIER_FINGERPRINTS, exist_ok=True)
    return os.path.join(core.DOSSIER_FINGERPRINTS, f"yt_{video_id}.json")


def est_hote_youtube_valide(url_brute: str) -> bool:
    try:
        parsed = urllib.parse.urlparse((url_brute or "").strip())
        if parsed.scheme not in ("http", "https"):
            return False
        host = (parsed.hostname or "").lower()
        return host == "youtube.com" or host.endswith(".youtube.com") or host == "youtu.be"
    except Exception:
        return False


def extraire_video_id_youtube(url_brute: str) -> Optional[str]:
    if not url_brute:
        return None
    texte = url_brute.strip()
    if not est_hote_youtube_valide(texte):
        return None
    patterns = [
        r"(?:v=|/v/|youtu\.be/|/shorts/|/embed/)([A-Za-z0-9_-]{11})",
    ]
    for pat in patterns:
        m = re.search(pat, texte)
        if m and REGEX_VIDEO_ID_YT_STRICT.match(m.group(1)):
            return m.group(1)
    return None


def normaliser_url_chaine_youtube(url_brute: str) -> str:
    """
    Normalise une adresse ou un identifiant @handle de chaîne YouTube
    vers une URL propre exploitable par le scanner (onglet /videos).
    """
    texte = (url_brute or "").strip()
    if not texte:
        raise ValueError("Veuillez saisir l'adresse ou l'identifiant (@chaine) de la chaîne YouTube.")

    if texte.startswith("@"):
        handle = texte.split("/")[0].strip()
        if len(handle) < 2:
            raise ValueError("Identifiant @chaine YouTube invalide.")
        return f"https://www.youtube.com/{handle}/videos"

    if not texte.startswith(("http://", "https://")):
        texte = "https://" + texte

    parsed = urllib.parse.urlparse(texte)
    host = (parsed.hostname or "").lower()
    if not (
        host == "youtube.com"
        or host.endswith(".youtube.com")
        or host == "youtu.be"
    ):
        raise ValueError("L'adresse fournie doit être une chaîne YouTube valide (youtube.com).")

    if extraire_video_id_youtube(texte):
        raise ValueError(
            "Ceci est le lien d'une vidéo unique. Pour surveiller une chaîne, indiquez l'URL de la chaîne (ex. https://www.youtube.com/@MoozVibes)."
        )

    chemin = (parsed.path or "").rstrip("/")
    if not chemin or chemin == "/":
        raise ValueError("Veuillez préciser le nom ou l'identifiant de la chaîne YouTube dans l'URL.")

    if not chemin.endswith(("/videos", "/streams", "/shorts", "/releases")):
        chemin = f"{chemin}/videos"

    return f"https://www.youtube.com{chemin}"


def marquer_fichier_sorti_sur_youtube_et_notifier_premium(
    db: Session,
    fichier_audio: models.FichierAudio,
    url_youtube: str,
    titre_youtube: str,
    nom_chaine: Optional[str] = None,
) -> int:
    """
    Marque un fichier du coffre-fort comme désormais disponible sur YouTube
    et envoie une notification cloche EXCLUSIVEMENT aux possesseurs Premium.
    Les comptes Gratuits et Invités ne reçoivent aucune alerte.
    """
    deja_detecte = bool(fichier_audio.youtube_detecte)
    fichier_audio.youtube_detecte = True
    fichier_audio.youtube_url = (url_youtube or "")[:400] or None
    fichier_audio.youtube_titre = (titre_youtube or fichier_audio.nom_original)[:300]
    if nom_chaine:
        fichier_audio.youtube_chaine_nom = nom_chaine[:150]
    if not fichier_audio.youtube_date_detection:
        fichier_audio.youtube_date_detection = datetime.now(timezone.utc)
    db.flush()

    if deja_detecte:
        return 0

    possessions = (
        db.query(models.EntreeBibliotheque)
        .filter(models.EntreeBibliotheque.fichier_id == fichier_audio.id)
        .all()
    )

    source_txt = f"{nom_chaine} — « {fichier_audio.youtube_titre} »" if nom_chaine else f"« {fichier_audio.youtube_titre} »"
    nb_notifies = 0

    for pos in possessions:
        proprietaire = (
            db.query(models.Utilisateur)
            .filter(models.Utilisateur.id == pos.utilisateur_id)
            .first()
        )
        if not proprietaire or proprietaire.est_invite or proprietaire.en_quarantaine:
            continue

        est_prem = core.synchroniser_statut_premium(db, proprietaire, commit=False)
        if not est_prem:
            continue

        core.creer_notification(
            db=db,
            utilisateur_id=proprietaire.id,
            titre="Ex-exclu détectée sur YouTube",
            message=(
                f"Votre morceau « {pos.nom_affiche or fichier_audio.nom_original} » vient de sortir sur YouTube "
                f"({source_txt}). Vous pouvez supprimer cette ex-exclu en un clic depuis votre bibliothèque."
            )[:600],
            lien="/bibliotheque",
        )
        nb_notifies += 1

    return nb_notifies


def comparer_empreinte_youtube_au_coffre(
    db: Session,
    sig_youtube: Dict[str, Any],
    url_youtube: str,
    titre_youtube: str,
    nom_chaine: Optional[str] = None,
    cache_empreintes_coffre: Optional[Dict[int, Dict[str, Any]]] = None,
) -> Tuple[List[models.FichierAudio], float, int]:
    """
    Compare l'empreinte acoustique d'une vidéo YouTube à l'ensemble des pistes hébergées
    sur TrackDeck (même si le titre YouTube n'a aucun rapport avec le nom du fichier).
    """
    duree_yt = float(sig_youtube.get("duree_sec", 0.0))
    if duree_yt < 10.0:
        return [], 0.0, 0

    candidats_coffre = (
        db.query(models.FichierAudio)
        .filter(
            (models.FichierAudio.youtube_detecte == False)
            | (models.FichierAudio.youtube_detecte.is_(None))
        )
        .all()
    )

    correspondances: List[models.FichierAudio] = []
    meilleur_score = 0.0
    total_notifies = 0

    for fich in candidats_coffre:
        sig_vault = None
        if cache_empreintes_coffre is not None and fich.id in cache_empreintes_coffre:
            sig_vault = cache_empreintes_coffre[fich.id]
        else:
            sig_vault = audio_matcher.obtenir_ou_creer_empreinte_coffre(
                fich.chemin_disque,
                fich.hash_sha256,
                core.DOSSIER_FINGERPRINTS,
            )
            if cache_empreintes_coffre is not None and sig_vault is not None:
                cache_empreintes_coffre[fich.id] = sig_vault

        if not sig_vault:
            continue

        res = audio_matcher.comparer_deux_empreintes(
            sig_vault,
            sig_youtube,
            exiger_duree_minimale_candidat=False,
            mode_strict_youtube=True,
        )
        conf = float(res.get("confiance", 0.0))
        if conf > meilleur_score:
            meilleur_score = conf

        if res.get("correspondance"):
            correspondances.append(fich)
            total_notifies += marquer_fichier_sorti_sur_youtube_et_notifier_premium(
                db=db,
                fichier_audio=fich,
                url_youtube=url_youtube,
                titre_youtube=titre_youtube,
                nom_chaine=nom_chaine,
            )

    return correspondances, round(meilleur_score, 3), total_notifies


def verifier_fichier_unique_contre_cache_youtube(fichier_id: int) -> bool:
    """
    Appelé automatiquement en tâche de fond juste après l'upload d'un nouveau morceau :
    compare immédiatement le fichier uploadé à TOUTES les empreintes YouTube déjà indexées
    dans `videos_youtube_scannees`, sans retélécharger aucune vidéo YouTube !
    """
    db = database.SessionLocal()
    try:
        fich = (
            db.query(models.FichierAudio)
            .filter(models.FichierAudio.id == fichier_id)
            .first()
        )
        if not fich or fich.youtube_detecte or not fich.chemin_disque or not os.path.exists(fich.chemin_disque):
            return False

        videos_cache = (
            db.query(models.VideoYoutubeScannee)
            .order_by(models.VideoYoutubeScannee.date_scan.desc())
            .all()
        )
        if not videos_cache:
            return False

        sig_vault = audio_matcher.obtenir_ou_creer_empreinte_coffre(
            fich.chemin_disque,
            fich.hash_sha256,
            core.DOSSIER_FINGERPRINTS,
        )
        if not sig_vault:
            return False

        chaines_map = {
            c.id: c.nom
            for c in db.query(models.ChaineYoutubeSurveillee).all()
        }

        for vid in videos_cache:
            chemin_fp = vid.chemin_empreinte or chemin_empreinte_youtube(vid.video_id)
            if not os.path.exists(chemin_fp):
                continue
            try:
                sig_yt = audio_matcher.charger_empreinte_json(chemin_fp)
            except Exception:
                continue

            res = audio_matcher.comparer_deux_empreintes(
                sig_vault,
                sig_yt,
                exiger_duree_minimale_candidat=False,
                mode_strict_youtube=True,
            )
            if res.get("correspondance"):
                nom_chaine = chaines_map.get(vid.chaine_id, "YouTube") if vid.chaine_id else "YouTube"
                marquer_fichier_sorti_sur_youtube_et_notifier_premium(
                    db=db,
                    fichier_audio=fich,
                    url_youtube=vid.url_youtube,
                    titre_youtube=vid.titre_youtube,
                    nom_chaine=nom_chaine,
                )
                if not vid.fichier_correspondant_id:
                    vid.fichier_correspondant_id = fich.id
                vid.score_confiance = max(
                    float(vid.score_confiance or 0.0),
                    float(res.get("confiance", 0.0)),
                )
                db.commit()
                return True
        return False
    except Exception as err:
        print(f"[Scanner YouTube Upload Check] {err}")
        return False
    finally:
        db.close()


def _comparer_coffre_contre_toutes_empreintes_cache(
    db: Session,
    cache_coffre: Dict[int, Dict[str, Any]],
) -> Tuple[int, int]:
    """
    Passe ultra-rapide (100 % locale, 0 appel réseau) qui recroise tous les morceaux
    non encore détectés du coffre contre toutes les empreintes YouTube déjà en cache.
    Garantit qu'un morceau uploadé APRÈS le premier scan d'une chaîne soit bien détecté !
    """
    candidats = (
        db.query(models.FichierAudio)
        .filter(
            (models.FichierAudio.youtube_detecte == False)
            | (models.FichierAudio.youtube_detecte.is_(None))
        )
        .all()
    )
    if not candidats:
        return 0, 0

    videos = (
        db.query(models.VideoYoutubeScannee)
        .order_by(models.VideoYoutubeScannee.date_scan.desc())
        .all()
    )
    if not videos:
        return 0, 0

    chaines_map = {
        c.id: c.nom
        for c in db.query(models.ChaineYoutubeSurveillee).all()
    }

    nouvelles_detections = 0
    notifications_premium = 0

    for vid in videos:
        chemin_fp = vid.chemin_empreinte or chemin_empreinte_youtube(vid.video_id)
        if not os.path.exists(chemin_fp):
            continue
        try:
            sig_yt = audio_matcher.charger_empreinte_json(chemin_fp)
        except Exception:
            continue

        nom_chaine = chaines_map.get(vid.chaine_id, "YouTube") if vid.chaine_id else "YouTube"
        correspondances, score_max, nb_notif = comparer_empreinte_youtube_au_coffre(
            db=db,
            sig_youtube=sig_yt,
            url_youtube=vid.url_youtube,
            titre_youtube=vid.titre_youtube,
            nom_chaine=nom_chaine,
            cache_empreintes_coffre=cache_coffre,
        )
        if correspondances:
            nouvelles_detections += len(correspondances)
            notifications_premium += nb_notif
            if not vid.fichier_correspondant_id:
                vid.fichier_correspondant_id = correspondances[0].id
            vid.score_confiance = max(float(vid.score_confiance or 0.0), score_max)
            if vid.chaine_id:
                ch = (
                    db.query(models.ChaineYoutubeSurveillee)
                    .filter(models.ChaineYoutubeSurveillee.id == vid.chaine_id)
                    .first()
                )
                if ch:
                    ch.nb_exclus_detectees = (ch.nb_exclus_detectees or 0) + len(correspondances)
            db.commit()

    return nouvelles_detections, notifications_premium


def lister_dernieres_videos_chaine(url_chaine: str, limite: int = 25) -> List[Dict[str, str]]:
    import yt_dlp

    ydl_opts = {
        "extract_flat": True,
        "playlistend": max(1, min(int(limite or 25), 50)),
        "quiet": True,
        "no_warnings": True,
        "socket_timeout": 20,
        "ignoreerrors": True,
        "allowed_extractors": YT_ALLOWED_EXTRACTORS,
    }
    videos: List[Dict[str, str]] = []
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url_chaine, download=False)
        entries = (info or {}).get("entries") or []
        for ent in entries:
            if not ent:
                continue
            vid_id = str(ent.get("id") or "").strip()
            if not REGEX_VIDEO_ID_YT_STRICT.match(vid_id):
                continue
            titre = str(ent.get("title") or "Sortie YouTube").strip()
            url_v = f"https://www.youtube.com/watch?v={vid_id}"
            videos.append(
                {
                    "video_id": vid_id,
                    "titre": titre[:300],
                    "url": url_v,
                }
            )
    return videos


def telecharger_et_calculer_empreinte_youtube(
    url_video: str,
) -> Tuple[Dict[str, Any], str, str, Optional[str], str]:
    """
    Télécharge temporairement le flux audio d'une vidéo YouTube, calcule son empreinte
    spectrale (jusqu'aux 5 premières minutes), la sauvegarde sur disque en cache JSON
    (`uploads/fingerprints/yt_{vid_id}.json`), puis supprime immédiatement l'audio temporaire.
    Retourne : (empreinte, video_id, titre_youtube, nom_chaine_detecte, chemin_empreinte_json)
    """
    import yt_dlp

    vid_verif = extraire_video_id_youtube(url_video)
    if not vid_verif:
        raise ValueError("Adresse vidéo YouTube invalide.")
    url_canon_sure = f"https://www.youtube.com/watch?v={vid_verif}"

    with tempfile.TemporaryDirectory() as tmpdir:
        modele_sortie = os.path.join(tmpdir, "yt_scan.%(ext)s")
        ydl_opts = {
            "format": "bestaudio/best",
            "outtmpl": modele_sortie,
            "noplaylist": True,
            "quiet": True,
            "no_warnings": True,
            "socket_timeout": 20,
            "max_filesize": 40 * 1024 * 1024,
            "allowed_extractors": YT_ALLOWED_EXTRACTORS,
        }
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url_canon_sure, download=True)

        fichiers = [os.path.join(tmpdir, f) for f in os.listdir(tmpdir)]
        if not fichiers:
            raise ValueError("Aucun flux audio téléchargeable trouvé sur cette vidéo YouTube.")

        vid_id = (
            str((info or {}).get("id") or "").strip()
            or vid_verif
        )[:32]
        titre = str((info or {}).get("title") or "Vidéo YouTube").strip()[:300]
        auteur = str((info or {}).get("uploader") or (info or {}).get("channel") or "").strip()[:150] or None

        pcm = audio_matcher.decoder_audio_pcm_mono(fichiers[0], max_secondes=300)
        empreinte = audio_matcher.calculer_empreinte_depuis_pcm(pcm)

        chemin_fp = chemin_empreinte_youtube(vid_id)
        try:
            audio_matcher.sauvegarder_empreinte_json(empreinte, chemin_fp)
        except Exception:
            chemin_fp = ""

        return empreinte, vid_id, titre, auteur, chemin_fp


def executer_scan_youtube(
    db: Session,
    url_video_test: Optional[str] = None,
    nom_chaine_test: Optional[str] = None,
    limite_par_chaine: int = 25,
    forcer_comparaison_cache: bool = True,
) -> Dict[str, Any]:
    """
    Lance une passe complète du Bot Scanner YouTube :
    - Sur une vidéo précise (`url_video_test`) fournie depuis le panneau Admin.
    - Ou sur toutes les chaînes relais actives (indexation initiale des 25 dernières vidéos,
      sauvegarde persistante des empreintes `yt_{video_id}.json`, puis croisement global
      contre tous les morceaux du coffre — y compris ceux uploadés après coup).
    """
    if not SCAN_LOCK.acquire(blocking=False):
        return {
            "statut": "deja_en_cours",
            "message": "Une analyse YouTube est déjà en cours en arrière-plan.",
            "videos_analysees": 0,
            "nouvelles_detections": 0,
            "notifications_premium": 0,
        }

    ETAT_SCANNER["en_cours"] = True
    videos_analysees = 0
    nouvelles_detections = 0
    notifications_premium = 0
    erreurs: List[str] = []
    cache_coffre: Dict[int, Dict[str, Any]] = {}

    try:
        if url_video_test and url_video_test.strip():
            url_propre = url_video_test.strip()
            vid_id_extrait = extraire_video_id_youtube(url_propre)
            if not vid_id_extrait:
                raise ValueError(
                    "Lien vidéo YouTube invalide (attendu : youtube.com/watch?v=... ou youtu.be/...)."
                )

            url_canon_requete = f"https://www.youtube.com/watch?v={vid_id_extrait}"
            sig_yt, vid_id, titre_yt, auteur_yt, chemin_fp = telecharger_et_calculer_empreinte_youtube(
                url_canon_requete
            )
            videos_analysees += 1
            nom_source = (nom_chaine_test or "").strip() or auteur_yt or "YouTube"
            url_canon = f"https://www.youtube.com/watch?v={vid_id}"

            correspondances, score_max, nb_notif = comparer_empreinte_youtube_au_coffre(
                db=db,
                sig_youtube=sig_yt,
                url_youtube=url_canon,
                titre_youtube=titre_yt,
                nom_chaine=nom_source,
                cache_empreintes_coffre=cache_coffre,
            )
            nouvelles_detections += len(correspondances)
            notifications_premium += nb_notif

            deja_journal = (
                db.query(models.VideoYoutubeScannee)
                .filter(models.VideoYoutubeScannee.video_id == vid_id)
                .first()
            )
            premier_fid = correspondances[0].id if correspondances else None
            if deja_journal:
                deja_journal.titre_youtube = titre_yt
                deja_journal.url_youtube = url_canon
                if chemin_fp:
                    deja_journal.chemin_empreinte = chemin_fp
                if premier_fid:
                    deja_journal.fichier_correspondant_id = premier_fid
                deja_journal.score_confiance = max(float(deja_journal.score_confiance or 0.0), score_max)
            else:
                db.add(
                    models.VideoYoutubeScannee(
                        video_id=vid_id,
                        chaine_id=None,
                        titre_youtube=titre_yt,
                        url_youtube=url_canon,
                        fichier_correspondant_id=premier_fid,
                        score_confiance=score_max,
                        chemin_empreinte=chemin_fp or None,
                    )
                )
            db.commit()
        else:
            chaines_actives = (
                db.query(models.ChaineYoutubeSurveillee)
                .filter(models.ChaineYoutubeSurveillee.active == True)
                .order_by(models.ChaineYoutubeSurveillee.id.asc())
                .all()
            )
            for chaine in chaines_actives:
                maintenant = datetime.now(timezone.utc)
                chaine.derniere_verification = maintenant
                # Indexe jusqu'aux 25 dernières vidéos tant que la chaîne n'a pas été indexée en profondeur
                nb_deja = int(chaine.nb_videos_scannees or 0)
                limite_effective = max(int(limite_par_chaine or 8), 25 if nb_deja < 25 else 8)
                try:
                    sorties = lister_dernieres_videos_chaine(
                        chaine.url_chaine, limite=limite_effective
                    )
                    chaine.derniere_erreur = None
                except Exception as err_liste:
                    msg_err = f"{chaine.nom} : {str(err_liste)[:180]}"
                    chaine.derniere_erreur = str(err_liste)[:280]
                    erreurs.append(msg_err)
                    db.commit()
                    continue

                for item in sorties:
                    vid_id = item["video_id"]
                    deja = (
                        db.query(models.VideoYoutubeScannee)
                        .filter(models.VideoYoutubeScannee.video_id == vid_id)
                        .first()
                    )
                    chemin_fp_attendu = chemin_empreinte_youtube(vid_id)

                    # Si déjà scannée ET que l'empreinte JSON est déjà en cache -> on évite le re-téléchargement
                    # (le recroisement local avec les nouveaux uploads a lieu juste après en quelques ms)
                    if deja and os.path.exists(deja.chemin_empreinte or chemin_fp_attendu):
                        if not deja.chemin_empreinte:
                            deja.chemin_empreinte = chemin_fp_attendu
                        continue

                    try:
                        sig_yt, _, titre_yt, _, chemin_fp = telecharger_et_calculer_empreinte_youtube(
                            item["url"]
                        )
                        videos_analysees += 1
                        if not deja:
                            chaine.nb_videos_scannees = (chaine.nb_videos_scannees or 0) + 1

                        correspondances, score_max, nb_notif = comparer_empreinte_youtube_au_coffre(
                            db=db,
                            sig_youtube=sig_yt,
                            url_youtube=item["url"],
                            titre_youtube=titre_yt or item["titre"],
                            nom_chaine=chaine.nom,
                            cache_empreintes_coffre=cache_coffre,
                        )
                        if correspondances:
                            nouvelles_detections += len(correspondances)
                            chaine.nb_exclus_detectees = (chaine.nb_exclus_detectees or 0) + len(
                                correspondances
                            )
                        notifications_premium += nb_notif

                        if deja:
                            deja.chemin_empreinte = chemin_fp or chemin_fp_attendu
                            deja.titre_youtube = (titre_yt or item["titre"])[:300]
                            if correspondances and not deja.fichier_correspondant_id:
                                deja.fichier_correspondant_id = correspondances[0].id
                            deja.score_confiance = max(float(deja.score_confiance or 0.0), score_max)
                        else:
                            db.add(
                                models.VideoYoutubeScannee(
                                    video_id=vid_id,
                                    chaine_id=chaine.id,
                                    titre_youtube=(titre_yt or item["titre"])[:300],
                                    url_youtube=item["url"][:400],
                                    fichier_correspondant_id=(
                                        correspondances[0].id if correspondances else None
                                    ),
                                    score_confiance=score_max,
                                    chemin_empreinte=chemin_fp or None,
                                )
                            )
                        db.commit()
                    except Exception as err_vid:
                        erreurs.append(f"Vidéo {vid_id} ({chaine.nom}) : {str(err_vid)[:140]}")
                        db.rollback()
                        continue

                db.commit()

            # Recroisement local instantané contre toutes les empreintes YouTube en cache
            # (détecte aussi les morceaux uploadés APRÈS le premier scan des chaînes)
            if forcer_comparaison_cache:
                det_cache, notif_cache = _comparer_coffre_contre_toutes_empreintes_cache(
                    db=db,
                    cache_coffre=cache_coffre,
                )
                nouvelles_detections += det_cache
                notifications_premium += notif_cache

        bilan = {
            "statut": "succès",
            "videos_analysees": videos_analysees,
            "nouvelles_detections": nouvelles_detections,
            "notifications_premium": notifications_premium,
            "erreurs": erreurs[:5],
            "horodatage": datetime.now(timezone.utc).strftime("%d/%m/%Y %H:%M UTC"),
        }
        ETAT_SCANNER["dernier_scan"] = bilan["horodatage"]
        ETAT_SCANNER["dernier_bilan"] = bilan
        return bilan
    finally:
        ETAT_SCANNER["en_cours"] = False
        SCAN_LOCK.release()
