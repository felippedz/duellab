from collections import Counter


def deck_stats(lines):
    main = [l for l in lines if l.section == "main" and l.card]
    extra = [l for l in lines if l.section == "extra" and l.card]
    main_total = sum(l.quantity for l in main)

    cat = Counter()
    for l in main:
        cat[l.card.category] += l.quantity
    ratios = {k: round(v / main_total, 4) for k, v in cat.items()} if main_total else {}

    levels = Counter()
    for l in main:
        if l.card.category == "monster" and l.card.level is not None:
            levels[l.card.level] += l.quantity

    arche = Counter()
    for l in main + extra:
        arche[l.card.archetype or "(none)"] += l.quantity

    attrs, races = Counter(), Counter()
    for l in main:
        if l.card.category == "monster":
            attrs[l.card.attribute or "?"] += l.quantity
            races[l.card.race or "?"] += l.quantity

    extra_kinds = Counter()
    for l in extra:
        extra_kinds[l.card.frame_type or "?"] += l.quantity

    return {
        "main_known_cards": main_total,
        "unresolved_cards": sum(l.quantity for l in lines if not l.card),
        "category_counts": dict(cat),
        "category_ratios": ratios,
        "monster_level_distribution": dict(sorted(levels.items())),
        "archetype_distribution": dict(arche.most_common()),
        "attribute_distribution": dict(attrs.most_common()),
        "monster_type_distribution": dict(races.most_common()),
        "extra_deck_composition": dict(extra_kinds.most_common()),
        "not_computed": ["engine vs non-engine ratio (needs strategic classification, planned for Phase 2)"],
    }
