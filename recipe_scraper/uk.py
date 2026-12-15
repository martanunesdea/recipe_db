"""Make recipe text suit a UK cook: metric units, UK oven settings, UK names.

UK sites (BBC Good Food, Jamie Oliver, ...) already write metric, so for them
this mostly tidies spelling ("tablespoons" -> "tbsp"). It does real work on
US recipes: "2 cups all-purpose flour" -> "250g (2 cups) plain flour",
"bake at 350°F" -> "bake at 180C/160C fan/gas 4".

The original measurement is kept in brackets so nothing is lost if a
conversion is rough (cups of a dry ingredient depend on how it is packed).
"""
from __future__ import annotations

import re
from fractions import Fraction

# ---------------------------------------------------------------- quantities

_UNICODE_FRACTIONS = {
    "½": "1/2", "⅓": "1/3", "⅔": "2/3", "¼": "1/4", "¾": "3/4",
    "⅕": "1/5", "⅖": "2/5", "⅗": "3/5", "⅘": "4/5", "⅙": "1/6",
    "⅚": "5/6", "⅛": "1/8", "⅜": "3/8", "⅝": "5/8", "⅞": "7/8",
}


def ascii_fractions(text: str) -> str:
    """'1½ tsp' -> '1 1/2 tsp'."""
    for char, ascii_ in _UNICODE_FRACTIONS.items():
        text = re.sub(rf"(\d)\s*{char}", rf"\1 {ascii_}", text)
        text = text.replace(char, ascii_)
    return text.replace("⁄", "/")  # fraction slash


# A number: "2", "2.5", "1/2", "1 1/2"
_NUM = r"(?:\d+\s+\d+/\d+|\d+/\d+|\d+(?:\.\d+)?)"
# A quantity: a number or a range "2-3", "2 to 3"
_QTY = rf"(?P<qty>{_NUM}(?:\s*(?:-|–|to)\s*{_NUM})?)"


def _to_number(text: str) -> float:
    total = Fraction(0)
    for part in text.split():
        total += Fraction(part)
    return float(total)


def _round_metric(value: float) -> str:
    if value >= 1000:
        return f"{round(value / 50) * 50:,.0f}".replace(",", "")
    if value >= 100:
        return f"{round(value / 5) * 5:.0f}"
    if value >= 10:
        return f"{round(value):.0f}"
    return f"{round(value, 1):g}"


def _fmt_mass(grams: float) -> str:
    if grams >= 1000:
        return f"{round(grams / 1000, 2):g}kg"
    return f"{_round_metric(grams)}g"


def _fmt_volume(ml: float) -> str:
    if ml >= 1000:
        return f"{round(ml / 1000, 2):g} litres"
    return f"{_round_metric(ml)}ml"


def _convert_range(qty: str, factor: float, fmt) -> str:
    parts = re.split(r"\s*(?:-|–|to)\s*", qty)
    values = [_to_number(p) * factor for p in parts]
    if len(values) == 1:
        return fmt(values[0])
    low, high = (fmt(v) for v in values)
    # "200-250g" rather than "200g-250g"
    unit = re.sub(r"^[\d.]+", "", high)
    if low.endswith(unit):
        low = low[: -len(unit)] if unit else low
    return f"{low}-{high}"


# Grams in one US cup, for dry ingredients where weight is what UK cooks use.
# Matched against the rest of the ingredient line, first match wins.
_CUP_WEIGHTS = [
    ("icing sugar", 120), ("powdered sugar", 120), ("confectioners", 120),
    ("brown sugar", 200), ("caster sugar", 200), ("superfine sugar", 200),
    ("sugar", 200),
    ("flour", 125), ("cornflour", 120), ("cornstarch", 120),
    ("cocoa", 85), ("oats", 90), ("breadcrumbs", 60), ("panko", 50),
    ("butter", 225), ("rice", 185), ("quinoa", 170), ("couscous", 180),
    ("lentils", 200), ("chocolate chips", 175), ("raisins", 150),
    ("sultanas", 150), ("ground almonds", 100), ("almond flour", 100),
    ("grated", 100), ("shredded", 100), ("parmesan", 100),
    ("cheese", 115), ("nuts", 140), ("walnuts", 120), ("pecans", 110),
]
_ML_PER_CUP = 240

# unit pattern, factor to grams/ml, formatter
_UNITS = [
    (r"(?:fl\.?\s?oz|fluid ounces?)", 29.57, _fmt_volume),
    (r"(?:oz|ounces?)", 28.35, _fmt_mass),
    (r"(?:lbs?|pounds?)", 453.6, _fmt_mass),
    (r"(?:quarts?|qts?)", 946, _fmt_volume),
    (r"sticks?(?= (?:of )?(?:unsalted |salted )?butter)", 113, _fmt_mass),
]

_TBSP = re.compile(r"\b(?:tablespoons?|tbsps?|tbs|tbls?)\b\.?", re.I)
_TSP = re.compile(r"\b(?:teaspoons?|tsps?)\b\.?", re.I)


def _cup_replacement(match: re.Match, rest_of_line: str) -> str:
    qty, original = match.group("qty"), match.group(0)
    rest = rest_of_line.lower()
    for word, grams in _CUP_WEIGHTS:
        if word in rest:
            return f"{_convert_range(qty, grams, _fmt_mass)} ({original.strip()})"
    return f"{_convert_range(qty, _ML_PER_CUP, _fmt_volume)} ({original.strip()})"


def metric_quantities(text: str) -> str:
    """Convert imperial/US quantities in a line to metric, keeping the original."""
    text = ascii_fractions(text)
    for unit, factor, fmt in _UNITS:
        pattern = re.compile(rf"\b{_QTY}\s*-?{unit}\b\.?", re.I)
        text = pattern.sub(
            lambda m, f=factor, fm=fmt: (
                f"{_convert_range(m.group('qty'), f, fm)} ({m.group(0).strip()})"
            ),
            text,
        )
    cup = re.compile(rf"\b{_QTY}\s*(?:US\s+)?cups?\b", re.I)
    out, last = [], 0
    for m in cup.finditer(text):
        out.append(text[last:m.start()])
        out.append(_cup_replacement(m, text[m.end():]))
        last = m.end()
    out.append(text[last:])
    text = "".join(out)

    # "9-inch tin" / "9 x 13 inch dish"
    text = re.sub(
        rf"\b(?P<a>{_NUM})\s*(?:x|×)\s*(?P<b>{_NUM})[\s-]*(?:inch(?:es)?|in\.|\")",
        lambda m: f"{round(_to_number(m['a']) * 2.54)} x "
                  f"{round(_to_number(m['b']) * 2.54)}cm",
        text,
    )
    text = re.sub(
        rf"\b(?P<a>{_NUM})[\s-]*(?:inch(?:es)?|in\.|\")",
        lambda m: f"{_cm(_to_number(m['a']))}",
        text,
    )
    # "85 g" -> "85g", "50 ml" -> "50ml"
    text = re.sub(r"(\d)\s+(g|kg|ml|cl)\b", r"\1\2", text)
    # tidy UK spoon abbreviations
    text = _TBSP.sub("tbsp", text)
    text = _TSP.sub("tsp", text)
    return text


def _cm(inches: float) -> str:
    cm = inches * 2.54
    return f"{round(cm, 1):g}cm" if cm < 5 else f"{round(cm)}cm"


# --------------------------------------------------------------- temperatures

# Standard UK oven conversions: conventional C -> gas mark.
_GAS = [(130, "1/2"), (140, "1"), (150, "2"), (170, "3"), (180, "4"),
        (190, "5"), (200, "6"), (220, "7"), (230, "8"), (240, "9")]


def _gas_mark(celsius: int) -> str:
    return min(_GAS, key=lambda pair: abs(pair[0] - celsius))[1]


def _oven(celsius: float) -> str:
    c = int(round(celsius / 10) * 10)
    return f"{c}C/{c - 20}C fan/gas {_gas_mark(c)}"


_FAHRENHEIT = re.compile(
    r"(?P<f>\d{3})\s*(?:°|º|degrees?)?\s*F(?:ahrenheit)?\b"
    r"(?:\s*\(\s*\d{2,3}\s*(?:°|º|degrees?)?\s*C(?:elsius)?\s*\))?",
)


def uk_temperatures(text: str) -> str:
    """'350°F' -> '180C/160C fan/gas 4'. Low temperatures (food/sugar) -> C only."""
    def replace(m: re.Match) -> str:
        f = int(m["f"])
        c = (f - 32) * 5 / 9
        if f >= 250:  # an oven
            return _oven(c)
        return f"{round(c)}C"
    return _FAHRENHEIT.sub(replace, text)


# ------------------------------------------------------------------- language

# US -> UK cooking words. Order matters: longer phrases first.
_WORDS = [
    ("all-purpose flour", "plain flour"), ("all purpose flour", "plain flour"),
    ("self-rising flour", "self-raising flour"), ("bread flour", "strong white bread flour"),
    ("heavy whipping cream", "double cream"), ("heavy cream", "double cream"),
    ("light cream", "single cream"),
    ("half-and-half", "single cream"), ("half and half", "single cream"),
    ("confectioners' sugar", "icing sugar"), ("confectioners sugar", "icing sugar"),
    ("powdered sugar", "icing sugar"), ("superfine sugar", "caster sugar"),
    ("granulated sugar", "caster sugar"), ("light brown sugar", "light soft brown sugar"),
    ("dark brown sugar", "dark muscovado sugar"),
    ("baking soda", "bicarbonate of soda"), ("cornstarch", "cornflour"),
    ("semisweet chocolate", "dark chocolate"), ("bittersweet chocolate", "dark chocolate"),
    ("ground beef", "beef mince"), ("ground pork", "pork mince"),
    ("ground turkey", "turkey mince"), ("ground lamb", "lamb mince"),
    ("ground chicken", "chicken mince"),
    ("garbanzo beans", "chickpeas"), ("navy beans", "haricot beans"),
    ("lima beans", "butter beans"), ("fava beans", "broad beans"),
    ("snow peas", "mangetout"), ("bell peppers", "peppers"), ("bell pepper", "pepper"),
    ("green onions", "spring onions"), ("green onion", "spring onion"),
    ("scallions", "spring onions"), ("scallion", "spring onion"),
    ("cilantro", "coriander"), ("arugula", "rocket"),
    ("eggplants", "aubergines"), ("eggplant", "aubergine"),
    ("zucchinis", "courgettes"), ("zucchini", "courgette"),
    ("rutabaga", "swede"), ("golden raisins", "sultanas"),
    ("shrimp", "prawns"), ("canola oil", "rapeseed oil"),
    ("broiler", "grill"), ("broil", "grill"), ("skillet", "frying pan"),
    ("stovetop", "hob"), ("plastic wrap", "cling film"),
    ("aluminum foil", "foil"), ("parchment paper", "baking parchment"),
    ("cookie sheet", "baking sheet"), ("sheet pan", "baking tray"),
    ("ketchup", "tomato ketchup"), ("chili powder", "chilli powder"),
    ("chili flakes", "chilli flakes"), ("red pepper flakes", "chilli flakes"),
    ("chiles", "chillies"), ("chilies", "chillies"),
]
_WORD_PATTERNS = [
    (re.compile(rf"\b{re.escape(us)}\b", re.I), uk) for us, uk in _WORDS
]


def _match_case(original: str, replacement: str) -> str:
    if original[:1].isupper():
        return replacement[:1].upper() + replacement[1:]
    return replacement


def uk_words(text: str) -> str:
    for pattern, uk in _WORD_PATTERNS:
        # skip when the UK word is already there ("tomato ketchup")
        text = pattern.sub(
            lambda m, uk=uk: m.group(0) if text_has(text, m, uk) else _match_case(m.group(0), uk),
            text,
        )
    return text


def text_has(text: str, m: re.Match, uk: str) -> bool:
    """True when the match is already part of its UK replacement."""
    us = m.group(0).lower()
    idx = uk.lower().find(us)
    if idx < 0:
        return False
    start = m.start() - idx
    return text[start:start + len(uk)].lower() == uk.lower()


# ------------------------------------------------------- both units given

_RANGE = rf"~?{_NUM}(?:\s*(?:-|–)\s*{_NUM})?"
_METRIC = rf"{_RANGE}\s*(?:kg|g|ml|cl|litres?|l|cm|mm)\b|\d{{2,3}}\s*(?:°\s*C|C°?)(?![a-z])"
_IMPERIAL = (
    rf"{_RANGE}\s*(?:fl\.?\s?oz|oz|ounces?|lbs?|pounds?|cups?|inch(?:es)?|in\.|\")"
    rf"|\d{{3}}\s*(?:°|º|degrees?)?\s*F(?:ahrenheit)?\b"
)
_PAIRS = [
    re.compile(rf"(?P<m>{_METRIC})\s*/\s*(?:{_IMPERIAL})", re.I),
    re.compile(rf"(?:{_IMPERIAL})\s*/\s*(?P<m>{_METRIC})", re.I),
    re.compile(rf"(?:{_IMPERIAL})\s*\(\s*(?P<m>{_METRIC})\s*\)", re.I),
    re.compile(rf"(?P<m>{_METRIC})\s*\(\s*(?:{_IMPERIAL})\s*\)", re.I),
]


def drop_paired_imperial(text: str) -> str:
    """'180°C/350°F' -> '180°C', '2 oz (57g)' -> '57g': the site did the work."""
    for pattern in _PAIRS:
        text = pattern.sub(lambda m: m["m"], text)
    return text


def _tidy(text: str) -> str:
    text = re.sub(r"\(\(([^()]*)\)\)", r"(\1)", text)   # ((note)) -> (note)
    text = re.sub(r"\(\s*[,;]\s*", "(", text)          # (, unsweetened
    text = re.sub(r"\b([a-z][a-z ]*?) / \1\b", r"\1", text, flags=re.I)  # plain / plain
    text = re.sub(r"(\d+)\s*°\s*C\b|(\d+)C°", lambda m: f"{m[1] or m[2]}C", text)
    return re.sub(r"\s{2,}", " ", text).strip()


# ----------------------------------------------------------------------- API

def localise(text: str) -> str:
    """Apply every UK conversion to one ingredient or instruction line."""
    text = drop_paired_imperial(ascii_fractions(text))
    text = uk_temperatures(text)
    text = metric_quantities(text)
    return _tidy(uk_words(text))
