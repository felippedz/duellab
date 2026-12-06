"""YGOPRODeck API v7 client with local file cache and graceful degradation.

API guidance (https://ygoprodeck.com/api-guide/): download once and store locally instead of
calling per card. We fetch the full card list, cache it on disk, and upsert into our own DB.
"""
import hashlib
import json
import logging
from datetime import timedelta

import requests
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from ..models import Card, CardPoints, FormatPointListVersion
from .normalize import normalize_name

log = logging.getLogger(__name__)

CARD_UPDATE_FIELDS = [
    "name", "name_normalized", "card_type", "frame_type", "race", "attribute", "level", "link_rating",
    "atk", "def_value", "description", "archetype", "image_url", "image_small_url", "alt_ids",
    "source", "last_updated",
]


class YGOProError(Exception):
    pass


class NoGenesysPointsError(YGOProError):
    pass


def _session():
    s = requests.Session()
    retry = Retry(total=3, backoff_factor=1.5, status_forcelist=(429, 500, 502, 503, 504), allowed_methods=("GET",))
    s.mount("https://", HTTPAdapter(max_retries=retry))
    s.headers["User-Agent"] = "DuelLabAI/0.1 (personal deck analysis tool)"
    return s


def _cache_path(params):
    key = hashlib.sha1(json.dumps(params or {}, sort_keys=True).encode()).hexdigest()[:12]
    d = settings.CACHE_DIR
    d.mkdir(parents=True, exist_ok=True)
    return d / f"cardinfo-{key}.json"


def fetch_cardinfo(params=None, *, force=False, ttl_hours=None):
    """Return (cards, meta). Uses fresh cache if available; falls back to stale cache on network errors."""
    ttl = timedelta(hours=settings.CARDINFO_CACHE_TTL_HOURS if ttl_hours is None else ttl_hours)
    path = _cache_path(params)
    cached = None
    if path.exists():
        try:
            cached = json.loads(path.read_text())
        except (OSError, ValueError):
            cached = None
    if cached and not force:
        fetched = parse_datetime(cached["fetched_at"])
        if fetched and timezone.now() - fetched < ttl:
            return cached["data"], {"from_cache": True, "stale": False, "fetched_at": cached["fetched_at"]}

    url = f"{settings.YGOPRODECK_BASE_URL}/cardinfo.php"
    try:
        resp = _session().get(url, params=params or {}, timeout=90)
        payload = resp.json()
        if resp.status_code != 200 or "data" not in payload:
            raise YGOProError(payload.get("error") or f"HTTP {resp.status_code} from YGOPRODeck")
    except (requests.RequestException, ValueError, YGOProError) as exc:
        if cached:
            log.warning("YGOPRODeck unavailable (%s); using stale cache", exc)
            return cached["data"], {"from_cache": True, "stale": True, "fetched_at": cached["fetched_at"],
                                    "warning": f"Live fetch failed: {exc}"}
        raise YGOProError(f"Could not fetch card data and no cache exists: {exc}") from exc

    now = timezone.now().isoformat()
    path.write_text(json.dumps({"fetched_at": now, "params": params or {}, "data": payload["data"]}))
    return payload["data"], {"from_cache": False, "stale": False, "fetched_at": now}


def check_db_version():
    """Cheap freshness check (single small request)."""
    try:
        r = _session().get(f"{settings.YGOPRODECK_BASE_URL}/checkDBVer.php", timeout=15)
        return r.json()
    except (requests.RequestException, ValueError) as exc:
        raise YGOProError(f"Could not check database version: {exc}") from exc


def map_card(raw: dict) -> dict:
    images = raw.get("card_images") or []
    first = images[0] if images else {}
    return {
        "ygopro_id": raw["id"],
        "name": raw["name"],
        "name_normalized": normalize_name(raw["name"]),
        "card_type": raw.get("type", ""),
        "frame_type": raw.get("frameType", ""),
        "race": raw.get("race", ""),
        "attribute": raw.get("attribute") or "",
        "level": raw.get("level"),
        "link_rating": raw.get("linkval"),
        "atk": raw.get("atk"),
        "def_value": raw.get("def"),
        "description": raw.get("desc", ""),
        "archetype": raw.get("archetype", ""),
        "image_url": first.get("image_url", ""),
        "image_small_url": first.get("image_url_small", ""),
        "alt_ids": [i["id"] for i in images if i.get("id") and i["id"] != raw["id"]],
    }


def _genesys_points(raw):
    points = raw.get("genesys_points")
    if points is not None:
        return points
    return (raw.get("misc_info") or [{}])[0].get("genesys_points")


@transaction.atomic
def upsert_cards(raw_cards):
    now = timezone.now()
    existing = set(Card.objects.values_list("ygopro_id", flat=True))
    objs = [Card(source="ygoprodeck", last_updated=now, **map_card(r)) for r in raw_cards if "id" in r and "name" in r]
    Card.objects.bulk_create(objs, batch_size=500, update_conflicts=True,
                             unique_fields=["ygopro_id"], update_fields=CARD_UPDATE_FIELDS)
    created = sum(1 for o in objs if o.ygopro_id not in existing)
    return {"total": len(objs), "created": created, "updated": len(objs) - created}


@transaction.atomic
def store_points_from_api(raw_cards, version: str, *, activate=False):
    rows = [(r["id"], _genesys_points(r)) for r in raw_cards if "id" in r]
    rows = [(cid, p) for cid, p in rows if p is not None]
    if not rows:
        raise NoGenesysPointsError("API response contained no genesys_points values; refusing to create an empty point list.")
    plist, _ = FormatPointListVersion.objects.get_or_create(
        format="genesys", version=version,
        defaults={"source_kind": "ygoprodeck_api",
                  "source": f"{settings.YGOPRODECK_BASE_URL}/cardinfo.php?format=genesys",
                  "unlisted_cards_cost_zero": False,
                  "notes": "Mirrored from YGOPRODeck. Cross-check against the official Konami list."},
    )
    pk_by_gid = dict(Card.objects.values_list("ygopro_id", "id"))
    objs = [CardPoints(point_list=plist, card_id=pk_by_gid[cid], points=int(p)) for cid, p in rows if cid in pk_by_gid]
    CardPoints.objects.bulk_create(objs, batch_size=500, update_conflicts=True,
                                   unique_fields=["point_list", "card"], update_fields=["points"])
    if activate:
        plist.activate()
    return plist, len(objs)


def sync_cards(*, genesys_version: str | None = None, force=False, activate=False):
    """Sync card data (and optionally a Genesys point-list version) from YGOPRODeck."""
    params = {"format": "genesys"} if genesys_version else None
    raw, meta = fetch_cardinfo(params, force=force)
    summary = {"cards": upsert_cards(raw), "fetch": meta}
    if genesys_version:
        try:
            plist, n = store_points_from_api(raw, genesys_version, activate=activate)
        except NoGenesysPointsError as exc:
            summary["point_list"] = {
                "status": "skipped",
                "version": genesys_version,
                "warning": str(exc),
            }
            log.warning("Card sync completed without a Genesys point list: %s", exc)
        else:
            summary["point_list"] = {
                "id": plist.id, "version": plist.version, "rows": n, "active": plist.is_active,
            }
    return summary
