"""Command line: python -m recipe_scraper URL_OR_FILE [...]"""
from __future__ import annotations

import argparse
import json
import os
import sys

from . import BlockedError, FetchError, RecipeNotFound, parse


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m recipe_scraper",
        description="Parse recipes from web pages (BBC Good Food, Jamie Oliver, "
                    "Waitrose, delicious., ...) into the recipe collection's format.",
    )
    parser.add_argument("sources", nargs="+", metavar="URL_OR_FILE",
                        help="recipe page URL, or an .html file saved from your browser")
    parser.add_argument("-f", "--format", choices=("text", "json", "form"), default="text",
                        help="text: the recipes/parsed_recipes layout (default); "
                             "json: every field; form: the fields the app's create form takes")
    parser.add_argument("-o", "--out-dir", metavar="DIR",
                        help="write one file per recipe into DIR instead of printing")
    parser.add_argument("--keep-units", action="store_true",
                        help="don't convert to metric / UK names; keep the site's wording")
    args = parser.parse_args(argv)

    failures = 0
    for source in args.sources:
        try:
            recipe = parse(source, localise=not args.keep_units)
        except (FetchError, RecipeNotFound, OSError) as err:
            print(f"✗ {source}\n  {err}", file=sys.stderr)
            failures += 1
            continue

        if args.format == "text":
            output, ext = recipe.to_text(), ".txt"
        elif args.format == "json":
            output, ext = json.dumps(recipe.to_dict(), indent=2, ensure_ascii=False) + "\n", ".json"
        else:
            output, ext = json.dumps(recipe.to_app_form(), indent=2, ensure_ascii=False) + "\n", ".json"

        if args.out_dir:
            os.makedirs(args.out_dir, exist_ok=True)
            path = os.path.join(args.out_dir, recipe.filename().replace(".txt", ext))
            with open(path, "w", encoding="utf-8") as f:
                f.write(output)
            print(f"✓ {recipe.title} -> {path}", file=sys.stderr)
        else:
            if len(args.sources) > 1:
                print(f"===== {source}")
            print(output)

    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
