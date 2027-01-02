# aiden-profiles

Brew profiles for the [Fellow Aiden](https://fellowproducts.com), and the Claude skill that makes them.

Send Claude a link to a coffee, a photo of the bag, or just its name. You get a brew.link that installs the profile on your Aiden, a grind setting, and a new row in the table below.

## Profiles

<!-- profiles:start -->
| Coffee | Process | Recipe | 32 oz / 15 oz | Grind | Rating | Notes | Install |
|---|---|---|---|---|---|---|---|
| [Process Coffee Rwanda Nyungwe](https://fellowproducts.com/blogs/brew-talks/fellows-take-on-rwanda-nyungwe-by-process-coffee-brew-recipe) | Anaerobic Natural | 1:16.5, 205→201°F | 58.1 g / 27.2 g | 26 | 3.75/5 | The strawberry is a bit synthetically sweet, but it is good otherwise | [Install](https://brew.link/p/W8vD) |
| [DAK Rhubarb Fizz](https://www.dakcoffeeroasters.com/product/rhubarb-fizz/) | Washed | 1:16.5, 205→201°F | 58.1 g / 27.2 g | 26 | 5/5 | Fantastic. Bright and syrupy sweet with the berry rhubarb flavor | [Install](https://brew.link/p/8SSx) |
<!-- profiles:end -->

Newest first, latest version of each. Temperatures are for a single serving, the ounces column is how much coffee to weigh out for each size, and grind is on a Baratza Encore. [profiles/](profiles) has every version in full, with batch settings, the reason for each choice and every brew.

## Use it

1. Add the [Aiden Profile Creator](https://github.com/GabrielGLevine/aiden-profile-creator) connector to Claude: [Customize > Connectors](https://claude.ai/customize/connectors), add a custom connector with no sign-in and the URL `https://aiden-profile-mcp-w5buzrolhq-uc.a.run.app/mcp`.
2. In the Claude app, start a Claude Code session on this repository.
3. Send a coffee. Later, say how it tasted ("4 stars at 26, a bit sour") to save a rating and, if it needs one, get an adjusted version.

To use your own grinder, fork this repository and edit [grinder.json](.claude/skills/aiden-profile/grinder.json).

## How profiles are made

Claude reads the coffee's roast, process and origin. A script with [fixed rules](.claude/skills/aiden-profile/rules.md) turns those into settings, so the same coffee always gets the same recipe. If the roaster or Fellow publishes an Aiden profile for that coffee, that is used instead. The grind comes from the advice published for each coffee, converted to a Baratza Encore.

The profiles are starting points, not taste-tested recipes.

## Development

Python standard library only.

```bash
python3 -m unittest discover tests
```

## Credits

- [Aiden Profile Creator](https://github.com/GabrielGLevine/aiden-profile-creator) by Gabriel Levine makes the brew.links, and its recipe table helped check the rules.
- [fellow-aiden](https://github.com/9b/fellow-aiden) by Brandon Dixon documents the profile format and limits.
- [Fellow](https://fellowproducts.com/blogs/brew-talks)'s tested recipes for about 50 roasters are the main evidence for the rules.

Not affiliated with Fellow, Baratza or any roaster.
