# aiden-profiles

A public log of Fellow Aiden brew profiles, plus the `aiden-profile` skill that makes them.

- A coffee link, bag photo, coffee name or taste feedback means: use the `aiden-profile` skill.
- Saving a profile means committing `profiles/` and `profiles.csv` and pushing to `main`, with no pull request.
- `profiles/*.json` is the source of truth. Never edit `profiles.csv` by hand; run `aiden.py csv`.
- This repository is public. Never commit emails, passwords, tokens, brewer IDs or bag photos.
- After changing `aiden.py`, run `python3 -m unittest discover tests`. After changing a brewing rule, also bump `RULES_VERSION` and update `rules.md`.
