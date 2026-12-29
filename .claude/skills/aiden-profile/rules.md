# Where the numbers come from (rules version 3)

The same coffee facts always give the same profile. To change results, change the rules in `aiden.py`, bump `RULES_VERSION`, and update this file.

## The rules

| Roast | First pour |
|---|---|
| Light | 94.5C |
| Medium-light | 94C |
| Medium | 93.5C |
| Medium-dark | 91C |
| Dark | 89.5C |

| Process | First pour changes by | Drop at each pour |
|---|---|---|
| Washed | 0 | 0, -1, -2, -3 |
| Natural | 0 | 0, -1, -3, -4 |
| Honey, semi-washed | -1.5 | 0, -1, -2, -3 |
| Anaerobic, co-ferment, other experimental | -0.5 | 0, -2, -4 |
| Any medium-dark or dark roast | as above | 0, -1.5, -3 |

- Bloom is 1C above the first pour. Washed: 3x for 35 s. Other processes: 2.5x for 30 s. Medium-dark and dark: 2x for 30 s.
- Ratio is 1:16 for washed, otherwise 1:15.5.
- Pours are 30 s apart. Single serve and batch use the same pours.
- Roasted under 7 days ago: bloom 10 s longer. Over 35 days ago: 1C hotter.
- A roaster's published ratio replaces ours. A roaster's published temperature becomes the average of our pours.
- Unknown roast counts as medium. Unknown process counts as washed. Both are reported as assumptions.
- Decaf and altitude are logged but change nothing. There was too little evidence for either.

## The evidence

Two sets of existing Aiden recipes, compared on single-serve temperatures:

| Set | Recipes | Average miss, first pour | Average miss, mean of all pours |
|---|---|---|---|
| Onyx Advent 2026 | 24 | 1.1C | 1.2C |
| Table of mostly roaster recipes, 2024-2025 | 40 | 2.1C | 2.8C |

- The rules were tuned on these same recipes, so expect a bit worse on new coffees.
- The two sets disagree. The older one mostly holds one temperature for every pour; Onyx cools by 3-5C. The rules lean toward Onyx on purpose, because the owner's grind setting was dialed in on those recipes.
- Dark and medium-dark roasts rest on five recipes.
- The roast-date rules, and matching batch to single serve, are judgement. Onyx often uses five pours for batches.
- Matching other recipes is not the same as tasting good. Taste feedback should win.

## Grind

`grinder.json` holds dial settings for a Baratza Encore with 40 mm M3 burrs. 26 is the owner's working setting. The medium-dark and dark settings are estimates stepped from it. Encore ESP charts do not apply; that grinder has different burrs.

Each roast has one setting for every brew size. That is the owner's choice. Fellow's own guide does suggest going coarser for bigger batches, so if a full carafe drains slowly, overflows or tastes bitter, try 1-2 clicks coarser.
