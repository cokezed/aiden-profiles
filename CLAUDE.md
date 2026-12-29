# aiden-profiles

A public log of Fellow Aiden brew profiles, plus the `aiden-profile` skill that makes them.

- A coffee link, bag photo, coffee name or taste feedback means: use the `aiden-profile` skill.
- Saving a profile means committing `profiles/` and `README.md` and pushing to `main`, with no pull request.
- `profiles/*.json` is the source of truth. The table in `README.md` between the `profiles` markers is built from it. Never edit that table by hand; run `aiden.py table`.
- This repository is public. Never commit emails, passwords, tokens, brewer IDs or bag photos.
- After changing `aiden.py`, run `python3 -m unittest discover tests`. After changing a brewing rule, also bump `RULES_VERSION` and update `rules.md`.
