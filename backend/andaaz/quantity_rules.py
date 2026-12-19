"""Deterministic quantity rules: "thoda sa ghee" -> "1-2 bada chammach".

This module is the ONLY place in Andaaz Se where a number for a quantity is
produced. The LLM never writes a number: it only points at the words the cook
said (a quote that we verify against the transcript) and at the visual hint
Nova saw in a frame. Everything here is plain Python, table driven, so every
quantity on the recipe card can be traced back to a rule id.

Input text can be Devanagari (Amazon Transcribe hi-IN output), romanised
Hinglish ("thoda sa ghee") or English, so every lexicon has all three.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import asdict, dataclass, field
from fractions import Fraction

# ---------------------------------------------------------------------------
# Units
# ---------------------------------------------------------------------------

# unit id -> (display singular Hinglish, display English, approx metric per unit, metric unit)
UNITS: dict[str, tuple[str, str, float | None, str | None]] = {
    # unit id -> (display shown on the card, short English, approx metric per unit, metric unit)
    "tsp": ("tsp", "tsp", 5, "ml"),
    "tbsp": ("tbsp", "tbsp", 15, "ml"),
    "spoon": ("household spoon (chammach)", "household spoon", 10, "ml"),
    "cup": ("tea cup", "tea cup", 150, "ml"),
    "glass": ("glass", "glass", 250, "ml"),
    "katori": ("katori (small bowl)", "small bowl", 150, "ml"),
    "handful": ("handful (mutthi)", "handful", None, None),
    "pinch": ("pinch (chutki)", "pinch", None, None),
    "piece": ("piece", "piece", None, None),
    "inch": ("inch", "inch", None, None),
    "clove": ("clove (kali)", "clove", None, None),
    "leaf": ("leaf", "leaf", None, None),
    # the classic rice/dal trick: water one finger-joint above the grain
    "finger": ("finger-joint of water above the rice (ek ungli)", "finger-joint above the grain", None, None),
    # "dugna paani": a multiple of the grain's own measure, resolved in verifier.py
    "times": ("x the rice/dal measure", "x the rice/dal measure", None, None),
    "g": ("g", "g", 1, "g"),
    "kg": ("kg", "kg", 1000, "g"),
    "ml": ("ml", "ml", 1, "ml"),
    "l": ("litre", "litre", 1000, "ml"),
}

# words -> unit id. Longest match wins, so "chhota chammach" beats "chammach".
UNIT_WORDS: dict[str, str] = {
    # teaspoon
    "chhota chammach": "tsp", "chota chammach": "tsp", "chhota chamach": "tsp", "chota chamach": "tsp",
    "छोटा चम्मच": "tsp", "छोटी चम्मच": "tsp", "teaspoon": "tsp", "tea spoon": "tsp", "tsp": "tsp",
    "टी स्पून": "tsp", "टीस्पून": "tsp",
    # tablespoon
    "bada chammach": "tbsp", "bada chamach": "tbsp", "bade chammach": "tbsp", "badi chammach": "tbsp",
    "बड़ा चम्मच": "tbsp", "बड़े चम्मच": "tbsp", "बड़ी चम्मच": "tbsp", "बडा चम्मच": "tbsp",
    "tablespoon": "tbsp", "table spoon": "tbsp", "tbsp": "tbsp", "टेबलस्पून": "tbsp", "टेबल स्पून": "tbsp",
    # generic household spoon
    "chammach": "spoon", "chamach": "spoon", "chammch": "spoon", "chamcha": "spoon", "chammachi": "spoon",
    "चम्मच": "spoon", "चमच": "spoon", "चम्मची": "spoon", "spoon": "spoon", "spoons": "spoon", "स्पून": "spoon",
    # cups and vessels
    "cup": "cup", "cups": "cup", "कप": "cup", "pyala": "cup", "pyali": "cup", "प्याला": "cup", "प्याली": "cup",
    "glass": "glass", "gilas": "glass", "gilaas": "glass", "गिलास": "glass", "ग्लास": "glass",
    "katori": "katori", "katoree": "katori", "कटोरी": "katori", "bowl": "katori",
    # hand measures
    "mutthi": "handful", "mutthi bhar": "handful", "muththi": "handful", "mutti": "handful",
    "मुट्ठी": "handful", "मुट्ठी भर": "handful", "मुठ्ठी": "handful", "handful": "handful",
    "chutki": "pinch", "chutki bhar": "pinch", "चुटकी": "pinch", "चुटकी भर": "pinch", "pinch": "pinch",
    # counts
    "piece": "piece", "pieces": "piece", "tukda": "piece", "tukde": "piece", "टुकड़ा": "piece", "टुकड़े": "piece",
    "inch": "inch", "इंच": "inch",
    "kali": "clove", "kaliyan": "clove", "कली": "clove", "कलियां": "clove", "कलियाँ": "clove", "clove": "clove", "cloves": "clove",
    "ungli": "finger", "ungal": "finger", "ungliyan": "finger", "unglii": "finger", "उंगली": "finger", "उँगली": "finger",
    "उंगल": "finger", "pora": "finger", "pore": "finger", "पोर": "finger", "पोरा": "finger", "finger": "finger", "fingers": "finger",
    "patta": "leaf", "patte": "leaf", "पत्ता": "leaf", "पत्ते": "leaf", "leaf": "leaf", "leaves": "leaf",
    # metric
    "gram": "g", "grams": "g", "gm": "g", "g": "g", "ग्राम": "g",
    "kilo": "kg", "kg": "kg", "किलो": "kg",
    "ml": "ml", "एमएल": "ml", "मिलीलीटर": "ml",
    "litre": "l", "liter": "l", "लीटर": "l",
}

# ---------------------------------------------------------------------------
# Numbers
# ---------------------------------------------------------------------------

NUMBER_WORDS: dict[str, float] = {
    "ek": 1, "एक": 1, "one": 1, "a": 1, "an": 1,
    "do": 2, "दो": 2, "two": 2,
    "teen": 3, "तीन": 3, "three": 3,
    "char": 4, "chaar": 4, "चार": 4, "four": 4,
    "paanch": 5, "panch": 5, "पांच": 5, "पाँच": 5, "five": 5,
    "chhe": 6, "chhah": 6, "छह": 6, "छः": 6, "six": 6,
    "saat": 7, "सात": 7, "seven": 7,
    "aath": 8, "आठ": 8, "eight": 8,
    "das": 10, "दस": 10, "ten": 10,
    "aadha": 0.5, "adha": 0.5, "aadhi": 0.5, "adhi": 0.5, "आधा": 0.5, "आधी": 0.5, "half": 0.5,
    "dedh": 1.5, "डेढ़": 1.5, "डेढ": 1.5,
    "dhai": 2.5, "dhaai": 2.5, "ढाई": 2.5,
    "pao": 0.25, "paav": 0.25, "पाव": 0.25, "quarter": 0.25,
}

# ---------------------------------------------------------------------------
# Ratios ("chawal se dugna paani") and pressure-cooker whistles ("teen seeti")
# ---------------------------------------------------------------------------

RATIO_WORDS: dict[str, float] = {
    "dugna": 2, "duguna": 2, "dugana": 2, "do guna": 2, "do gunaa": 2, "double": 2, "dabal": 2,
    "दुगना": 2, "दुगुना": 2, "दोगुना": 2, "दो गुना": 2, "डबल": 2,
    "dedh guna": 1.5, "डेढ़ गुना": 1.5, "डेढ गुना": 1.5,
    "dhai guna": 2.5, "ढाई गुना": 2.5,
    "teen guna": 3, "tigna": 3, "tiguna": 3, "तीन गुना": 3, "तिगुना": 3, "triple": 3,
    "utna hi": 1, "जितना चावल उतना": 1, "barabar paani": 1, "बराबर पानी": 1,
}

WHISTLE_WORDS = ["seeti", "seetiyan", "seetiya", "siti", "sitiyan", "sitti", "सीटी", "सीटियां", "सीटियाँ", "सिटी",
                 "सीटि", "whistle", "whistles"]
# "sawa do" = 2.25, "paune do" = 1.75
PREFIX_MODIFIERS: dict[str, float] = {"sawa": 0.25, "सवा": 0.25, "paune": -0.25, "पौने": -0.25}

# words that are not numbers on their own in Hinglish ("do" also means "give")
AMBIGUOUS_NUMBER_WORDS = {"do", "a", "an"}

# ---------------------------------------------------------------------------
# Vague phrases
# ---------------------------------------------------------------------------

VAGUE_PHRASES: dict[str, str] = {
    # small
    "thoda sa": "small", "thoda": "small", "thodi si": "small", "thodi": "small", "thoda thoda": "small",
    "थोड़ा सा": "small", "थोड़ा": "small", "थोड़ी सी": "small", "थोड़ी": "small", "थोडा": "small", "थोड़ासा": "small",
    "zara sa": "small", "jara sa": "small", "ज़रा सा": "small", "जरा सा": "small", "little": "small", "a little": "small",
    "a bit": "small", "bit": "small", "halka sa": "small", "हल्का सा": "small",
    # large
    "zyada": "large", "jyada": "large", "jada": "large", "ज़्यादा": "large", "ज्यादा": "large", "जादा": "large",
    "bahut": "large", "बहुत": "large", "achha khasa": "large", "अच्छा खासा": "large", "lots": "large", "a lot": "large",
    "bhar ke": "large", "भर के": "large", "bhar bhar ke": "large",
    # estimate (andaaz se)
    "andaaz se": "estimate", "andaz se": "estimate", "andaze se": "estimate", "अंदाज़ से": "estimate",
    "अंदाज से": "estimate", "अंदाजे से": "estimate", "jitna chahiye": "estimate", "जितना चाहिए": "estimate",
    "as needed": "estimate", "zaroorat ke hisaab se": "estimate", "ज़रूरत के हिसाब से": "estimate",
    # to taste
    "swaad anusaar": "to_taste", "swad anusar": "to_taste", "swadanusar": "to_taste", "स्वादानुसार": "to_taste",
    "स्वाद अनुसार": "to_taste", "swaad ke hisaab se": "to_taste", "swad ke hisab se": "to_taste",
    "स्वाद के हिसाब से": "to_taste", "to taste": "to_taste", "taste ke hisaab se": "to_taste",
}

# ---------------------------------------------------------------------------
# Ingredient categories
# ---------------------------------------------------------------------------

INGREDIENT_CATEGORIES: dict[str, list[str]] = {
    "fat": ["ghee", "घी", "oil", "tel", "तेल", "butter", "makkhan", "मक्खन", "makhan"],
    "salt": ["namak", "नमक", "salt", "kala namak", "sendha namak"],
    "sweetener": ["cheeni", "chini", "चीनी", "sugar", "shakkar", "शक्कर", "gud", "गुड़", "jaggery", "mishri", "honey", "shahad"],
    "tea": ["chai patti", "chaipatti", "चायपत्ती", "चाय पत्ती", "chai ki patti", "tea leaves", "tea", "patti", "पत्ती"],
    "liquid": ["paani", "pani", "पानी", "water", "doodh", "dudh", "दूध", "milk", "cream", "malai", "मलाई"],
    "spice_powder": ["haldi", "हल्दी", "turmeric", "mirch powder", "lal mirch", "लाल मिर्च", "masala", "मसाला",
                     "garam masala", "गरम मसाला", "dhaniya powder", "jeera powder", "elaichi powder",
                     "chai masala", "चाय मसाला", "kali mirch", "काली मिर्च", "pepper", "hing", "हींग"],
    "whole_spice": ["elaichi", "इलायची", "cardamom", "laung", "लौंग", "clove", "jeera", "जीरा", "cumin",
                    "dalchini", "दालचीनी", "cinnamon", "tej patta", "तेज पत्ता", "rai", "राई", "sarson", "saunf", "सौंफ"],
    "aromatic": ["adrak", "अदरक", "ginger", "lehsun", "lahsun", "लहसुन", "garlic", "hari mirch", "हरी मिर्च", "green chilli"],
    "herb": ["dhaniya", "धनिया", "coriander", "pudina", "पुदीना", "mint", "kasuri methi", "कसूरी मेथी",
             "curry patta", "kadi patta", "करी पत्ता", "tulsi", "तुलसी", "lemongrass", "lemon grass"],
    "nut": ["kaju", "काजू", "cashew", "badam", "बादाम", "almond", "kishmish", "किशमिश", "raisin", "pista", "पिस्ता"],
    "flour": ["atta", "आटा", "besan", "बेसन", "maida", "मैदा", "suji", "sooji", "सूजी", "rava"],
    "grain": ["chawal", "chaawal", "चावल", "rice", "basmati", "बासमती", "dal", "daal", "दाल", "arhar", "अरहर",
              "toor", "tuvar", "moong", "मूंग", "मूँग", "masoor", "मसूर", "chana dal", "चना दाल", "urad", "उड़द",
              "khichdi", "खिचड़ी", "poha", "पोहा", "daliya", "दलिया", "sabudana", "साबूदाना"],
    "solid": ["gajar", "गाजर", "carrot", "aloo", "आलू", "potato", "pyaaz", "pyaz", "प्याज", "onion",
              "tamatar", "टमाटर", "tomato", "paneer", "पनीर", "matar", "मटर", "peas"],
}

# vague class x category -> (min, max, unit)
VAGUE_RULES: dict[tuple[str, str], tuple[float, float, str]] = {
    ("small", "fat"): (1, 2, "tbsp"),
    ("small", "salt"): (0.25, 0.5, "tsp"),
    ("small", "sweetener"): (1, 2, "tsp"),
    ("small", "tea"): (1, 1.5, "tsp"),
    ("small", "liquid"): (2, 4, "tbsp"),
    ("small", "spice_powder"): (0.25, 0.5, "tsp"),
    ("small", "whole_spice"): (2, 3, "piece"),
    ("small", "aromatic"): (0.5, 1, "inch"),
    ("small", "herb"): (1, 2, "tbsp"),
    ("small", "nut"): (1, 2, "tbsp"),
    ("small", "flour"): (1, 2, "tbsp"),
    ("small", "grain"): (0.5, 1, "katori"),
    ("small", "solid"): (0.25, 0.5, "cup"),
    ("small", "default"): (1, 2, "tsp"),
    ("large", "fat"): (3, 4, "tbsp"),
    ("large", "salt"): (1, 1.5, "tsp"),
    ("large", "sweetener"): (2, 3, "tbsp"),
    ("large", "tea"): (2, 3, "tsp"),
    ("large", "liquid"): (1, 2, "cup"),
    ("large", "spice_powder"): (1, 2, "tsp"),
    ("large", "whole_spice"): (5, 6, "piece"),
    ("large", "aromatic"): (1.5, 2, "inch"),
    ("large", "herb"): (0.5, 1, "handful"),
    ("large", "nut"): (0.25, 0.5, "cup"),
    ("large", "flour"): (0.5, 1, "cup"),
    ("large", "grain"): (2, 3, "katori"),
    ("large", "solid"): (1, 2, "cup"),
    ("large", "default"): (1, 2, "tbsp"),
}
# "andaaz se" and "swaad anusaar" fall back to the "small" amounts, but are always flagged.
VAGUE_FALLBACK = {"estimate": "small", "to_taste": "small"}

# ---------------------------------------------------------------------------
# Visual hints (closed vocabulary Nova must use, see vision.py)
# ---------------------------------------------------------------------------

VISUAL_HINTS = [
    "none", "pinch", "half_spoon", "spoon_level", "spoon_heaped", "two_spoons",
    "small_handful", "handful", "splash", "pour_short", "pour_long",
    "cup_partial", "cup_full", "glass_partial", "glass_full", "two_glasses", "katori_full",
    "one_piece", "few_pieces", "grated_small", "grated_large",
]

# hint -> {category or "default": (min, max, unit)}
VISUAL_RULES: dict[str, dict[str, tuple[float, float, str]]] = {
    "pinch": {"default": (1, 2, "pinch")},
    "half_spoon": {"fat": (0.5, 0.5, "tbsp"), "liquid": (0.5, 0.5, "tbsp"), "default": (0.5, 0.5, "tsp")},
    "spoon_level": {"fat": (1, 1, "tbsp"), "liquid": (1, 1, "tbsp"), "flour": (1, 1, "tbsp"),
                    "nut": (1, 1, "tbsp"), "herb": (1, 1, "tbsp"), "default": (1, 1, "tsp")},
    "spoon_heaped": {"fat": (1.5, 2, "tbsp"), "flour": (1.5, 2, "tbsp"), "nut": (1.5, 2, "tbsp"),
                     "sweetener": (1.5, 2, "tsp"), "tea": (1.5, 2, "tsp"), "default": (1.5, 2, "tsp")},
    "two_spoons": {"fat": (2, 2, "tbsp"), "liquid": (2, 2, "tbsp"), "default": (2, 2, "tsp")},
    "small_handful": {"default": (0.25, 0.5, "handful")},
    "handful": {"default": (1, 1, "handful")},
    "splash": {"liquid": (2, 3, "tbsp"), "fat": (1, 1, "tbsp"), "default": (1, 2, "tbsp")},
    "pour_short": {"liquid": (0.25, 0.5, "cup"), "fat": (1, 2, "tbsp"), "default": (2, 4, "tbsp")},
    "pour_long": {"liquid": (1, 1.5, "cup"), "fat": (3, 4, "tbsp"), "default": (0.5, 1, "cup")},
    "cup_partial": {"default": (0.5, 0.75, "cup")},
    "cup_full": {"default": (1, 1, "cup")},
    "glass_partial": {"default": (0.5, 0.75, "glass")},
    "glass_full": {"default": (1, 1, "glass")},
    "two_glasses": {"default": (2, 2, "glass")},
    "katori_full": {"default": (1, 1, "katori")},
    "one_piece": {"aromatic": (1, 1, "inch"), "default": (1, 1, "piece")},
    "few_pieces": {"aromatic": (1, 1.5, "inch"), "whole_spice": (2, 4, "piece"), "default": (2, 4, "piece")},
    "grated_small": {"aromatic": (0.5, 1, "inch"), "default": (1, 2, "tsp")},
    "grated_large": {"aromatic": (1, 2, "inch"), "default": (1, 2, "tbsp")},
}


# ---------------------------------------------------------------------------
# Result type
# ---------------------------------------------------------------------------


@dataclass
class QuantityResult:
    amount_min: float | None
    amount_max: float | None
    unit: str | None
    source: str  # "spoken" | "visual" | "rule"
    rule_id: str
    explanation: str
    needs_confirmation: bool
    matched_text: str | None = None
    display: str = ""
    display_en: str = ""
    metric: str | None = None
    extras: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_PUNCT = re.compile(r"[\u0964\u0965,.;:!?\"'()\[\]{}…\-–—]+")
_SPACES = re.compile(r"\s+")


def normalise_text(text: str) -> str:
    """Lowercase, NFC-normalise, strip punctuation (incl. Devanagari danda)."""
    if not text:
        return ""
    text = unicodedata.normalize("NFC", text).lower()
    # nukta variants: treat ज़/ज, ड़/ड consistently by keeping NFC (lexicons contain both)
    text = _PUNCT.sub(" ", text)
    return _SPACES.sub(" ", text).strip()


def _contains_phrase(haystack: str, phrase: str) -> bool:
    return re.search(r"(?<![\w\u0900-\u097f])" + re.escape(phrase) + r"(?![\w\u0900-\u097f])", haystack) is not None


def _find_longest(haystack: str, lexicon: dict[str, str]) -> tuple[str, str] | None:
    best = None
    for phrase, value in lexicon.items():
        if _contains_phrase(haystack, phrase) and (best is None or len(phrase) > len(best[0])):
            best = (phrase, value)
    return best


def categorise(ingredient: str | None) -> str:
    """Map a free-text ingredient name to a rule category."""
    if not ingredient:
        return "default"
    norm = normalise_text(ingredient)
    best: tuple[int, str] | None = None
    for category, words in INGREDIENT_CATEGORIES.items():
        for word in words:
            if _contains_phrase(norm, word) and (best is None or len(word) > best[0]):
                best = (len(word), category)
    return best[1] if best else "default"


def _fmt_number(x: float) -> str:
    frac = Fraction(x).limit_denominator(4)
    whole, rem = divmod(frac.numerator, frac.denominator)
    if rem == 0:
        return str(whole)
    rem_str = {(1, 4): "¼", (1, 2): "½", (3, 4): "¾"}.get((rem, frac.denominator), f"{rem}/{frac.denominator}")
    return rem_str if whole == 0 else f"{whole}{rem_str}"


def _fmt_range(lo: float, hi: float) -> str:
    return _fmt_number(lo) if lo == hi else f"{_fmt_number(lo)}–{_fmt_number(hi)}"


def _decorate(result: QuantityResult) -> QuantityResult:
    if result.unit is None or result.amount_min is None:
        result.display = result.display or "as needed (andaaz se)"
        result.display_en = result.display_en or "as needed"
        return result
    hi_name, en_name, per_unit, metric_unit = UNITS[result.unit]
    rng = _fmt_range(result.amount_min, result.amount_max or result.amount_min)
    prefix = "about " if result.source != "spoken" else ""
    result.display = f"{prefix}{rng} {hi_name}"
    result.display_en = f"{prefix}{rng} {en_name}"
    if per_unit and metric_unit and result.unit not in ("g", "kg", "ml", "l"):
        lo = result.amount_min * per_unit
        hi = (result.amount_max or result.amount_min) * per_unit
        result.metric = f"{int(round(lo))}–{int(round(hi))} {metric_unit}" if lo != hi else f"{int(round(lo))} {metric_unit}"
    return result


# ---------------------------------------------------------------------------
# Parsing explicit amounts ("do chammach", "1/2 cup", "डेढ़ कप")
# ---------------------------------------------------------------------------

_NUM_RE = r"(\d+(?:\.\d+)?(?:\s*/\s*\d+)?)"


def _parse_numeric_token(tok: str) -> float | None:
    tok = tok.replace(" ", "")
    if "/" in tok:
        a, b = tok.split("/", 1)
        try:
            return float(a) / float(b) if float(b) else None
        except ValueError:
            return None
    try:
        return float(tok)
    except ValueError:
        return None


def _parse_explicit(norm: str) -> tuple[float, str, str] | None:
    """Return (amount, unit, matched_text) when a number is directly followed by a unit."""
    unit_alts = "|".join(sorted((re.escape(u) for u in UNIT_WORDS), key=len, reverse=True))
    number_alts = "|".join(sorted((re.escape(w) for w in NUMBER_WORDS), key=len, reverse=True))
    prefix_alts = "|".join(re.escape(p) for p in PREFIX_MODIFIERS)
    pattern = re.compile(
        rf"(?<![\w\u0900-\u097f])(?:(?P<prefix>{prefix_alts})\s+)?"
        rf"(?P<num>{_NUM_RE}|{number_alts})\s+"
        rf"(?:(?:bade|bada|badi|chhota|chota|chhoti|बड़े|बड़ा|बड़ी|छोटा|छोटी)\s+)?"
        rf"(?P<unit>{unit_alts})(?![\w\u0900-\u097f])"
    )
    best = None
    for m in pattern.finditer(norm):
        num_txt = m.group("num")
        value = NUMBER_WORDS.get(num_txt)
        if value is None:
            value = _parse_numeric_token(num_txt)
        if value is None:
            continue
        if m.group("prefix"):
            value = value + PREFIX_MODIFIERS[m.group("prefix")]
        unit_txt = m.group("unit")
        # re-check size words just before the unit: "do bade chammach" -> tbsp
        span = m.group(0)
        unit = UNIT_WORDS[unit_txt]
        if unit == "spoon":
            if re.search(r"(bade|bada|badi|बड़े|बड़ा|बड़ी)\s+", span):
                unit = "tbsp"
            elif re.search(r"(chhota|chota|chhoti|छोटा|छोटी)\s+", span):
                unit = "tsp"
        candidate = (value, unit, span)
        if best is None or len(span) > len(best[2]):
            best = candidate
    return best


def _parse_count(norm: str, ingredient: str | None) -> tuple[float, str] | None:
    """'do elaichi', 'teen laung', '2 pyaaz' -> count of pieces of the ingredient itself."""
    if not ingredient:
        return None
    cat = categorise(ingredient)
    if cat not in ("whole_spice", "solid", "aromatic"):
        return None
    ing_words = [w for words in INGREDIENT_CATEGORIES.values() for w in words if _contains_phrase(normalise_text(ingredient), w)]
    number_alts = "|".join(sorted((re.escape(w) for w in NUMBER_WORDS), key=len, reverse=True))
    for word in sorted(ing_words, key=len, reverse=True):
        m = re.search(
            rf"(?<![\w\u0900-\u097f])(?P<num>\d+|{number_alts})\s+(?:\S+\s+)?{re.escape(word)}(?![\w\u0900-\u097f])", norm
        )
        if m:
            tok = m.group("num")
            if tok in AMBIGUOUS_NUMBER_WORDS and tok != "do":
                continue
            value = NUMBER_WORDS.get(tok) or _parse_numeric_token(tok)
            if value:
                return value, m.group(0)
    return None


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def resolve(text: str | None, ingredient: str | None = None, visual_hint: str | None = None) -> QuantityResult | None:
    """Turn what was said (and/or what was seen) into a quantity.

    Priority:
      1. Explicit spoken amount + unit  -> source "spoken", no confirmation needed.
      2. Spoken count of whole items    -> source "spoken".
      3. Vague phrase + visual hint     -> source "visual", needs confirmation.
      4. Visual hint only               -> source "visual", needs confirmation.
      5. Vague phrase only              -> source "rule", needs confirmation.
      6. Nothing usable                 -> None (the caller flags the step).
    """
    norm = normalise_text(text or "")
    category = categorise(ingredient)
    hint = visual_hint if visual_hint in VISUAL_RULES else None

    if norm and category == "liquid":
        ratio = _find_longest(norm, {k: str(v) for k, v in RATIO_WORDS.items()})
        if ratio:
            phrase, factor = ratio[0], float(ratio[1])
            return _decorate(QuantityResult(
                amount_min=factor, amount_max=factor, unit="times", source="spoken",
                rule_id="S-RATIO", explanation=f'Cook said "{phrase}" ({_fmt_number(factor)} x the rice/dal measure)',
                needs_confirmation=False, matched_text=phrase, extras={"ratio": factor},
            ))

    if norm:
        explicit = _parse_explicit(norm)
        if explicit:
            value, unit, matched = explicit
            res = QuantityResult(
                amount_min=value, amount_max=value, unit=unit, source="spoken",
                rule_id=f"S-EXPLICIT-{unit.upper()}",
                explanation=f'Cook said "{matched}"',
                needs_confirmation=unit == "spoon",  # plain "chammach" is ambiguous (tsp or tbsp?)
                matched_text=matched,
            )
            if unit == "spoon":
                res.explanation += " (teaspoon or tablespoon? please confirm)"
            return _decorate(res)

        count = _parse_count(norm, ingredient)
        if count:
            value, matched = count
            unit = "inch" if category == "aromatic" else "piece"
            return _decorate(QuantityResult(
                amount_min=value, amount_max=value, unit=unit, source="spoken",
                rule_id=f"S-COUNT-{unit.upper()}", explanation=f'Cook said "{matched}"',
                needs_confirmation=category == "aromatic", matched_text=matched,
            ))

    vague = _find_longest(norm, VAGUE_PHRASES) if norm else None
    # a bare unit without a number ("mutthi bhar", "chutki bhar") is a vague amount of that unit
    bare_unit = _find_longest(norm, {k: v for k, v in UNIT_WORDS.items() if v in ("handful", "pinch", "finger")}) if norm else None

    if hint and hint != "none":
        table = VISUAL_RULES[hint]
        lo, hi, unit = table.get(category, table["default"])
        said = f' + cook said "{vague[0]}"' if vague else ""
        return _decorate(QuantityResult(
            amount_min=lo, amount_max=hi, unit=unit, source="visual",
            rule_id=f"V-{hint.upper()}-{category.upper()}",
            explanation=f"Seen in the video frame: {hint.replace('_', ' ')}{said} ({category})",
            needs_confirmation=True, matched_text=vague[0] if vague else None,
            extras={"vague_class": vague[1] if vague else None},
        ))

    if bare_unit:
        phrase, unit = bare_unit
        return _decorate(QuantityResult(
            amount_min=1, amount_max=1, unit=unit, source="spoken",
            rule_id=f"S-BARE-{unit.upper()}", explanation=f'Cook said "{phrase}"',
            needs_confirmation=unit == "handful", matched_text=phrase,
        ))

    if vague:
        phrase, vclass = vague
        base = VAGUE_FALLBACK.get(vclass, vclass)
        lo, hi, unit = VAGUE_RULES.get((base, category), VAGUE_RULES[(base, "default")])
        res = QuantityResult(
            amount_min=lo, amount_max=hi, unit=unit, source="rule",
            rule_id=f"R-{vclass.upper()}-{category.upper()}",
            explanation=f'Cook said "{phrase}": fixed rule for {category}',
            needs_confirmation=True, matched_text=phrase, extras={"vague_class": vclass},
        )
        res = _decorate(res)
        if vclass == "to_taste":
            res.display = f"to taste (start with {res.display.replace('about ', '')})"
            res.display_en = f"to taste (start with {res.display_en.replace('about ', '')})"
        return res

    return None


def parse_whistles(text: str | None) -> int | None:
    """'teen seeti aane do' / '3 सीटी' -> 3. Pressure-cooker time is counted in whistles, not minutes."""
    norm = normalise_text(text or "")
    if not norm:
        return None
    number_alts = "|".join(sorted((re.escape(w) for w in NUMBER_WORDS), key=len, reverse=True))
    whistle_alts = "|".join(sorted((re.escape(w) for w in WHISTLE_WORDS), key=len, reverse=True))
    m = re.search(
        rf"(?<![\w\u0900-\u097f])(?P<num>\d+|{number_alts})\s+(?:\S+\s+)?(?:{whistle_alts})(?![\w\u0900-\u097f])", norm
    )
    if not m:
        return None
    tok = m.group("num")
    value = NUMBER_WORDS.get(tok) or _parse_numeric_token(tok)
    if not value or value != int(value) or not 1 <= value <= 15:
        return None
    return int(value)


def scale_ratio(factor: float, grain_min: float, grain_max: float | None) -> tuple[float, float]:
    """'dugna paani' after '2 glass chawal' -> (4, 4): the water uses the grain's own unit."""
    return factor * grain_min, factor * (grain_max if grain_max is not None else grain_min)


def explain_rules_table() -> list[dict]:
    """Flat table of every rule, used by the README and the /rules API endpoint."""
    rows = []
    for (vclass, cat), (lo, hi, unit) in VAGUE_RULES.items():
        rows.append({"rule_id": f"R-{vclass.upper()}-{cat.upper()}", "when": f"{vclass} phrase + {cat}",
                     "gives": f"{_fmt_range(lo, hi)} {UNITS[unit][1]}"})
    for hint, table in VISUAL_RULES.items():
        for cat, (lo, hi, unit) in table.items():
            rows.append({"rule_id": f"V-{hint.upper()}-{cat.upper()}", "when": f"frame shows {hint} ({cat})",
                         "gives": f"{_fmt_range(lo, hi)} {UNITS[unit][1]}"})
    return rows
