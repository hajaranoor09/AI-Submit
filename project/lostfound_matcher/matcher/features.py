"""Entity extraction from free text: colours, items, colour+item pairs, age, gender."""
import re
from dataclasses import dataclass, field
from typing import Optional

from .lexicon import COLOR_VARIANTS, ITEM_VARIANTS, MALE_WORDS, FEMALE_WORDS
from .preprocess import normalize

_COLORS = set(COLOR_VARIANTS)
_ITEMS = set(ITEM_VARIANTS)

_AGE_PATTERNS = [
    re.compile(r"\b(?:aged?|umar|age of|عمر)\s*(?:about|around|approx\.?)?\s*(\d{1,2})\b"),
    re.compile(r"\b(\d{1,2})\s*(?:years?|yrs?|yr|saal|sal|سال)\b"),
    re.compile(r"\b(\d{1,2})\s*(?:year|yr)[- ]old\b"),
]


@dataclass
class Features:
    colors: set = field(default_factory=set)
    items: set = field(default_factory=set)
    pairs: set = field(default_factory=set)      # {(color or None, item), ...}
    age: Optional[float] = None
    gender: Optional[str] = None


def extract(text: str) -> Features:
    norm = normalize(text)
    toks = norm.split()
    f = Features()
    for i, tok in enumerate(toks):
        if tok in _COLORS:
            f.colors.add(tok)
        elif tok in _ITEMS:
            f.items.add(tok)
            color = None
            for back in (1, 2):             # colour directly before the item ("blue hoodie")
                if i - back >= 0 and toks[i - back] in _COLORS:
                    color = toks[i - back]
                    break
            if color is None and i + 1 < len(toks) and toks[i + 1] in _COLORS:
                color = toks[i + 1]         # "hoodie blue"
            f.pairs.add((color, tok))
    for pat in _AGE_PATTERNS:
        m = pat.search(norm)
        if m and 0 < int(m.group(1)) < 100:
            f.age = float(m.group(1))
            break
    male = sum(w in MALE_WORDS for w in toks)
    female = sum(w in FEMALE_WORDS for w in toks)
    if male > female:
        f.gender = "male"
    elif female > male:
        f.gender = "female"
    return f
