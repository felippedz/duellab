"""Exact opening-hand probabilities (hypergeometric family). No sampling, no estimation."""
from fractions import Fraction
from math import comb


def hypergeom_pmf(total: int, successes: int, hand: int, k: int) -> Fraction:
    _check(total, successes, hand)
    if k < 0 or k > min(successes, hand) or hand - k > total - successes:
        return Fraction(0)
    return Fraction(comb(successes, k) * comb(total - successes, hand - k), comb(total, hand))


def p_at_least(total, successes, hand, k) -> Fraction:
    return sum((hypergeom_pmf(total, successes, hand, i) for i in range(max(k, 0), min(successes, hand) + 1)), Fraction(0))


def distribution(total, successes, hand) -> list:
    return [hypergeom_pmf(total, successes, hand, k) for k in range(min(successes, hand) + 1)]


def prob_requirements(total: int, cards: list, hand: int, minimums: dict) -> Fraction:
    """P(hand satisfies: for every tag t, #cards in hand carrying t >= minimums[t]).

    cards: list of (copies, frozenset_of_tags). Tags may overlap (a card can be starter AND extender);
    handled exactly by DP over distinct cards. Untagged cards are the remaining `total - tagged copies`.
    """
    tags = sorted(minimums)
    relevant = [(c, frozenset(t for t in ts if t in minimums)) for c, ts in cards if c > 0]
    tagged = sum(c for c, ts in relevant if ts)
    _check(total, tagged, hand)

    states = {(tuple(0 for _ in tags), 0): 1}
    for copies, ts in relevant:
        if not ts:
            continue
        nxt = {}
        for (counts, drawn), ways in states.items():
            for j in range(0, min(copies, hand - drawn) + 1):
                new = tuple(min(counts[i] + (j if t in ts else 0), minimums[t]) for i, t in enumerate(tags))
                key = (new, drawn + j)
                nxt[key] = nxt.get(key, 0) + ways * comb(copies, j)
        states = nxt

    rest = total - tagged
    goal = tuple(minimums[t] for t in tags)
    good = sum(ways * comb(rest, hand - drawn) for (counts, drawn), ways in states.items()
               if counts == goal and hand - drawn <= rest)
    return Fraction(good, comb(total, hand))


def _check(total, successes, hand):
    if not (0 <= successes <= total):
        raise ValueError("successes must be between 0 and deck size")
    if not (0 < hand <= total):
        raise ValueError("hand size must be between 1 and deck size")


def as_result(frac: Fraction) -> dict:
    return {"probability": float(frac), "exact_fraction": f"{frac.numerator}/{frac.denominator}"}
