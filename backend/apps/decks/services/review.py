"""Turns parsed entries into a review payload. Nothing is saved here and nothing uncertain is auto-accepted."""
from apps.cards.models import Card
from apps.cards.serializers import card_summary
from apps.cards.services.matcher import CardIndex


def build_review(entries, parse_warnings=None, *, explicit_sections=True, force_review=False):
    index = CardIndex()
    results = []
    for e in entries:
        res = index.match(e.raw_name, e.card_id)
        qty, warnings = e.quantity, list(e.warnings)
        if e.fallback_name:
            alt = index.match(e.fallback_name)
            if alt.status == "exact":
                res, qty = alt, 1
                warnings = ["A number was treated as part of the card name"]
        results.append((e, res, qty, warnings))

    pks = {pk for _, r, _, _ in results for pk in [r.card_pk] + [c[0] for c in r.candidates] if pk}
    cards = Card.objects.in_bulk(pks)

    rows = []
    for e, res, qty, warnings in results:
        card = cards.get(res.card_pk)
        needs_review = force_review or res.status != "exact"
        if index.empty:
            warnings.append("Local card database is empty: run `python manage.py sync_cards` first")
        suggested_section = None
        if card and card.is_extra_deck and e.section == "main" and not explicit_sections:
            suggested_section = "extra"
            needs_review = True
        elif card and card.is_extra_deck and e.section == "main":
            warnings.append("Extra Deck monster listed in Main Deck")
        rows.append({
            "line": e.line, "raw_name": e.raw_name, "quantity": qty, "section": e.section,
            "suggested_section": suggested_section,
            "status": res.status, "confidence": res.confidence,
            "ocr_confidence": e.ocr_confidence,
            "needs_review": needs_review,
            "card": card_summary(card),
            "candidates": [{"score": s, "card": card_summary(cards.get(pk))} for pk, s in res.candidates],
            "warnings": warnings,
        })
    by_section = {s: sum(r["quantity"] for r in rows if r["section"] == s) for s in ("main", "extra", "side")}
    return {
        "entries": rows,
        "warnings": list(parse_warnings or []),
        "summary": {
            "counts": by_section,
            "exact": sum(r["status"] == "exact" for r in rows),
            "fuzzy": sum(r["status"] == "fuzzy" for r in rows),
            "unknown": sum(r["status"] == "unknown" for r in rows),
            "needs_review": sum(r["needs_review"] for r in rows),
        },
    }
