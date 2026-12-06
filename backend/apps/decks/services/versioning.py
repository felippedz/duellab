"""Deck creation, versioning, restore, diff and export."""
from collections import defaultdict

from django.db import transaction

from apps.cards.models import Card, FormatRules
from apps.cards.services.normalize import normalize_name
from apps.cards.services.points import active_point_list, points_map

from ..models import Deck, DeckAnalysis, DeckCard, DeckVersion
from .stats import deck_stats
from .validator import DeckLine, validate_deck


def lines_for(version):
    return [DeckLine(dc.card, dc.raw_name, dc.section, dc.quantity)
            for dc in version.cards.select_related("card")]


@transaction.atomic
def create_version(deck, entries, *, label="", note="", origin="manual"):
    """entries: [{card_id(ygopro)|None, raw_name, section, quantity}] -> new immutable DeckVersion."""
    ids = {e["card_id"] for e in entries if e.get("card_id") is not None}
    cards = {c.ygopro_id: c for c in Card.objects.filter(ygopro_id__in=ids)}
    missing = ids - set(cards)
    if missing:
        raise ValueError(f"Unknown card ids: {sorted(missing)}")

    merged = defaultdict(int)
    names = {}
    for e in entries:
        card = cards.get(e.get("card_id"))
        raw = (e.get("raw_name") or "").strip()
        key = (e["section"], card.pk if card else None, None if card else normalize_name(raw))
        merged[key] += e["quantity"]
        names[key] = (card, raw)

    last = deck.versions.order_by("-number").first()
    version = DeckVersion.objects.create(deck=deck, number=(last.number + 1) if last else 1,
                                         label=label, note=note, origin=origin)
    DeckCard.objects.bulk_create([
        DeckCard(version=version, card=names[k][0], raw_name="" if names[k][0] else names[k][1],
                 section=k[0], quantity=q)
        for k, q in merged.items()
    ])
    deck.save(update_fields=["updated_at"])
    return version


def run_analysis(version, *, point_list=None, budget=None, include_side=False, save=True):
    deck = version.deck
    rules = FormatRules.for_format(deck.format)
    plist = point_list or active_point_list(deck.format)
    pmap = points_map(plist)
    budget = budget if budget is not None else (deck.point_budget if deck.point_budget is not None else rules.default_point_budget)
    lines = lines_for(version)
    result = {
        "version": version.number,
        "rules": {"format": rules.format, "main_min": rules.main_min, "main_max": rules.main_max,
                  "extra_max": rules.extra_max, "side_max": rules.side_max, "max_copies": rules.max_copies,
                  "verified": rules.verified, "source": rules.source},
        "validation": validate_deck(lines, rules, plist, pmap, budget=budget, include_side_in_budget=include_side),
        "stats": deck_stats(lines),
    }
    if not save:
        return result
    DeckAnalysis.objects.create(version=version, point_list=plist, result=result)
    return result


def latest_analysis(version):
    a = version.analyses.filter(kind="structure").first()
    return a.result if a else None


@transaction.atomic
def restore_version(deck, number):
    src = deck.versions.get(number=number)
    entries = [{"card_id": dc.card.ygopro_id if dc.card else None, "raw_name": dc.raw_name,
                "section": dc.section, "quantity": dc.quantity} for dc in src.cards.select_related("card")]
    return create_version(deck, entries, label=f"Restored from v{number}", origin="restore")


def _snapshot(version):
    snap = defaultdict(int)
    for l in lines_for(version):
        snap[(l.section, l.name)] += l.quantity
    return snap


def diff_versions(a, b):
    sa, sb = _snapshot(a), _snapshot(b)
    added, removed, changed = [], [], []
    for k in sorted(set(sa) | set(sb)):
        if k not in sa:
            added.append({"section": k[0], "name": k[1], "quantity": sb[k]})
        elif k not in sb:
            removed.append({"section": k[0], "name": k[1], "quantity": sa[k]})
        elif sa[k] != sb[k]:
            changed.append({"section": k[0], "name": k[1], "from": sa[k], "to": sb[k]})
    return {"from": a.number, "to": b.number, "added": added, "removed": removed, "changed": changed}


def export_text(version, fmt="txt"):
    lines = lines_for(version)
    if fmt == "ydk":
        if any(not l.card for l in lines):
            raise ValueError("Cannot export .ydk: deck contains unresolved cards")
        out = ["#created by DuelLab AI"]
        for header, sec in (("#main", "main"), ("#extra", "extra"), ("!side", "side")):
            out.append(header)
            out += [str(l.card.ygopro_id) for l in lines if l.section == sec for _ in range(l.quantity)]
        return "\n".join(out) + "\n"
    out = []
    for title, sec in (("Main Deck", "main"), ("Extra Deck", "extra"), ("Side Deck", "side")):
        sec_lines = sorted((l for l in lines if l.section == sec), key=lambda l: l.name)
        if sec_lines:
            out.append(f"{title}:")
            out += [f"{l.quantity}x {l.name}" for l in sec_lines]
            out.append("")
    return "\n".join(out)
