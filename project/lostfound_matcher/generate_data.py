"""Generate a SYNTHETIC dataset of lost/found item and missing/found person reports.

No real people or real cases are used. Each matching pair is written independently, with
different wording, synonyms, Roman-Urdu words, typos, missing fields and observer errors, so
that simple keyword matching struggles and semantic matching is actually needed.

Outputs (in ./data):
  reports.csv        what the system sees
  ground_truth.csv   which lost report matches which found report (used only for evaluation)
"""
import argparse
import os
import random
from datetime import datetime, timedelta

import pandas as pd

from matcher.areas import AREAS, nearby_areas
from matcher.lexicon import COLOR_VARIANTS, ITEM_VARIANTS, ROMAN_URDU

COLORS = list(COLOR_VARIANTS)
CONFUSABLE = {"blue": "black", "black": "blue", "white": "grey", "grey": "white",
              "red": "pink", "pink": "red", "brown": "black", "green": "blue"}

# ---------------------------------------------------------------------------- items
ITEM_CATEGORIES = ["phone", "wallet", "backpack", "laptop", "keys", "watch", "glasses",
                   "umbrella", "bottle", "earbuds", "handbag"]
BRANDS = {
    "phone": ["Samsung", "iPhone", "Infinix", "Oppo", "Vivo", "Xiaomi", "Tecno"],
    "laptop": ["Dell", "HP", "Lenovo", "Asus", "MacBook"],
    "backpack": ["Adidas", "Nike", "Skybags", "Puma"],
    "wallet": ["Levis", "Fossil", "Hush Puppies"], "watch": ["Casio", "Seiko", "Citizen"],
    "glasses": ["Ray-Ban", "Oakley"], "earbuds": ["AirPods", "Samsung", "Realme"],
    "bottle": ["Milton", "Thermos"], "handbag": ["Khaadi", "Gul Ahmed"],
    "keys": [], "umbrella": [],
}
EXTRAS = {
    "phone": [("cracked screen", "screen is cracked"), ("scratches on the back", "scratched back panel"),
              ("cat photo as wallpaper", "lock screen shows a cat"), ("sticker on the back", "has a sticker at the back")],
    "wallet": [("cnic and some cash inside", "has id card and money inside"), ("broken zip", "zipper is broken"),
               ("family photo inside", "a photo of a family inside")],
    "backpack": [("laptop compartment", "has a laptop pocket"), ("keychain on the zip", "keychain attached"),
                 ("name tag inside", "name written inside"), ("torn strap", "one strap is torn")],
    "laptop": [("stickers on the lid", "stickers on the cover"), ("charger inside", "comes with its charger"),
               ("dent on the corner", "corner is dented")],
    "keys": [("three keys on a ring", "bunch of 3 keys"), ("car remote attached", "has a car remote"),
             ("small teddy keychain", "teddy keychain")],
    "watch": [("metal strap", "steel belt"), ("cracked glass", "glass is cracked"), ("leather strap", "leather belt")],
    "glasses": [("thick frame", "frame is thick"), ("in a hard case", "comes with a case"), ("one arm taped", "tape on one side")],
    "umbrella": [("wooden handle", "handle is wooden"), ("automatic open", "auto open type"), ("one rib broken", "broken rib")],
    "bottle": [("steel with dents", "dented"), ("cricket team sticker", "has a cricket sticker"), ("straw lid", "has a straw cap")],
    "earbuds": [("charging case included", "with its case"), ("only one earbud", "single bud"), ("scratched case", "case has scratches")],
    "handbag": [("zip pocket", "has a zipper pocket"), ("chain strap", "chain handle"), ("makeup inside", "has cosmetics inside")],
}
LOST_ITEM_TPL = [
    "I lost my {color} {item}{brand}. {extra} Last seen around {area}.",
    "Missing {item}: {color}{brand}. {extra} Dropped it near {area} in the evening.",
    "Please help, my {item} is gone. It is {color}{brand}. {extra} I was at {area}.",
    "Kho gaya hai mera {color} {item}{brand}. {extra} {area} ke paas.",
]
FOUND_ITEM_TPL = [
    "Found a {item} ({color}){brand} at {area}. {extra} Owner can describe it to claim.",
    "{color} {item}{brand} found lying near {area}. {extra} Handed to security desk.",
    "Picked up a {item} today at {area}. Colour {color}.{brand} {extra}",
    "Mil gaya {item}, {color}{brand}. {extra} {area} par.",
]

# ---------------------------------------------------------------------------- persons
TOPS = ["hoodie", "shirt", "jacket", "shalwar_kameez", "kurta", "sweater"]
BOTTOMS = ["jeans", "trousers"]
FEATURES = [("mole on the left cheek", "small mole on left cheek"),
            ("scar on the forehead", "mark on forehead"),
            ("wears glasses", "has spectacles on"),
            ("carries a school bag", "has a backpack with him"),
            ("wearing a cap", "has a topi on"),
            ("limps slightly", "walks with a slight limp")]
MISSING_TPL = [
    "Missing {who}, age {age}. Wearing a {tcolor} {titem} and {bcolor} {bitem}. {feat} Last seen near {area}.",
    "{who} aged about {age} years has not returned home. Dress: {tcolor} {titem}, {bcolor} {bitem}. {feat} Last seen at {area}.",
    "Help find a missing {who} ({age} yrs). Clothes {tcolor} {titem} with {bitem}. {feat} Seen last in {area}.",
    "{who} gum ho gaya hai, umar {age} saal. {tcolor} {titem} aur {bcolor} {bitem} pehna tha. {feat} {area} ke paas.",
]
FOUND_PERSON_TPL = [
    "A {who} around {age} years old found alone near {area}. In {tcolor} {titem} and {bcolor} {bitem}. {feat} Waiting with volunteers.",
    "Sighted: {who}, looks about {age}, confused and could not give an address. Wearing {tcolor} {titem}, {bitem} {bcolor}. {feat} Location {area}.",
    "{who} (approx {age} years) found at {area}. Has on a {tcolor} {titem}. {feat} Please contact the nearest police station.",
    "{area} mein ek {who} mila, umar {age} saal. {tcolor} {titem} pehna hua hai, {bcolor} {bitem}. {feat}",
]


# ---------------------------------------------------------------------------- noise helpers
def pick_surface(table, key, rng, tags):
    """Pick a surface form; 40 % of the time the plain English one, otherwise any variant."""
    variants = table[key]
    v = variants[0] if rng.random() < 0.4 else rng.choice(variants)
    if v in ROMAN_URDU:
        tags.add("roman_urdu")
    if v != variants[0]:
        tags.add("synonym")
    return v


def add_typo(text, rng, tags, p=0.2):
    if rng.random() > p:
        return text
    words = text.split(" ")
    cand = [i for i, w in enumerate(words) if len(w) > 5 and w.isalpha()]
    if not cand:
        return text
    i = rng.choice(cand)
    w = words[i]
    j = rng.randrange(1, len(w) - 2)
    op = rng.choice(["swap", "drop", "dup"])
    if op == "swap":
        w = w[:j] + w[j + 1] + w[j] + w[j + 2:]
    elif op == "drop":
        w = w[:j] + w[j + 1:]
    else:
        w = w[:j] + w[j] + w[j:]
    words[i] = w
    tags.add("typo")
    return " ".join(words)


def tidy(text):
    return " ".join(text.split()).replace(" .", ".").replace("..", ".")


def random_time(rng, start=datetime(2026, 10, 1), days=58):
    return start + timedelta(minutes=rng.randrange(days * 24 * 60))


def maybe_phone(rng, p=0.1):
    if rng.random() < p:
        return f" Call 03{rng.randrange(0, 5)}{rng.randrange(0, 10)}-{rng.randrange(1000000, 9999999)}."
    return ""


# ---------------------------------------------------------------------------- items
def item_base(rng):
    cat = rng.choice(ITEM_CATEGORIES)
    return {"category": cat, "color": rng.choice(COLORS),
            "brand": rng.choice(BRANDS[cat]) if BRANDS[cat] else None,
            "extra": rng.choice(EXTRAS[cat]), "area": rng.choice(list(AREAS))}


def render_item(base, status, rng, area, tags, observer_error=False, drop_brand_p=0.0):
    color = base["color"]
    if observer_error and rng.random() < 0.10 and color in CONFUSABLE:
        color = CONFUSABLE[color]
        tags.add("colour_confusion")
    item_word = pick_surface(ITEM_VARIANTS, base["category"], rng, tags)
    color_word = pick_surface(COLOR_VARIANTS, color, rng, tags)
    brand = base["brand"] if base["brand"] and rng.random() >= drop_brand_p else None
    if base["brand"] and brand is None:
        tags.add("missing_brand")
    brand_s = "" if brand is None else rng.choice([f" ({brand})", f" by {brand}", f", {brand} make"])
    extra = base["extra"][0 if status == "lost" else 1]
    if status == "found" and rng.random() < 0.3:
        extra = ""
        tags.add("missing_detail")
    tpl = rng.choice(LOST_ITEM_TPL if status == "lost" else FOUND_ITEM_TPL)
    text = tpl.format(color=color_word, item=item_word, brand=brand_s, extra=extra, area=area)
    text = add_typo(tidy(text), rng, tags)
    if status == "lost":
        text += maybe_phone(rng)
    return text, (brand if brand else None)


# ---------------------------------------------------------------------------- persons
def who_word(gender, age, rng):
    if age < 15:
        return rng.choice(["boy", "young boy", "child"] if gender == "male" else ["girl", "young girl", "child"])
    if age < 60:
        return "man" if gender == "male" else "woman"
    return "elderly man" if gender == "male" else "elderly woman"


def person_base(rng):
    group = rng.choice(["child", "child", "adult", "elderly"])
    age = {"child": rng.randint(4, 14), "adult": rng.randint(18, 50), "elderly": rng.randint(62, 85)}[group]
    return {"gender": rng.choice(["male", "female"]), "age": age,
            "tcolor": rng.choice(COLORS[:10]), "titem": rng.choice(TOPS),
            "bcolor": rng.choice(["blue", "black", "grey", "brown", "white"]),
            "bitem": rng.choice(BOTTOMS), "feat": rng.choice(FEATURES),
            "area": rng.choice(list(AREAS))}


def render_person(base, status, rng, area, tags):
    age = base["age"]
    if status == "found":
        age = max(2, age + rng.randint(-2 if age < 15 else -5, 2 if age < 15 else 5))
    tcolor = base["tcolor"]
    if status == "found" and rng.random() < 0.10 and tcolor in CONFUSABLE:
        tcolor = CONFUSABLE[tcolor]
        tags.add("colour_confusion")
    who = who_word(base["gender"], base["age"], rng)
    feat = base["feat"][0 if status == "lost" else 1]
    if status == "found" and rng.random() < 0.25:
        feat = ""
        tags.add("missing_detail")
    tpl = rng.choice(MISSING_TPL if status == "lost" else FOUND_PERSON_TPL)
    text = tpl.format(who=who, age=age,
                      tcolor=pick_surface(COLOR_VARIANTS, tcolor, rng, tags),
                      titem=pick_surface(ITEM_VARIANTS, base["titem"], rng, tags),
                      bcolor=pick_surface(COLOR_VARIANTS, base["bcolor"], rng, tags),
                      bitem=pick_surface(ITEM_VARIANTS, base["bitem"], rng, tags),
                      feat=feat, area=area)
    text = add_typo(tidy(text), rng, tags)
    if status == "lost":
        text += maybe_phone(rng)
    return text, age


# ---------------------------------------------------------------------------- build dataset
def build(n_items, n_persons, seed):
    rng = random.Random(seed)
    reports, truth = [], []
    counters = {"LI": 0, "FI": 0, "MP": 0, "FP": 0}

    def new_id(prefix):
        counters[prefix] += 1
        return f"{prefix}-{counters[prefix]:04d}"

    def phone():
        return f"03{rng.randrange(0, 5)}{rng.randrange(0, 10)}-{rng.randrange(1000000, 9999999)}"

    def add(kind, status, text, area, ts, **extra):
        prefix = {("item", "lost"): "LI", ("item", "found"): "FI",
                  ("person", "lost"): "MP", ("person", "found"): "FP"}[(kind, status)]
        rid = new_id(prefix)
        reports.append({"report_id": rid, "kind": kind, "status": status, "description": text,
                        "category": extra.get("category"), "brand": extra.get("brand"),
                        "age": extra.get("age"), "gender": extra.get("gender"),
                        "area": area, "timestamp": ts.isoformat(timespec="minutes"),
                        "contact": phone()})
        return rid

    def far_area(area):
        near = {area, *nearby_areas(area, 4)}
        return rng.choice([a for a in AREAS if a not in near])

    # ---- items
    for _ in range(n_items):
        b = item_base(rng)
        tags = set()
        t_lost = random_time(rng)
        t_found = t_lost + timedelta(hours=rng.uniform(1, 48))
        found_area = b["area"] if rng.random() < 0.5 else rng.choice(nearby_areas(b["area"], 3))
        txt_l, _ = render_item(b, "lost", rng, b["area"], tags)
        txt_f, brand_f = render_item(b, "found", rng, found_area, tags, observer_error=True,
                                     drop_brand_p=0.4)
        lid = add("item", "lost", txt_l, b["area"], t_lost, category=b["category"], brand=b["brand"])
        fid = add("item", "found", txt_f, found_area, t_found,
                  category=b["category"] if rng.random() > 0.15 else None, brand=brand_f)
        truth.append({"lost_id": lid, "found_id": fid, "kind": "item", "tags": "|".join(sorted(tags))})
        # hard negatives: same category, different colour / different place
        d1 = dict(b, color=rng.choice([c for c in COLORS if c != b["color"]]),
                  brand=rng.choice(BRANDS[b["category"]]) if BRANDS[b["category"]] else None,
                  extra=rng.choice(EXTRAS[b["category"]]))
        txt, br = render_item(d1, "found", rng, b["area"], set())
        add("item", "found", txt, b["area"], t_lost + timedelta(hours=rng.uniform(1, 48)),
            category=b["category"], brand=br)
        d2 = dict(b, extra=rng.choice(EXTRAS[b["category"]]))
        a2 = far_area(b["area"])
        txt, br = render_item(d2, "found", rng, a2, set())
        add("item", "found", txt, a2, t_lost + timedelta(days=rng.randint(3, 20)),
            category=b["category"], brand=br)

    # unmatched items (no true partner exists)
    for _ in range(n_items // 3):
        b = item_base(rng)
        add("item", "found", render_item(b, "found", rng, b["area"], set())[0], b["area"],
            random_time(rng), category=b["category"])
        b = item_base(rng)
        add("item", "lost", render_item(b, "lost", rng, b["area"], set())[0], b["area"],
            random_time(rng), category=b["category"], brand=b["brand"])

    # ---- persons
    for _ in range(n_persons):
        b = person_base(rng)
        tags = set()
        t_lost = random_time(rng)
        t_found = t_lost + timedelta(hours=rng.uniform(1, 36))
        found_area = b["area"] if rng.random() < 0.5 else rng.choice(nearby_areas(b["area"], 3))
        txt_l, age_l = render_person(b, "lost", rng, b["area"], tags)
        txt_f, age_f = render_person(b, "found", rng, found_area, tags)
        lid = add("person", "lost", txt_l, b["area"], t_lost, age=age_l, gender=b["gender"])
        fid = add("person", "found", txt_f, found_area, t_found,
                  age=age_f if rng.random() > 0.15 else None,
                  gender=b["gender"] if rng.random() > 0.15 else None)
        truth.append({"lost_id": lid, "found_id": fid, "kind": "person", "tags": "|".join(sorted(tags))})
        # hard negatives: same gender and similar age but different clothes / place
        d1 = dict(b, tcolor=rng.choice([c for c in COLORS[:10] if c != b["tcolor"]]),
                  titem=rng.choice(TOPS), age=max(3, b["age"] + rng.randint(-2, 2)))
        txt, ag = render_person(d1, "found", rng, b["area"], set())
        add("person", "found", txt, b["area"], t_lost + timedelta(hours=rng.uniform(1, 36)),
            age=ag, gender=b["gender"])
        d2 = dict(b, feat=rng.choice(FEATURES))
        a2 = far_area(b["area"])
        txt, ag = render_person(d2, "found", rng, a2, set())
        add("person", "found", txt, a2, t_lost + timedelta(days=rng.randint(3, 20)),
            age=ag, gender=b["gender"])

    for _ in range(n_persons // 3):
        b = person_base(rng)
        txt, ag = render_person(b, "found", rng, b["area"], set())
        add("person", "found", txt, b["area"], random_time(rng), age=ag, gender=b["gender"])

    df = pd.DataFrame(reports).sample(frac=1.0, random_state=seed).reset_index(drop=True)
    return df, pd.DataFrame(truth)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--items", type=int, default=200, help="number of matching item pairs")
    ap.add_argument("--persons", type=int, default=120, help="number of matching person pairs")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", default="data")
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    df, truth = build(args.items, args.persons, args.seed)
    df.to_csv(os.path.join(args.out, "reports.csv"), index=False)
    truth.to_csv(os.path.join(args.out, "ground_truth.csv"), index=False)
    print(f"Wrote {len(df)} reports and {len(truth)} true pairs to '{args.out}/'")
    print(df.groupby(["kind", "status"]).size().to_string())


if __name__ == "__main__":
    main()
