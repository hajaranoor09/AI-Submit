import os
import sys

import pandas as pd
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from matcher import Matcher                                   # noqa: E402
from matcher.audit import log_decision, read_log              # noqa: E402
from matcher.features import extract                          # noqa: E402
from matcher.preprocess import normalize                      # noqa: E402
from matcher.privacy import mask_pii, mask_contact            # noqa: E402


def test_synonyms_and_roman_urdu_normalise_to_same_concepts():
    assert "blue" in normalize("dark blue").split()
    assert normalize("navy sweatshirt") == normalize("blue hoodie")
    f = extract("kala bag")
    assert f.colors == {"black"} and f.items == {"backpack"}


def test_colour_item_pairs_and_age_gender():
    f = extract("A boy aged 8 wearing a navy hoodie and black jeans")
    assert (("blue", "hoodie")) in f.pairs and (("black", "jeans")) in f.pairs
    assert f.age == 8 and f.gender == "male"


def test_pii_is_masked():
    t = mask_pii("Call 0300-1234567 or mail a@b.com, CNIC 35202-1234567-1")
    assert "1234567" not in t and "a@b.com" not in t
    assert mask_contact("03001234567").endswith("67")


def _tiny():
    return pd.DataFrame([
        {"report_id": "L1", "kind": "item", "status": "lost", "category": "backpack",
         "description": "Lost my black backpack near F-7", "area": "F-7", "timestamp": "2026-11-01 10:00"},
        {"report_id": "F1", "kind": "item", "status": "found", "category": "backpack",
         "description": "Found a kala bag at F-7", "area": "F-7", "timestamp": "2026-11-01 15:00"},
        {"report_id": "F2", "kind": "item", "status": "found", "category": "phone",
         "description": "Found a red phone at Saddar", "area": "Saddar", "timestamp": "2026-11-05 15:00"},
        {"report_id": "F3", "kind": "person", "status": "found", "category": None,
         "description": "Boy aged 8 found at F-7", "area": "F-7", "timestamp": "2026-11-01 12:00"},
    ])


def test_matches_different_wording_and_respects_kind():
    m = Matcher(_tiny())
    ranked = m.rank("L1", top_k=5)
    assert [r["report_id"] for r in ranked][0] == "F1"
    assert "F3" not in [r["report_id"] for r in ranked]        # person never matched to an item
    assert ranked[0]["reasons"]                                # explanation is provided


def test_audit_log_requires_reviewer(tmp_path):
    p = str(tmp_path / "log.jsonl")
    with pytest.raises(ValueError):
        log_decision("L1", "F1", 0.9, "approved_as_lead", reviewer="  ", path=p)
    log_decision("L1", "F1", 0.9, "approved_as_lead", reviewer="Officer A", path=p)
    assert read_log(p)[0]["reviewer"] == "Officer A"


def test_matching_works_in_reverse_from_found_report():
    m = Matcher(_tiny())
    ranked = m.rank("F1", top_k=5)
    assert ranked
    assert ranked[0]["report_id"] == "L1"


def test_explanation_flags_conflicting_person_details():
    reports = pd.DataFrame([
        {"report_id": "P1", "kind": "person", "status": "lost", "age": 8,
         "gender": "male", "description": "boy aged 8 wearing blue shirt", "area": "F-7",
         "timestamp": "2026-11-01 10:00"},
        {"report_id": "P2", "kind": "person", "status": "found", "age": 25,
         "gender": "female", "description": "woman aged 25 wearing blue shirt", "area": "F-7",
         "timestamp": "2026-11-01 12:00"},
    ])
    m = Matcher(reports)
    result = m.rank("P1", top_k=1)[0]
    explanation = " ".join(result["reasons"])
    assert "Age difference needs review" in explanation
    assert "Gender descriptions conflict" in explanation
    assert result["conflicts"]


def test_urdu_script_normalises_to_same_concepts():
    f = extract("میرا کالا بیگ گم ہو گیا")
    assert "black" in f.colors
    assert "backpack" in f.items
