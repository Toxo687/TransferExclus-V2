import hashlib
import os
import re
import shutil
import subprocess
import urllib.parse
import uuid
from typing import Optional, Tuple

from fastapi import HTTPException, Request, UploadFile
from sqlalchemy.orm import Session

from src.artistes.models import LivraisonArtisteLien
from src.audio.ffmpeg import FFMPEG_SEMAPHORE
from src.bibliotheque.constants import VISIBILITES_AUTORISEES
from src.bibliotheque.models import EntreeBibliotheque, FichierAudio
from src.communaute.models import PropositionQuete
from src.config import DOSSIER_FINGERPRINTS, DOSSIER_PREVIEWS, DOSSIER_UPLOADS, MAX_UPLOAD_BYTES
from src.echanges.models import Echange, PisteEchange
from src.transferts.models import Transfert
from src.transferts.utils import verifier_expiration_transfert
from src.utilisateurs.models import Utilisateur
from src.youtube.models import VideoYoutubeScannee

EXTENSIONS_AUDIO_AUTORISEES = {".mp3", ".wav", ".flac", ".m4a", ".aac"}

# Extensions exécutables / scripts bloquées PARTOUT dans le nom (ex: musique.mp3.exe, virus.exe.mp3, xss.html.mp3)
EXTENSIONS_DANGEREUSES = {
    "exe",
    "dll",
    "bat",
    "cmd",
    "ps1",
    "vbs",
    "vbe",
    "js",
    "jse",
    "mjs",
    "cjs",
    "wsf",
    "wsh",
    "scr",
    "pif",
    "com",
    "msi",
    "msp",
    "hta",
    "cpl",
    "jar",
    "apk",
    "sh",
    "bash",
    "zsh",
    "php",
    "phtml",
    "py",
    "rb",
    "pl",
    "cgi",
    "asp",
    "aspx",
    "jsp",
    "html",
    "htm",
    "xhtml",
    "svg",
    "xml",
    "swf",
    "lnk",
    "reg",
}

SIGNATURES_BINAIRES_INTERDITES = (
    b"MZ",  # Exécutable Windows PE (.exe / .dll)
    b"\x7fELF",  # Exécutable Linux ELF
    b"\xfe\xed\xfa\xce",  # Mach-O 32-bit
    b"\xce\xfa\xed\xfe",  # Mach-O 32-bit LE
    b"\xfe\xed\xfa\xcf",  # Mach-O 64-bit
    b"\xcf\xfa\xed\xfe",  # Mach-O 64-bit LE
    b"\xca\xfe\xba\xbe",  # Mach-O / Java class
    b"PK\x03\x04",  # Archive ZIP / JAR / APK / DOCX
    b"%PDF-",  # Document PDF
    b"#!",  # Script shell / Python shebang
    b"Rar!\x1a\x07",  # Archive RAR
    b"7z\xbc\xaf\x27\x1c",  # Archive 7z
)


def verifier_nom_fichier_securise(nom_brut: str) -> Tuple[str, str]:
    """
    Valide strictement le nom d'un fichier audio uploadé :
    - Refuse octets nuls, traversées de chemin (`..`, `/`, `\\`) et caractères de contrôle.
    - Refuse toute double extension exécutable/script (`musique.mp3.exe`, `malware.exe.mp3`, `xss.html.mp3`).
    - Vérifie que l'extension finale réelle fait partie de la liste blanche audio.
    """
    brut = str(nom_brut or "")
    if "\x00" in brut or "\r" in brut or "\n" in brut:
        raise HTTPException(status_code=400, detail="Nom de fichier invalide.")
    if ".." in brut or "/" in brut or "\\" in brut:
        # On extrait le basename uniquement si c'est un chemin navigateur classique, tout en refusant '..'
        if ".." in brut:
            raise HTTPException(status_code=400, detail="Nom de fichier non autorisé.")

    nom_propre = nettoyer_nom_premier_upload(brut)
    # Supprime les guillemets / chevrons / caractères dangereux pour Content-Disposition
    nom_propre = re.sub(r'[<>"\x00-\x1f\x7f]', "", nom_propre).strip()
    if not nom_propre or len(nom_propre) > 220:
        raise HTTPException(status_code=400, detail="Nom de fichier invalide ou trop long.")

    segments = [seg.lower() for seg in nom_propre.split(".") if seg]
    if len(segments) < 2:
        raise HTTPException(
            status_code=400,
            detail="Format non autorisé. MP3, WAV, FLAC, M4A et AAC uniquement.",
        )

    for seg in segments[1:]:
        if seg in EXTENSIONS_DANGEREUSES:
            raise HTTPException(
                status_code=400,
                detail="Fichier bloqué pour raisons de sécurité (extension exécutable ou script détectée).",
            )

    ext = "." + segments[-1]
    if ext not in EXTENSIONS_AUDIO_AUTORISEES:
        raise HTTPException(
            status_code=400,
            detail="Format non autorisé. MP3, WAV, FLAC, M4A et AAC uniquement.",
        )

    return nom_propre, ext


def verifier_signature_binaire_audio(chemin_fichier: str, ext: str):
    """
    Inspecte les vrais octets d'en-tête (Magic Bytes) du fichier sur disque :
    - Bloque immédiatement un exécutable (.exe/.elf), une archive (.zip/.apk) ou du HTML/JS renommé en `.mp3`.
    - Vérifie que la signature binaire réelle correspond bien à un conteneur audio valide.
    """
    try:
        with open(chemin_fichier, "rb") as f:
            entete = f.read(4096)
    except Exception:
        raise HTTPException(status_code=400, detail="Impossible de lire le fichier envoyé.")

    if len(entete) < 16:
        raise HTTPException(status_code=400, detail="Fichier audio vide ou corrompu.")

    for sig in SIGNATURES_BINAIRES_INTERDITES:
        if entete.startswith(sig):
            raise HTTPException(
                status_code=400,
                detail="Contenu binaire refusé : ce fichier n'est pas un fichier audio authentique.",
            )

    entete_lstrip_lower = entete.lstrip().lower()
    for motif_web in (b"<!doctype", b"<html", b"<script", b"<svg", b"<?php", b"<?xml", b"javascript:"):
        if entete_lstrip_lower.startswith(motif_web) or (motif_web in entete[:512].lower()):
            raise HTTPException(
                status_code=400,
                detail="Contenu web ou script détecté : fichier refusé par sécurité.",
            )

    est_audio_valide = False
    if ext == ".wav":
        est_audio_valide = entete.startswith(b"RIFF") and entete[8:12] == b"WAVE"
    elif ext == ".flac":
        est_audio_valide = entete.startswith(b"fLaC")
    elif ext == ".m4a":
        est_audio_valide = entete[4:8] == b"ftyp"
    elif ext == ".aac":
        est_audio_valide = (
            entete.startswith(b"ID3") or entete[4:8] == b"ftyp" or (entete[0] == 0xFF and (entete[1] & 0xF0) == 0xF0)
        )
    elif ext == ".mp3":
        if entete.startswith(b"ID3"):
            est_audio_valide = True
        else:
            # Recherche d'une trame de synchronisation MPEG audio valide (0xFF 0xE0..0xFF, layer != 00)
            for idx in range(0, min(len(entete) - 1, 2048)):
                if entete[idx] == 0xFF and (entete[idx + 1] & 0xE0) == 0xE0 and (entete[idx + 1] & 0x06) != 0:
                    est_audio_valide = True
                    break

    if not est_audio_valide:
        raise HTTPException(
            status_code=400,
            detail=f"La signature réelle de ce fichier ne correspond pas à un vrai fichier audio {ext.upper()}.",
        )


def nettoyer_nom_premier_upload(nom_brut: str, retirer_prefixes_anciens: bool = False) -> str:
    base = os.path.basename((nom_brut or "piste.mp3").strip())
    if re.search(r"%[0-9A-Fa-f]{2}", base):
        try:
            base = urllib.parse.unquote(base)
        except Exception:
            pass
    base = re.sub(r'[\r\n\x00-\x1f\x7f"]', "", base)
    base = base.replace("\ufffd20", " ").replace("\ufffd", " ")
    base = re.sub(r"\s{2,}", " ", base).strip()
    if retirer_prefixes_anciens:
        base = re.sub(r"^EXCLU_", "", base)
        base = re.sub(r"^\[AUDIT_ADMIN\]_", "", base)
        base = re.sub(r"^user_\d+_(?:\d+_)?", "", base)
    return base or "piste.mp3"


def flags_depuis_visibilite(visibilite: str) -> Tuple[bool, bool]:
    if visibilite == "publique_echangeable":
        return True, True
    if visibilite == "visible_non_echangeable":
        return True, False
    return False, False


def calculer_sha256_disque(chemin_fichier: str) -> str:
    h = hashlib.sha256()
    with open(chemin_fichier, "rb") as f:
        while True:
            bloc = f.read(1024 * 1024)
            if not bloc:
                break
            h.update(bloc)
    return h.hexdigest()


def obtenir_duree_audio_ffmpeg(chemin_fichier: str) -> float:
    try:
        with FFMPEG_SEMAPHORE:
            proc = subprocess.run(
                [
                    "ffmpeg",
                    "-protocol_whitelist",
                    "file,pipe",
                    "-i",
                    os.path.abspath(chemin_fichier),
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="ignore",
                timeout=15,
            )
        match = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", proc.stderr or "")
        if match:
            heures = int(match.group(1))
            minutes = int(match.group(2))
            secondes = float(match.group(3))
            return heures * 3600 + minutes * 60 + secondes
    except Exception:
        pass
    return 0.0


def generer_extrait_20s_fichier(chemin_source: str, chemin_preview: str) -> str:
    if not chemin_source or not os.path.exists(chemin_source):
        raise HTTPException(status_code=404, detail="Fichier audio source introuvable.")

    if os.path.exists(chemin_preview) and os.path.getsize(chemin_preview) > 1024:
        return chemin_preview

    duree_totale = obtenir_duree_audio_ffmpeg(chemin_source)
    debut = 30 if duree_totale >= 50.0 else 0

    def executer_decoupe(seconde_debut: int) -> bool:
        try:
            with FFMPEG_SEMAPHORE:
                subprocess.run(
                    [
                        "ffmpeg",
                        "-y",
                        "-protocol_whitelist",
                        "file,pipe",
                        "-ss",
                        str(seconde_debut),
                        "-t",
                        "20",
                        "-i",
                        os.path.abspath(chemin_source),
                        "-vn",
                        "-acodec",
                        "libmp3lame",
                        "-b:a",
                        "128k",
                        os.path.abspath(chemin_preview),
                    ],
                    capture_output=True,
                    timeout=60,
                    check=False,
                )
            return os.path.exists(chemin_preview) and os.path.getsize(chemin_preview) > 1024
        except FileNotFoundError:
            raise HTTPException(
                status_code=503,
                detail="Le service de pré-écoute audio est temporairement indisponible sur le serveur.",
            )
        except Exception:
            return False

    succes = executer_decoupe(debut)
    if not succes and debut > 0:
        succes = executer_decoupe(0)

    if not succes:
        if os.path.exists(chemin_preview):
            try:
                os.remove(chemin_preview)
            except Exception:
                pass
        raise HTTPException(
            status_code=500,
            detail="Impossible de générer l'extrait audio de 20 secondes (fichier invalide ou corrompu).",
        )

    return chemin_preview


def obtenir_ou_creer_extrait_20s(fichier_audio: FichierAudio, db: Optional[Session] = None) -> str:
    if not fichier_audio or not os.path.exists(fichier_audio.chemin_disque):
        raise HTTPException(status_code=404, detail="Fichier audio introuvable dans le coffre-fort.")

    chemin_preview = fichier_audio.chemin_extrait_20s or os.path.join(
        DOSSIER_PREVIEWS, f"{fichier_audio.hash_sha256}.mp3"
    )
    generer_extrait_20s_fichier(fichier_audio.chemin_disque, chemin_preview)
    if db and fichier_audio.chemin_extrait_20s != chemin_preview:
        fichier_audio.chemin_extrait_20s = chemin_preview
        db.commit()
    return chemin_preview


def recevoir_fichier_temporaire_et_hasher(request: Request, fichier: UploadFile) -> Tuple[str, str, str, int]:
    content_length = request.headers.get("content-length")
    if content_length:
        try:
            if int(content_length) > MAX_UPLOAD_BYTES + (2 * 1024 * 1024):
                raise HTTPException(
                    status_code=413,
                    detail="Fichier trop volumineux. La limite maximale est fixée à 100 Mo par piste.",
                )
        except ValueError:
            pass

    nom_propre, ext = verifier_nom_fichier_securise(fichier.filename or "piste.mp3")

    os.makedirs(DOSSIER_UPLOADS, exist_ok=True)
    os.makedirs(DOSSIER_PREVIEWS, exist_ok=True)
    chemin_temp = os.path.join(DOSSIER_UPLOADS, f"tmp_{uuid.uuid4().hex}{ext}")
    hasher = hashlib.sha256()
    taille_totale = 0

    try:
        with open(chemin_temp, "wb") as buffer:
            while True:
                chunk = fichier.file.read(1024 * 1024)
                if not chunk:
                    break
                taille_totale += len(chunk)
                if taille_totale > MAX_UPLOAD_BYTES:
                    buffer.close()
                    if os.path.exists(chemin_temp):
                        os.remove(chemin_temp)
                    raise HTTPException(
                        status_code=413,
                        detail="Fichier trop volumineux. La limite maximale est fixée à 100 Mo par piste.",
                    )
                hasher.update(chunk)
                buffer.write(chunk)
    except HTTPException:
        raise
    except Exception:
        if os.path.exists(chemin_temp):
            try:
                os.remove(chemin_temp)
            except Exception:
                pass
        raise HTTPException(status_code=500, detail="Erreur lors de la réception du fichier sur le serveur.")

    if taille_totale < 1024:
        if os.path.exists(chemin_temp):
            os.remove(chemin_temp)
        raise HTTPException(status_code=400, detail="Le fichier audio envoyé est vide.")

    # Vérification stricte de la vraie signature binaire (Magic Bytes) avant tout traitement
    try:
        verifier_signature_binaire_audio(chemin_temp, ext)
    except HTTPException:
        if os.path.exists(chemin_temp):
            try:
                os.remove(chemin_temp)
            except Exception:
                pass
        raise

    return nom_propre, chemin_temp, hasher.hexdigest(), taille_totale


def obtenir_pseudo_artiste_certifie(
    db: Session,
    fichier_audio: Optional[FichierAudio],
    cache_pseudos: Optional[dict] = None,
) -> Optional[str]:
    if not fichier_audio or not fichier_audio.artiste_certifie_id:
        return None
    aid = fichier_audio.artiste_certifie_id
    if cache_pseudos is not None and aid in cache_pseudos:
        return cache_pseudos[aid]
    art = db.query(Utilisateur).filter(Utilisateur.id == aid).first()
    pseudo = art.pseudo if (art and art.est_artiste) else None
    if cache_pseudos is not None:
        cache_pseudos[aid] = pseudo
    return pseudo


def enregistrer_dans_coffre_fort_sha256(
    db: Session,
    nom_premier_upload: str,
    chemin_temp: str,
    sha256_hex: str,
    taille_octets: int,
    uploadeur_id: int,
) -> Tuple[FichierAudio, bool]:
    # La certification Artiste ne se fait JAMAIS automatiquement à l'upload :
    # elle est strictement déclenchée depuis le Studio Artiste uniquement.
    existant = db.query(FichierAudio).filter(FichierAudio.hash_sha256 == sha256_hex).first()

    if existant and os.path.exists(existant.chemin_disque):
        if os.path.exists(chemin_temp):
            try:
                os.remove(chemin_temp)
            except Exception:
                pass
        obtenir_ou_creer_extrait_20s(existant)
        return existant, True

    ext = os.path.splitext(nom_premier_upload)[1].lower() or ".mp3"
    chemin_definitif = os.path.join(DOSSIER_UPLOADS, f"{sha256_hex}{ext}")
    chemin_preview = os.path.join(DOSSIER_PREVIEWS, f"{sha256_hex}.mp3")

    try:
        if os.path.exists(chemin_definitif):
            os.remove(chemin_temp)
        else:
            shutil.move(chemin_temp, chemin_definitif)
    except Exception:
        if os.path.exists(chemin_temp):
            try:
                os.remove(chemin_temp)
            except Exception:
                pass
        raise HTTPException(
            status_code=500,
            detail="Impossible d'archiver le fichier dans le coffre-fort.",
        )

    try:
        generer_extrait_20s_fichier(chemin_definitif, chemin_preview)
    except HTTPException as exc:
        if os.path.exists(chemin_definitif):
            try:
                os.remove(chemin_definitif)
            except Exception:
                pass
        raise HTTPException(status_code=400, detail=exc.detail)

    if existant:
        existant.chemin_disque = chemin_definitif
        existant.chemin_extrait_20s = chemin_preview
        existant.taille_octets = taille_octets
        db.flush()
        return existant, False

    nouveau_fichier = FichierAudio(
        hash_sha256=sha256_hex,
        nom_original=nom_premier_upload,
        chemin_disque=chemin_definitif,
        chemin_extrait_20s=chemin_preview,
        taille_octets=taille_octets,
        premier_uploadeur_id=uploadeur_id,
        artiste_certifie_id=None,
    )
    db.add(nouveau_fichier)
    db.flush()
    return nouveau_fichier, False


def lier_fichier_a_bibliotheque_dj(
    db: Session,
    utilisateur_id: int,
    fichier_audio: FichierAudio,
    visibilite: str = "publique_echangeable",
    nom_personnalise: Optional[str] = None,
) -> Tuple[EntreeBibliotheque, bool]:
    deja = (
        db.query(EntreeBibliotheque)
        .filter(
            EntreeBibliotheque.utilisateur_id == utilisateur_id,
            EntreeBibliotheque.fichier_id == fichier_audio.id,
        )
        .first()
    )
    if deja:
        return deja, True

    vis_propre = visibilite if visibilite in VISIBILITES_AUTORISEES else "publique_echangeable"
    est_pub, ech_aut = flags_depuis_visibilite(vis_propre)

    nouvelle_entree = EntreeBibliotheque(
        utilisateur_id=utilisateur_id,
        fichier_id=fichier_audio.id,
        nom_affiche=(nom_personnalise or fichier_audio.nom_original)[:255],
        est_public=est_pub,
        echange_autorise=ech_aut,
        visibilite=vis_propre,
    )
    db.add(nouvelle_entree)
    db.flush()
    return nouvelle_entree, False


def supprimer_fichiers_physiques_coffre(fichier_audio: FichierAudio):
    if fichier_audio and fichier_audio.chemin_disque and os.path.exists(fichier_audio.chemin_disque):
        try:
            os.remove(fichier_audio.chemin_disque)
        except Exception:
            pass
    if fichier_audio and fichier_audio.chemin_extrait_20s and os.path.exists(fichier_audio.chemin_extrait_20s):
        try:
            os.remove(fichier_audio.chemin_extrait_20s)
        except Exception:
            pass
    if fichier_audio and fichier_audio.hash_sha256:
        chemin_fp = os.path.join(DOSSIER_FINGERPRINTS, f"vault_{fichier_audio.hash_sha256}.json")
        if os.path.exists(chemin_fp):
            try:
                os.remove(chemin_fp)
            except Exception:
                pass


def compter_references_et_purger_si_orphelin(db: Session, fichier_id: int) -> bool:
    fichier_audio = db.query(FichierAudio).filter(FichierAudio.id == fichier_id).first()
    if not fichier_audio:
        return False

    nb_biblio = db.query(EntreeBibliotheque).filter(EntreeBibliotheque.fichier_id == fichier_id).count()

    nb_salles_actives = (
        db.query(Echange)
        .filter(
            Echange.statut == "en_attente",
            (Echange.piste_createur_id == fichier_id) | (Echange.piste_invite_id == fichier_id),
        )
        .count()
    )

    nb_pistes_salles_actives = (
        db.query(PisteEchange)
        .join(Echange, Echange.id == PisteEchange.echange_id)
        .filter(
            Echange.statut == "en_attente",
            PisteEchange.fichier_id == fichier_id,
        )
        .count()
    )

    transferts_lies = db.query(Transfert).filter(Transfert.piste_id == fichier_id).all()
    nb_transferts_actifs = 0
    for t in transferts_lies:
        if verifier_expiration_transfert(t) is not None:
            db.delete(t)
        else:
            nb_transferts_actifs += 1

    nb_props_actives = (
        db.query(PropositionQuete)
        .filter(
            PropositionQuete.statut.in_(["verifiee_choix_recompense", "en_attente_createur"]),
            (PropositionQuete.fichier_propose_id == fichier_id) | (PropositionQuete.piste_recompense_id == fichier_id),
        )
        .count()
    )

    nb_livraisons_actives = (
        db.query(LivraisonArtisteLien)
        .filter(
            LivraisonArtisteLien.fichier_id == fichier_id,
            LivraisonArtisteLien.est_consomme == False,
        )
        .count()
    )

    total_references = (
        nb_biblio
        + nb_salles_actives
        + nb_pistes_salles_actives
        + nb_transferts_actifs
        + nb_props_actives
        + nb_livraisons_actives
    )
    if total_references > 0:
        return False

    db.query(LivraisonArtisteLien).filter(LivraisonArtisteLien.fichier_id == fichier_id).delete()
    db.query(PisteEchange).filter(PisteEchange.fichier_id == fichier_id).delete()
    db.query(Echange).filter(Echange.piste_createur_id == fichier_id).update({"piste_createur_id": None})
    db.query(Echange).filter(Echange.piste_invite_id == fichier_id).update({"piste_invite_id": None})
    db.query(PropositionQuete).filter(PropositionQuete.fichier_propose_id == fichier_id).update(
        {"fichier_propose_id": None}
    )
    db.query(PropositionQuete).filter(PropositionQuete.piste_recompense_id == fichier_id).update(
        {"piste_recompense_id": None}
    )
    db.query(VideoYoutubeScannee).filter(VideoYoutubeScannee.fichier_correspondant_id == fichier_id).update(
        {"fichier_correspondant_id": None}
    )

    supprimer_fichiers_physiques_coffre(fichier_audio)
    db.delete(fichier_audio)
    return True


def resoudre_possession_dj(
    db: Session,
    utilisateur_id: int,
    identifiant_piste: int,
) -> Optional[Tuple[EntreeBibliotheque, FichierAudio]]:
    entree = (
        db.query(EntreeBibliotheque)
        .filter(
            EntreeBibliotheque.id == identifiant_piste,
            EntreeBibliotheque.utilisateur_id == utilisateur_id,
        )
        .first()
    )
    if not entree:
        entree = (
            db.query(EntreeBibliotheque)
            .filter(
                EntreeBibliotheque.fichier_id == identifiant_piste,
                EntreeBibliotheque.utilisateur_id == utilisateur_id,
            )
            .first()
        )
    if not entree:
        return None
    fichier_audio = db.query(FichierAudio).filter(FichierAudio.id == entree.fichier_id).first()
    if not fichier_audio or not os.path.exists(fichier_audio.chemin_disque):
        return None
    return entree, fichier_audio
