"""Offline tests: python -m pytest recipe_scraper/tests"""
import json

import pytest

from recipe_scraper import RecipeNotFound, build_recipe
from recipe_scraper.fetch import _looks_blocked
from recipe_scraper.uk import localise, metric_quantities, uk_temperatures, uk_words


def page(data, extra=""):
    return (
        "<html><head><title>T</title>"
        '<link rel="canonical" href="https://www.bbcgoodfood.com/recipes/x">'
        f'<script type="application/ld+json">{json.dumps(data)}</script>{extra}'
        "</head><body></body></html>"
    )


BBC_LIKE = {
    "@context": "https://schema.org",
    "@id": "https://www.bbcgoodfood.com/recipes/x#Recipe",
    "@type": "Recipe",
    "name": "Double bean &amp; roasted pepper chilli",
    "author": [{"@type": "Person", "name": "Sarah Cook"}],
    "keywords": "Chilli, Family, Sarah Cook, Vegetarian",
    "recipeCategory": "Dinner, Main course",
    "prepTime": "PT30M",
    "cookTime": "PT1H15M",
    "recipeYield": 8,
    "recipeIngredient": ["2 onions chopped", "2 x 400g cans  black beans"],
    "recipeInstructions": [
        {"@type": "HowToStep", "text": "<p>Fry the onions.</p>"},
        {"@type": "HowToStep", "text": "Add the beans."},
    ],
}


def test_bbc_style_json_ld():
    r = build_recipe(page(BBC_LIKE))
    assert r.title == "Double bean & roasted pepper chilli"
    assert r.ingredients == ["2 onions chopped", "2 x 400g cans black beans"]
    assert r.instructions == ["Fry the onions.", "Add the beans."]
    assert r.serves == "Serves 8"
    assert (r.prep_time, r.cook_time) == ("30 mins", "1 hr 15 mins")
    assert r.source == "BBC Good Food"
    assert r.url == "https://www.bbcgoodfood.com/recipes/x"
    assert "sarah cook" not in r.tags  # author name isn't a useful tag
    assert {"vegetarian", "dinner", "chilli"} <= set(r.tags)


def test_text_output_matches_parsed_recipes_layout():
    text = build_recipe(page(BBC_LIKE)).to_text().splitlines()
    assert text[0] == "Double bean & roasted pepper chilli"
    assert text[1] == "Ingredients"
    assert text.index("Instructions") == 4
    assert text[-1].startswith("Source: BBC Good Food (")


def test_app_form_fields():
    form = build_recipe(page(BBC_LIKE)).to_app_form()
    assert set(form) == {"title", "ingredients", "instructions", "tags"}
    assert form["ingredients"].split("\n")[0] == "2 onions chopped"


def test_graph_sections_and_type_list():
    data = {
        "@context": "https://schema.org",
        "@graph": [
            {"@type": "WebPage", "name": "page"},
            {
                "@type": ["Recipe", "NewsArticle"],
                "name": "Cake",
                "recipeYield": ["12", "Makes 12 slices"],
                "recipeIngredient": ["100g butter"],
                "recipeInstructions": [
                    {"@type": "HowToSection", "name": "For the sponge",
                     "itemListElement": [{"@type": "HowToStep", "text": "1. Beat."}]},
                    {"@type": "HowToSection", "name": "To serve",
                     "itemListElement": [{"@type": "HowToStep", "text": "Slice."}]},
                ],
            },
        ],
    }
    r = build_recipe(page(data), url="https://www.deliciousmagazine.co.uk/recipes/cake/")
    assert r.title == "Cake"
    assert r.serves == "Makes 12 slices"
    assert r.instructions == ["For the sponge:", "Beat.", "To serve:", "Slice."]
    assert r.source == "delicious. magazine"


def test_instructions_as_one_string():
    data = dict(BBC_LIKE, recipeInstructions="Step 1: Chop.<br>Step 2: Cook.\nServe.")
    assert build_recipe(page(data)).instructions == ["Chop.", "Cook.", "Serve."]


def test_microdata_fallback():
    html = """<div itemscope itemtype="http://schema.org/Recipe">
      <h1 itemprop="name">Soup</h1>
      <meta itemprop="recipeYield" content="4">
      <ul><li itemprop="recipeIngredient">1 <b>leek</b></li>
          <li itemprop="recipeIngredient">500ml stock</li></ul>
      <div itemprop="recipeInstructions"><p>Simmer.</p></div>
    </div>"""
    r = build_recipe(html, url="https://example.co.uk/soup")
    assert r.title == "Soup"
    assert r.ingredients == ["1 leek", "500ml stock"]
    assert r.instructions == ["Simmer."]
    assert r.serves == "Serves 4"


def test_no_recipe():
    with pytest.raises(RecipeNotFound):
        build_recipe("<html><body>Hello</body></html>")


def test_blocked_page_detected():
    assert _looks_blocked("<title>Attention Required! | Cloudflare</title>")
    assert not _looks_blocked("<title>Chilli recipe</title>")


# ----------------------------------------------------------- UK conversions

@pytest.mark.parametrize("us, uk", [
    ("8 oz cheddar", "225g (8 oz) cheddar"),
    ("1 lb ground beef", "455g (1 lb) beef mince"),
    ("2 1/2 lbs potatoes", "1.13kg (2 1/2 lbs) potatoes"),
    ("2 cups all-purpose flour", "250g (2 cups) plain flour"),
    ("½ cup heavy cream", "120ml (1/2 cup) double cream"),
    ("1 stick butter", "115g (1 stick) butter"),
    ("4 fl oz milk", "120ml (4 fl oz) milk"),
    ("2 tablespoons olive oil", "2 tbsp olive oil"),
    ("1½ teaspoons baking soda", "1 1/2 tsp bicarbonate of soda"),
    ("3 zucchini, sliced", "3 courgette, sliced"),
    ("Cilantro, to serve", "Coriander, to serve"),
    ("85 g stuffing mix", "85g stuffing mix"),
    ("2 x 400g cans chopped tomatoes", "2 x 400g cans chopped tomatoes"),
    ("2 cinnamon sticks", "2 cinnamon sticks"),
    ("tomato ketchup", "tomato ketchup"),
])
def test_localise_ingredients(us, uk):
    assert localise(us) == uk


def test_oven_temperatures():
    assert uk_temperatures("Bake at 350°F for 20 mins") == "Bake at 180C/160C fan/gas 4 for 20 mins"
    assert uk_temperatures("Heat oven to 425 degrees F (220 C).") == "Heat oven to 220C/200C fan/gas 7."
    assert uk_temperatures("until it reaches 165F") == "until it reaches 74C"
    # UK recipes are left alone
    assert uk_temperatures("Heat oven to 200C/180C fan/gas 6") == "Heat oven to 200C/180C fan/gas 6"


def test_tins_in_inches():
    assert metric_quantities("a 9-inch springform tin") == "a 23cm springform tin"
    assert metric_quantities("a 9 x 13 inch dish") == "a 23 x 33cm dish"


def test_uk_words_keep_case_and_existing_uk_words():
    assert uk_words("Eggplant and zucchini in a skillet") == "Aubergine and courgette in a frying pan"
    assert uk_words("chopped peppers") == "chopped peppers"


@pytest.mark.parametrize("given, expected", [
    ("Preheat oven to 180°C/350°F (160°C fan).", "Preheat oven to 180C (160C fan)."),
    ("Heat oven to 350°F/180°C.", "Heat oven to 180C."),
    ("2 eggs (~55-65g / 2 oz each)", "2 eggs (~55-65g each)"),
    ("8 oz (225g) spaghetti", "225g spaghetti"),
    ("Grease a 22cm/9\" tin", "Grease a 22cm tin"),
    ("1 3/4 cups plain / all purpose flour", "220g (1 3/4 cups) plain flour"),
    ("2 cups sugar ((Note 1))", "400g (2 cups) sugar (Note 1)"),
    ("Heat oven to 200C/180C fan/gas 6", "Heat oven to 200C/180C fan/gas 6"),
])
def test_sites_that_already_give_metric(given, expected):
    assert localise(given) == expected
