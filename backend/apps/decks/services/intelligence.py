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
        # Restrict this role to clear interruption language. Generic destruction
        # can be removal on the controller's own turn, not necessarily interaction.
        re.compile(r"\bnegate (?:the )?activation\b", re.I),
        re.compile(r"\bnegate (?:its|that|the) effect\b", re.I),
        re.compile(r"\bdestroy\b.{0,100}\byour opponent controls\b", re.I),
        re.compile(r"\bbanish\b.{0,100}\byour opponent controls\b", re.I),
        re.compile(r"\bnegate the effects? of\b", re.I),
    ),
    "protection": (
        re.compile(r"\bcannot be destroyed by\b", re.I),
        re.compile(r"\bcannot be targeted by\b", re.I),
        re.compile(r"\bunaffected by your opponent", re.I),
        re.compile(r"\bwould be destroyed, you can\b", re.I),
    ),
    "recovery": (
        re.compile(r"\badd\b.{0,100}\bfrom your (?:gy|graveyard) to your hand\b", re.I),
        re.compile(r"\breturn\b.{0,100}\bfrom your (?:gy|graveyard)\b", re.I),
        re.compile(r"\bspecial summon\b.{0,100}\bfrom your (?:gy|graveyard)\b", re.I),
    ),
    "draw": (
        re.compile(r"\bdraw\s+(?:1|one|2|two|3|three)\s+cards?\b", re.I),
    ),
}

# Conditions are only reported when their wording is explicit in the effect text.
CONDITION_PATTERNS = (
    ("requires_control", re.compile(r"\b(?:if|while) you control\b.{0,100}", re.I)),
    ("requires_card_state", re.compile(r"\bif this card is\b.{0,100}", re.I)),
    ("requires_graveyard_setup", re.compile(r"\bif you have\b.{0,100}\bin your (?:gy|graveyard)\b", re.I)),
    ("requires_opponent_action", re.compile(r"\bif your opponent\b.{0,100}", re.I)),
    ("requires_prior_summon", re.compile(r"\bif you have (?:normal|special) summoned\b.{0,100}", re.I)),
    ("requires_summon_event", re.compile(
        r"\b(?:if|when|whenever)\b.{0,140}\b(?:is|are) (?:normal or special |normal |special )?summoned\b.{0,100}", re.I
    )),
    ("requires_card_summon", re.compile(
        r"\b(?:if|when) this card is (?:normal or special |normal |special )?summoned\b.{0,100}", re.I
    )),
    ("requires_turn_or_phase", re.compile(r"\b(?:during|at the start of) (?:your|your opponent's) (?:turn|main phase|battle phase)\b", re.I)),
    ("requires_archetype_or_card", re.compile(r"\bif you control a[n]?\b.{0,100}\b(?:monster|card)\b", re.I)),
)
COST_PATTERNS = (
    ("discard", re.compile(r"\bdiscard\s+(?:(?:1|one|a)\s+)?cards?\b.{0,70}", re.I)),
    ("pay_lp", re.compile(r"\bpay\s+(?:(?:up to|half of)\s+)?(?:\d[\d,]*|half your)\s+lp\b", re.I)),
    ("tribute", re.compile(r"\btribute\s+(?:this card|1|one|a)\b.{0,70}", re.I)),
    ("banish_as_cost", re.compile(r"\bbanish\s+(?:this card|1|one|a|\d+)\b.{0,70}", re.I)),
    ("send_as_cost", re.compile(r"\bsend\s+(?:this card|1|one|a)\s+to the gy\b.{0,70}", re.I)),
    ("detach", re.compile(r"\bdetach\s+(?:1|one|\d+)\s+material\b.{0,70}", re.I)),
)
EXTERNAL_DEPENDENCY_PATTERNS = (
    ("requires_field_presence", re.compile(r"\b(?:if|while) you control\b", re.I)),
    ("requires_graveyard_resource", re.compile(r"\b(?:if you have|if there is)\b.{0,80}\b(?:gy|graveyard)\b", re.I)),
    ("requires_opponent_action", re.compile(r"\bif your opponent\b", re.I)),
    ("requires_prior_summon", re.compile(r"\bif you have (?:normal|special) summoned\b", re.I)),
    ("requires_summon_event", re.compile(r"\b(?:if|when|whenever)\b.{0,140}\b(?:is|are) (?:normal or special |normal |special )?summoned\b", re.I)),
    ("requires_turn_or_phase", re.compile(r"\b(?:during|at the start of) (?:your|your opponent's) (?:turn|main phase|battle phase)\b", re.I)),
)


def _matched_evidence(text, patterns):
    found = []
    for name, pattern in patterns:
        for match in pattern.finditer(text or ""):
            value = re.sub(r"\s+", " ", match.group(0)).strip(" .;")
            item = {"kind": name, "text": value[:220]}
            if item not in found:
                found.append(item)
    return found


def _role_matches(text):
    text = text or ""
    return {
        role: [re.sub(r"\s+", " ", match.group(0)).strip(" .;")[:220]
               for pattern in patterns for match in pattern.finditer(text)]
        for role, patterns in ROLE_PATTERNS.items()
        if any(pattern.search(text) for pattern in patterns)
    }


def _signals(effect_text):
    return list(_role_matches(effect_text))


def _activation_profile(text, roles, costs, conditions):
    if not roles:
        return "not_detected"
    # A textual action is not enough to prove a standalone starter. Any explicit
    # prerequisite or cost makes the activation conditional for this conservative pass.
    if conditions or costs:
        return "conditional"
    if "starter" in roles:
        return "autonomous_candidate"
    if "extender" in roles or "recovery" in roles:
        return "state_dependent_candidate"
    return "context_dependent"


def analyze_deck_roles(lines):
    """Return evidence-backed, conservative role clues for recognized Main Deck cards."""
    assessments = []
    role_counts = Counter()
    profile_counts = Counter()
    classified_ids = set()
    role_copy_counts = Counter()

    for line in lines:
        card = line.card
        if not card or line.section != "main":
            continue
        effect = card.description or ""
        matches = _role_matches(effect)
        roles = list(matches)
        if not roles:
            continue

        conditions = _matched_evidence(effect, CONDITION_PATTERNS)
        costs = _matched_evidence(effect, COST_PATTERNS)
        dependencies = _matched_evidence(effect, EXTERNAL_DEPENDENCY_PATTERNS)
        activation_profile = _activation_profile(effect, roles, costs, conditions)
        classified_ids.add(card.ygopro_id)
        for role in roles:
            role_counts[role] += line.quantity
            role_copy_counts[role] += line.quantity
        profile_counts[activation_profile] += line.quantity

        role_evidence = [
            {"role": role, "matches": matches[role]}
            for role in roles
        ]
        summary = (
            "Roles detectados: " + ", ".join(roles) + ". "
            f"Perfil de activación: {activation_profile}. "
            "La etiqueta describe señales del texto, no garantiza que la carta pueda activarse en cualquier estado."
        )
        assessments.append({
            "title": card.name,
            "detail": summary,
            "evidence": [card_summary(card)],
            "roles": roles,
            "role_evidence": role_evidence,
            "activation_profile": activation_profile,
            "conditions": conditions,
            "possible_costs": costs,
            "dependencies": dependencies,
            "confidence": "text_signal_with_context",
        })

    return {
        "role_assessments": assessments[:40],
        "role_counts": dict(role_counts.most_common()),
        "activation_profile_counts": dict(profile_counts.most_common()),
        "classified_cards": len(classified_ids),
        "method": "effect_patterns_with_explicit_conditions_and_costs",
        "limitations": [
            "Las coincidencias de rol son indicios textuales; no validan timing, legalidad, ventanas de activación ni rulings.",
            "Autonomous candidate significa que no se detectó una condición/coste explícito en los patrones conocidos; no prueba que sea un starter real.",
            "Los costes y dependencias se extraen con patrones conservadores y pueden omitir redacciones no contempladas.",
            "Las condiciones incluyen eventos de invocación y ventanas de turno; aun así, el motor no interpreta por completo el texto ni sus rulings.",
            "La función interaction solo se asigna ante negaciones o eliminación claramente dirigida al campo del oponente.", 
            "Una misma carta puede cumplir varios roles y cada conteo se suma por copias; los totales de roles no son excluyentes.",
        ],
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
        elif action == "summons" and re.search(r"\bfrom your extra deck\b", action_text, re.I):
            transfer = "extra_deck_to_field"
        elif action == "sends_to_gy":
            transfer = "to_gy"
        else:
            continue
        if transfer not in transfers:
            transfers.append(transfer)
    return transfers

def _archetype_reference_is_action_target(clause, reference_start, action_name, action_match):
    """Accept archetype mentions only when they occupy the action's target slot.

    This rejects material/condition mentions such as
    'Special Summon this card ... using 3 "Archetype" monsters'.
    """
    action = action_name.casefold()
    prefix = clause[action_match.start():reference_start].rstrip(" \"'")
    modifiers = (
        r"(?:level\s+\d+(?:\s+or\s+(?:lower|higher))?|"
        r"DARK|DIVINE|EARTH|FIRE|LIGHT|WATER|WIND|"
        r"Aqua|Beast(?:-Warrior)?|Cyberse|Dinosaur|Dragon|Fairy|Fiend|"
        r"Fish|Insect|Machine|Plant|Psychic|Pyro|Reptile|Rock|"
        r"Sea\s+Serpent|Spellcaster|Thunder|Warrior|Winged\s+Beast|Wyrm|Zombie)"
    )
    count = r"(?:(?:up to)\s+)?(?:(?:\d+|one|a|an)\s*)?"
    suffix = rf"(?:\s+{modifiers})*"
    patterns = {
        "searches": rf"^add\s+{count}{suffix}$",
        "recovers": rf"^(?:add|return)\s+{count}{suffix}$",
        "summons": rf"^(?:special|normal) summon\s+{count}{suffix}$",
        "sends_to_gy": rf"^send\s+{count}{suffix}$",
    }
    pattern = patterns.get(action)
    return bool(pattern and re.match(pattern, prefix, re.I))


ARCHETYPE_SELECTOR_ATTRIBUTES = {"DARK", "DIVINE", "EARTH", "FIRE", "LIGHT", "WATER", "WIND"}
ARCHETYPE_SELECTOR_RACES = {
    "Aqua", "Beast", "Beast-Warrior", "Cyberse", "Dinosaur", "Divine-Beast",
    "Dragon", "Fairy", "Fiend", "Fish", "Insect", "Machine", "Plant",
    "Psychic", "Pyro", "Reptile", "Rock", "Sea Serpent", "Spellcaster",
    "Thunder", "Warrior", "Winged Beast", "Wyrm", "Zombie",
}


def _validate_archetype_selector(action_text, target, required_category):
    """Validate common explicit selector filters against card metadata."""
    text = action_text or ""
    validated = []
    unresolved = []

    category = (getattr(target, "category", "") or "").casefold()
    card_type = (getattr(target, "card_type", "") or "").casefold()
    if required_category not in {category, card_type} and required_category not in card_type:
        return False, validated, unresolved, ["category_mismatch"]
    validated.append("category")

    levels = re.findall(r"\blevel\s+(\d+)(?:\s+or\s+(lower|higher))?", text, re.I)
    for raw_level, comparator in levels:
        target_level = getattr(target, "level", None)
        if target_level is None:
            return False, validated, unresolved, ["level_metadata_missing"]
        value = int(raw_level)
        comparator = (comparator or "").casefold()
        if (comparator == "lower" and target_level > value
                or comparator == "higher" and target_level < value
                or not comparator and target_level != value):
            return False, validated, unresolved, [f"level_{comparator or 'exact'}_mismatch"]
        validated.append("level")

    attributes = {
        value for value in ARCHETYPE_SELECTOR_ATTRIBUTES
        if re.search(r"\b" + value + r"\b", text, re.I)
    }
    if attributes:
        target_attribute = (getattr(target, "attribute", "") or "").upper()
        if not target_attribute:
            return False, validated, unresolved, ["attribute_metadata_missing"]
        if target_attribute not in attributes:
            return False, validated, unresolved, ["attribute_mismatch"]
        validated.append("attribute")

    races = [
        race for race in ARCHETYPE_SELECTOR_RACES
        if re.search(r"\b" + re.escape(race) + r"\s+monster\b", text, re.I)
    ]
    if races:
        target_race = (getattr(target, "race", "") or "").casefold()
        if not target_race:
            return False, validated, unresolved, ["race_metadata_missing"]
        if target_race not in {race.casefold() for race in races}:
            return False, validated, unresolved, ["race_mismatch"]
        validated.append("race")

    if re.search(r"\b(?:or less|or more|at least|at most)\b", text, re.I) and not levels:
        unresolved.append("numeric_stat_or_level_filter")
    if re.search(r"\b(?:face-up|face-down|in your hand|in your graveyard|in your gy)\b", text, re.I):
        unresolved.append("zone_or_position_filter")
    return True, validated, unresolved, []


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
                "reference_kind": "card_name",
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

    # Broader, lower-confidence links: an effect may refer to an archetype
    # rather than naming a specific card. Keep these explicitly labeled so they
    # cannot be confused with literal card-name references.
    for source in targets:
        effect = source.description or ""
        if not effect:
            continue
        target_archetypes = sorted(
            {target.archetype.strip() for target in targets
             if target.ygopro_id != source.ygopro_id and getattr(target, "archetype", "")
             and target.archetype.strip()},
            key=len,
            reverse=True,
        )
        for archetype in target_archetypes:
            pattern = re.compile(
                r"(?<![A-Za-z0-9])" + re.escape(archetype) + r"(?![A-Za-z0-9])",
                re.I,
            )
            for match in pattern.finditer(effect):
                clause, reference_start = _effect_clause_for_reference(effect, match)
                action_matches = [
                    (name, action_match)
                    for name, action_match in _relationship_action_matches(clause, reference_start)
                    if _archetype_reference_is_action_target(clause, reference_start, name, action_match)
                ]
                if not action_matches:
                    continue
                relation_types = list(dict.fromkeys(name for name, _ in action_matches))
                zone_transfers = _relationship_zone_transfers(clause, reference_start)
                action_text = action_matches[0][1].group(0)
                required_category = next(
                    (category for category in ("monster", "spell", "trap")
                     if re.search(r"\b" + category + r"\b", action_text, re.I)),
                    None,
                )
                # Without an explicit card category, archetype metadata alone is
                # insufficient to decide whether a card belongs to the selector.
                if not required_category:
                    continue
                for target in targets:
                    if target.ygopro_id == source.ygopro_id:
                        continue
                    if (getattr(target, "archetype", "") or "").strip().casefold() != archetype.casefold():
                        continue
                    matches_selector, validated_filters, unresolved_filters, _ = (
                        _validate_archetype_selector(action_text, target, required_category)
                    )
                    if not matches_selector:
                        continue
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
                        "reference_kind": "archetype",
                        "confidence": "archetype_action_reference",
                        "selector_validation": {
                            "validated_filters": validated_filters,
                            "unresolved_filters": unresolved_filters,
                            "status": "partially_validated" if unresolved_filters else "validated_known_filters",
                        },
                        "validation": (
                            f"El efecto menciona el arquetipo {archetype} dentro de una acción compatible. "
                            f"Filtros comprobados: {', '.join(validated_filters) if validated_filters else 'solo categoría/arquetipo'}. "
                            + (f"Filtros aún no interpretados: {', '.join(unresolved_filters)}. " if unresolved_filters else "")
                            + "La relación sigue siendo una candidata textual; no confirma zona, coste, timing ni legalidad completa."
                        ),
                    })

    return {
        "relationships": relationships[:100],
        "relationship_count": len(relationships),
        "method": "card_name_and_archetype_action_references",
        "limitations": [
            "Detecta nombres literales del Main y Extra Deck y exige que el nombre quede dentro del fragmento textual de la acción.",
            "Separa alternativas indicadas con viñetas y segmentos delimitados por puntuación para evitar mezclar acciones distintas.",
            "Las relaciones por arquetipo solo se infieren cuando la mención ocupa el objeto de una acción y declara categoría (monster/spell/trap); menciones como materiales o costes se excluyen.",
            "Las relaciones por arquetipo validan categoría y, cuando aparecen explícitos, nivel, atributo y raza; filtros de zona, posición, estadísticas, cantidad y condiciones aún pueden quedar sin resolver.",
        ],
    }




def _candidate_step_requirements(evidence, actions):
    """Extract textual hints without asserting game-rule validity."""
    text = evidence or ""
    requirements = []
    windows = []
    for zone, pattern in (
        ("deck", r"from your deck"),
        ("hand", r"from your hand"),
        ("gy", r"from your (?:gy|graveyard)"),
        ("banishment", r"from your (?:banished zone|banishment)"),
        ("field", r"you control|on the field"),
    ):
        if re.search(pattern, text, re.I):
            requirements.append({"kind": "zone_reference", "value": zone, "evidence": text[:300]})

    for cost, pattern in (
        ("discard", r"discard(?:ing)?(?:\s+\d+|\s+1|\s+one)?\s+cards?"),
        ("tribute", r"tribute\s+(?:this card|1|one|a)"),
        ("banish", r"banish\s+(?:this card|1|one|a|cards?)"),
        ("pay_lp", r"pay\s+\d+\s+lp"),
        ("detach", r"detach\s+(?:\d+|1|one)\s+material"),
        ("send_to_gy_as_cost", r"send\s+(?:this card|1|one|a|it)\s+to the gy"),
    ):
        if re.search(pattern, text, re.I):
            requirements.append({"kind": "possible_cost", "value": cost, "evidence": text[:300]})

    if re.search(r"once per turn", text, re.I):
        requirements.append({"kind": "restriction", "value": "once_per_turn", "evidence": text[:300]})
    if re.search(r"you cannot special summon", text, re.I):
        requirements.append({"kind": "restriction", "value": "summon_restriction", "evidence": text[:300]})
    if re.search(r"if you control|while you control|if this card is", text, re.I):
        requirements.append({"kind": "condition", "value": "field_condition", "evidence": text[:300]})
    if re.search(r"target\s+1|choose 1", text, re.I):
        requirements.append({"kind": "targeting_or_selection", "value": "target_or_choose", "evidence": text[:300]})

    window_map = {
        "searches": ("search_or_add", "La búsqueda o adición puede ser un punto de interacción; depende del efecto y del timing."),
        "summons": ("summon", "La invocación puede abrir una ventana de respuesta; no se determina aquí si es negable."),
        "recovers": ("graveyard_recovery", "La recuperación desde el Cementerio puede ser interrumpible según el efecto y el timing."),
        "returns": ("return_or_bounce", "El retorno puede ser un punto de interacción; depende del efecto concreto."),
    }
    for action in actions:
        if action in window_map:
            code, note = window_map[action]
            windows.append({"kind": code, "note": note})
    return {
        "requirements": requirements,
        "potential_interruption_windows": windows,
        "assessment": "textual_hints_only",
    }


RESOURCE_SIGNAL_PATTERNS = (
    # Resource providers: the effect explicitly creates or moves a resource
    # into a zone another effect may consume.
    ("provides_gy_card", "graveyard_card", "deck_to_gy",
     re.compile(r"\bsend\b.{0,100}\bfrom your deck to (?:the )?(?:gy|graveyard)\b", re.I)),
    ("provides_gy_card", "graveyard_card", "hand_to_gy",
     re.compile(r"\bsend\b.{0,100}\bfrom your hand to (?:the )?(?:gy|graveyard)\b", re.I)),
    ("provides_hand_card", "hand_card", "gy_to_hand",
     re.compile(r"\b(?:add|return)\b.{0,120}\bfrom your (?:gy|graveyard) to (?:your )?hand\b", re.I)),
    ("provides_hand_card", "hand_card", "deck_to_hand",
     re.compile(r"\badd\b.{0,120}\bfrom your deck to your hand\b", re.I)),
    ("provides_field_body", "monster_on_field", "gy_to_field",
     re.compile(r"\bspecial summon\b.{0,120}\bfrom your (?:gy|graveyard)\b", re.I)),
    ("provides_field_body", "monster_on_field", "hand_to_field",
     re.compile(r"\bspecial summon\b.{0,120}\bfrom your hand\b", re.I)),
    # Resource consumers: costs/requirements that explicitly use cards in a zone.
    ("consumes_hand_card", "hand_card", "discard_from_hand",
     re.compile(r"\bdiscard\s+(?:(?:1|one|a|an)\s+)?(?:card|cards)\b", re.I)),
    ("consumes_hand_monster", "hand_monster", "reveal_from_hand",
     re.compile(r"\breveal\s+(?:1|one|a|an)\s+(?:other\s+)?monster\s+in your hand\b", re.I)),
    ("consumes_gy_card", "graveyard_card", "banish_from_gy",
     re.compile(r"\bbanish\b.{0,100}\bfrom your (?:gy|graveyard)\b", re.I)),
    ("consumes_gy_card", "graveyard_card", "target_from_gy",
     re.compile(r"\btarget\b.{0,100}\bin your (?:gy|graveyard)\b", re.I)),
    ("consumes_field_monster", "monster_on_field", "tribute_field_monster",
     re.compile(r"\btribute\b.{0,100}\bmonster you control\b", re.I)),
    ("consumes_field_monster", "monster_on_field", "send_field_monster_to_gy",
     re.compile(r"\bsend\b.{0,100}\bmonster you control\b.{0,80}\bto (?:the )?(?:gy|graveyard)\b", re.I)),
)


def _apply_resource_selector_filters(selector, text, resolved_card=None):
    """Attach only explicit selector metadata or metadata from a resolved card."""
    selector["attribute"] = (
        (getattr(resolved_card, "attribute", "") or "").upper() or None
        if resolved_card else None
    )
    selector["race"] = (
        getattr(resolved_card, "race", "") or None
        if resolved_card else None
    )
    selector["level"] = getattr(resolved_card, "level", None) if resolved_card else None

    if not resolved_card:
        attributes = [
            value for value in ARCHETYPE_SELECTOR_ATTRIBUTES
            if re.search(r"\b" + value + r"\b", text or "", re.I)
        ]
        races = [
            value for value in ARCHETYPE_SELECTOR_RACES
            if re.search(r"\b" + re.escape(value) + r"\b.{0,50}\bmonster\b", text or "", re.I)
        ]
        level_match = re.search(r"\blevel\s+(\d+)(?:\s+or\s+(lower|higher))?\b", text or "", re.I)
        selector["attribute"] = attributes[0] if len(attributes) == 1 else None
        selector["race"] = races[0] if len(races) == 1 else None
        if level_match:
            level = int(level_match.group(1))
            comparator = (level_match.group(2) or "").casefold()
            selector["level"] = {
                "max": level if comparator == "lower" else None,
                "min": level if comparator == "higher" else None,
                "exact": level if not comparator else None,
            }


def _resource_selector(evidence, card, cards_by_name, role):
    """Describe the actual card(s) moved, separately from the zone movement."""
    text = evidence or ""
    selector = {
        "scope": "external_resource",
        "card_name": None,
        "archetype": None,
        "category": None,
        "resolved_card": None,
        "certainty": "unknown",
    }
    if role == "consumer" and re.search(r"\bthis card\b", text, re.I):
        selector.update({
            "scope": "self_only",
            "card_name": card.name,
            "archetype": getattr(card, "archetype", "") or None,
            "category": getattr(card, "category", "") or None,
            "resolved_card": card_summary(card),
            "certainty": "resolved_self",
        })
        _apply_resource_selector_filters(selector, text, card)
        return selector

    quoted = re.search(r"""["“]([^"”]+)["”]""", text)
    if quoted:
        value = quoted.group(1).strip()
        normalized = value.casefold()
        selector["archetype"] = value
        selector["certainty"] = "explicit_archetype"
        resolved = cards_by_name.get(normalized)
        if resolved:
            selector.update({
                "card_name": resolved.name,
                "archetype": getattr(resolved, "archetype", "") or None,
                "category": getattr(resolved, "category", "") or None,
                "resolved_card": card_summary(resolved),
                "certainty": "resolved_named_card",
            })
            _apply_resource_selector_filters(selector, text, resolved)
        else:
            # Quoted names that do not resolve to a card in the current build
            # are treated as archetype/card selectors, never as a known card.
            selector["category"] = (
                "monster" if re.search(r"\bmonster\b", text, re.I)
                else "spell" if re.search(r"\bspell\b", text, re.I)
                else "trap" if re.search(r"\btrap\b", text, re.I)
                else None
            )
            _apply_resource_selector_filters(selector, text)
        return selector

    # "Send this card" is a known resource: the card carrying the effect.
    if re.search(r"\bthis card\b", text, re.I) and role == "provider":
        selector.update({
            "card_name": card.name,
            "archetype": getattr(card, "archetype", "") or None,
            "category": getattr(card, "category", "") or None,
            "resolved_card": card_summary(card),
            "certainty": "resolved_self",
        })
        _apply_resource_selector_filters(selector, text, card)
        return selector

    if re.search(r"\bmonster\b", text, re.I):
        selector["category"] = "monster"
        selector["certainty"] = "category_only"
    elif re.search(r"\bspell\b", text, re.I):
        selector["category"] = "spell"
        selector["certainty"] = "category_only"
    elif re.search(r"\btrap\b", text, re.I):
        selector["category"] = "trap"
        selector["certainty"] = "category_only"
    _apply_resource_selector_filters(selector, text)
    return selector


def _resource_subject_is_eligible(provider_selector, consumer_selector):
    """Return eligible / ineligible / unverified from explicit selector evidence."""
    if consumer_selector.get("scope") == "self_only":
        return "ineligible", ["consumer_uses_its_own_card"]
    required_archetype = consumer_selector.get("archetype")
    provided_archetype = provider_selector.get("archetype")
    if required_archetype:
        if not provided_archetype:
            if provider_selector.get("certainty") in {"resolved_self", "resolved_named_card"}:
                return "ineligible", ["provider_card_not_in_required_archetype"]
            return "unverified", ["provider_archetype_unknown"]
        if provided_archetype.casefold() != required_archetype.casefold():
            return "ineligible", ["archetype_mismatch"]
    required_category = consumer_selector.get("category")
    provided_category = provider_selector.get("category")
    if required_category:
        if not provided_category:
            return "unverified", ["provider_category_unknown"]
        if provided_category.casefold() != required_category.casefold():
            return "ineligible", ["category_mismatch"]
    required_attribute = consumer_selector.get("attribute")
    if required_attribute:
        provided_attribute = provider_selector.get("attribute")
        if not provided_attribute:
            return "unverified", ["provider_attribute_unknown"]
        if provided_attribute.upper() != required_attribute.upper():
            return "ineligible", ["attribute_mismatch"]
    required_race = consumer_selector.get("race")
    if required_race:
        provided_race = provider_selector.get("race")
        if not provided_race:
            return "unverified", ["provider_race_unknown"]
        if provided_race.casefold() != required_race.casefold():
            return "ineligible", ["race_mismatch"]
    required_level = consumer_selector.get("level")
    if isinstance(required_level, dict):
        provided_level = provider_selector.get("level")
        if provided_level is None:
            return "unverified", ["provider_level_unknown"]
        if isinstance(provided_level, dict):
            # A provider-side filter is not the actual Level of a resolved card.
            # Only identical explicit ranges are accepted in this conservative pass.
            if provided_level != required_level:
                return "unverified", ["provider_level_filter_not_equivalent"]
        elif (required_level.get("exact") is not None and provided_level != required_level["exact"]
                or required_level.get("max") is not None and provided_level > required_level["max"]
                or required_level.get("min") is not None and provided_level < required_level["min"]):
            return "ineligible", ["level_mismatch"]
    if provider_selector.get("certainty") == "unknown" and (
        required_archetype or required_category or required_attribute or required_race or required_level
    ):
        return "unverified", ["provider_resource_subject_unknown"]
    return "eligible", ["all_detected_selector_filters_match"]


def analyze_resource_profiles(lines):
    """Extract resource movement and the identity/filter of the moved card."""
    active = [
        line for line in lines
        if line.card and line.section in {"main", "extra"}
    ]
    cards_by_name = {line.card.name.casefold(): line.card for line in active}
    profiles = []
    resource_counts = Counter()
    seen_cards = set()
    for line in active:
        card = line.card
        effect = card.description or ""
        signals = []
        for kind, resource, operation, pattern in RESOURCE_SIGNAL_PATTERNS:
            for match in pattern.finditer(effect):
                evidence = re.sub(r"\s+", " ", match.group(0)).strip(" .;")[:240]
                role = "provider" if kind.startswith("provides_") else "consumer"
                item = {
                    "kind": kind,
                    "resource": resource,
                    "operation": operation,
                    "evidence": evidence,
                    "subject": _resource_selector(evidence, card, cards_by_name, role),
                }
                if item not in signals:
                    signals.append(item)
        if not signals:
            continue
        seen_cards.add(card.ygopro_id)
        for signal in signals:
            resource_counts[f"{signal['kind']}:{signal['resource']}"] += line.quantity
        profiles.append({
            "card": card_summary(card),
            "section": line.section,
            "quantity": line.quantity,
            "signals": signals,
            "assessment": "explicit_resource_text_with_subject_selector",
        })

    return {
        "profiles": profiles[:100],
        "profile_count": len(profiles),
        "classified_cards": len(seen_cards),
        "resource_counts": dict(resource_counts.most_common()),
        "method": "explicit_zone_resource_patterns_with_subject_validation_v2",
        "status": "resource_signals_found" if profiles else "no_supported_resource_signals",
        "limitations": [
            "Los movimientos de zona y la identidad/filtros del recurso se extraen por separado.",
            "Los selectores no cubiertos por patrones quedan como desconocidos; no se presumen elegibles.",
            "La coincidencia de recurso no demuestra disponibilidad simultánea, timing, costes ni legalidad.",
            "No se interpretan por completo efectos opcionales, restricciones, OPT/HOPT ni rulings.",
        ],
    }



RESOURCE_COMPATIBILITY = {
    "graveyard_card": {"graveyard_card"},
    "hand_card": {"hand_card"},
    "hand_monster": {"hand_monster"},
    "monster_on_field": {"monster_on_field"},
}



SUMMON_LOCK_PATTERN = re.compile(
    r"\byou cannot special summon\b.{0,180}",
    re.I,
)


def analyze_interference_candidates(lines, engine_analysis):
    """Flag only explicit broad Special Summon locks that may affect another package."""
    package_map = engine_analysis.get("_card_engine_map", {})
    active = [line for line in lines if line.card and line.section in {"main", "extra"}]
    restrictions = []
    summon_cards = [
        line for line in active
        if re.search(r"\b(?:special summon|cannot be special summoned)\b", line.card.description or "", re.I)
        or line.section == "extra"
    ]
    for source_line in active:
        source = source_line.card
        source_package = package_map.get(source.ygopro_id)
        if not source_package:
            continue
        for match in SUMMON_LOCK_PATTERN.finditer(source.description or ""):
            evidence = re.sub(r"\s+", " ", match.group(0)).strip(" .;")[:240]
            # An explicit exception may permit exactly the other package. Do not
            # guess its scope; leave such clauses unclassified until parsed.
            if re.search(r"\bexcept\b", evidence, re.I):
                continue
            for target_line in summon_cards:
                target = target_line.card
                target_package = package_map.get(target.ygopro_id)
                if target.ygopro_id == source.ygopro_id or not target_package or target_package == source_package:
                    continue
                restrictions.append({
                    "relation_type": "possible_summon_restriction_interference",
                    "classification": "interference_candidate",
                    "source_package": source_package,
                    "target_package": target_package,
                    "restricting_card": card_summary(source),
                    "potentially_affected_card": card_summary(target),
                    "restriction_evidence": evidence,
                    "affected_card_evidence": (target.description or "")[:240],
                    "confidence": "explicit_broad_summon_lock_candidate",
                    "assessment": "potential_conflict_requires_effect_timing_and_scope_validation",
                })
                if len(restrictions) >= 100:
                    return restrictions
    return restrictions


def _assess_resource_availability(lines, provider_signal, consumer_signal):
    """Check whether the provider's selected resource exists in its source zone.

    This is a deck-composition check only. It does not assume an effect can be
    activated or that the required game state has been reached.
    """
    operation = provider_signal.get("operation")
    source_zone = {
        "deck_to_hand": "deck", "deck_to_gy": "deck",
        "hand_to_gy": "hand", "hand_to_field": "hand",
        "gy_to_hand": "gy", "gy_to_field": "gy",
    }.get(operation)
    if source_zone is None:
        return {"status": "unresolved", "source_zone": None, "eligible_card_count": None,
                "eligible_cards": [], "detail": "El movimiento de origen no está cubierto."}

    selector = provider_signal.get("subject") or {}
    evidence = provider_signal.get("evidence") or ""
    # ATK/DEF filters are not represented in the current card selector model.
    # Never report a deck target as eligible when such a filter was not checked.
    if re.search(r"\b\d[\d,]*\s+(?:or less|or more|or lower|or higher)\s+(?:atk|def)\b", evidence, re.I):
        return {"status": "unverified_selector", "source_zone": source_zone,
                "eligible_card_count": None, "eligible_cards": [],
                "detail": "El efecto incluye un filtro ATK/DEF que todavía no se valida contra los datos de las cartas."}
    if selector.get("certainty") == "unknown":
        return {"status": "unverified_selector", "source_zone": source_zone,
                "eligible_card_count": None, "eligible_cards": [],
                "detail": "No se reconoce la identidad ni los filtros del recurso que el proveedor movería."}

    candidates = []
    for line in lines:
        if not line.card or line.section not in {"main", "extra"}:
            continue
        if source_zone in {"deck", "hand"} and line.section != "main":
            continue
        card = line.card
        if selector.get("scope") == "self_only" or selector.get("certainty") in {"resolved_self", "resolved_named_card"}:
            resolved = selector.get("resolved_card") or {}
            if resolved.get("ygopro_id") and card.ygopro_id != resolved["ygopro_id"]:
                continue
            if not resolved.get("ygopro_id") and card.name.casefold() != (selector.get("card_name") or "").casefold():
                continue
        archetype = selector.get("archetype")
        if archetype and (getattr(card, "archetype", "") or "").casefold() != archetype.casefold():
            continue
        category = selector.get("category")
        card_category = (getattr(card, "category", "") or getattr(card, "card_type", "") or "").casefold()
        if category and category.casefold() not in card_category:
            continue
        attribute = selector.get("attribute")
        if attribute and (getattr(card, "attribute", "") or "").casefold() != attribute.casefold():
            continue
        race = selector.get("race")
        if race and (getattr(card, "race", "") or "").casefold() != race.casefold():
            continue
        level = selector.get("level")
        card_level = getattr(card, "level", None)
        if isinstance(level, dict):
            if card_level is None:
                continue
            if (level.get("exact") is not None and card_level != level["exact"]
                    or level.get("max") is not None and card_level > level["max"]
                    or level.get("min") is not None and card_level < level["min"]):
                continue
        candidates.append({"card": card_summary(card), "quantity": line.quantity})

    count = sum(item["quantity"] for item in candidates)
    if count <= 0:
        return {"status": "no_matching_card_in_source_zone", "source_zone": source_zone,
                "eligible_card_count": 0, "eligible_cards": [],
                "detail": "La lista no contiene una carta que coincida con el selector en la zona de origen."}
    if source_zone == "deck":
        status, detail = "target_present_in_deck", "Hay objetivos elegibles en el Main Deck; no se valida la activación ni el resto de condiciones."
    elif source_zone == "hand":
        status, detail = "requires_starting_hand", "El recurso debe estar en la mano al resolver; su presencia en el deck no lo garantiza."
    else:
        status, detail = "requires_prior_graveyard_setup", "El recurso debe llegar al Cementerio antes de resolver el efecto."
    return {"status": status, "source_zone": source_zone, "eligible_card_count": count,
            "eligible_cards": candidates[:10], "detail": detail}


def _selector_has_specific_subject(selector):
    """Whether the effect identifies a resource beyond an unrestricted card in a zone."""
    selector = selector or {}
    return any((
        selector.get("card_name"),
        selector.get("archetype"),
        selector.get("category"),
        selector.get("attribute"),
        selector.get("race"),
        selector.get("level") is not None,
    ))


def analyze_functional_synergy(lines, engine_analysis, resource_analysis, structural_analysis=None):
    """Connect explicit resource providers and consumers across deck packages.

    Broad zone matches are retained as generic resource candidates. Only links
    whose provider and consumer both identify a meaningful resource selector
    are promoted to functional support.
    """
    package_map = engine_analysis.get("_card_engine_map", {})
    profiles = resource_analysis.get("profiles", [])
    providers = []
    consumers = []
    for profile in profiles:
        card_id = profile["card"]["ygopro_id"]
        package = package_map.get(card_id, "Soporte genérico")
        for signal in profile["signals"]:
            record = {
                "card": profile["card"],
                "package": package,
                "quantity": profile["quantity"],
                "signal": signal,
            }
            if signal["kind"].startswith("provides_"):
                providers.append(record)
            elif signal["kind"].startswith("consumes_"):
                consumers.append(record)

    relations = []
    eligibility_reviews = []
    generic_resource_matches = []
    seen_generic = set()
    seen = set()
    for consumer in consumers:
        expected = consumer["signal"]["resource"]
        for provider in providers:
            provided = provider["signal"]["resource"]
            if expected not in RESOURCE_COMPATIBILITY or provided not in RESOURCE_COMPATIBILITY[expected]:
                continue
            consumer_id = consumer["card"]["ygopro_id"]
            provider_id = provider["card"]["ygopro_id"]
            if consumer_id == provider_id or consumer["package"] == provider["package"]:
                continue
            eligibility, eligibility_evidence = _resource_subject_is_eligible(
                provider["signal"].get("subject", {}),
                consumer["signal"].get("subject", {}),
            )
            review = {
                "provider_card": provider["card"],
                "consumer_card": consumer["card"],
                "provider_package": provider["package"],
                "consumer_package": consumer["package"],
                "resource": expected,
                "eligibility": eligibility,
                "evidence": eligibility_evidence,
                "provider_subject": provider["signal"].get("subject", {}),
                "consumer_subject": consumer["signal"].get("subject", {}),
            }
            if eligibility != "eligible":
                eligibility_reviews.append(review)
                continue
            if not (
                _selector_has_specific_subject(provider["signal"].get("subject", {}))
                and _selector_has_specific_subject(consumer["signal"].get("subject", {}))
            ):
                generic_key = (provider_id, consumer_id, expected, provider["package"], consumer["package"])
                if generic_key in seen_generic:
                    continue
                seen_generic.add(generic_key)
                generic_resource_matches.append({
                    **review,
                    "classification": "generic_resource_match",
                    "provider_operation": provider["signal"]["operation"],
                    "consumer_operation": consumer["signal"]["operation"],
                    "provider_evidence": provider["signal"]["evidence"],
                    "consumer_evidence": consumer["signal"]["evidence"],
                    "resource_availability": _assess_resource_availability(
                        lines, provider["signal"], consumer["signal"]
                    ),
                    "assessment": (
                        "Coincide la zona/recurso, pero al menos un efecto no identifica "
                        "un selector suficientemente específico. Se conserva como pista, "
                        "no como apoyo funcional."
                    ),
                })
                continue
            key = (provider_id, consumer_id, expected, provider["package"], consumer["package"])
            if key in seen:
                continue
            seen.add(key)
            relations.append({
                "relation_type": "functional_support_candidate",
                "classification": "support",
                "source_package": provider["package"],
                "target_package": consumer["package"],
                "provider_card": provider["card"],
                "consumer_card": consumer["card"],
                "resource": expected,
                "provider_operation": provider["signal"]["operation"],
                "consumer_operation": consumer["signal"]["operation"],
                "provider_evidence": provider["signal"]["evidence"],
                "consumer_evidence": consumer["signal"]["evidence"],
                "provider_subject": provider["signal"].get("subject", {}),
                "consumer_subject": consumer["signal"].get("subject", {}),
                "eligibility_status": "eligible_for_detected_filters",
                "eligibility_evidence": eligibility_evidence,
                "resource_availability": _assess_resource_availability(
                    lines, provider["signal"], consumer["signal"]
                ),
                "provider_quantity": provider["quantity"],
                "consumer_quantity": consumer["quantity"],
                "confidence": "explicit_resource_and_subject_filter_match",
                "assessment": "candidate_support_not_execution_proof",
                "limitations": [
                    "La elegibilidad solo cubre los filtros textuales reconocidos.",
                    "No se ha comprobado disponibilidad simultánea, timing, costes, cantidades ni OPT/HOPT.",
                ],
            })

    # Explicit structural requirements (currently Attribute hand reveals) are
    # represented as dependencies, not generic resource matches.
    for match in (structural_analysis or {}).get("matches", []):
        relations.append({
            "relation_type": "structural_dependency_candidate",
            "classification": "dependency",
            "source_package": match["supporting_package"],
            "target_package": match["source_package"],
            "provider_card": match["supporting_card"],
            "consumer_card": match["source_card"],
            "resource": "hand_monster_attribute",
            "provider_operation": "can_satisfy_reveal_filter",
            "consumer_operation": match["requirement"],
            "provider_evidence": f"Attribute {match['matching_attribute']}",
            "consumer_evidence": match["evidence"],
            "provider_quantity": match["copy_count"],
            "consumer_quantity": 1,
            "confidence": match["confidence"],
            "assessment": "structural_dependency_candidate_not_activation_proof",
            "limitations": [
                "La carta proveedora debe estar en la mano cuando se active el efecto.",
                "No se ha comprobado que la carta fuente pueda activar el efecto en el estado real del juego.",
            ],
        })

    # Complementarity requires reciprocal, selector-specific support across
    # at least two distinct resource classes. One generic resource loop is not enough.
    reciprocal_resources = {}
    for item in relations:
        if item["classification"] != "support":
            continue
        pair = tuple(sorted((item["source_package"], item["target_package"])))
        reciprocal_resources.setdefault(pair, set()).add(item["resource"])
    reciprocal_pairs = {
        pair for pair, resources in reciprocal_resources.items()
        if len(resources) >= 2
        and any(
            item["source_package"] == pair[0] and item["target_package"] == pair[1]
            for item in relations
        )
        and any(
            item["source_package"] == pair[1] and item["target_package"] == pair[0]
            for item in relations
        )
    }
    for item in relations:
        pair = tuple(sorted((item["source_package"], item["target_package"])))
        if item["classification"] == "support" and pair in reciprocal_pairs:
            item["classification"] = "complementarity_candidate"
            item["relation_type"] = "reciprocal_functional_support_candidate"

    interference = analyze_interference_candidates(lines, engine_analysis)

    package_pairs = {
        package["name"]: package["name"]
        for package in engine_analysis.get("package_candidates", [])
    }
    pair_classifications = {}
    for item in relations:
        pair = tuple(sorted((item["source_package"], item["target_package"])))
        pair_classifications.setdefault(pair, set()).add(item["classification"])
    for item in interference:
        pair = tuple(sorted((item["source_package"], item["target_package"])))
        pair_classifications.setdefault(pair, set()).add("interference_candidate")

    pair_assessments = []
    pair_names = sorted(package_pairs)
    for index, first in enumerate(pair_names):
        for second in pair_names[index + 1:]:
            pair = tuple(sorted((first, second)))
            classifications = sorted(pair_classifications.get(pair, set()))
            if "interference_candidate" in classifications:
                status = "interference_candidate"
            elif "complementarity_candidate" in classifications:
                status = "complementarity_candidate"
            elif "dependency" in classifications:
                status = "dependency_candidate"
            elif "support" in classifications:
                status = "support_candidate"
            else:
                status = "not_assessed"
            pair_assessments.append({
                "package_a": first,
                "package_b": second,
                "classification": status,
                "observed_relation_types": classifications,
                "assessment": (
                    "Se observaron señales de " + ", ".join(classifications) + "."
                    if classifications else
                    "No se encontró una relación cubierta por los patrones actuales; no equivale a incompatibilidad."
                ),
            })

    classification_counts = Counter(item["classification"] for item in relations)
    classification_counts.update(item["classification"] for item in interference)
    return {
        "relations": relations[:200],
        "interference_candidates": interference,
        "eligibility_reviews": eligibility_reviews[:200],
        "eligibility_review_count": len(eligibility_reviews),
        "generic_resource_matches": generic_resource_matches[:200],
        "generic_resource_match_count": len(generic_resource_matches),
        "ineligible_resource_match_count": sum(1 for item in eligibility_reviews if item["eligibility"] == "ineligible"),
        "unverified_resource_match_count": sum(1 for item in eligibility_reviews if item["eligibility"] == "unverified"),
        "relation_count": len(relations),
        "interference_candidate_count": len(interference),
        "classification_counts": dict(classification_counts),
        "package_assessments": pair_assessments[:100],
        "status": (
            "functional_relations_found" if relations or interference
            else "generic_resource_matches_only" if generic_resource_matches
            else "no_supported_functional_matches"
        ),
        "method": "cross_package_resource_and_subject_eligibility_v3",
        "limitations": [
            "Solo se clasifican como apoyo las coincidencias elegibles cuyos dos extremos identifican un recurso mediante filtros concretos.",
            "Las coincidencias de zona/recurso sin selector específico se conservan en generic_resource_matches y no cuentan como apoyo.",
            "Las coincidencias no elegibles o no verificables se registran en eligibility_reviews y no se presentan como apoyo funcional.",
            "Las relaciones son candidatos funcionales, no combos confirmados ni puntuaciones de sinergia.",
            "La dependencia se limita a requisitos de recursos reconocidos y filtros estructurales explícitos; no se infieren dependencias por compartir tipo, atributo, raza o arquetipo.",
            "La complementariedad exige apoyo recíproco mediante al menos dos clases de recursos distintas. La interferencia solo se marca ante restricciones amplias de Invocación Especial sin excepción reconocida; sigue siendo candidata.",
            "Los pares sin relación detectada quedan sin evaluar, nunca se etiquetan como incompatibles.",
        ],
    }



def annotate_combo_functional_evidence(combo_analysis, functional_analysis):
    """Attach resource evidence and expose two-card functional link candidates."""
    relations = functional_analysis.get("relations", [])
    for line in combo_analysis.get("lines", []):
        line_ids = {card.get("ygopro_id") for card in line.get("cards", [])}
        supporting = [
            relation for relation in relations
            if relation["provider_card"]["ygopro_id"] in line_ids
            and relation["consumer_card"]["ygopro_id"] in line_ids
        ]
        line["functional_support_evidence"] = supporting[:10]
        line["functional_support_status"] = (
            "both_cards_present_in_candidate_path" if supporting else "not_established"
        )
        if supporting:
            line["validation"] = (
                line.get("validation", "") +
                " La secuencia contiene ambos extremos de una relación funcional candidata; "
                "esto no demuestra que el recurso esté disponible al resolverla."
            )

    combo_analysis["generic_resource_candidates"] = [
        {
            "provider_card": item["provider_card"],
            "consumer_card": item["consumer_card"],
            "provider_package": item["provider_package"],
            "consumer_package": item["consumer_package"],
            "resource": item["resource"],
            "provider_evidence": item["provider_evidence"],
            "consumer_evidence": item["consumer_evidence"],
            "resource_availability": item.get("resource_availability"),
            "assessment": item["assessment"],
        }
        for item in functional_analysis.get("generic_resource_matches", [])[:100]
    ]
    combo_analysis["functional_link_candidates"] = [
        {
            "provider_card": relation["provider_card"],
            "consumer_card": relation["consumer_card"],
            "provider_package": relation["source_package"],
            "consumer_package": relation["target_package"],
            "resource": relation["resource"],
            "classification": relation["classification"],
            "provider_evidence": relation["provider_evidence"],
            "consumer_evidence": relation["consumer_evidence"],
            "confidence": relation["confidence"],
            "resource_availability": relation.get("resource_availability"),
            "assessment": "two_card_resource_link_candidate_not_executable_combo",
        }
        for relation in relations[:100]
        if relation.get("eligibility_status") == "eligible_for_detected_filters"
        or relation.get("classification") == "dependency"
    ]
    combo_analysis["functional_evidence_method"] = (
        "resource_provider_consumer_candidates_separate_from_executable_paths"
    )
    combo_analysis.setdefault("limitations", []).append(
        "Los enlaces funcionales de dos cartas se presentan separados de las secuencias textuales: no son combos ejecutables confirmados ni se pueden simular todavía."
    )
    return combo_analysis


def analyze_deck_engines(lines):
    """Identify archetype packages conservatively; metadata alone never proves an engine."""
    main_lines = [line for line in lines if line.card and line.section == "main"]
    groups = {}
    card_package_map = {}

    for line in main_lines:
        archetype = (getattr(line.card, "archetype", "") or "").strip()
        key = archetype.casefold() if archetype else "__generic_support__"
        label = archetype if archetype else "Soporte genérico"
        kind = "archetype_package_candidate" if archetype else "generic_support"
        group = groups.setdefault(key, {
            "key": key, "name": label, "kind": kind, "copy_count": 0,
            "cards": [], "card_ids": [],
        })
        group["copy_count"] += line.quantity
        if line.card.ygopro_id not in group["card_ids"]:
            group["cards"].append(card_summary(line.card))
            group["card_ids"].append(line.card.ygopro_id)
        card_package_map[line.card.ygopro_id] = (
            label if archetype else "Soporte genérico"
        )

    package_candidates = []
    isolated_archetype_cards = []
    generic = groups.get("__generic_support__")
    for key, group in groups.items():
        if key == "__generic_support__":
            continue
        if len(group["card_ids"]) >= 2:
            package_candidates.append(group)
        else:
            isolated_archetype_cards.append({
                "name": group["name"],
                "copy_count": group["copy_count"],
                "share_percent": 0,
                "cards": group["cards"][:10],
                "classification": "isolated_archetype_card",
                "reason": (
                    "Una sola carta distinta comparte este metadato de arquetipo; "
                    "no se considera un motor ni un paquete funcional por sí sola."
                ),
            })

    package_candidates.sort(key=lambda item: (-item["copy_count"], item["name"].casefold()))
    total = sum(line.quantity for line in main_lines)
    if len(package_candidates) > 1:
        architecture = "hybrid"
    elif len(package_candidates) == 1:
        architecture = "single_package_candidate"
    elif isolated_archetype_cards:
        architecture = "unclassified_with_isolated_archetype_cards"
    else:
        architecture = "unclassified"

    largest = package_candidates[0]["copy_count"] if package_candidates else 0
    leaders = sum(1 for package in package_candidates if package["copy_count"] == largest)
    for package in package_candidates:
        package["position"] = (
            "co_primary" if package["copy_count"] == largest and leaders > 1
            else "primary" if package["copy_count"] == largest
            else "secondary"
        )
        package["share_percent"] = round(package["copy_count"] / total * 100, 1) if total else 0
        package["distinct_card_count"] = len(package["card_ids"])
        package["classification"] = "archetype_package_candidate"
        package["cards"] = package["cards"][:30]
        package.pop("card_ids", None)

    if generic:
        generic["share_percent"] = round(generic["copy_count"] / total * 100, 1) if total else 0
        generic["distinct_card_count"] = len(generic["card_ids"])
        generic["cards"] = generic["cards"][:30]
        generic.pop("card_ids", None)

    isolated_names = {item["name"] for item in isolated_archetype_cards}
    for card_id, package_name in list(card_package_map.items()):
        if package_name in isolated_names:
            card_package_map[card_id] = f"Carta aislada: {package_name}"

    for isolated in isolated_archetype_cards:
        isolated["share_percent"] = round(isolated["copy_count"] / total * 100, 1) if total else 0

    return {
        "architecture": architecture,
        "engine_count": len(package_candidates),
        "package_candidate_count": len(package_candidates),
        "main_copy_count": total,
        "engines": package_candidates,
        "package_candidates": package_candidates,
        "isolated_archetype_cards": isolated_archetype_cards,
        "generic_support": generic,
        "synergy_index": None,
        "synergy_status": "pending_relationship_validation",
        "method": "archetype_package_candidates_minimum_two_distinct_cards",
        "limitations": [
            "Los metadatos de arquetipo solo proponen paquetes candidatos; no demuestran que formen un motor funcional.",
            "Un arquetipo representado por una sola carta distinta se informa como carta aislada, no como motor.",
            "La pertenencia a un paquete no demuestra que sus efectos se apoyen entre sí ni que todas sus cartas sean necesarias.",
            "El porcentaje de sinergia no se calcula: requiere validar relaciones positivas, dependencias e interferencias.",
            "Las cartas sin arquetipo se agrupan como soporte genérico; esto no significa que sean neutrales o poco útiles.",
            "Principal/secundario describe únicamente la cantidad de copias dentro de los paquetes candidatos, no potencia ni importancia estratégica.",
        ],
        "_card_engine_map": card_package_map,
    }


def analyze_package_relationships(engine_analysis, relationship_analysis):
    """Summarize observed textual links between packages without inferring synergy."""
    package_map = engine_analysis.get("_card_engine_map", {})
    observed = {}
    for relation in relationship_analysis.get("relationships", []):
        source_id = relation.get("source", {}).get("ygopro_id")
        target_id = relation.get("target", {}).get("ygopro_id")
        source_package = package_map.get(source_id)
        target_package = package_map.get(target_id)
        if not source_package or not target_package or source_package == target_package:
            continue
        key = (source_package, target_package)
        item = observed.setdefault(key, {
            "source_package": source_package,
            "target_package": target_package,
            "relationship_count": 0,
            "relation_types": [],
            "reference_kinds": [],
            "evidence": [],
            "assessment": "observed_textual_connection_not_validated_synergy",
        })
        item["relationship_count"] += 1
        item["relation_types"] = sorted(set(item["relation_types"]) | set(relation.get("relation_types", [])))
        item["reference_kinds"] = sorted(set(item["reference_kinds"]) | {relation.get("reference_kind", "unknown")})
        if len(item["evidence"]) < 3:
            item["evidence"].append({
                "source": relation.get("source", {}).get("name"),
                "target": relation.get("target", {}).get("name"),
                "text": relation.get("evidence", "")[:400],
            })
    return {
        "observed_connections": list(observed.values())[:50],
        "connection_count": len(observed),
        "status": "textual_observations_only" if observed else "no_cross_package_textual_links_detected",
        "limitations": [
            "Una conexión textual no demuestra compatibilidad práctica, activación legal ni beneficio estratégico.",
            "La ausencia de conexión textual no demuestra ausencia de sinergia.",
            "No se infieren interferencias negativas sin evidencia específica de restricciones o recursos incompatibles.",
        ],
    }


ATTRIBUTE_NAMES = ("DARK", "DIVINE", "EARTH", "FIRE", "LIGHT", "WATER", "WIND")
ATTRIBUTE_REVEAL_PATTERN = re.compile(
    r"\breveal\s+(?:1|one|a|an)\s+(?:other\s+)?monster\s+in\s+your\s+hand"
    r".{0,180}?\bwith\s+(?:(?:the|a|an)\s+)?(same|different)\s+attribute\s+(?:as|from)\s+this\s+card\b",
    re.I,
)


def analyze_structural_compatibility(lines, engine_analysis):
    """Find explicit hand-reveal attribute requirements another package can satisfy.

    Shared attributes alone are never treated as synergy. A relation is emitted only
    when an effect explicitly asks to reveal a monster with the same/different
    Attribute as the source card and a distinct package contains a matching monster.
    """
    main_lines = [
        line for line in lines
        if line.card and line.section == "main" and line.card.category == "monster"
    ]
    package_map = engine_analysis.get("_card_engine_map", {})
    valid_packages = {
        package.get("name")
        for package in engine_analysis.get("engines", [])
    }
    if engine_analysis.get("generic_support"):
        valid_packages.add("Soporte genérico")

    matches = []
    seen = set()
    for source_line in main_lines:
        source = source_line.card
        source_package = package_map.get(source.ygopro_id)
        if source_package not in valid_packages or not source.attribute:
            continue
        effect = source.description or ""
        for requirement in ATTRIBUTE_REVEAL_PATTERN.finditer(effect):
            mode = requirement.group(1).casefold()
            expected_attribute = source.attribute.upper()
            for candidate_line in main_lines:
                candidate = candidate_line.card
                target_package = package_map.get(candidate.ygopro_id)
                if candidate.ygopro_id == source.ygopro_id or target_package not in valid_packages:
                    continue
                if target_package == source_package or not candidate.attribute:
                    continue
                candidate_attribute = candidate.attribute.upper()
                satisfied = (
                    candidate_attribute == expected_attribute
                    if mode == "same"
                    else candidate_attribute != expected_attribute
                )
                if not satisfied:
                    continue
                key = (source.ygopro_id, candidate.ygopro_id, mode)
                if key in seen:
                    continue
                seen.add(key)
                evidence_start = max(0, requirement.start() - 35)
                evidence_end = min(len(effect), requirement.end() + 55)
                matches.append({
                    "source_package": source_package,
                    "supporting_package": target_package,
                    "source_card": card_summary(source),
                    "supporting_card": card_summary(candidate),
                    "requirement": f"reveal_{mode}_attribute",
                    "matching_attribute": candidate_attribute,
                    "source_attribute": expected_attribute,
                    "evidence": re.sub(r"\s+", " ", effect[evidence_start:evidence_end]).strip()[:260],
                    "assessment": "explicit_requirement_candidate_satisfied_by_other_package",
                    "confidence": "textual_structural_match",
                    "copy_count": candidate_line.quantity,
                })

    return {
        "matches": matches[:100],
        "match_count": len(matches),
        "status": "explicit_requirement_matches_found" if matches else "no_supported_requirement_matches",
        "method": "explicit_same_or_different_attribute_hand_reveal",
        "limitations": [
            "Solo se detectan requisitos explícitos de revelar un monstruo en la mano con el mismo o diferente Atributo que la carta fuente.",
            "La coincidencia demuestra que una carta del otro paquete cumple el filtro textual; no demuestra que esté en la mano, que la activación sea legal o que la línea sea óptima.",
            "No se infiere sinergia por compartir Atributo, Tipo, Nivel o Raza sin un requisito de efecto que lo utilice.",
            "No se analizan todavía costes, restricciones, timing, OPT/HOPT, selección de objetivos ni ventanas de cadena.",
            "La cobertura es parcial: otros requisitos de efectos y recursos compartidos se incorporarán solo con patrones y pruebas específicos.",
        ],
    }

def analyze_strategic_routes(lines):
    """Recognize narrowly-scoped, evidence-backed Xyz routes and field-wide type effects.

    These are strategic route candidates, not legal-play simulations. The detector
    requires the named cards/effect wording plus the relevant Main/Extra Deck bodies.
    """
    main = [line for line in lines if line.card and line.section == "main"]
    extra = [line for line in lines if line.card and line.section == "extra"]
    def is_machine(card):
        return (getattr(card, "race", "") or "").casefold() == "machine"

    def is_monster(card):
        return (getattr(card, "category", "") or "").casefold() == "monster"

    urgent = next((line.card for line in main if line.card.name.casefold() == "urgent schedule"), None)
    number_27 = next((line.card for line in extra if line.card.name.casefold() == "number 27: dreadnought dreadnoid"), None)
    route = None
    if urgent and number_27:
        urgent_text = urgent.description or ""
        number_text = number_27.description or ""
        schedule_pattern = re.search(
            r"special summon\s+2\s+(?:machine )?monsters?.{0,220}level\s+4\s+or\s+lower.{0,100}level\s+5\s+or\s+higher.{0,180}from your deck",
            urgent_text, re.I | re.S
        )
        number_pattern = re.search(
            r"destroys? an opponent'?s monster by battle.{0,400}detach\s+1 material.{0,400}special summon\s+1 machine xyz monster.{0,200}rank\s+(?:is\s+)?10 or higher",
            number_text, re.I | re.S
        )
        # Urgent Schedule itself is a Spell Card, but incomplete test/import data can
        # classify it as a generic Level 4 Machine monster. Never count the enabler
        # as one of the bodies it summons or as the separate second Level 4 body.
        body_lines = [line for line in main if line.card is not urgent]
        low_machine_level4 = [
            line for line in body_lines
            if is_monster(line.card) and is_machine(line.card)
            and getattr(line.card, "level", None) == 4
        ]
        other_level4 = [
            line for line in body_lines
            if is_monster(line.card) and getattr(line.card, "level", None) == 4
        ]
        high_machine = [
            line for line in body_lines
            if is_monster(line.card) and is_machine(line.card)
            and (getattr(line.card, "level", None) or 0) >= 5
        ]
        rank_targets = [
            line for line in extra
            if is_monster(line.card) and is_machine(line.card)
            and "xyz" in (getattr(line.card, "card_type", "") or "").casefold()
            and (getattr(line.card, "level", None) or 0) >= 10
        ]
        # Number 27 needs two Level 4 materials. Urgent Schedule supplies one
        # eligible low-level body; a second Level 4 body must be available separately.
        if schedule_pattern and number_pattern and low_machine_level4 and sum(line.quantity for line in other_level4) >= 2 and high_machine and rank_targets:
            route = {
                "id": "urgent_schedule_number27_rank10",
                "title": "Urgent Schedule → Number 27 → Xyz Máquina de Rango 10+",
                "classification": "strategic_route_candidate",
                "confidence": "effect_text_and_deck_composition_match",
                "cards": [card_summary(urgent), card_summary(number_27)],
                "supporting_cards": [card_summary(line.card) for line in other_level4[:6] + high_machine[:6]],
                "extra_deck_targets": [card_summary(line.card) for line in rank_targets[:10]],
                "requirements": [
                    "Urgent Schedule solo puede activarse si el adversario controla más monstruos que tú.",
                    "Urgent Schedule debe resolver y encontrar un Máquina de Nivel 4 o menor y otro de Nivel 5 o mayor; para Number 27, el primero debe ser exactamente Nivel 4.",
                    "Se necesita otro monstruo de Nivel 4 para completar los dos materiales de Number 27; ese segundo cuerpo no tiene que ser Máquina.",
                    "Después de resolver Urgent Schedule, solo puedes Invocar de Modo Especial monstruos Máquina durante el resto de ese turno.",
                    "Number 27 debe poder atacar, destruir un monstruo del adversario en batalla y mandarlo al Cementerio.",
                    "Después, su efecto puede invocar un Xyz Máquina de Rango 10 o superior usando a Number 27 como material.",
                ],
                "evidence": {
                    "urgent_schedule": re.sub(r"\s+", " ", schedule_pattern.group(0)).strip()[:360],
                    "number_27": re.sub(r"\s+", " ", number_pattern.group(0)).strip()[:420],
                },
                "validation": "La composición contiene los cuerpos y destinos necesarios. No se simulan mano, invocaciones previas, restricciones del turno, batalla, destrucción, materiales ni resolución de efectos.",
                "missing_conditions": [
                    "La ruta requiere que el segundo Nivel 4 llegue al Campo por una vía adicional.",
                    "La evolución de Number 27 depende de destruir en batalla un monstruo del adversario y mandarlo al Cementerio.",
                ],
            }

    clockwork = next((line.card for line in main if line.card.name.casefold() == "clockwork night"), None)
    type_conversion = None
    if clockwork:
        effect = clockwork.description or ""
        converts = re.search(r"all monsters on the field become machine monsters", effect, re.I)
        atk_bonus = re.search(r"(?:your machine monsters|machine monsters you control) gain 500 atk", effect, re.I)
        atk_reduction = re.search(r"monsters your opponent controls lose 500 atk", effect, re.I)
        if converts or atk_bonus or atk_reduction:
            type_conversion = {
                "card": card_summary(clockwork),
                "classification": "field_wide_type_and_stat_modifier",
                "effects_detected": {
                    "converts_field_monsters_to_machine": bool(converts),
                    "your_machine_monsters_gain_500_atk": bool(atk_bonus),
                    "opponent_monsters_lose_500_atk": bool(atk_reduction),
                },
                "evidence": [match.group(0) for match in (converts, atk_bonus, atk_reduction) if match],
                "deck_machine_cards": [
                    card_summary(line.card) for line in main
                    if is_monster(line.card) and is_machine(line.card)
                ][:20],
                "strategic_note": "La conversión de Tipo puede alterar requisitos o interacciones que dependan del Tipo en ambos campos; el modificador de ATK favorece tus Máquinas y debilita los monstruos del adversario.",
                "limitations": [
                    "No se identifica automáticamente qué efectos rivales quedan deshabilitados: depende de sus requisitos concretos de Tipo.",
                    "No se calcula el daño ni se resuelven interacciones continuas, efectos que cambian Tipo o cambios de ATK de otras fuentes.",
                ],
            }

    routes = [route] if route else []
    return {
        "routes": routes,
        "route_count": len(routes),
        "type_conversion_synergies": [type_conversion] if type_conversion else [],
        "type_conversion_count": 1 if type_conversion else 0,
        "method": "named_effect_pattern_plus_deck_composition",
        "limitations": [
            "Las rutas estratégicas se reconocen mediante nombres y patrones de efecto específicos; no constituyen una simulación completa de reglas.",
            "La presencia de cuerpos y destinos en la lista no garantiza que estén disponibles en la mano, Deck o Extra Deck al mismo tiempo.",
            "No se infiere una línea si falta un requisito estructural detectable.",
        ],
    }


def discover_combo_lines(lines, max_steps=4, max_lines=20):
    """Build conservative multi-card paths from explicit in-deck action references.

    A path is only a textual candidate: this does not simulate costs, once-per-turn
    clauses, summon restrictions, timing, available zones, or game state.
    """
    active_lines = [
        line for line in lines
        if line.card and line.section in {"main", "extra"}
    ]
    cards = {line.card.ygopro_id: line.card for line in active_lines}
    quantities = {
        line.card.ygopro_id: line.quantity
        for line in active_lines if line.section == "main"
    }
    relationships = analyze_card_relationships(lines)["relationships"]
    engine_analysis = analyze_deck_engines(lines)
    card_engine_map = engine_analysis["_card_engine_map"]
    useful_actions = {"searches", "summons", "recovers", "returns"}
    edges = {}
    for relation in relationships:
        # Archetype mentions are useful context, but currently do not prove
        # that a specific in-deck card is a legal target or summon destination.
        # Keep them in the relationship report, never use them as combo edges.
        if relation.get("reference_kind") == "archetype":
            continue
        source_id = relation["source"]["ygopro_id"]
        target_id = relation["target"]["ygopro_id"]
        actions = [action for action in relation["relation_types"] if action in useful_actions]
        if actions and source_id in cards and target_id in cards:
            edges.setdefault(source_id, []).append({
                "source": relation["source"],
                "target": relation["target"],
                "actions": actions,
                "zone_transfers": relation.get("zone_transfers", []),
                "evidence": relation["evidence"],
                **_candidate_step_requirements(relation["evidence"], actions),
            })

    starters = [
        card_id for card_id, card in cards.items()
        if card_id in quantities and "starter" in _signals(card.description)
    ]
    discovered = []
    seen_paths = set()

    def walk(current_id, visited, steps):
        if len(discovered) >= max_lines or len(steps) >= max_steps:
            return
        for edge in edges.get(current_id, []):
            target_id = edge["target"]["ygopro_id"]
            if target_id in visited:
                continue
            next_steps = steps + [{
                "from": edge["source"],
                "to": edge["target"],
                "actions": edge["actions"],
                "zone_transfers": edge["zone_transfers"],
                "evidence": edge["evidence"],
                "requirements": edge["requirements"],
                "potential_interruption_windows": edge["potential_interruption_windows"],
                "assessment": edge["assessment"],
            }]
            next_visited = visited | {target_id}
            if len(next_steps) >= 2:
                path_key = tuple([next_steps[0]["from"]["ygopro_id"]] + [
                    step["to"]["ygopro_id"] for step in next_steps
                ])
                if path_key not in seen_paths:
                    seen_paths.add(path_key)
                    path_cards = [next_steps[0]["from"]] + [step["to"] for step in next_steps]
                    engine_path = list(dict.fromkeys(
                        card_engine_map.get(card["ygopro_id"], "Soporte genérico")
                        for card in path_cards
                    ))
                    discovered.append({
                        "start_card": next_steps[0]["from"],
                        "end_card": next_steps[-1]["to"],
                        "cards": path_cards,
                        "engine_path": engine_path,
                        "cross_engine": len(engine_path) > 1,
                        "steps": next_steps,
                        "step_count": len(next_steps),
                        "confidence": "textual_candidate",
                        "validation": (
                            "Línea candidata construida con referencias explícitas entre cartas. "
                            "No confirma que pueda ejecutarse: faltan costes, condiciones, restricciones, "
                            "timing, disponibilidad de zonas y validación de rulings."
                        ),
                    })
            walk(target_id, next_visited, next_steps)
            if len(discovered) >= max_lines:
                return

    for starter_id in starters:
        walk(starter_id, {starter_id}, [])

    return {
        "lines": discovered,
        "candidate_line_count": len(discovered),
        "starter_count": len(starters),
        "max_steps": max_steps,
        "method": "starter_seeded_explicit_relationship_paths",
        "engine_analysis": {key: value for key, value in engine_analysis.items() if not key.startswith("_")},
        "limitations": [
            "Solo se generan líneas de dos o más acciones enlazadas mediante nombres literales de cartas del Main o Extra Deck.",
            "Las líneas son candidatas textuales, no combos confirmados ni simulaciones de reglas.",
            "Costes, condiciones, zonas, OPT/HOPT y ventanas de interacción son pistas extraídas del texto, no validaciones de reglas.",
            "No se valida legalidad de objetivos, prioridad, cadenas, timing, restricciones completas ni estado real del campo.",
            "Las cartas del Side Deck no participan en las líneas.",
            "Las relaciones inferidas por arquetipo se excluyen del grafo de combos hasta validar filtros, elegibilidad y función gramatical de cada referencia.",
            "Las líneas entre motores distintos solo se muestran cuando existe una relación textual explícita entre cartas; no se presupone compatibilidad por compartir un arquetipo.",
        ],
    }


def simulate_combo_line(lines, line_index, starting_hand_ids, interrupt_at_step=None):
    """Run a bounded zone-availability simulation, not a Yu-Gi-Oh! rules engine."""
    discovery = discover_combo_lines(lines)
    candidates = discovery["lines"]
    if not isinstance(line_index, int) or line_index < 0 or line_index >= len(candidates):
        return {
            "status": "invalid_line",
            "detail": "El índice de línea no existe en las candidatas actuales.",
            "candidate_line_count": len(candidates),
        }

    main_counts, extra_counts, cards = {}, {}, {}
    for deck_line in lines:
        if not deck_line.card:
            continue
        card_id = deck_line.card.ygopro_id
        cards[card_id] = deck_line.card
        if deck_line.section == "main":
            main_counts[card_id] = main_counts.get(card_id, 0) + deck_line.quantity
        elif deck_line.section == "extra":
            extra_counts[card_id] = extra_counts.get(card_id, 0) + deck_line.quantity

    hand_counts = {}
    for card_id in starting_hand_ids:
        if card_id not in main_counts:
            return {
                "status": "invalid_hand",
                "detail": f"La carta {card_id} no pertenece al Main Deck reconocido.",
                "candidate_line_count": len(candidates),
            }
        hand_counts[card_id] = hand_counts.get(card_id, 0) + 1
        if hand_counts[card_id] > main_counts[card_id]:
            return {
                "status": "invalid_hand",
                "detail": f"La mano contiene más copias de {cards[card_id].name} que las incluidas en el Main Deck.",
                "candidate_line_count": len(candidates),
            }

    line = candidates[line_index]
    zones = {
        "hand": dict(hand_counts),
        "deck": {card_id: count - hand_counts.get(card_id, 0) for card_id, count in main_counts.items()},
        "field": {},
        "gy": {},
        "extra_deck": dict(extra_counts),
        "banishment": {},
    }
    steps = []
    status = "completed"
    detail = "La secuencia textual pudo recorrer las zonas que el motor reconoce."
    for index, step in enumerate(line["steps"], start=1):
        source_id = step["from"]["ygopro_id"]
        target_id = step["to"]["ygopro_id"]
        if interrupt_at_step == index:
            status = "interrupted"
            detail = f"Se simuló una interrupción exitosa antes de resolver el paso {index}."
            steps.append({
                "step": index, "status": "interrupted",
                "from": step["from"], "to": step["to"],
                "actions": step["actions"], "evidence": step["evidence"],
            })
            break

        source_zone = next(
            (zone for zone in ("hand", "field", "gy") if zones[zone].get(source_id, 0) > 0),
            None,
        )
        if source_zone is None:
            status = "blocked"
            detail = f"No se encuentra {step['from']['name']} en mano, campo o Cementerio para continuar la secuencia."
            steps.append({
                "step": index, "status": "blocked",
                "from": step["from"], "to": step["to"],
                "actions": step["actions"], "evidence": step["evidence"],
                "reason": "source_unavailable",
            })
            break

        transfer_map = {
            "deck_to_hand": ("deck", "hand"),
            "hand_to_field": ("hand", "field"),
            "gy_to_hand": ("gy", "hand"),
            "gy_to_field": ("gy", "field"),
            "extra_deck_to_field": ("extra_deck", "field"),
        }
        transfer = next((item for item in step.get("zone_transfers", []) if item in transfer_map), None)
        if transfer is None:
            status = "incomplete"
            detail = "La acción no especifica una transferencia de zona compatible; no se puede comprobar la disponibilidad del objetivo."
            steps.append({
                "step": index, "status": "unresolved",
                "from": step["from"], "to": step["to"],
                "actions": step["actions"], "evidence": step["evidence"],
                "reason": "unsupported_or_unspecified_zone_transfer",
            })
            break

        origin, destination = transfer_map[transfer]
        if zones[origin].get(target_id, 0) <= 0:
            status = "blocked"
            detail = f"{step['to']['name']} no está disponible en la zona requerida ({origin})."
            steps.append({
                "step": index, "status": "blocked",
                "from": step["from"], "to": step["to"],
                "actions": step["actions"], "evidence": step["evidence"],
                "reason": "target_unavailable",
                "required_zone": origin,
            })
            break

        zones[origin][target_id] -= 1
        zones[destination][target_id] = zones[destination].get(target_id, 0) + 1
        unresolved = [
            item for item in step.get("requirements", [])
            if item["kind"] in {"possible_cost", "condition", "restriction", "targeting_or_selection"}
        ]
        steps.append({
            "step": index, "status": "simulated",
            "from": step["from"], "to": step["to"],
            "actions": step["actions"], "zone_transfer": transfer,
            "evidence": step["evidence"],
            "unresolved_requirements": unresolved,
            "source_assumption": f"Se asume que el efecto de {step['from']['name']} puede activarse desde su zona actual ({source_zone}); esto no se valida con reglas.",
        })

    def zone_cards(zone):
        return [
            {"card": card_summary(cards[card_id]), "quantity": count}
            for card_id, count in zones[zone].items()
            if count > 0 and card_id in cards
        ]

    return {
        "status": status,
        "detail": detail,
        "line": line,
        "steps": steps,
        "final_state": {
            "hand": zone_cards("hand"),
            "field": zone_cards("field"),
            "gy": zone_cards("gy"),
            "deck_remaining": zone_cards("deck"),
            "extra_deck_remaining": zone_cards("extra_deck"),
            "banishment": zone_cards("banishment"),
        },
        "starting_hand": [card_summary(cards[card_id]) for card_id in starting_hand_ids],
        "interrupt_at_step": interrupt_at_step,
        "limitations": [
            "Simulación parcial de disponibilidad y movimientos de zona; no es un simulador completo de Yu-Gi-Oh!.",
            "No valida costes, condiciones, OPT/HOPT, restricciones, legalidad de objetivos, prioridad, cadenas, timing ni rulings.",
            "Se asume que el efecto de la carta origen puede activarse desde la zona actual; esa condición requiere validación específica.",
            "Una interrupción se modela como negación exitosa del paso indicado; no simula cartas concretas ni respuestas alternativas.",
        ],
    }
