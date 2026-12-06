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
    # The matched action span must contain the literal card reference.
    # This prevents an action elsewhere in the same effect text from being
    # incorrectly attached to every card name mentioned nearby.
    ("searches", re.compile(
        r"\badd\b.{0,300}\bfrom your deck to your hand\b", re.I
    )),
    ("recovers", re.compile(
        r"\b(?:add|return)\b.{0,240}\bfrom your (?:gy|graveyard) to (?:your )?hand\b", re.I
    )),
    ("summons", re.compile(
        r"\b(?:special summon|normal summon)\b.{0,240}", re.I
    )),
    ("sends_to_gy", re.compile(
        r"\bsend\b.{0,240}\bto (?:the )?(?:graveyard|gy)\b", re.I
    )),
    ("destroys", re.compile(
        r"\bdestroy\b.{0,180}", re.I
    )),
    ("banishes", re.compile(
        r"\bbanish\b.{0,180}", re.I
    )),
    ("negates", re.compile(
        r"\bnegate\b.{0,180}", re.I
    )),
    ("draws", re.compile(
        r"\bdraw\s+(?:\d+|one|two|three)\s+cards?\b", re.I
    )),
    ("returns", re.compile(
        r"\breturn\b.{0,240}\bto (?:the hand|your hand|the deck|your deck)\b", re.I
    )),
    ("equips", re.compile(
        r"\bequip\b.{0,180}", re.I
    )),
    ("protects", re.compile(
        r"\b(?:protect|cannot be destroyed|cannot be targeted|unaffected|would be destroyed)\b.{0,180}", re.I
    )),
)


def _effect_clause_for_reference(effect, match):
    """Return the smallest punctuation/bullet-delimited segment containing a reference."""
    text = effect or ""
    # Card databases commonly encode alternate effects with bullets. Treat each
    # bullet as its own segment so an action in one option cannot leak into another.
    start = 0
    for boundary in re.finditer(r"(?<![A-Z]\.[A-Z]\.)(?<=[.;])\s+|\s*[●•▪]\s*", text):
        end = boundary.start()
        if start <= match.start() < end:
            segment = text[start:end].strip()
            leading = len(text[start:end]) - len(text[start:end].lstrip())
            return segment, match.start() - start - leading
        start = boundary.end()
    segment = text[start:].strip()
    leading = len(text[start:]) - len(text[start:].lstrip())
    return segment, match.start() - start - leading


def _relationship_action_matches(clause, reference_start):
    """Return action matches whose textual span actually contains the card name."""
    return [
        (name, action_match)
        for name, pattern in RELATION_PATTERNS
        for action_match in pattern.finditer(clause)
        if action_match.start() <= reference_start < action_match.end()
    ]


def _relationship_actions(clause, reference_start):
    return list(dict.fromkeys(
        name for name, _ in _relationship_action_matches(clause, reference_start)
    ))


def _relationship_zone_transfers(clause, reference_start):
    """Describe only zone movements explicitly present in the matched action span."""
    transfers = []
    for action, action_match in _relationship_action_matches(clause, reference_start):
        action_text = action_match.group(0)
        if re.search(r"\bfrom your deck to your hand\b", action_text, re.I):
            transfer = "deck_to_hand"
        elif re.search(r"\bfrom your (?:gy|graveyard) to (?:your )?hand\b", action_text, re.I):
            transfer = "gy_to_hand"
        elif action == "summons" and re.search(r"\bfrom your hand\b", action_text, re.I):
            transfer = "hand_to_field"
        elif action == "summons" and re.search(r"\bfrom your (?:gy|graveyard)\b", action_text, re.I):
            transfer = "gy_to_field"
        elif action == "sends_to_gy":
            transfer = "to_gy"
        else:
            continue
        if transfer not in transfers:
            transfers.append(transfer)
    return transfers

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
            clause, reference_start = _effect_clause_for_reference(effect, match)
            relation_types = _relationship_actions(clause, reference_start)
            zone_transfers = _relationship_zone_transfers(clause, reference_start)
            key = (source.ygopro_id, target.ygopro_id)
            if key in seen:
                continue
            seen.add(key)
            relationships.append({
                "source": card_summary(source),
                "target": card_summary(target),
                "relation_types": relation_types,
                "zone_transfers": zone_transfers,
                "evidence": clause[:900],
                "confidence": (
                    "explicit_name_within_action_span" if relation_types else "explicit_name_reference"
                ),
                "validation": (
                    "El nombre de la carta está dentro del fragmento textual de la acción detectada. "
                    "Esto mejora la asociación frente a una coincidencia en el mismo párrafo, pero "
                    "no confirma por sí solo la legalidad, las condiciones ni una línea de combo."
                    if relation_types else
                    "Referencia literal detectada, pero el nombre no quedó dentro del fragmento "
                    "de ninguna acción compatible; la relación queda sin acción confirmada."
                ),
            })

    return {
        "relationships": relationships[:100],
        "relationship_count": len(relationships),
        "method": "explicit_name_within_action_span",
        "limitations": [
            "Detecta nombres literales del Main y Extra Deck y exige que el nombre quede dentro del fragmento textual de la acción.",
            "Separa alternativas indicadas con viñetas y segmentos delimitados por puntuación para evitar mezclar acciones distintas.",
            "La coincidencia textual no valida costes, condiciones, timing, restricciones, objetivos legales ni rulings; tampoco resuelve alias o referencias por categoría/arquetipo.",
        ],
    }
