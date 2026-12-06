"""Decklist text / .ydk parser. Pure functions, no DB access."""
import re
from dataclasses import dataclass, field

SECTION_ALIASES = {
    "main": "main", "main deck": "main", "maindeck": "main",
    "extra": "extra", "extra deck": "extra", "extradeck": "extra",
    "side": "side", "side deck": "side", "sidedeck": "side", "sideboard": "side",
}
IGNORED_SUBHEADERS = {
    "monster", "monsters", "monster cards", "spell", "spells", "spell cards",
    "trap", "traps", "trap cards", "deck", "decklist", "deck list",
}

_SET_CODE = re.compile(r"\s*[\[(]\s*[A-Z0-9]{2,6}-[A-Z]{0,3}\d{2,4}\s*[\])]\s*$")
_PREFIX_X = re.compile(r"^(\d{1,2})\s*[xX×]\s+(.+)$")        # 3x Name
_SUFFIX_X = re.compile(r"^(.+?)\s+[xX×]\s*(\d{1,2})$")       # Name x3
_SUFFIX_NX = re.compile(r"^(.+?)\s+(\d{1,2})\s*[xX×]$")      # Name 3x
_SUFFIX_PLAIN = re.compile(r"^(.+?)\s+(\d{1,2})$")           # Name 3
_PREFIX_PLAIN = re.compile(r"^(\d{1,2})\s+(.+)$")            # 3 Name
_ONLY_DIGITS = re.compile(r"^\d{5,10}$")


@dataclass
class ParsedEntry:
    raw_name: str
    quantity: int
    section: str
    line: int
    card_id: int | None = None
    fallback_name: str | None = None   # full line, used if a leading number was really part of the name
    ocr_confidence: float | None = None
    warnings: list = field(default_factory=list)


@dataclass
class ParseResult:
    entries: list
    warnings: list
    explicit_sections: bool


def header_key(line: str) -> str:
    s = line.strip().lstrip("#!*-= ").rstrip(":= -*").lower()
    s = re.sub(r"\(.*?\)|\[.*?\]", "", s)
    s = re.sub(r"[:\-–]\s*\d+\s*(cards?)?$", "", s)
    s = re.sub(r"\s+\d+\s*(cards?)?$", "", s)
    return s.strip()


def parse_line(text: str):
    """Return (name, qty, fallback_name) for one card line."""
    s = _SET_CODE.sub("", text.strip())
    for rx, name_first in ((_PREFIX_X, False), (_SUFFIX_X, True), (_SUFFIX_NX, True)):
        m = rx.match(s)
        if m:
            name, qty = (m.group(1), m.group(2)) if name_first else (m.group(2), m.group(1))
            return name.strip(), int(qty), None
    m = _SUFFIX_PLAIN.match(s)
    if m:
        return m.group(1).strip(), int(m.group(2)), s
    m = _PREFIX_PLAIN.match(s)
    if m:
        return m.group(2).strip(), int(m.group(1)), s     # "7 Completed" ambiguity -> keep fallback
    return s, 1, None


def parse_decklist(text: str) -> ParseResult:
    section, explicit = "main", False
    entries, warnings, order = {}, [], []

    def add(e: ParsedEntry):
        key = (e.section, e.card_id, e.raw_name.lower() if e.card_id is None else None)
        if key in entries:
            entries[key].quantity += e.quantity
        else:
            entries[key] = e
            order.append(key)

    for i, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("//") or line.lower().startswith(("#created by", "#by")):
            continue
        key = header_key(line)
        if key in SECTION_ALIASES:
            section, explicit = SECTION_ALIASES[key], True
            continue
        if key in IGNORED_SUBHEADERS:
            continue
        if line.startswith("#"):
            continue  # unknown comment
        if _ONLY_DIGITS.match(line):
            add(ParsedEntry("", 1, section, i, card_id=int(line)))
            continue
        name, qty, fb = parse_line(line)
        if not re.search(r"[A-Za-z]{2}", name):
            warnings.append(f"Line {i}: ignored unreadable line {raw!r}")
            continue
        e = ParsedEntry(name, qty, section, i, fallback_name=fb)
        if qty > 3:
            e.warnings.append(f"Quantity {qty} exceeds 3: check the line was read correctly")
        add(e)
    return ParseResult([entries[k] for k in order], warnings, explicit)
