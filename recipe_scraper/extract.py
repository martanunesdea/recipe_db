"""Find the recipe in a page's HTML.

Nearly every recipe site (BBC Good Food, Jamie Oliver, Waitrose, delicious.,
Olive, Guardian, Sainsbury's, ...) publishes its recipe as schema.org
``Recipe`` data, because Google needs it for recipe search results. That is
far more stable than scraping each site's layout, so this module reads it:

1. JSON-LD (``<script type="application/ld+json">``) - used by most sites.
2. Microdata (``itemprop="recipeIngredient"`` etc.) - older sites.
"""
from __future__ import annotations

import html as html_lib
import json
import re
from html.parser import HTMLParser
from typing import Any, Iterator

_LD_JSON = re.compile(
    r"<script[^>]+application/ld\+json[^>]*>(.*?)</script>", re.S | re.I
)
_TAG = re.compile(r"<[^>]+>")
_SPACE = re.compile(r"\s+")


class RecipeNotFound(Exception):
    """The page has no machine-readable recipe."""


def clean_text(value: Any) -> str:
    """Strip tags and entities, collapse whitespace."""
    if value is None:
        return ""
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, dict):
        value = value.get("text") or value.get("name") or ""
    if isinstance(value, list):
        value = " ".join(clean_text(v) for v in value)
    text = _TAG.sub(" ", str(value))
    text = html_lib.unescape(html_lib.unescape(text))  # some sites double-escape
    return _SPACE.sub(" ", text.replace(" ", " ")).strip()


# --------------------------------------------------------------------- JSON-LD

def _is_recipe(node: Any) -> bool:
    if not isinstance(node, dict):
        return False
    kind = node.get("@type")
    kinds = kind if isinstance(kind, list) else [kind]
    return any(isinstance(k, str) and k.split("/")[-1] == "Recipe" for k in kinds)


def _walk(node: Any) -> Iterator[dict]:
    """Yield every dict inside a JSON-LD document (handles @graph, lists, nesting)."""
    if isinstance(node, list):
        for item in node:
            yield from _walk(item)
    elif isinstance(node, dict):
        yield node
        for value in node.values():
            if isinstance(value, (list, dict)):
                yield from _walk(value)


def _load_json(raw: str) -> Any:
    raw = raw.strip().removeprefix("<!--").removesuffix("-->")
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        # Control characters inside strings are a common site bug.
        try:
            return json.loads(re.sub(r"[\x00-\x1f]", " ", raw))
        except json.JSONDecodeError:
            return None


def _from_json_ld(page: str) -> dict | None:
    recipe = None
    extras: list[dict] = []
    for match in _LD_JSON.finditer(page):
        data = _load_json(match.group(1))
        if data is None:
            continue
        for node in _walk(data):
            if recipe is None and _is_recipe(node):
                recipe = dict(node)
            elif "@type" not in node and "@id" in node:
                extras.append(node)  # e.g. BBC's separate rating block
    if recipe is None:
        return None
    # Merge blocks that describe the same @id without a @type.
    for extra in extras:
        if extra.get("@id") == recipe.get("@id"):
            for key, value in extra.items():
                recipe.setdefault(key, value)
    return recipe


# ------------------------------------------------------------------- Microdata

class _MicrodataParser(HTMLParser):
    WANTED = {
        "name", "recipeIngredient", "ingredients", "recipeInstructions",
        "recipeYield", "prepTime", "cookTime", "totalTime", "description",
        "recipeCategory", "recipeCuisine", "keywords",
    }
    VOID = {"meta", "link", "img", "br", "hr", "input", "source"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.in_recipe = 0  # depth inside an itemtype=Recipe scope; 0 = outside
        self.depth = 0
        self.captures: list[list] = []  # [prop, start_depth, [text]]
        self.found: dict[str, list[str]] = {}

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag not in self.VOID:
            self.depth += 1
        if not self.in_recipe and "Recipe" in (a.get("itemtype") or ""):
            self.in_recipe = self.depth
            return
        if not self.in_recipe:
            return
        prop = a.get("itemprop")
        if prop not in self.WANTED:
            return
        content = a.get("content") or a.get("datetime")
        if content is not None or tag in self.VOID:
            if content:
                self.found.setdefault(prop, []).append(content)
            return
        self.captures.append([prop, self.depth, []])

    def handle_endtag(self, tag):
        if tag in self.VOID:
            return
        while self.captures and self.captures[-1][1] >= self.depth:
            prop, _, parts = self.captures.pop()
            text = clean_text(" ".join(parts))
            if text:
                self.found.setdefault(prop, []).append(text)
        if self.in_recipe and self.depth == self.in_recipe:
            self.in_recipe = 0
        self.depth -= 1

    def handle_data(self, data):
        for capture in self.captures:
            capture[2].append(data)


def _from_microdata(page: str) -> dict | None:
    parser = _MicrodataParser()
    parser.feed(page)
    found = parser.found
    ingredients = found.get("recipeIngredient") or found.get("ingredients")
    if not ingredients:
        return None
    recipe: dict[str, Any] = {"recipeIngredient": ingredients}
    for key, values in found.items():
        if key in ("recipeIngredient", "ingredients"):
            continue
        recipe[key] = values if key == "recipeInstructions" else values[0]
    return recipe


# ------------------------------------------------------------------------ API

def find_recipe(page: str) -> dict:
    """Return the raw schema.org Recipe found in *page*."""
    recipe = _from_json_ld(page) or _from_microdata(page)
    if not recipe:
        raise RecipeNotFound(
            "No recipe data found on this page. It may not be a recipe page, "
            "or the site may only build the recipe with JavaScript."
        )
    return recipe


def page_title(page: str) -> str:
    match = re.search(r"<title[^>]*>(.*?)</title>", page, re.S | re.I)
    return clean_text(match.group(1)) if match else ""
