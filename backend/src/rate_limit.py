import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException

# ==========================================
# ANTI-BRUTEFORCE (RATE LIMITER) & VALIDATEURS STRICTS
# ==========================================

_RATE_LIMIT_LOCK = threading.Lock()
_RATE_LIMIT_BUCKETS = defaultdict(deque)
_MAX_RATE_LIMIT_KEYS = 20000
_LAST_RATE_CLEANUP = 0.0


def verifier_limite_requetes(
    cle: str,
    max_essais: int,
    fenetre_secondes: int,
    message_erreur: str = "Trop de tentatives. Veuillez patienter quelques minutes avant de réessayer.",
):
    global _LAST_RATE_CLEANUP
    maintenant = time.monotonic()
    seuil = maintenant - fenetre_secondes
    with _RATE_LIMIT_LOCK:
        # Purge périodique anti-épuisement RAM
        if len(_RATE_LIMIT_BUCKETS) > _MAX_RATE_LIMIT_KEYS or (maintenant - _LAST_RATE_CLEANUP) > 300:
            _LAST_RATE_CLEANUP = maintenant
            cles_vides = [k for k, dq in _RATE_LIMIT_BUCKETS.items() if not dq or dq[-1] < (maintenant - 3600)]
            for k in cles_vides:
                _RATE_LIMIT_BUCKETS.pop(k, None)
            if len(_RATE_LIMIT_BUCKETS) > _MAX_RATE_LIMIT_KEYS:
                # Éviction des plus anciennes clés si saturation anormale
                for k in list(_RATE_LIMIT_BUCKETS.keys())[: len(_RATE_LIMIT_BUCKETS) - _MAX_RATE_LIMIT_KEYS]:
                    _RATE_LIMIT_BUCKETS.pop(k, None)

        bucket = _RATE_LIMIT_BUCKETS[cle]
        while bucket and bucket[0] < seuil:
            bucket.popleft()
        if len(bucket) >= max_essais:
            raise HTTPException(status_code=429, detail=message_erreur)
        bucket.append(maintenant)
