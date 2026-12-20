"""Field-level similarity functions used by the hybrid scorer. All return values in [0, 1]."""
import math

import numpy as np
import pandas as pd

from .areas import distance_between
from .lexicon import ITEM_FAMILY, BRAND_ALIASES

NEUTRAL = 0.5   # score for "unknown / not provided" so missing data neither helps nor hurts


def item_sim(a, b):
    if a is None or b is None:
        return NEUTRAL
    if a == b:
        return 1.0
    fa, fb = ITEM_FAMILY.get(a), ITEM_FAMILY.get(b)
    return 0.5 if fa and fa == fb else 0.0


def _pair_sim(p, q):
    (ca, ia), (cb, ib) = p, q
    s = item_sim(ia, ib)
    if s == 0.0:
        return 0.0
    if ca is None or cb is None:
        return s * 0.7
    return s * (1.0 if ca == cb else 0.15)


def pairs_similarity(A, B):
    """Soft, symmetric best-match similarity between two sets of (colour, item) pairs."""
    if not A and not B:
        return NEUTRAL
    if not A or not B:
        return 0.0
    left = sum(max(_pair_sim(a, b) for b in B) for a in A)
    right = sum(max(_pair_sim(a, b) for a in A) for b in B)
    return (left + right) / (len(A) + len(B))


def jaccard(A, B):
    if not A and not B:
        return NEUTRAL
    return len(A & B) / len(A | B)


def entity_similarity(fa, fb):
    return 0.75 * pairs_similarity(fa.pairs, fb.pairs) + 0.25 * jaccard(fa.colors, fb.colors)


def _norm_brand(b):
    if not isinstance(b, str) or not b.strip():
        return None
    key = "".join(ch for ch in b.lower() if ch.isalnum())
    return BRAND_ALIASES.get(key, key)


def _is_missing(v):
    return v is None or (isinstance(v, float) and math.isnan(v)) or v is pd.NA or v == ""


def age_similarity(a, b):
    if _is_missing(a) or _is_missing(b):
        return NEUTRAL
    a, b = float(a), float(b)
    tol = max(2.0, 0.3 * min(a, b))
    return max(0.0, 1.0 - abs(a - b) / (2 * tol))


def gender_similarity(a, b):
    if _is_missing(a) or _is_missing(b):
        return NEUTRAL
    return 1.0 if a == b else 0.0


def attribute_similarity(kind, ra, rb, fa, fb):
    """Structured-field similarity. Falls back to text-extracted values when a field is blank."""
    if kind == "person":
        age_a = ra.get("age") if not _is_missing(ra.get("age")) else fa.age
        age_b = rb.get("age") if not _is_missing(rb.get("age")) else fb.age
        g_a = ra.get("gender") if not _is_missing(ra.get("gender")) else fa.gender
        g_b = rb.get("gender") if not _is_missing(rb.get("gender")) else fb.gender
        return 0.5 * age_similarity(age_a, age_b) + 0.5 * gender_similarity(g_a, g_b)
    cat_a = ra.get("category") if not _is_missing(ra.get("category")) else None
    cat_b = rb.get("category") if not _is_missing(rb.get("category")) else None
    cat = item_sim(cat_a, cat_b)
    ba, bb = _norm_brand(ra.get("brand")), _norm_brand(rb.get("brand"))
    brand = NEUTRAL if (ba is None or bb is None) else (1.0 if ba == bb else 0.0)
    return 0.75 * cat + 0.25 * brand


def spatial_similarity(area_a, area_b, scale_km=4.0):
    d = distance_between(area_a, area_b)
    if d is None:
        return NEUTRAL, None
    return math.exp(-d / scale_km), d


def temporal_similarity(lost_ts, found_ts, scale_h=72.0):
    """Found-time should be at/after lost-time. Far-earlier 'found' reports are implausible."""
    if pd.isna(lost_ts) or pd.isna(found_ts):
        return NEUTRAL, None
    dt_h = (found_ts - lost_ts).total_seconds() / 3600.0
    if dt_h < -6:
        return 0.1, dt_h
    if dt_h < 0:
        return 0.6, dt_h
    return math.exp(-dt_h / scale_h), dt_h


def spatiotemporal_similarity(area_a, area_b, lost_ts, found_ts):
    sp, d = spatial_similarity(area_a, area_b)
    tm, dt = temporal_similarity(lost_ts, found_ts)
    return 0.5 * sp + 0.5 * tm, d, dt
