import shutil
import threading

# Limite le nombre de processus FFmpeg concurrents pour éviter tout épuisement CPU
FFMPEG_SEMAPHORE = threading.BoundedSemaphore(value=3)


def ffmpeg_disponible() -> bool:
    return shutil.which("ffmpeg") is not None
