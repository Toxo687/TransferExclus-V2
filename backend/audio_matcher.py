import json
import os
import re
import subprocess
import tempfile
import urllib.parse
import urllib.request
from typing import Dict, Any, Optional, Tuple, List

import numpy as np

SAMPLE_RATE = 11025
FFT_WIN = 2048
FFT_HOP = 512  # ~46.4 ms par trame (~21.5 trames/sec)


# =========================================================
# 1. VALIDATION & EXTRACTION DE L'ID VIDÉO TIKTOK (LECTEUR INTÉGRÉ)
# =========================================================

def est_url_tiktok_valide(url: str) -> bool:
    if not url:
        return False
    try:
        parsed = urllib.parse.urlparse(url.strip())
        if parsed.scheme not in ("http", "https"):
            return False
        host = (parsed.hostname or "").lower()
        return host == "tiktok.com" or host.endswith(".tiktok.com")
    except Exception:
        return False


def extraire_id_depuis_texte_url(url: str) -> Optional[str]:
    if not url:
        return None
    patterns = [
        r"/(?:video|photo|v)/(\d{15,22})",
        r"embed/v2/(\d{15,22})",
        r"item_id=(\d{15,22})",
    ]
    for pat in patterns:
        m = re.search(pat, url)
        if m:
            return m.group(1)
    return None


def resoudre_url_et_id_tiktok(url_brute: str) -> Tuple[str, Optional[str]]:
    """
    Normalise un lien TikTok (y compris liens courts vm.tiktok.com / vt.tiktok.com)
    et extrait l'identifiant vidéo numérique pour le lecteur intégré TrackDeck.
    """
    url = url_brute.strip()
    if not est_url_tiktok_valide(url):
        raise ValueError("Le lien fourni n'est pas une adresse TikTok valide (tiktok.com).")

    vid_id = extraire_id_depuis_texte_url(url)
    if vid_id:
        return url, vid_id

    # Résolution sécurisée anti-SSRF des liens courts (vm.tiktok.com / vt.tiktok.com)
    # Vérifie l'IP publique sur l'hôte initial ET à chaque redirection HTTP.
    try:
        import core as _core_sec
        hote_cible = (urllib.parse.urlparse(url).hostname or "").lower()
        if not _core_sec.est_hote_public_sur(hote_cible):
            raise ValueError("Hôte non autorisé.")
        opener = urllib.request.build_opener(_core_sec.NoPrivateRedirectHandler())
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
                )
            }
        )
        with opener.open(req, timeout=10) as resp:
            url_finale = resp.geturl()
            if est_url_tiktok_valide(url_finale):
                vid_id = extraire_id_depuis_texte_url(url_finale)
                if vid_id:
                    return url_finale, vid_id
    except Exception:
        pass

    return url, None


# =========================================================
# 2. DÉCODAGE AUDIO VIA FFMPEG & EMPREINTE SONORE SPECTRALE
# =========================================================

def decoder_audio_pcm_mono(chemin_audio: str, max_secondes: int = 420) -> np.ndarray:
    """Décode n'importe quel fichier audio en PCM mono float32 à 11025 Hz via FFmpeg."""
    import core as _core_sec
    cmd = [
        "ffmpeg",
        "-v", "error",
        "-protocol_whitelist", "file,pipe",
        "-t", str(max_secondes),
        "-i", os.path.abspath(chemin_audio),
        "-vn",
        "-ac", "1",
        "-ar", str(SAMPLE_RATE),
        "-f", "s16le",
        "-"
    ]
    with _core_sec.FFMPEG_SEMAPHORE:
        proc = subprocess.run(cmd, capture_output=True, timeout=60, check=False)
    if proc.returncode != 0 or len(proc.stdout) < SAMPLE_RATE * 2:
        raise ValueError("Fichier audio illisible, vide ou trop court.")

    pcm = np.frombuffer(proc.stdout, dtype=np.int16).astype(np.float32) / 32768.0
    return pcm


def calculer_empreinte_depuis_pcm(pcm: np.ndarray) -> Dict[str, Any]:
    """
    Calcule une double signature acoustique robuste :
    1. Empreintes de pics spectraux façon Shazam (constellation hashes) invariantes au décalage temporel.
    2. Enveloppe spectrale normalisée à 16 bandes log-fréquentielles pour validation par corrélation croisée.
    """
    duree_sec = float(len(pcm)) / SAMPLE_RATE
    rms = float(np.sqrt(np.mean(np.square(pcm)))) if len(pcm) > 0 else 0.0

    if duree_sec < 3.0:
        raise ValueError("L'extrait sonore doit durer au moins 3 secondes.")
    if rms < 8e-4:
        raise ValueError("Le fichier audio ne contient que du silence ou un niveau sonore quasi nul.")

    n_frames = 1 + (len(pcm) - FFT_WIN) // FFT_HOP
    if n_frames < 10:
        raise ValueError("Extrait sonore trop court pour l'analyse spectrale.")

    window = np.hanning(FFT_WIN).astype(np.float32)
    # Découpage vectorisé en trames STFT
    strides = (pcm.strides[0] * FFT_HOP, pcm.strides[0])
    frames = np.lib.stride_tricks.as_strided(
        pcm,
        shape=(n_frames, FFT_WIN),
        strides=strides
    )
    spec = np.abs(np.fft.rfft(frames * window, axis=1))  # (n_frames, 1025)
    log_spec = np.log1p(spec * 20.0)

    # Plage fréquentielle utile : ~120 Hz (bin 22) à ~4800 Hz (bin 890)
    bin_min, bin_max = 22, 890
    edges_16 = np.geomspace(bin_min, bin_max, 17).astype(int)

    band_energy = np.zeros((n_frames, 16), dtype=np.float32)
    for b in range(16):
        b0, b1 = edges_16[b], max(edges_16[b] + 1, edges_16[b + 1])
        band_energy[:, b] = np.mean(log_spec[:, b0:b1], axis=1)

    # Normalisation par trame (insensible au volume et à l'égalisation globale)
    mean_frame = np.mean(band_energy, axis=1, keepdims=True)
    std_frame = np.std(band_energy, axis=1, keepdims=True) + 1e-6
    chroma_norm = (band_energy - mean_frame) / std_frame

    # Sous-échantillonnage x2 pour l'enveloppe (~10.77 Hz) afin d'alléger le stockage
    n_sub = n_frames // 2
    envelope = chroma_norm[: n_sub * 2].reshape(n_sub, 2, 16).mean(axis=1)

    # Extraction de pics spectraux locaux (6 bandes logarithmiques) -> Constellation Hashes
    edges_6 = np.geomspace(bin_min, bin_max, 7).astype(int)
    peaks: List[Tuple[int, int]] = []  # (frame_idx, freq_bin)

    for b in range(6):
        b0, b1 = edges_6[b], max(edges_6[b] + 1, edges_6[b + 1])
        sub = log_spec[:, b0:b1]
        best_local_bin = np.argmax(sub, axis=1) + b0
        best_local_val = np.max(sub, axis=1)
        seuil_bande = float(np.percentile(best_local_val, 68))

        # Maximum local sur fenêtre temporelle de +-3 trames (~280 ms)
        for t in range(3, n_frames - 3):
            val = best_local_val[t]
            if val >= seuil_bande and val >= np.max(best_local_val[t - 3 : t + 4]):
                peaks.append((t, int(best_local_bin[t])))

    peaks.sort(key=lambda x: x[0])

    # Génération des paires d'empreintes (fan-out = 6 cibles entre +3 et +38 trames)
    hashes: Dict[str, List[int]] = {}
    n_peaks = len(peaks)
    for i in range(n_peaks):
        t1, f1 = peaks[i]
        cibles = 0
        for j in range(i + 1, n_peaks):
            t2, f2 = peaks[j]
            dt = t2 - t1
            if dt < 3:
                continue
            if dt > 38:
                break
            # Quantification légère des bins (tolérance compression audio TikTok)
            h_key = f"{f1 // 2}_{f2 // 2}_{dt}"
            if h_key not in hashes:
                hashes[h_key] = [t1]
            elif len(hashes[h_key]) < 5:
                hashes[h_key].append(t1)
            cibles += 1
            if cibles >= 6:
                break

    return {
        "duree_sec": round(duree_sec, 2),
        "rms": round(rms, 5),
        "n_frames": int(n_frames),
        "envelope": np.round(envelope, 3).tolist(),
        "hashes": hashes,
    }


def calculer_empreinte_fichier(chemin_audio: str) -> Dict[str, Any]:
    pcm = decoder_audio_pcm_mono(chemin_audio)
    return calculer_empreinte_depuis_pcm(pcm)


def sauvegarder_empreinte_json(empreinte: Dict[str, Any], chemin_json: str):
    os.makedirs(os.path.dirname(chemin_json), exist_ok=True)
    with open(chemin_json, "w", encoding="utf-8") as f:
        json.dump(empreinte, f)


def charger_empreinte_json(chemin_json: str) -> Dict[str, Any]:
    with open(chemin_json, "r", encoding="utf-8") as f:
        return json.load(f)


# =========================================================
# 3. TÉLÉCHARGEMENT DE LA BANDE-SON TIKTOK & SIGNATURE
# =========================================================

def extraire_et_sauvegarder_signature_tiktok(
    url_tiktok: str,
    chemin_signature_json: str
) -> Tuple[Optional[str], bool, str]:
    """
    1. Résout l'URL TikTok et extrait le video_id pour le lecteur intégré.
    2. Télécharge temporairement l'audio du TikTok via yt-dlp + FFmpeg.
    3. Calcule et sauvegarde la signature sonore dans chemin_signature_json, puis supprime l'audio temporaire.
    Retourne : (video_id, signature_creee: bool, message_info: str)
    """
    url_finale, video_id = resoudre_url_et_id_tiktok(url_tiktok)

    try:
        import yt_dlp
    except ImportError:
        return video_id, False, "Module yt-dlp non disponible : validation manuelle activée."

    with tempfile.TemporaryDirectory() as tmpdir:
        modele_sortie = os.path.join(tmpdir, "tiktok_audio.%(ext)s")
        base_opts = {
            "format": "bestaudio/best",
            "outtmpl": modele_sortie,
            "noplaylist": True,
            "quiet": True,
            "no_warnings": True,
            "socket_timeout": 20,
            "retries": 2,
            "fragment_retries": 2,
            "max_filesize": 30 * 1024 * 1024,
            "allowed_extractors": ["TikTok", "tiktok:user", "tiktok:sound", "tiktok:effect", "vm.tiktok"],
            "http_headers": {
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
                ),
                "Referer": "https://www.tiktok.com/",
            },
        }

        def _tenter_telechargement(ignorer_certificat: bool = False):
            nonlocal video_id
            opts = dict(base_opts)
            if ignorer_certificat:
                opts["nocheckcertificate"] = True
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url_finale, download=True)
                if not video_id and info and info.get("id"):
                    id_str = str(info.get("id"))
                    if id_str.isdigit():
                        video_id = id_str

        try:
            _tenter_telechargement(ignorer_certificat=False)
        except Exception as err:
            err_txt = str(err)
            if "SSL" in err_txt.upper() or "CERTIFICATE" in err_txt.upper():
                try:
                    _tenter_telechargement(ignorer_certificat=True)
                except Exception:
                    return (
                        video_id,
                        False,
                        "La bande-son de ce TikTok n'a pas pu être récupérée automatiquement. La validation par extrait 20s sera utilisée.",
                    )
            else:
                return (
                    video_id,
                    False,
                    "La bande-son de ce TikTok n'a pas pu être récupérée automatiquement. La validation par extrait 20s sera utilisée.",
                )

        fichiers = [
            os.path.join(tmpdir, f)
            for f in os.listdir(tmpdir)
            if os.path.isfile(os.path.join(tmpdir, f)) and not f.endswith(".part")
        ]
        if not fichiers:
            return video_id, False, "Aucun flux audio détecté dans ce TikTok. La validation par extrait 20s sera utilisée."

        chemin_audio_tmp = fichiers[0]
        try:
            empreinte = calculer_empreinte_fichier(chemin_audio_tmp)
            sauvegarder_empreinte_json(empreinte, chemin_signature_json)
            return video_id, True, "Extrait sonore du TikTok mémorisé avec succès."
        except Exception:
            return video_id, False, "Bande-son TikTok inexploitable. La validation par extrait 20s sera utilisée."


# =========================================================
# 4. COMPARAISON SONORE ANTI-ARNAQUE (PISTE DJ B vs TIKTOK DJ A)
# =========================================================

def comparer_deux_empreintes(
    sig_ref: Dict[str, Any],
    cand: Dict[str, Any],
    exiger_duree_minimale_candidat: bool = True,
    mode_strict_youtube: bool = False,
) -> Dict[str, Any]:
    """
    Compare deux signatures acoustiques déjà calculées (en mémoire).
    Utilisé à la fois pour la vérification anti-arnaque TikTok et pour le Bot Scanner YouTube.
    """
    duree_cand = float(cand.get("duree_sec", 0.0))
    duree_ref = float(sig_ref.get("duree_sec", 0.0))
    if exiger_duree_minimale_candidat and duree_cand < min(15.0, duree_ref * 0.8):
        return {
            "correspondance": False,
            "confiance": 0.0,
            "correlation": 0.0,
            "alignement_hashes": 0,
            "detail": f"Fichier refusé : durée beaucoup trop courte ({duree_cand:.1f}s)."
        }

    # --- CRITÈRE 1 : Alignement temporel des empreintes spectrales (Constellation Hashes) ---
    ref_hashes: Dict[str, List[int]] = sig_ref.get("hashes", {})
    cand_hashes: Dict[str, List[int]] = cand.get("hashes", {})

    offsets_hist: Dict[int, int] = {}
    for h_key, ref_times in ref_hashes.items():
        cand_times = cand_hashes.get(h_key)
        if not cand_times:
            continue
        for tr in ref_times:
            for tc in cand_times:
                # Regroupement par tolérance de +-1 trame (~46ms)
                delta_bin = round((tc - tr) / 2.0)
                offsets_hist[delta_bin] = offsets_hist.get(delta_bin, 0) + 1

    meilleur_pic_hashes = 0
    ratio_pic_bruit = 0.0
    if offsets_hist:
        best_bin = max(offsets_hist, key=offsets_hist.get)
        score_pic_elargi = (
            offsets_hist.get(best_bin - 1, 0)
            + offsets_hist.get(best_bin, 0)
            + offsets_hist.get(best_bin + 1, 0)
        )
        # On mesure le bruit de fond réel à partir des 20 meilleurs bins hors pic principal
        # (évite les faux pics sur deux morceaux de même BPM / même style club)
        valeurs_hors_pic = sorted(
            (v for b, v in offsets_hist.items() if abs(b - best_bin) > 2),
            reverse=True,
        )
        if valeurs_hors_pic:
            top_bruit = valeurs_hors_pic[:20]
            bruit_ref = max(1.0, float(np.mean(top_bruit)))
        else:
            bruit_ref = 1.0
        ratio_pic_bruit = score_pic_elargi / bruit_ref
        meilleur_pic_hashes = score_pic_elargi

    # --- CRITÈRE 2 : Corrélation croisée dynamique de l'enveloppe 16 bandes (sans EQ statique) ---
    env_ref = np.array(sig_ref["envelope"], dtype=np.float32)   # (L_ref, 16)
    env_cand = np.array(cand["envelope"], dtype=np.float32)     # (L_cand, 16)

    # Retrait de la courbe EQ moyenne statique de chaque bande (axis=0) :
    # empêche deux morceaux différents du même genre/producteur (même basse/EQ) de corréler entre eux.
    env_ref = env_ref - np.mean(env_ref, axis=0, keepdims=True)
    env_cand = env_cand - np.mean(env_cand, axis=0, keepdims=True)

    # On prend la portion la plus dynamique du signal le plus court et on la fait glisser sur le plus long
    if len(env_ref) <= len(env_cand):
        env_court, env_long = env_ref, env_cand
    else:
        env_court, env_long = env_cand, env_ref

    # Fenêtre d'analyse : jusqu'à ~24s consécutives les plus dynamiques (~260 trames à 10.77 Hz)
    max_win = min(len(env_court), 260)
    if len(env_court) > max_win:
        energie_glissante = np.convolve(
            np.sum(np.square(env_court), axis=1), np.ones(max_win), mode="valid"
        )
        start_ref = int(np.argmax(energie_glissante))
        patch_ref = env_court[start_ref : start_ref + max_win]
    else:
        patch_ref = env_court

    patch_centered = patch_ref - np.mean(patch_ref, axis=0, keepdims=True)
    patch_flat = patch_centered.ravel()
    norm_ref = float(np.linalg.norm(patch_flat)) + 1e-8

    L_patch = len(patch_ref)
    n_positions = len(env_long) - L_patch + 1
    meilleure_corr = 0.0

    if n_positions >= 1 and L_patch >= 5:
        pas = 1 if n_positions < 2500 else 2
        best_pos = 0
        for pos in range(0, n_positions, pas):
            seg = env_long[pos : pos + L_patch]
            seg_c = seg - np.mean(seg, axis=0, keepdims=True)
            seg_flat = seg_c.ravel()
            denom = norm_ref * (float(np.linalg.norm(seg_flat)) + 1e-8)
            corr = float(np.dot(patch_flat, seg_flat)) / denom
            if corr > meilleure_corr:
                meilleure_corr = corr
                best_pos = pos

        # Affinage au pas de 1 autour du meilleur alignement
        if pas > 1:
            for pos in range(max(0, best_pos - 2), min(n_positions, best_pos + 3)):
                seg = env_long[pos : pos + L_patch]
                seg_c = seg - np.mean(seg, axis=0, keepdims=True)
                seg_flat = seg_c.ravel()
                denom = norm_ref * (float(np.linalg.norm(seg_flat)) + 1e-8)
                corr = float(np.dot(patch_flat, seg_flat)) / denom
                if corr > meilleure_corr:
                    meilleure_corr = corr

    if mode_strict_youtube:
        # Mode Bot Scanner YouTube : exige une véritable empreinte identique (zéro faux positif entre remixes du même style)
        est_valide = (
            (meilleure_corr >= 0.62 and (meilleur_pic_hashes >= 22 or meilleure_corr >= 0.72))
            or (meilleur_pic_hashes >= 45 and ratio_pic_bruit >= 5.5 and meilleure_corr >= 0.42)
            or (meilleur_pic_hashes >= 90 and ratio_pic_bruit >= 8.0 and meilleure_corr >= 0.30)
        )
    else:
        # Mode Recherches TikTok (tolère des extraits courts / compressés / filmés au téléphone)
        est_valide = (
            (meilleure_corr >= 0.58 and ratio_pic_bruit >= 2.2)
            or meilleure_corr >= 0.68
            or (meilleur_pic_hashes >= 25 and ratio_pic_bruit >= 4.5 and meilleure_corr >= 0.35)
            or (meilleur_pic_hashes >= 50 and ratio_pic_bruit >= 7.0)
        )

    confiance = min(
        1.0,
        max(
            meilleure_corr,
            min(1.0, meilleur_pic_hashes / 80.0) if ratio_pic_bruit >= 4.0 else 0.0,
        ),
    )

    if est_valide:
        detail = f"Authenticité sonore confirmée (score de correspondance : {int(round(confiance * 100))} %)."
    else:
        detail = (
            "Aucune correspondance sonore détectée "
            f"(similarité mesurée : {int(max(0, round(meilleure_corr * 100)))} %)."
        )

    return {
        "correspondance": bool(est_valide),
        "confiance": round(float(confiance), 3),
        "correlation": round(float(meilleure_corr), 3),
        "alignement_hashes": int(meilleur_pic_hashes),
        "ratio_pic_bruit": round(float(ratio_pic_bruit), 2),
        "detail": detail,
    }


def obtenir_ou_creer_empreinte_coffre(
    chemin_disque: str,
    hash_sha256: str,
    dossier_fingerprints: str,
) -> Optional[Dict[str, Any]]:
    """
    Charge depuis le disque ou calcule une seule fois l'empreinte acoustique d'un fichier du coffre-fort.
    Permet au Bot Scanner YouTube de comparer une sortie vidéo contre des centaines de morceaux en quelques ms.
    """
    if not chemin_disque or not os.path.exists(chemin_disque):
        return None
    os.makedirs(dossier_fingerprints, exist_ok=True)
    chemin_cache = os.path.join(dossier_fingerprints, f"vault_{hash_sha256}.json")
    if os.path.exists(chemin_cache):
        try:
            return charger_empreinte_json(chemin_cache)
        except Exception:
            pass
    try:
        emp = calculer_empreinte_fichier(chemin_disque)
        sauvegarder_empreinte_json(emp, chemin_cache)
        return emp
    except Exception:
        return None


def comparer_piste_avec_signature(
    chemin_piste_candidate: str,
    chemin_signature_json: str
) -> Dict[str, Any]:
    """
    Compare le fichier audio complet envoyé par DJ B avec la signature mémorisée du TikTok de DJ A.
    """
    if not os.path.exists(chemin_signature_json):
        raise FileNotFoundError("Signature sonore de référence introuvable.")

    sig_ref = charger_empreinte_json(chemin_signature_json)
    cand = calculer_empreinte_fichier(chemin_piste_candidate)
    return comparer_deux_empreintes(sig_ref, cand, exiger_duree_minimale_candidat=True)
