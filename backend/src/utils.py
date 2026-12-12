from datetime import datetime, timezone
from typing import Optional


def normaliser_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def formater_date_expiration(dt: Optional[datetime]) -> Optional[str]:
    if not dt:
        return None
    exp_utc = normaliser_utc(dt)
    return exp_utc.strftime("%Y-%m-%d %H:%M UTC") if exp_utc else None
