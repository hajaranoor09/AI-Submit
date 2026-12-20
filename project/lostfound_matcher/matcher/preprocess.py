"""Text normalisation: maps synonyms / Roman-Urdu words to canonical concepts."""
import re

from .lexicon import COLOR_VARIANTS, ITEM_VARIANTS, STOPWORDS

_LOOKUP = {}
for _canon, _variants in {**COLOR_VARIANTS, **ITEM_VARIANTS}.items():
    for _v in _variants:
        _LOOKUP.setdefault(_v, _canon)

# Longest phrases first so "navy blue" wins over "navy".
_PATTERN = re.compile(
    r"\b(" + "|".join(re.escape(v) for v in sorted(_LOOKUP, key=len, reverse=True)) + r")\b"
)


def normalize(text: str) -> str:
    """Lower-case, strip punctuation, replace surface forms by canonical concepts."""
    if not isinstance(text, str):
        return ""
    t = text.lower().replace("-", " ")
    t = re.sub(r"[^a-z0-9_\u0600-\u06ff\s']", " ", t)
    t = _PATTERN.sub(lambda m: " " + _LOOKUP[m.group(1)] + " ", t)
    return re.sub(r"\s+", " ", t).strip()


def tokens(text: str):
    """Canonical tokens with domain stop-words removed."""
    return [w for w in normalize(text).split() if w not in STOPWORDS]


def canonical_text(text: str) -> str:
    return " ".join(tokens(text))
