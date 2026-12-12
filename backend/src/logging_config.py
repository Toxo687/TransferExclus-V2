import logging
import sys


def configurer_logging(niveau: str = "INFO") -> None:
    racine = logging.getLogger()
    if getattr(racine, "_trackdeck_configure", False):
        return
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s [%(name)s] %(message)s", "%Y-%m-%d %H:%M:%S"))
    racine.handlers = [handler]
    racine.setLevel(niveau.upper())
    racine._trackdeck_configure = True  # type: ignore[attr-defined]
