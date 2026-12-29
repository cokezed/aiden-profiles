# Where the numbers come from (rules version 4)

The same coffee facts always give the same profile. To change results, change the rules in `aiden.py`, bump `RULES_VERSION`, and update this file.

A published Aiden profile for the exact coffee always beats these rules.

## The rules

Light to medium roasts go by process:

| Process | First pour and bloom | Ratio | Bloom |
|---|---|---|---|
| Washed | 95.5C | 1:16.5 | 3x, 40 s |
| Natural | 95.5C | 1:15.5 | 2.5x, 35 s |
| Honey, semi-washed | 93.5C | 1:16 | 2.5x, 35 s |
| Anaerobic, co-ferment, other experimental | 93C | 1:16 | 2.5x, 35 s |

Medium roasts use a ratio 0.5 stronger. Darker roasts go by roast:

| Roast | First pour | Bloom | Ratio |
|---|---|---|---|
| Medium-dark | 92C | 95C, 2.5x, 40 s | 1:15.5 |
| Dark | 87C | 96C, 2x, 30 s | 1:16 |

- Single serve: 3 pours, 23 s apart, each 1C cooler.
- Batch: 3 pours, 30 s apart, each 1.5C cooler.
- Roasted under 7 days ago: bloom 10 s longer. Over 35 days ago: 1C hotter.
- A roaster's published ratio replaces ours. A roaster's published temperature becomes the average of the single-serve pours, and the bloom temperature.
- Unknown roast counts as medium. Unknown process counts as washed. Both are reported as assumptions.
- Decaf and altitude are logged but change nothing.

## The evidence

The main source is Fellow's own "Fellow's Take on..." recipe pages: 57 Aiden profiles for coffees from about 50 roasters, read in December 2026. The rules were then compared with two other sets. Figures are the average miss for the mean pour temperature.

| Set | Profiles | Single serve | Batch |
|---|---|---|---|
| Fellow's recipe pages (the 50 that state a roast) | 50 | 2.1C | 2.0C |
| Table of mostly roaster recipes, 2024-2025 | 40 | 2.1C | not compared |
| Onyx Advent 2026 | 24 | 2.6C | not compared |

- Recipes for similar coffees often differ by several degrees, so some miss is unavoidable. Using one flat temperature for every coffee misses by 2.5C at best on the first set, so the rules help, but only modestly.
- The rules were picked from the first set, with the others as a check, so expect new coffees to do a little worse.
- Onyx brews cooler, with 4 pours. Version 3 leaned toward that; version 4 does not, because these rules have to suit every roaster.
- Within light to medium roasts, process mattered more than roast level.
- Thin evidence: natural (5 profiles), honey (4), medium-dark (3), dark (2).
- Pure judgement: the roast-date rule, and the sizes of the taste-feedback changes.
- Matching other recipes is not the same as tasting good. Taste feedback should win.

## Dose

The printed doses are for the owner's two usual brews, 32 oz and 15 oz, set in `grinder.json`. They use 950 ml and 450 ml because the Aiden seems to round ounces that way: at 1:16.5 it asked for 54.5 g for 30 oz, which is exactly 900 ml. Doses are whole grams, so they can differ from the Aiden's by about half a gram.

## Grind

Each coffee's setting comes from the grind advice published for that coffee, converted to the owner's Baratza Encore (40 mm M3 burrs) and given as one number for every brew size.

1. **A number for the Encore, Ode Gen 2 or Ode + SSP.** The middle of the published range is used. Fellow gives separate ranges for single serve and batch; the middle of the whole span is used because the owner does not change grind with volume.
   - Ode Gen 2 to Encore uses the owner's own earlier brew guide, which paired the two for 24 coffees brewed on the Aiden. It covers Ode 6.5 to 8.5. Outside that, 1 click per Ode number is an estimate. Its V60 pairs are not used here, because they made Aiden settings about 2 clicks too fine.
   - Ode + SSP reads 1 higher than Ode Gen 2 on Fellow's pages.
   - Pour-over advice gets 2 clicks coarser, the typical gap on 40 of Fellow's pages.
2. **Words such as "medium-fine".** Rough estimates.
3. **Nothing published.** The owner's usual setting, 26, and the reply says so. Across their logged Aiden brews, 26 and 27 rated about the same. The cups they called bitter or drying, where a grind was logged, were all at 26, so the first move for those is 27.

Results are held between 22 and 32. No conversion is attempted for other grinders or for microns, because no reliable one was found. Encore ESP numbers do not apply; that grinder has different burrs. Fellow's pages show no clear link between roast level and grind, so roast does not change it.
