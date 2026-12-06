"""Point-list file parsing + lookup helpers."""
import csv
import io
import json
import re
from dataclasses import dataclass

from django.db import transaction

from ..models import Card, CardPoints, FormatPointListVersion
from .matcher import CardIndex


def _point_value(value) -> int:
    if isinstance(value, bool):
        raise ValueError("Point values must be non-negative integers.")
    if isinstance(value, int):
        points = value
    elif isinstance(value, str) and re.fullmatch(r"[0-9]+", value.strip()):
        points = int(value.strip())
    else:
        raise ValueError("Point values must be non-negative integers.")
    if points < 0:
        raise ValueError("Point values must be non-negative integers.")
    return points


def parse_points_text(text: str) -> list[tuple[str, int]]:
    """Accepts CSV/TSV (name,points), JSON ({name: points} or [{name, points}]) or a markdown/pipe table
    like the one on the official Konami Genesys page."""
    text = text.strip()
    if text.startswith(("{", "[")):
        data = json.loads(text)
        if isinstance(data, dict):
            if any(not name.strip() for name in data):
                raise ValueError("JSON point-list card names cannot be empty.")
            return [(name.strip(), _point_value(value)) for name, value in data.items()]
        if not isinstance(data, list):
            raise ValueError("JSON point lists must be an object or an array of rows.")
        rows = []
        for item in data:
            if not isinstance(item, dict):
                raise ValueError("JSON point rows must be objects.")
            name = item.get("name") or item.get("Card Name")
            points = item.get("points")
            if points is None:
                points = item.get("Points")
            if not isinstance(name, str) or not name.strip() or points is None:
                raise ValueError("JSON point rows must include a card name and points value.")
            rows.append((name.strip(), _point_value(points)))
        return rows
    out = []
    for line in text.splitlines():
        line = line.strip()
        if not line or re.fullmatch(r"[|\s:\-]+", line):
            continue
        if "|" in line:
            cells = [c.strip() for c in line.strip("|").split("|")]
        else:
            delim = "\t" if "\t" in line else ","
            cells = next(csv.reader(io.StringIO(line), delimiter=delim))
            cells = [c.strip() for c in cells]
        if len(cells) < 2 or not re.fullmatch(r"\d+", cells[-1]):
            continue  # header or junk line
        out.append((",".join(cells[:-1]) if len(cells) > 2 else cells[0], int(cells[-1])))
    return out


@dataclass
class ImportReport:
    point_list_id: int
    matched: int
    unmatched: list


@transaction.atomic
def import_points(rows, *, version, source, source_kind="official_konami", effective_date=None,
                  unlisted_cards_cost_zero=False, activate=False, notes=""):
    """Exact (normalized) name matching only. Unmatched rows are reported, never guessed."""
    index = CardIndex()
    plist, _ = FormatPointListVersion.objects.get_or_create(
        format="genesys", version=version,
        defaults=dict(source_kind=source_kind, source=source, effective_date=effective_date,
                      unlisted_cards_cost_zero=unlisted_cards_cost_zero, notes=notes),
    )
    objs, unmatched = {}, []
    for name, pts in rows:
        res = index.match(name)
        if res.status == "exact":
            objs[res.card_pk] = CardPoints(point_list=plist, card_id=res.card_pk, points=pts)
        else:
            unmatched.append({"name": name, "points": pts,
                              "suggestions": [Card.objects.get(pk=pk).name for pk, _ in res.candidates[:3]]})
    CardPoints.objects.bulk_create(list(objs.values()), batch_size=500, update_conflicts=True,
                                   unique_fields=["point_list", "card"], update_fields=["points"])
    if activate:
        plist.activate()
    return ImportReport(plist.id, len(objs), unmatched)


def points_map(point_list) -> dict:
    return dict(CardPoints.objects.filter(point_list=point_list).values_list("card_id", "points")) if point_list else {}


def active_point_list(fmt="genesys"):
    return FormatPointListVersion.objects.filter(format=fmt, is_active=True).first()


def resolve_points(card, pmap, point_list):
    """Return (points|None, status). status: verified | unlisted_zero | unverified | no_list."""
    if point_list is None:
        return None, "no_list"
    if card is None:
        return None, "unverified"
    if card.pk in pmap:
        return pmap[card.pk], "verified"
    if point_list.unlisted_cards_cost_zero:
        return 0, "unlisted_zero"
    return None, "unverified"
