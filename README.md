# xteink-recipes

Recipes for an Xteink e-reader. Catalog: https://ryandmccready-prog.github.io/xteink-recipes/opds.xml

To add one: put a JSON file in `recipes/`, run `python3 build.py`, commit everything.

Format:
- Overview first: yield, real start-to-finish time, then "Heads up" for anything that could surprise you later (rests, softened butter, oven changes, timers)
- Timeline of the whole recipe, including rests and cooling
- Full ingredient list as a table (amount, ingredient), grouped, in order of use, then gear
- One step per screen, with that step's ingredients repeated as bullets
- Grams always; spoon measures alongside tiny amounts
- Storage notes and source at the end, in our own words

Sizes: add `"scales": [1, 1.5, 2]` to a recipe to build one file per size. Grams and anything in parentheses in ingredient lines are multiplied. Elsewhere, wrap a number in braces to scale it, like `Serves {10}`.
