"""Domain lexicon: synonyms, spelling variants and Roman-Urdu words.

Every surface form (left) is mapped to a canonical concept (key). This is what lets the
system connect "dark blue sweatshirt" with "navy hoodie" or "kala bag" with "black backpack".
"""

COLOR_VARIANTS = {
    "black": ["black", "jet black", "charcoal", "kala", "kaala", "kali", "کالا", "کالی", "سیاہ"],
    "white": ["white", "off white", "cream", "safaid", "safed", "سفید"],
    "blue": ["blue", "navy", "navy blue", "dark blue", "sky blue", "light blue",
             "royal blue", "neela", "nila", "نیلا", "نیلی"],
    "red": ["red", "maroon", "crimson", "laal", "lal", "لال", "سرخ"],
    "green": ["green", "olive", "dark green", "hara", "hari", "ہرا", "ہری", "سبز"],
    "yellow": ["yellow", "mustard", "peela", "پیلا", "پیلی"],
    "grey": ["grey", "gray", "slate", "bhoora", "سلیٹی"],
    "brown": ["brown", "tan", "khaki", "beige", "coffee", "بھورا", "بھوری", "خاکی"],
    "pink": ["pink", "gulabi", "rose", "گلابی"],
    "purple": ["purple", "violet", "jamni", "جامنی"],
    "orange": ["orange", "narangi", "نارنجی"],
    "golden": ["golden", "gold", "سنہری"],
    "silver": ["silver", "چاندی"],
}

ITEM_VARIANTS = {
    # clothing (upper body)
    "hoodie": ["hoodie", "hoody", "sweatshirt", "pullover", "hooded jacket", "ہوڈی"],
    "sweater": ["sweater", "jersey", "cardigan", "سویٹر"],
    "jacket": ["jacket", "coat", "windcheater", "جیکٹ", "کوٹ"],
    "shirt": ["shirt", "t shirt", "tshirt", "tee", "polo", "قمیض", "شرٹ"],
    "shalwar_kameez": ["shalwar kameez", "salwar kameez", "shalwar qameez", "shalwar suit",
                       "kameez", "qameez", "شلوار قمیض", "شلوار سوٹ"],
    "kurta": ["kurta", "kurtah", "کرتا", "کرتہ"],
    # clothing (lower body, footwear, head)
    "jeans": ["jeans", "denim", "jean pant", "جینز"],
    "trousers": ["trousers", "trouser", "pants", "pant", "track pants", "پتلون", "ٹراؤزر"],
    "shoes": ["shoes", "sneakers", "joggers", "trainers", "boots", "جوتے", "جوتا"],
    "sandals": ["sandals", "slippers", "chappal", "chappals", "flip flops", "چپل", "سینڈل"],
    "cap": ["cap", "topi", "baseball cap", "ٹوپی"],
    "shawl": ["shawl", "chadar", "chaddar", "چادر", "شال"],
    # things people lose
    "phone": ["phone", "mobile", "mobile phone", "cellphone", "cell phone", "smartphone", "فون", "موبائل"],
    "wallet": ["wallet", "purse", "billfold", "money pouch", "بٹوہ", "پرس"],
    "backpack": ["backpack", "rucksack", "school bag", "schoolbag", "knapsack", "bagpack",
                 "bag", "بیگ", "بستہ", "اسکول بیگ"],
    "handbag": ["handbag", "hand bag", "ladies bag", "shoulder bag", "tote", "ہینڈ بیگ"],
    "laptop": ["laptop", "notebook computer", "macbook", "لیپ ٹاپ"],
    "keys": ["keys", "key ring", "keychain", "bunch of keys", "chabi", "chabian", "چابی", "چابیاں"],
    "watch": ["watch", "wristwatch", "wrist watch", "ghari", "گھڑی"],
    "glasses": ["glasses", "spectacles", "eyeglasses", "specs", "chasma", "چشمہ", "عینک"],
    "umbrella": ["umbrella", "chatri", "چھتری"],
    "bottle": ["bottle", "water bottle", "flask", "thermos", "بوتل"],
    "earbuds": ["earbuds", "airpods", "earphones", "headphones", "ایئربڈز", "ہیڈفون"],
}

# Items in the same family get partial credit (e.g. a "handbag" vs a "backpack").
ITEM_FAMILY = {
    "hoodie": "top", "sweater": "top", "jacket": "top", "shirt": "top", "kurta": "top",
    "jeans": "bottom", "trousers": "bottom",
    "shoes": "footwear", "sandals": "footwear",
    "backpack": "bag", "handbag": "bag",
}

# Variants that are Roman-Urdu (used only to tag noise in the synthetic data).
ROMAN_URDU = {
    "kala", "kaala", "kali", "safaid", "safed", "neela", "nila", "laal", "lal", "hara",
    "hari", "peela", "bhoora", "gulabi", "jamni", "narangi", "topi", "chadar", "chaddar",
    "chappal", "chappals", "chabi", "chabian", "ghari", "chasma", "chatri", "kameez",
    "qameez", "kurtah",
}

MALE_WORDS = {"boy", "man", "male", "gentleman", "guy", "ladka", "banda", "he", "his", "him", "لڑکا", "مرد", "آدمی"}
FEMALE_WORDS = {"girl", "woman", "female", "lady", "ladki", "larki", "aurat", "she", "her", "لڑکی", "عورت", "خاتون"}

BRAND_ALIASES = {
    "iphone": "apple", "apple": "apple", "airpods": "apple", "macbook": "apple",
    "samsung": "samsung", "infinix": "infinix", "oppo": "oppo", "vivo": "vivo",
    "xiaomi": "xiaomi", "redmi": "xiaomi", "tecno": "tecno",
}

# Words removed before similarity (domain stop-words: they carry no matching signal).
STOPWORDS = {
    "a", "an", "the", "of", "at", "in", "on", "near", "my", "was", "is", "it", "its",
    "with", "and", "for", "to", "i", "me", "he", "she", "his", "her", "him", "they",
    "around", "about", "last", "seen", "lost", "found", "missing", "please", "help",
    "contact", "anyone", "who", "this", "that", "ke", "ka", "ki", "se", "par", "paas",
    "hai", "ho", "gaya", "gayi", "mil", "kho", "mera", "meri", "ne", "hain", "or", "aur",
    "wearing", "wore", "dress", "clothes", "has", "have", "had", "been", "by", "from",
    "owner", "can", "describe", "claim", "today", "probably", "evening", "dropped",
    "میرا", "میری", "کے", "کا", "کی", "کو", "سے", "پر", "پاس", "ہے", "ہیں", "ہو",
    "گیا", "گئی", "گم", "ملا", "ملی", "اور", "میں", "پہنا", "پہنی", "تھا", "تھی",
}
