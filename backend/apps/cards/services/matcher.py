from dataclasses import dataclass, field

from rapidfuzz import fuzz, process

from ..models import Card
from .normalize import normalize_name

FUZZY_CUTOFF = 75


@dataclass
class MatchResult:
    status: str                    # exact | fuzzy | unknown
    confidence: float              # 0-100
    card_pk: int | None = None
    candidates: list = field(default_factory=list)   # [(card_pk, score)]


class CardIndex:
    """In-memory lookup over the local card database."""

    def __init__(self):
        self.by_gid, self.by_norm = {}, {}
        self.norm_list, self.norm_pks = [], []
        for pk, gid, norm, alts in Card.objects.values_list("id", "ygopro_id", "name_normalized", "alt_ids"):
            self.by_gid[gid] = pk
            for a in alts or []:
                self.by_gid.setdefault(a, pk)
            if norm not in self.by_norm:
                self.by_norm[norm] = pk
                self.norm_list.append(norm)
                self.norm_pks.append(pk)

    @property
    def empty(self):
        return not self.norm_list

    def match(self, raw_name: str = "", card_id: int | None = None) -> MatchResult:
        if card_id is not None and card_id in self.by_gid:
            return MatchResult("exact", 100.0, self.by_gid[card_id])
        norm = normalize_name(raw_name)
        if not norm:
            return MatchResult("unknown", 0.0)
        if norm in self.by_norm:
            return MatchResult("exact", 100.0, self.by_norm[norm])
        if self.empty:
            return MatchResult("unknown", 0.0)
        hits = process.extract(norm, self.norm_list, scorer=fuzz.ratio, limit=5, score_cutoff=FUZZY_CUTOFF)
        cands = [(self.norm_pks[idx], round(score, 1)) for _, score, idx in hits]
        if not cands:
            return MatchResult("unknown", 0.0)
        return MatchResult("fuzzy", cands[0][1], cands[0][0], cands)
