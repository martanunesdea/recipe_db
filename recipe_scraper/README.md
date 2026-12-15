# recipe_scraper

A standalone program that parses a recipe from a web page into the recipe
collection's format. It uses only the Python standard library, so it needs no
installs and doesn't depend on the Flask app.

```bash
python3 -m recipe_scraper https://www.bbcgoodfood.com/recipes/double-bean-roasted-pepper-chilli
```

In the app, the **Add recipe** page has an *Import from a web page* box that
uses this program: paste a link (or upload a saved page), check the pre-filled
form, then press Submit.

## How it works

Recipe sites publish their recipes as [schema.org `Recipe`](https://schema.org/Recipe)
data for Google's recipe search. The parser reads that data (JSON-LD first, with
microdata as a fallback) rather than each site's layout, so it works on most
recipe sites without site-specific code and keeps working when a site is redesigned.

| Site | Direct URL | Saved page |
|---|---|---|
| BBC Good Food | ✅ | ✅ |
| Jamie Oliver | ✅ | ✅ |
| Waitrose | ❌ blocks scripts (times out) | ✅ |
| delicious. magazine | ❌ Cloudflare bot check | expected to work, not tested |

**When a site blocks scripts:** open the recipe in your browser, choose
*File > Save Page As…* ("Web Page, HTML only"), then pass the saved file:

```bash
python3 -m recipe_scraper ~/Downloads/swedish-style-stuffing-meatballs-mash.html
```

## Output formats

- `-f text` (default): the same layout as `recipes/parsed_recipes/*.txt`
  (title, `Ingredients`, `Instructions`, then serves, times and source), so
  `recipes/db_parse_bulk.py` can load it.
- `-f json`: every field (title, ingredients, instructions, serves, prep/cook/total
  time, description, tags, author, source, url, image).
- `-f form`: the `title` / `ingredients` / `instructions` / `tags` fields that
  `recipe_db.recipe.recipe_add()` takes.

Write files instead of printing with `-o DIR`. For example, this adds several
recipes straight to the collection's text files:

```bash
python3 -m recipe_scraper -o recipes/parsed_recipes URL1 URL2 URL3
```

From Python:

```python
from recipe_scraper import parse
recipe = parse("https://www.jamieoliver.com/recipes/chicken/golden-chicken-and-garlickly-beans/")
recipe.to_app_form()   # -> dict ready for recipe_add()
```

## UK assumptions

These apply unless you pass `--keep-units`:

- **Metric units:** oz, lb, fl oz, quarts, sticks of butter and inches become g,
  kg, ml and cm. The original amount stays in brackets: `225g (8 oz) cheddar`.
- **Cups:** dry ingredients become grams, using typical weights per cup (flour
  125g, sugar 200g, butter 225g, …). Liquids become ml.
- **Oven temperatures:** `350°F` becomes `180C/160C fan/gas 4`.
- **Units given twice:** when a site already gives metric alongside imperial
  (`180°C/350°F`, `57g / 2 oz`), the metric amount is kept and the imperial one
  is dropped.
- **UK ingredient and kitchen names:** cilantro becomes coriander, zucchini becomes
  courgette, heavy cream becomes double cream, all-purpose flour becomes plain flour,
  baking soda becomes bicarbonate of soda, skillet becomes frying pan, and so on.
- **Tidier text:** `tbsp`/`tsp` abbreviations, `85g` rather than `85 g`, and ASCII
  fractions (`1 1/2`).
- **Tags:** taken from the site's category, cuisine, keywords and diet fields, in
  lower case. The author's name is left out.

UK sites already write metric, so for them only the text tidying applies.

## Tests

```bash
python3 -m pytest recipe_scraper/tests
```
