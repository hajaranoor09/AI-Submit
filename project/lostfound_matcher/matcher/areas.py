"""Approximate area centroids for Islamabad / Rawalpindi (lat, lon).

These are rough coordinates used only for a distance-plausibility signal. Replace with a real
gazetteer / geocoder for production use.
"""
import math

AREAS = {
    "F-6": (33.7295, 73.0766), "F-7": (33.7217, 73.0553), "F-8": (33.7107, 73.0381),
    "F-10": (33.6934, 73.0147), "G-6": (33.7133, 73.0833), "G-9": (33.6963, 73.0380),
    "G-10": (33.6830, 73.0150), "G-11": (33.6680, 72.9890), "I-8": (33.6697, 73.0740),
    "I-10": (33.6500, 73.0400), "H-8": (33.6810, 73.0430), "Blue Area": (33.7125, 73.0600),
    "Centaurus Mall": (33.7075, 73.0510), "Faisal Mosque": (33.7296, 73.0372),
    "Pakistan Monument": (33.6931, 73.0683), "Daman-e-Koh": (33.7460, 73.0810),
    "Faizabad": (33.6591, 73.0833), "Saddar": (33.5977, 73.0479),
    "Committee Chowk": (33.6030, 73.0640), "Raja Bazaar": (33.6000, 73.0550),
    "Bahria Town Phase 4": (33.5280, 73.1230), "DHA Phase 2": (33.5290, 73.1480),
}


def haversine_km(a, b):
    """Great-circle distance in km between two (lat, lon) tuples."""
    (la1, lo1), (la2, lo2) = a, b
    p1, p2 = math.radians(la1), math.radians(la2)
    dphi, dl = p2 - p1, math.radians(lo2 - lo1)
    h = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * 6371.0 * math.asin(math.sqrt(h))


def distance_between(area_a, area_b):
    """Distance in km, or None if either area is unknown."""
    if area_a not in AREAS or area_b not in AREAS:
        return None
    return haversine_km(AREAS[area_a], AREAS[area_b])


def nearby_areas(area, k=3):
    """The k areas closest to `area` (excluding itself)."""
    others = sorted((distance_between(area, o), o) for o in AREAS if o != area)
    return [o for _, o in others[:k]]
