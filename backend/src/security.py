import ipaddress
import secrets
import socket
import urllib.error
import urllib.parse
import urllib.request
from typing import Optional

from fastapi import Request

from src.config import TRUSTED_PROXIES, settings


def _reseaux_de_confiance() -> list:
    reseaux = []
    for entree in TRUSTED_PROXIES:
        try:
            reseaux.append(ipaddress.ip_network(entree, strict=False))
        except ValueError:
            pass
    return reseaux


# Accepte des IP ou des plages CIDR (ex. 172.16.0.0/12 pour un réseau Docker)
_RESEAUX_PROXIES = _reseaux_de_confiance()


def est_proxy_de_confiance(ip: str) -> bool:
    try:
        adresse = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return any(adresse in reseau for reseau in _RESEAUX_PROXIES)


ALPHABET_CODES_SECURISES = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def generer_code_securise(longueur: int = 8) -> str:
    """Génère un code aléatoire cryptographiquement sûr (secrets.choice, sans caractères ambigus)."""
    return "".join(secrets.choice(ALPHABET_CODES_SECURISES) for _ in range(longueur))


def extraire_ip_client(request: Optional[Request]) -> str:
    if not request:
        return "local"
    peer_ip = str(request.client.host)[:64] if (request.client and request.client.host) else "local"
    # N'accepte les en-têtes proxy QUE si la connexion TCP provient d'un proxy de confiance
    if not est_proxy_de_confiance(peer_ip):
        return peer_ip

    if settings.TRUST_CF_CONNECTING_IP:
        cf_ip = (request.headers.get("cf-connecting-ip") or "").strip()[:64]
        if _ip_valide(cf_ip):
            return cf_ip

    # X-Forwarded-For est lu de DROITE à GAUCHE : la première entrée est fournie par le client
    # (falsifiable), seules les entrées ajoutées par nos proxys de confiance sont fiables.
    xff = request.headers.get("x-forwarded-for") or ""
    for cand in reversed([c.strip()[:64] for c in xff.split(",") if c.strip()]):
        if not _ip_valide(cand):
            break
        if not est_proxy_de_confiance(cand):
            return cand
    return peer_ip


def _ip_valide(valeur: str) -> bool:
    try:
        ipaddress.ip_address(valeur)
        return True
    except ValueError:
        return False


def est_hote_public_sur(hostname: str) -> bool:
    if not hostname:
        return False
    h = hostname.strip().lower().rstrip(".")
    if h in ("localhost", "localhost.localdomain") or h.endswith((".local", ".internal")):
        return False
    try:
        ip_obj = ipaddress.ip_address(h)
        return not (
            ip_obj.is_private or ip_obj.is_loopback or ip_obj.is_link_local or ip_obj.is_multicast or ip_obj.is_reserved
        )
    except ValueError:
        pass
    try:
        infos = socket.getaddrinfo(h, None)
        for info in infos:
            ip_str = info[4][0]
            ip_obj = ipaddress.ip_address(ip_str)
            if (
                ip_obj.is_private
                or ip_obj.is_loopback
                or ip_obj.is_link_local
                or ip_obj.is_multicast
                or ip_obj.is_reserved
            ):
                return False
    except Exception:
        # Fail-closed anti-SSRF : si la résolution DNS échoue, on refuse l'hôte
        return False
    return True


class NoPrivateRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Handler HTTP anti-SSRF : vérifie le protocole et l'IP publique à CHAQUE redirection."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        parsed = urllib.parse.urlparse(newurl)
        if parsed.scheme not in ("http", "https"):
            raise urllib.error.URLError("Protocole de redirection non autorisé.")
        if not est_hote_public_sur(parsed.hostname or ""):
            raise urllib.error.URLError("Redirection vers un hôte privé ou local bloquée.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)
