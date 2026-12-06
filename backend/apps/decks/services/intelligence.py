"""Deterministic, explainable signals extracted from card effect text.

This module deliberately reports textual clues, not authoritative gameplay roles.
A card's real role depends on timing, costs, activation conditions, board state and rulings.
"""
import re
from collections import Counter

from apps.cards.serializers import card_summary


ROLE_PATTERNS = {
    "starter": (
        re.compile(r"\badd\s+(?:1|one|a)\b.{0,100}\bfrom your deck to your hand\b", re.I),
        re.compile(r"\bspecial summon\b.{0,100}\bfrom your deck\b", re.I),
        re.compile(r"\bsend\b.{0,100}\bfrom your deck to the gy\b", re.I),
        re.compile(r"\bsearch your deck\b", re.I),
    ),
    "extender": (
        re.compile(r"\bspecial summon this card\b.{0,100}\bfrom your hand\b", re.I),
        re.compile(r"\bspecial summon this card\b.{0,100}\bfrom your gy\b", re.I),
        re.compile(r"\byou can special summon\b.{0,100}\bfrom your hand\b", re.I),
        re.compile(r"\bspecial summon\b.{0,100}\bfrom your gy\b", re.I),
    ),
    "interaction": (
        re.compile(r"\bnegate the activation\b", re.I),
        re.compile(r"\bnegate its effects?\b", re.I),
        re.compile(r"\bnegate that effect\b", re.I),
        re.compile(r"\bdestroy that card\b", re.I),
        re.compile(r"\bbanish\b.{0,100}\byour opponent\b", re.I),
    ),
    "protection": (
        re.compile(r"\bcannot be destroyed by\b", re.I),
        re.compile(r"\bcannot be targeted by\b", re.I),
        re.compile(r"\bunaffected by your opponent", re.I),
        re.compile(r"\bwould be destroyed, you can\b", re.I),
    ),
    "recovery": (
        re.compile(r"\badd\b.{0,100}\bfrom your gy to your hand\b", re.I),
        re.compile(r"\breturn\b.{0,100}\bfrom your gy\b", re.I),
        re.compile(r"\bspecial summon\b.{0,100}\bfrom your gy\b", re.I),
    ),
    "draw": (
        re.compile(r"\bdraw\s+(?:1|one|2|two|3|three)\s+cards?\b", re.I),
    ),
}


def _signals(effect_text):
    text = effect_text or ""
    return [role for role, patterns in ROLE_PATTERNS.items() if any(p.search(text) for p in patterns)]


def analyze_deck_roles(lines):
    """Return conservative role clues for recognized Main Deck cards."""
    assessments = []
    role_counts = Counter()
    classified_ids = set()

    for line in lines:
        card = line.card
        if not card or line.section != "main":
            continue
        roles = _signals(card.description)
        if not roles:
            continue
        classified_ids.add(card.ygopro_id)
        for role in roles:
            role_counts[role] += line.quantity
        assessments.append({
            "title": card.name,
            "detail": (
                "Indicios detectados: " + ", ".join(roles) +
                ". Clasificación preliminar basada en texto; confirma condiciones, costes, timing y contexto."
            ),
            "evidence": [card_summary(card)],
            "roles": roles,
            "confidence": "text_signal",
        })

    return {
        "role_assessments": assessments[:40],
        "role_counts": dict(role_counts.most_common()),
        "classified_cards": len(classified_ids),
    }
