"""Standalone recipe-from-URL parser for the recipe collection.

    from recipe_scraper import parse
    recipe = parse("https://www.bbcgoodfood.com/recipes/double-bean-roasted-pepper-chilli")
    print(recipe.to_text())

Uses only the Python standard library. Command line: ``python -m recipe_scraper --help``.
"""
from __future__ import annotations

from .extract import RecipeNotFound
from .fetch import BlockedError, FetchError, fetch_html, load
from .recipe import Recipe, build_recipe


def parse(source: str, localise: bool = True, public_only: bool = False) -> Recipe:
    """Parse a recipe from a URL or from a saved HTML file.

    *public_only* refuses URLs on private/local addresses (set it in web apps).
    """
    if source.startswith(("http://", "https://")):
        page = fetch_html(source, public_only=public_only)
    else:
        page = load(source)
    url = source if source.startswith(("http://", "https://")) else ""
    return build_recipe(page, url=url, localise=localise)


__all__ = ["parse", "build_recipe", "Recipe", "RecipeNotFound", "FetchError", "BlockedError"]
