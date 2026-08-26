"""
AI/classifier.py
------------------
Complaint Classification module.

Assigns each complaint to one of the fine-grained CATEGORIES below, maps
that category to one of the 10 civic DEPARTMENTS (must match the labels in
backend/auth.py exactly, since department logins filter on this value),
and computes a PRIORITY level.

Two modes (controlled by AI/config.py -> USE_ML_MODELS):
  1. ML mode: Sentence-Transformers embeddings are compared against a
     short natural-language description of every category and the
     closest match (highest cosine similarity) is chosen.
  2. Rule mode: fast keyword matching. Always available, zero setup.
"""

from AI.config import USE_ML_MODELS

# --------------------------------------------------------------------
# 32 fine-grained categories grouped under the 10 civic departments.
# Each entry: short natural-language description used for ML matching.
# --------------------------------------------------------------------
CATEGORIES = {
    # Roads
    "Potholes": "A pothole or crater damaging the road surface.",
    "Damaged Roads": "Broken, cracked or damaged road surface or footpath.",
    "Missing Road Signs": "Missing, faded or damaged traffic and road signage.",
    "Road Markings": "Faded or missing lane markings, zebra crossings.",
    # Water
    "Water Leakage": "Water pipeline leakage or a burst water pipe.",
    "Low Water Pressure": "Low or no water pressure in the supply line.",
    "Contaminated Water": "Dirty, contaminated or unsafe drinking water supply.",
    "No Water Supply": "No water supply or a water shortage in the area.",
    # Sanitation
    "Garbage Overflow": "Overflowing garbage bins or waste collection points.",
    "Missed Garbage Collection": "Garbage or waste collection missed or delayed.",
    "Open Dumping": "Illegal open dumping of waste or construction debris.",
    # Electricity
    "Power Outage": "Power cut or electricity outage in the area.",
    "Damaged Electric Poles": "Damaged, leaning or broken electric poles.",
    "Exposed Wires": "Exposed or live electrical wires, an electrocution hazard.",
    # Environment
    "Air Pollution": "Air pollution, smoke or industrial emissions.",
    "Illegal Waste Burning": "Illegal open burning of garbage or waste.",
    "Noise Pollution": "Excessive noise pollution from construction, traffic or events.",
    # Transport
    "Bus Delays": "Public bus service delays or unreliable bus schedules.",
    "Broken Bus Shelters": "Damaged or broken bus stop shelters.",
    "Illegal Parking": "Illegal or obstructive vehicle parking.",
    # Public Health
    "Mosquito Breeding": "Mosquito breeding grounds, risk of dengue or malaria.",
    "Stagnant Water": "Stagnant water pools posing a public health hazard.",
    "Unhygienic Markets": "Unhygienic conditions in a public market.",
    # Government Services
    "Certificate Delays": "Delay in issuing birth, death, income or caste certificates.",
    "Pension Issues": "Problems or delays with pension disbursement.",
    "Document Verification": "Delay or issues with government document verification.",
    # Corruption
    "Bribery": "A demand for, or offer of, a bribe by a public official.",
    "Misuse of Public Funds": "Misuse, diversion or embezzlement of public funds.",
    "Official Misconduct": "Misconduct or abuse of power by a public official.",
    # Public Safety
    "Broken Streetlights": "A streetlight that is not working or is damaged.",
    "Abandoned Vehicles": "An abandoned or derelict vehicle on public property.",
    "Unsafe Public Spaces": "An unsafe, poorly lit or dangerous public space.",
    "Emergency": "Fire, gas leak, accident, or another life-threatening emergency.",
}

CATEGORY_TO_DEPARTMENT = {
    "Potholes": "Roads", "Damaged Roads": "Roads",
    "Missing Road Signs": "Roads", "Road Markings": "Roads",

    "Water Leakage": "Water", "Low Water Pressure": "Water",
    "Contaminated Water": "Water", "No Water Supply": "Water",

    "Garbage Overflow": "Sanitation", "Missed Garbage Collection": "Sanitation",
    "Open Dumping": "Sanitation",

    "Power Outage": "Electricity", "Damaged Electric Poles": "Electricity",
    "Exposed Wires": "Electricity",

    "Air Pollution": "Environment", "Illegal Waste Burning": "Environment",
    "Noise Pollution": "Environment",

    "Bus Delays": "Transport", "Broken Bus Shelters": "Transport",
    "Illegal Parking": "Transport",

    "Mosquito Breeding": "Public Health", "Stagnant Water": "Public Health",
    "Unhygienic Markets": "Public Health",

    "Certificate Delays": "Government Services", "Pension Issues": "Government Services",
    "Document Verification": "Government Services",

    "Bribery": "Corruption", "Misuse of Public Funds": "Corruption",
    "Official Misconduct": "Corruption",

    "Broken Streetlights": "Public Safety", "Abandoned Vehicles": "Public Safety",
    "Unsafe Public Spaces": "Public Safety", "Emergency": "Public Safety",
}

KEYWORDS = {
    "Potholes": ["pothole", "potholes", "crater in the road"],
    "Damaged Roads": ["damaged road", "broken road", "road damage", "cracked road", "footpath", "pavement", "road crack"],
    "Missing Road Signs": ["missing sign", "road sign", "traffic sign", "no signage", "signboard"],
    "Road Markings": ["road marking", "lane marking", "zebra crossing", "faded marking"],

    "Water Leakage": ["water leak", "leakage", "pipe burst", "pipeline leak", "leaking pipe"],
    "Low Water Pressure": ["low pressure", "low water pressure", "weak water flow"],
    "Contaminated Water": ["contaminated water", "dirty water", "unsafe water", "smelly water", "muddy water"],
    "No Water Supply": ["no water supply", "no water", "water shortage", "water tanker"],

    "Garbage Overflow": ["garbage overflow", "overflowing bin", "bin overflow", "garbage pile"],
    "Missed Garbage Collection": ["missed collection", "garbage not collected", "waste not collected", "five days", "collection delay"],
    "Open Dumping": ["open dumping", "illegal dumping", "dumping waste", "debris dumped"],

    "Power Outage": ["power outage", "power cut", "no power", "no electricity", "current issue", "electricity cut"],
    "Damaged Electric Poles": ["damaged pole", "electric pole", "leaning pole", "broken pole"],
    "Exposed Wires": ["exposed wire", "exposed wires", "live wire", "loose wire", "hanging wire"],

    "Air Pollution": ["air pollution", "smoke", "industrial emission", "fumes", "dust pollution"],
    "Illegal Waste Burning": ["burning garbage", "waste burning", "illegal burning", "burning waste", "burning trash"],
    "Noise Pollution": ["noise pollution", "loud noise", "noisy construction", "loudspeaker"],

    "Bus Delays": ["bus delay", "bus late", "bus not on time", "bus schedule"],
    "Broken Bus Shelters": ["bus shelter", "broken shelter", "bus stop damaged"],
    "Illegal Parking": ["illegal parking", "wrong parking", "blocked road parking", "parked illegally"],

    "Mosquito Breeding": ["mosquito", "mosquito breeding", "dengue", "malaria breeding"],
    "Stagnant Water": ["stagnant water", "standing water", "water logged", "waterlogging"],
    "Unhygienic Markets": ["unhygienic market", "dirty market", "market hygiene", "market waste"],

    "Certificate Delays": ["certificate delay", "certificate", "birth certificate", "income certificate", "caste certificate"],
    "Pension Issues": ["pension", "pension delay", "pension not received"],
    "Document Verification": ["document verification", "verification delay", "aadhar", "ration card", "document issue"],

    "Bribery": ["bribe", "bribery", "asked for money", "demanded money"],
    "Misuse of Public Funds": ["misuse of funds", "public funds", "embezzlement", "fund diversion"],
    "Official Misconduct": ["misconduct", "corrupt official", "abuse of power", "misbehaving official"],

    "Broken Streetlights": ["streetlight", "street light", "light not working", "dark street"],
    "Abandoned Vehicles": ["abandoned vehicle", "abandoned car", "derelict vehicle"],
    "Unsafe Public Spaces": ["unsafe area", "unsafe public space", "dangerous area", "poorly lit"],
}

EMERGENCY_KEYWORDS = ["fire", "gas leak", "accident", "hospital emergency", "collapse",
                       "explosion", "electric shock", "drowning", "life threatening"]

# A small set of unambiguous, high-confidence phrases checked before the
# generic keyword scoring below. Without this, a sentence like "officer
# demanded a bribe for my certificate" could tie 1-1 between "Bribery" and
# "Certificate Delays" and lose to whichever category happens to be defined
# first in the dict - these strong signals make sure the more specific,
# unambiguous word always wins.
STRONG_KEYWORDS = {
    "Bribery": ["bribe", "bribery", "bribing"],
    "Exposed Wires": ["exposed wire", "exposed wires", "live wire", "hanging live wire"],
    "Misuse of Public Funds": ["misuse of funds", "misuse of public funds", "embezzlement", "embezzled"],
    "Official Misconduct": ["misconduct", "abuse of power"],
}

# Categories that are always treated as urgent regardless of sentiment,
# because they describe an immediate safety or public-health hazard.
CRITICAL_CATEGORIES = {"Emergency", "Exposed Wires"}
HIGH_PRIORITY_CATEGORIES = {
    "Contaminated Water", "Mosquito Breeding", "Stagnant Water", "Open Dumping",
    "Air Pollution", "No Water Supply", "Power Outage", "Broken Streetlights",
    "Unsafe Public Spaces",
}
# Serious governance issues - never let these fall all the way to "Low"
# just because the sentiment happened to read as neutral.
MEDIUM_MIN_CATEGORIES = {"Bribery", "Misuse of Public Funds", "Official Misconduct"}

DEFAULT_CATEGORY = "Document Verification"  # generic civic-office catch-all

_embedder = None
_category_embeddings = None


def _load_embedder():
    """Lazy-load the sentence-transformers model, shared with duplicate.py."""
    global _embedder, _category_embeddings
    if _embedder is not None:
        return _embedder
    try:
        from sentence_transformers import SentenceTransformer
        from AI.config import SENTENCE_MODEL_NAME
        _embedder = SentenceTransformer(SENTENCE_MODEL_NAME)
        _category_embeddings = _embedder.encode(list(CATEGORIES.values()), convert_to_tensor=True)
        return _embedder
    except Exception as e:
        print(f"[classifier] Falling back to keyword mode - could not load ML model: {e}")
        _embedder = False  # mark as failed so we don't retry every call
        return False


def _classify_rule_based(text: str) -> str:
    text_lower = text.lower()

    for word in EMERGENCY_KEYWORDS:
        if word in text_lower:
            return "Emergency"

    for cat, words in STRONG_KEYWORDS.items():
        for w in words:
            if w in text_lower:
                return cat

    scores = {cat: 0 for cat in KEYWORDS}
    for cat, words in KEYWORDS.items():
        for w in words:
            if w in text_lower:
                scores[cat] += 1
    best_cat = max(scores, key=scores.get)
    if scores[best_cat] == 0:
        return DEFAULT_CATEGORY
    return best_cat


def _classify_ml(text: str):
    from sentence_transformers import util
    text_lower = text.lower()
    for word in EMERGENCY_KEYWORDS:
        if word in text_lower:
            return "Emergency"
    for cat, words in STRONG_KEYWORDS.items():
        for w in words:
            if w in text_lower:
                return cat
    query_embedding = _embedder.encode(text, convert_to_tensor=True)
    hits = util.cos_sim(query_embedding, _category_embeddings)[0]
    best_idx = int(hits.argmax())
    return list(CATEGORIES.keys())[best_idx]


def classify_complaint(text: str) -> str:
    """Returns the best-matching category name (one of the 32 in CATEGORIES)."""
    if USE_ML_MODELS:
        embedder = _load_embedder()
        if embedder:
            try:
                return _classify_ml(text)
            except Exception as e:
                print(f"[classifier] ML classification failed, using rules: {e}")
    return _classify_rule_based(text)


def get_department(category: str) -> str:
    """Returns one of the 10 department labels (must match backend/auth.py)."""
    return CATEGORY_TO_DEPARTMENT.get(category, "Government Services")


def compute_priority(text: str, category: str, sentiment: str) -> str:
    """Rule-based priority engine (safety/health hazards always win)."""
    text_lower = text.lower()
    for word in EMERGENCY_KEYWORDS:
        if word in text_lower:
            return "Critical"
    if category in CRITICAL_CATEGORIES:
        return "Critical"
    if category in HIGH_PRIORITY_CATEGORIES:
        return "High" if sentiment != "Positive" else "Medium"
    if category in MEDIUM_MIN_CATEGORIES:
        return "High" if sentiment == "Negative" else "Medium"
    if sentiment == "Negative":
        return "Medium"
    return "Low"
