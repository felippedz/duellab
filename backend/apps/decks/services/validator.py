"""Format validation and Genesys point calculation.

Structural limits come from FormatRules (flagged `verified=False` until you confirm them against the
official rules). Points come only from a versioned point list; missing data is UNVERIFIED, never 0
(unless the list is explicitly declared complete).
"""
from collections import defaultdict
from dataclasses import dataclass

from apps.cards.services.points import resolve_points


@dataclass
class DeckLine:
    card: object          # Card | None
    raw_name: str
    section: str
    quantity: int

    @property
    def name(self):
        return self.card.name if self.card else (self.raw_name or "?")

    @property
    def key(self):
        return ("card", self.card.pk) if self.card else ("raw", (self.raw_name or "").lower())


def validate_deck(lines, rules, point_list=None, pmap=None, *, budget=None, include_side_in_budget=False):
    pmap = pmap or {}
    issues = []

    def issue(code, severity, message, **extra):
        issues.append({"code": code, "severity": severity, "message": message, **extra})

    sizes = {s: sum(l.quantity for l in lines if l.section == s) for s in ("main", "extra", "side")}
    if sizes["main"] < rules.main_min:
        issue("MAIN_TOO_SMALL", "error", f"Main Deck has {sizes['main']} cards (minimum {rules.main_min}).")
    if sizes["main"] > rules.main_max:
        issue("MAIN_TOO_LARGE", "error", f"Main Deck has {sizes['main']} cards (maximum {rules.main_max}).")
    if sizes["extra"] > rules.extra_max:
        issue("EXTRA_TOO_LARGE", "error", f"Extra Deck has {sizes['extra']} cards (maximum {rules.extra_max}).")
    if sizes["side"] > rules.side_max:
        issue("SIDE_TOO_LARGE", "error", f"Side Deck has {sizes['side']} cards (maximum {rules.side_max}).")

    copies = defaultdict(int)
    for l in lines:
        copies[l.key] += l.quantity
    seen = set()
    for l in lines:
        if l.key not in seen and copies[l.key] > rules.max_copies:
            issue("TOO_MANY_COPIES", "error", f"{l.name}: {copies[l.key]} copies across all sections (max {rules.max_copies}).",
                  card=l.name)
        seen.add(l.key)

    for l in lines:
        if not l.card:
            continue
        if l.card.is_extra_deck and l.section == "main":
            issue("EXTRA_CARD_IN_MAIN", "error", f"{l.name} is an Extra Deck monster but is in the Main Deck.", card=l.name)
        if l.section == "extra" and not l.card.is_extra_deck:
            issue("NON_EXTRA_IN_EXTRA", "error", f"{l.name} cannot be in the Extra Deck.", card=l.name)

    unknown = sorted({l.name for l in lines if not l.card})
    for n in unknown:
        issue("UNKNOWN_CARD", "warning", f"{n}: card not found in the local database; legality and points cannot be checked.", card=n)

    # ---- points ----
    per_card, totals = [], {"main": 0, "extra": 0, "side": 0}
    unverified = []
    for l in lines:
        pts, status = resolve_points(l.card, pmap, point_list)
        per_card.append({"name": l.name, "card_id": l.card.ygopro_id if l.card else None, "section": l.section,
                         "quantity": l.quantity, "points_each": pts, "point_status": status,
                         "points_total": pts * l.quantity if pts is not None else None})
        if pts is None:
            unverified.append(l.name)
        else:
            totals[l.section] += pts * l.quantity
    unverified = sorted(set(unverified))

    main_extra = totals["main"] + totals["extra"]
    total_with_side = main_extra + totals["side"]
    counted = total_with_side if include_side_in_budget else main_extra
    complete = not unverified

    if point_list is None:
        issue("NO_POINT_LIST", "warning", "No point list is active: Genesys points cannot be calculated. Import one first.")
    elif unverified:
        issue("POINTS_UNVERIFIED", "warning",
              f"{len(unverified)} card(s) have no verified point value in list {point_list.version}; "
              "totals below are a lower bound.", cards=unverified)
    if budget is not None and counted > budget:
        issue("OVER_BUDGET", "error", f"{counted} points exceeds the budget of {budget}"
              + ("" if complete else " (lower bound: some cards are unverified)") + ".")
    if not rules.verified:
        issue("RULES_UNVERIFIED", "info", f"Structural limits for '{rules.format}' are defaults not yet verified: {rules.source}")

    has_error = any(i["severity"] == "error" for i in issues)
    indeterminate = bool(unknown) or (point_list is None) or bool(unverified)
    status = "illegal" if has_error else ("indeterminate" if indeterminate else "legal")
    return {
        "status": status,
        "sizes": sizes,
        "points": {
            "by_section": totals, "main_extra": main_extra, "total_with_side": total_with_side,
            "counted_for_budget": counted, "budget": budget, "include_side_in_budget": include_side_in_budget,
            "complete": complete, "unverified_cards": unverified,
            "point_list": {"id": point_list.id, "version": point_list.version, "source": point_list.source,
                           "source_kind": point_list.source_kind} if point_list else None,
            "per_card": per_card,
        },
        "issues": issues,
    }
