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



RELATION_PATTERNS = (
    # Classify the action in the same effect clause as the referenced card.
    # Keep source/destination zones in the pattern where they disambiguate intent.
    ("searches", re.compile(
        r"\badd\b.{0,300}\bfrom your deck to your hand\b", re.I
    )),
    ("recovers", re.compile(
        r"\b(?:add|return)\b.{0,240}\bfrom your gy\b|\b(?:add|return)\b.{0,240}\bfrom your graveyard\b", re.I
    )),
    ("summons", re.compile(
        r"\b(?:special summon|normal summon)\b", re.I
    )),
    ("sends_to_gy", re.compile(
        r"\bsend\b.{0,180}\bto the graveyard\b|\bsend\b.{0,180}\bto the gy\b", re.I
    )),
    ("destroys", re.compile(
        r"\bdestroy\b", re.I
    )),
    ("banishes", re.compile(
        r"\bbanish\b", re.I
    )),
    ("negates", re.compile(
        r"\bnegate\b", re.I
    )),
    ("draws", re.compile(
        r"\bdraw\s+(?:\d+|one|two|three)\s+cards?\b", re.I
    )),
    ("returns", re.compile(
        r"\breturn\b.{0,180}\bto (?:the hand|your hand|the deck|your deck)\b", re.I
    )),
    ("equips", re.compile(
        r"\bequip\b", re.I
    )),
    ("protects", re.compile(
        r"\b(?:protect|cannot be destroyed|cannot be targeted|unaffected|would be destroyed)\b", re.I
    )),
)


def _effect_clause_for_reference(effect, match):
    """Return the punctuation-delimited effect clause containing a card reference."""
    clauses = re.split(r"(?<=[.;])\s+", effect or "")
    offset = 0
    for clause in clauses:
        clause_end = offset + len(clause)
        if offset <= match.start() <= clause_end:
            return clause.strip()
        offset = clause_end + 1
    return (effect or "").strip()


def _relationship_actions(clause):
    return [name for name, pattern in RELATION_PATTERNS if pattern.search(clause)]

def analyze_card_relationships(lines):
    """Find explicit card-name references and classify actions in the same effect clause.

    This remains a conservative lexical graph: a reference plus an action clue is not
    proof that the action targets that card, is legal, or is available in every game state.
    """
    deck_cards = {}
    for line in lines:
        # Side Deck cards are not part of the active build being evaluated.
        if not line.card or line.section not in {"main", "extra"}:
            continue
        card_id = line.card.ygopro_id
        deck_cards[card_id] = line.card

    targets = sorted(deck_cards.values(), key=lambda card: len(card.name), reverse=True)
    relationships = []
    seen = set()
    for source in targets:
        effect = source.description or ""
        if not effect:
            continue
        for target in targets:
            if source.ygopro_id == target.ygopro_id:
                continue
            match = re.search(
                r"(?<![A-Za-z0-9])" + re.escape(target.name) + r"(?![A-Za-z0-9])",
                effect,
                re.I,
            )
            if not match:
                continue

            # Use the complete punctuation-delimited clause, not a fixed character
            # window: long effect introductions otherwise hide the action verb.
            clause = _effect_clause_for_reference(effect, match)
            relation_types = _relationship_actions(clause)
            key = (source.ygopro_id, target.ygopro_id)
            if key in seen:
                continue
            seen.add(key)
            relationships.append({
                "source": card_summary(source),
                "target": card_summary(target),
                "relation_types": relation_types,
                "evidence": clause[:900],
                "confidence": (
                    "explicit_name_and_action" if relation_types else "explicit_name_reference"
                ),
                "validation": (
                    "La carta aparece literalmente en el mismo fragmento que la acción detectada. "
                    "Esto no demuestra por sí solo que sea el objetivo de esa acción ni confirma "
                    "una línea de combo, sus condiciones o su legalidad."
                    if relation_types else
                    "Referencia literal detectada, pero no se identificó una acción compatible "
                    "en el mismo fragmento del efecto."
                ),
            })

    return {
        "relationships": relationships[:100],
        "relationship_count": len(relationships),
        "method": "explicit_name_and_clause_action",
        "limitations": [
            "Detecta nombres literales del Main y Extra Deck y clasifica acciones en el mismo fragmento del efecto.",
            "Una acción en el mismo fragmento no demuestra necesariamente que la carta mencionada sea su objetivo.",
            "No resuelve alias, referencias por categoría, arquetipo o tipo de carta ni verifica costes, condiciones, timing, restricciones o rulings.",
        ],
    }
