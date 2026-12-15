"""Turn raw schema.org Recipe data into a tidy Recipe for the recipe collection."""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Any
from urllib.parse import urlparse

from . import uk
from .extract import clean_text, find_recipe, page_title

# Friendly names for the sites we expect most often.
SITE_NAMES = {
    "bbcgoodfood.com": "BBC Good Food",
    "bbc.co.uk": "BBC Food",
    "waitrose.com": "Waitrose",
    "deliciousmagazine.co.uk": "delicious. magazine",
    "jamieoliver.com": "Jamie Oliver",
    "olivemagazine.com": "olive magazine",
    "theguardian.com": "The Guardian",
    "sainsburysmagazine.co.uk": "Sainsbury's Magazine",
    "sainsburys.co.uk": "Sainsbury's",
    "tesco.com": "Tesco Real Food",
    "realfood.tesco.com": "Tesco Real Food",
    "nigella.com": "Nigella Lawson",
    "gousto.co.uk": "Gousto",
    "hellofresh.co.uk": "HelloFresh",
    "mobkitchen.co.uk": "MOB",
    "ottolenghi.co.uk": "Ottolenghi",
    "greatbritishchefs.com": "Great British Chefs",
}


@dataclass
class Recipe:
    title: str
    ingredients: list[str]
    instructions: list[str]
    serves: str = ""
    prep_time: str = ""
    cook_time: str = ""
    total_time: str = ""
    description: str = ""
    tags: list[str] = field(default_factory=list)
    author: str = ""
    source: str = ""
    url: str = ""
    image: str = ""

    def to_dict(self) -> dict:
        return asdict(self)

    def to_app_form(self) -> dict:
        """The fields recipe_db.recipe.recipe_add() expects (newline-separated)."""
        extras = [line for line in (self.serves, self.times_line(), self.source_line()) if line]
        return {
            "title": self.title,
            "ingredients": "\n".join(self.ingredients),
            "instructions": "\n".join(self.instructions + extras),
            "tags": "\n".join(self.tags),
        }

    def times_line(self) -> str:
        parts = [
            f"{label}: {value}" for label, value in
            (("Prep", self.prep_time), ("Cook", self.cook_time), ("Total", self.total_time))
            if value
        ]
        return " | ".join(parts)

    def source_line(self) -> str:
        if not (self.source or self.url):
            return ""
        return f"Source: {self.source} ({self.url})" if self.url else f"Source: {self.source}"

    def to_text(self) -> str:
        """Same layout as recipes/parsed_recipes/*.txt, so db_parse_bulk.py can read it."""
        lines = [self.title, "Ingredients", *self.ingredients, "Instructions", *self.instructions]
        lines += [line for line in (self.serves, self.times_line(), self.source_line()) if line]
        return "\n".join(lines) + "\n"

    def filename(self) -> str:
        slug = re.sub(r"[^a-z0-9]+", "_", self.title.lower().replace("&", "and")).strip("_")
        return f"{slug or 'recipe'}.txt"


# ----------------------------------------------------------------- helpers

def _as_list(value: Any) -> list:
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def _duration(value: Any) -> str:
    """ISO 8601 'PT1H15M' -> '1 hr 15 mins'. Non-ISO text is returned tidied."""
    text = clean_text(value[0] if isinstance(value, list) and value else value)
    m = re.fullmatch(
        r"P(?:(?P<d>\d+)D)?(?:T(?:(?P<h>\d+(?:\.\d+)?)H)?(?:(?P<m>\d+(?:\.\d+)?)M)?(?:\d+(?:\.\d+)?S)?)?",
        text, re.I,
    )
    if not m or not text or text.upper() in ("P", "PT"):
        return text
    minutes = int(float(m["d"] or 0) * 1440 + float(m["h"] or 0) * 60 + float(m["m"] or 0))
    if minutes == 0:
        return ""
    hours, mins = divmod(minutes, 60)
    parts = []
    if hours:
        parts.append(f"{hours} hr" + ("s" if hours > 1 else ""))
    if mins:
        parts.append(f"{mins} min" + ("s" if mins > 1 else ""))
    return " ".join(parts)


def _serves(value: Any) -> str:
    values = [clean_text(v) for v in _as_list(value) if clean_text(v)]
    if not values:
        return ""
    # Prefer the most descriptive form ("Makes 12 muffins" over "12").
    text = max(values, key=len)
    if re.fullmatch(r"\d+(?:\s*-\s*\d+)?", text):
        return f"Serves {text}"
    m = re.fullmatch(r"(\d+(?:\s*-\s*\d+)?)\s*(?:servings?|portions?|people)", text, re.I)
    if m:
        return f"Serves {m.group(1)}"
    if text[:1].isdigit():
        return "Serves " + re.sub(r"\s*-\s*", "-", text)
    return text[:1].upper() + text[1:]


def _instructions(value: Any) -> list[str]:
    steps: list[str] = []
    for item in _as_list(value):
        if isinstance(item, str):
            # One block of text: split on line breaks / HTML paragraphs.
            parts = re.split(r"<br\s*/?>|</p>|</li>|\n", item)
            steps += [clean_text(p) for p in parts if clean_text(p)]
        elif isinstance(item, dict):
            kind = str(item.get("@type", ""))
            if "HowToSection" in kind or "itemListElement" in item and "text" not in item:
                name = clean_text(item.get("name")).rstrip(":")
                if name:
                    steps.append(f"{name}:")
                steps += _instructions(item.get("itemListElement"))
            else:
                text = clean_text(item.get("text") or item.get("name") or item.get("description"))
                if text:
                    steps.append(text)
    # Drop leading "1." / "Step 1" numbering that some sites bake in.
    return [re.sub(r"^(?:step\s*)?\d+[.):]\s*", "", s, flags=re.I) for s in steps]


_DIETS = {
    "VegetarianDiet": "vegetarian", "VeganDiet": "vegan",
    "GlutenFreeDiet": "gluten free", "DiabeticDiet": "diabetic",
    "HalalDiet": "halal", "KosherDiet": "kosher",
    "LowCalorieDiet": "low calorie", "LowFatDiet": "low fat",
    "LowLactoseDiet": "dairy free", "LowSaltDiet": "low salt",
}


def _tags(raw: dict, author: str) -> list[str]:
    tags: list[str] = []
    for key in ("recipeCategory", "recipeCuisine", "keywords"):
        for value in _as_list(raw.get(key)):
            tags += [t.strip() for t in clean_text(value).split(",")]
    for diet in _as_list(raw.get("suitableForDiet")):
        name = clean_text(diet).rstrip("/").split("/")[-1]
        tags.append(_DIETS.get(name, name))
    seen, result = set(), []
    for tag in tags:
        tag = tag.lower()
        if len(tag) > 1 and tag != author.lower() and tag not in seen:
            seen.add(tag)
            result.append(tag)
    return result


def _author(raw: dict) -> str:
    names = [clean_text(a) for a in _as_list(raw.get("author"))]
    return ", ".join(n for n in names if n)


def _image(raw: dict) -> str:
    images = _as_list(raw.get("image"))
    if not images:
        return ""
    first = images[0]
    return clean_text(first.get("url") if isinstance(first, dict) else first)


def _site_name(url: str, raw: dict) -> str:
    host = urlparse(url).netloc.lower().removeprefix("www.")
    for domain, name in SITE_NAMES.items():
        if host == domain or host.endswith("." + domain):
            return name
    publisher = raw.get("publisher")
    if isinstance(publisher, dict) and publisher.get("name"):
        return clean_text(publisher["name"])
    return host


def _canonical_url(page: str) -> str:
    m = re.search(r'<link[^>]+rel=["\']canonical["\'][^>]*>', page, re.I)
    if m:
        href = re.search(r'href=["\']([^"\']+)', m.group(0))
        if href:
            return href.group(1)
    m = re.search(r'<meta[^>]+property=["\']og:url["\'][^>]+content=["\']([^"\']+)', page, re.I)
    return m.group(1) if m else ""


# --------------------------------------------------------------------- API

def build_recipe(page: str, url: str = "", localise: bool = True) -> Recipe:
    """Build a Recipe from a page's HTML. *url* is where the page came from."""
    raw = find_recipe(page)
    url = url or clean_text(raw.get("url")) or _canonical_url(page)
    if not url.startswith("http"):
        url = _canonical_url(page) or url

    ingredients = [clean_text(i) for i in _as_list(raw.get("recipeIngredient") or raw.get("ingredients"))]
    ingredients = [i for i in ingredients if i]
    instructions = _instructions(raw.get("recipeInstructions"))
    if localise:
        ingredients = [uk.localise(i) for i in ingredients]
        instructions = [uk.localise(s) for s in instructions]

    author = _author(raw)
    return Recipe(
        title=clean_text(raw.get("name") or raw.get("headline")) or page_title(page),
        ingredients=ingredients,
        instructions=instructions,
        serves=_serves(raw.get("recipeYield")),
        prep_time=_duration(raw.get("prepTime")),
        cook_time=_duration(raw.get("cookTime")),
        total_time=_duration(raw.get("totalTime")),
        description=clean_text(raw.get("description")),
        tags=_tags(raw, author),
        author=author,
        source=_site_name(url, raw),
        url=url,
        image=_image(raw),
    )
