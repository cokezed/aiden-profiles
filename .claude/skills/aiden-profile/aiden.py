#!/usr/bin/env python3
"""Turn coffee facts into Fellow Aiden brew profiles and keep the public log.

Standard library only. Run `aiden.py --help` for the commands.
"""
import argparse
import json
import os
import re
import sys
import unicodedata
import urllib.error
import urllib.request
from datetime import date, datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
RULES_VERSION = "5"
SHARED_URL = "https://l8qtmnc692.execute-api.us-west-2.amazonaws.com/v1/shared/"
USER_AGENT = "Fellow/5 CFNetwork/1568.300.101 Darwin/24.2.0"
TITLE_MAX = 45  # the connector's limit; it adds "GPT: " in front
TITLE_OK = re.compile(r"[A-Za-z0-9 !@#$%&*\-+?/.,:)(]+")

# See rules.md for the evidence behind every number here.
# Light to medium roasts, by process: first pour (C), ratio, bloom ratio, bloom seconds.
PROCESSES = {
    "washed": (95.5, 16.5, 3, 40),
    "natural": (95.5, 15.5, 2.5, 35),
    "honey": (93.5, 16, 2.5, 35),
    "fermented": (93, 16, 2.5, 35),
}
# Darker roasts, whatever the process: the same, plus a hotter bloom temperature.
DARKER = {
    "medium-dark": (92, 15.5, 2.5, 40, 95),
    "dark": (87, 16, 2, 30, 96),
}
ROASTS = ("light", "medium-light", "medium", "medium-dark", "dark")
SINGLE_DROPS, SINGLE_INTERVAL = (0, -1, -2), 23
BATCH_DROPS, BATCH_INTERVAL = (0, -1.5, -3), 30
TEMP_FLOOR, TEMP_CEILING = 80, 99

COFFEE_FIELDS = [
    "roaster", "name", "origin", "variety", "process", "roast", "altitude_m",
    "tasting_notes", "decaf", "roast_date", "source_type", "source_url",
    "roaster_recipe", "grind_advice",
]
SETTINGS = [
    "ratio", "bloomEnabled", "bloomRatio", "bloomDuration", "bloomTemperature",
    "ssPulsesEnabled", "ssPulsesNumber", "ssPulsesInterval", "ssPulseTemperatures",
    "batchPulsesEnabled", "batchPulsesNumber", "batchPulsesInterval",
    "batchPulseTemperatures",
]
TABLE_START, TABLE_END = "<!-- profiles:start -->", "<!-- profiles:end -->"


class AidenError(Exception):
    """A problem to show to the user as one plain line."""


def half(x):
    """Round to the nearest 0.5, halves up, as an int when whole."""
    v = int(float(x) * 2 + 0.5) / 2
    return int(v) if v == int(v) else v


def clamp(x, low, high):
    return max(low, min(high, x))


def temp(x):
    return half(clamp(x, TEMP_FLOOR, TEMP_CEILING))


def fahrenheit(c):
    return str(int(c * 9 / 5 + 32.5))


def ascii_text(s):
    s = str(s).translate(str.maketrans({
        "ø": "o", "Ø": "O", "ł": "l", "Ł": "L", "ß": "ss", "æ": "ae", "Æ": "AE",
        "–": "-", "—": "-", "’": "", "'": "", "‘": "", "“": "", "”": "", "_": " ",
    }))
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", s).strip()


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", ascii_text(s).lower()).strip("-")


def make_title(coffee, version=1):
    suffix = f" v{version}" if version > 1 else ""
    text = " ".join(p for p in (coffee.get("roaster"), coffee.get("name")) if p)
    text = re.sub(r"[^A-Za-z0-9 !@#$%&*\-+?/.,:)(]", "", ascii_text(text))
    return text[: TITLE_MAX - len(suffix)].strip() + suffix


# ---------------------------------------------------------------- reading facts

def classify_roast(text):
    """Return one of ROASTS, or None when the text does not say."""
    if not text:
        return None
    t = ascii_text(text).lower()
    light = bool(re.search(r"\b(light|nordic)\b", t))
    medium = bool(re.search(r"\b(medium|moderate|med)\b", t))
    dark = bool(re.search(r"\b(dark|french|italian)\b", t))
    if medium and light:
        return "medium-light"
    if medium and dark:
        return "medium-dark"
    if light and not dark:
        return "light"
    if medium:
        return "medium"
    if dark and not light:
        return "dark"
    return None


def classify_process(text):
    """Return one of PROCESSES, or None when the text does not say."""
    if not text:
        return None
    t = ascii_text(text).lower()
    if re.search(r"anaerobic|co-?\s?ferment|carbonic|thermal shock|infused|lactic|"
                 r"experimental|barrel|yeast", t):
        return "fermented"
    if re.search(r"honey|semi-?\s?washed|pulped", t):
        return "honey"
    if re.search(r"natural|\bdry\b", t):
        return "natural"
    if re.search(r"washed|\bwet\b|wet-?hulled", t):
        return "washed"
    return None


def check_coffee(coffee):
    if not isinstance(coffee, dict):
        raise AidenError("coffee facts must be a JSON object")
    unknown = sorted(set(coffee) - set(COFFEE_FIELDS))
    if unknown:
        raise AidenError(f"unknown coffee fields: {', '.join(unknown)}. "
                         f"Allowed: {', '.join(COFFEE_FIELDS)}")
    if not coffee.get("name"):
        raise AidenError("the coffee needs a name")
    return {k: coffee.get(k) for k in COFFEE_FIELDS}


# ----------------------------------------------------------------------- rules

def build_profile(coffee, today=None):
    """Return (settings, roast, reasons, assumptions). Same facts, same result."""
    today = today or date.today()
    reasons, assumptions = [], []

    roast = classify_roast(coffee.get("roast"))
    if roast is None:
        roast = "medium"
        assumptions.append("Roast level not stated: assumed medium")
    process = classify_process(coffee.get("process"))
    if process is None:
        process = "washed"
        assumptions.append("Process not stated: treated as washed")

    if roast in DARKER:
        start, ratio, bloom_ratio, bloom_s, bloom_temp = DARKER[roast]
        reasons.append(f"{roast} roast: hot bloom, then cooler pours from {start}C")
    else:
        start, ratio, bloom_ratio, bloom_s = PROCESSES[process]
        bloom_temp = start
        if roast == "medium":
            ratio -= 0.5
        reasons.append(f"{process} {roast} roast: pours start at {start}C, 1:{half(ratio)}")

    if coffee.get("roast_date"):
        try:
            age = (today - date.fromisoformat(str(coffee["roast_date"]))).days
        except ValueError:
            raise AidenError("roast_date must look like 2026-12-29") from None
        if age < 0:
            assumptions.append("Roast date is in the future: ignored")
        elif age < 7:
            bloom_s += 10
            reasons.append(f"roasted {age} days ago: bloom 10 s longer")
        elif age > 35:
            start += 1
            bloom_temp += 1
            reasons.append(f"roasted {age} days ago: 1C hotter")

    recipe = coffee.get("roaster_recipe") or {}
    if recipe.get("ratio"):
        ratio = half(clamp(float(recipe["ratio"]), 14, 20))
        reasons.append(f"ratio 1:{ratio} from the roaster's own recipe")
    if recipe.get("temp_c"):
        # A roaster's single temperature is a whole-brew figure: centre the pours on it.
        start = float(recipe["temp_c"]) - sum(SINGLE_DROPS) / len(SINGLE_DROPS)
        reasons[0] = f"{process} {roast} roast"  # its start temperature no longer applies
        bloom_temp = start
        reasons.append(f"pours centred on the roaster's {half(recipe['temp_c'])}C")

    single = [temp(start + d) for d in SINGLE_DROPS]
    batch = [temp(start + d) for d in BATCH_DROPS]
    settings = {
        "ratio": half(ratio),
        "bloomEnabled": True,
        "bloomRatio": bloom_ratio,
        "bloomDuration": bloom_s,
        "bloomTemperature": temp(bloom_temp),
        "ssPulsesEnabled": True,
        "ssPulsesNumber": len(single),
        "ssPulsesInterval": SINGLE_INTERVAL,
        "ssPulseTemperatures": single,
        "batchPulsesEnabled": True,
        "batchPulsesNumber": len(batch),
        "batchPulsesInterval": BATCH_INTERVAL,
        "batchPulseTemperatures": batch,
    }
    return settings, roast, reasons, assumptions


def dial_numbers(text, thirds):
    """Read '4-5.2' as numbers. On an Ode dial, .1 and .2 mean one and two thirds."""
    found = re.findall(r"\d+(?:\.\d+)?", str(text))
    if not found or len(found) > 2:
        raise AidenError(f"grind_advice range must look like '4-9' or '6.1', got {text!r}")
    values = [float(x) for x in found]
    if thirds:
        values = [int(v) + round((v - int(v)) * 10) / 3 for v in values]
    return values


def interpolate(points, x):
    """Straight lines between points, carrying on past both ends."""
    pairs = list(zip(points, points[1:]))
    (x0, y0), (x1, y1) = next((p for p in pairs if x <= p[1][0]), pairs[-1])
    return y0 + (x - x0) * (y1 - y0) / (x1 - x0)


def grind_for(advice):
    """Turn this coffee's published grind advice into one dial setting."""
    g = json.loads((HERE / "grinder.json").read_text())
    advice = advice or {}
    unknown = sorted(set(advice) - {"grinder", "range", "words", "brew", "url"})
    if unknown:
        raise AidenError(f"unknown grind_advice fields: {', '.join(unknown)}")
    brew = advice.get("brew") or "aiden"
    if brew not in ("aiden", "pour-over"):
        raise AidenError("grind_advice brew must be 'aiden' or 'pour-over'")

    grinder = ascii_text(advice.get("grinder") or "").lower()
    value, basis = None, None
    if advice.get("range"):
        shown = f"{advice['range']} on {advice.get('grinder') or 'an unnamed grinder'}, for {brew}"
        is_ode = grinder in ("ode gen 2", "ode + ssp")
        if is_ode or grinder == "encore":
            numbers = dial_numbers(advice["range"], thirds=is_ode)
            value = sum(numbers) / len(numbers)
            if is_ode:
                value = interpolate(g["ode_gen2_to_dial"], value - (grinder == "ode + ssp"))
            if brew == "pour-over":
                value += g["pour_over_to_aiden_clicks"]
            basis = f"published for this coffee: {shown}"
    if value is None and advice.get("words"):
        word = ascii_text(advice["words"]).lower().replace(" ", "-")
        if word not in g["words"]:
            raise AidenError(f"grind_advice words must be one of: {', '.join(g['words'])}")
        value, basis = g["words"][word], f"published for this coffee: \"{word}\""
    if value is None:
        value = g["usual"]
        basis = "your usual setting: "
        basis += (f"no conversion for {shown}" if advice.get("range")
                  else "no grind advice found for this coffee")

    setting = int(value + g["offset"] + 0.5)
    limited = clamp(setting, g["finest"], g["coarsest"])
    if limited != setting:
        basis += f" (works out to {setting}, held to {limited})"
    return {"grinder": g["name"], "setting": limited, "basis": basis}


def doses(ratio):
    """Grams of coffee, cut to 0.1 as the Aiden does, for each of the owner's usual brew sizes."""
    sizes = json.loads((HERE / "grinder.json").read_text())["brew_sizes_ml"]
    return {size: int(ml * 10 / ratio) / 10 for size, ml in sizes.items()}


def validate(settings, title):
    """Raise AidenError listing every value the Aiden would refuse."""
    bad = []

    def number(key, value, low, high, step):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            bad.append(f"{key} must be a number, got {value!r}")
        elif not low <= value <= high or (value / step) != int(value / step):
            bad.append(f"{key} must be {low}-{high} in steps of {step}, got {value}")

    missing = [k for k in SETTINGS if k not in settings]
    if missing:
        raise AidenError(f"missing settings: {', '.join(missing)}")
    if not title or len(title) > TITLE_MAX or not TITLE_OK.fullmatch(title):
        bad.append(f"title must be 1-{TITLE_MAX} plain characters, got {title!r}")
    number("ratio", settings["ratio"], 14, 20, 0.5)
    number("bloomRatio", settings["bloomRatio"], 1, 3, 0.5)
    number("bloomDuration", settings["bloomDuration"], 1, 120, 1)
    number("bloomTemperature", settings["bloomTemperature"], 50, 99, 0.5)
    for key in ("bloomEnabled", "ssPulsesEnabled", "batchPulsesEnabled"):
        if not isinstance(settings[key], bool):
            bad.append(f"{key} must be true or false")
    for mode, temps_key in (("ss", "ssPulseTemperatures"), ("batch", "batchPulseTemperatures")):
        count, temps = settings[f"{mode}PulsesNumber"], settings[temps_key]
        number(f"{mode}PulsesNumber", count, 1, 10, 1)
        number(f"{mode}PulsesInterval", settings[f"{mode}PulsesInterval"], 5, 60, 1)
        if not isinstance(temps, list) or len(temps) != count:
            bad.append(f"{temps_key} needs exactly {count} temperatures")
        else:
            for t in temps:
                number(temps_key, t, 50, 99, 0.5)
    if bad:
        raise AidenError("invalid profile: " + "; ".join(bad))


FEEDBACK = {
    "sour": "all temperatures +1C, bloom +5 s",
    "bitter": "all temperatures -1C",
    "weak": "ratio 0.5 stronger",
    "strong": "ratio 0.5 weaker",
    "harsh": "one fewer pour",
}
GRIND_TIP = {
    "sour": "If it is still sour, grind 1 click finer.",
    "bitter": "If it is still bitter, grind 1 click coarser.",
    "weak": "If it is still weak, grind 1 click finer.",
    "strong": "",
    "harsh": "If it is still harsh, grind 1-2 clicks coarser.",
}


def adjust(settings, said):
    """Apply one taste change and return new settings."""
    new = json.loads(json.dumps(settings))
    temp_keys = ("ssPulseTemperatures", "batchPulseTemperatures")
    if said in ("sour", "bitter"):
        step = 1 if said == "sour" else -1
        new["bloomTemperature"] = temp(new["bloomTemperature"] + step)
        for key in temp_keys:
            new[key] = [temp(t + step) for t in new[key]]
        if said == "sour":
            new["bloomDuration"] = min(120, new["bloomDuration"] + 5)
    elif said in ("weak", "strong"):
        step = -0.5 if said == "weak" else 0.5
        new["ratio"] = half(clamp(new["ratio"] + step, 14, 20))
    elif said == "harsh":
        for mode, key in (("ss", temp_keys[0]), ("batch", temp_keys[1])):
            if len(new[key]) > 1:
                del new[key][len(new[key]) // 2]  # keep the first and last pours
                new[f"{mode}PulsesNumber"] = len(new[key])
    else:
        raise AidenError(f"feedback must be one of: {', '.join(FEEDBACK)}")
    if new == settings:
        raise AidenError(f"already at the limit for '{said}'. {GRIND_TIP[said]}".strip())
    return new


# --------------------------------------------------------------------- storage

def profiles_dir(root):
    return Path(root) / "profiles"


def stem(pid):
    return re.sub(r"-v\d+$", "", pid)


def record_path(root, pid):
    if not re.fullmatch(r"[a-z0-9-]+", pid):
        raise AidenError(f"not a profile id: {pid}")
    return profiles_dir(root) / f"{pid}.json"


def load(root, pid):
    path = record_path(root, pid)
    if not path.exists():
        raise AidenError(f"no profile called {pid}")
    return json.loads(path.read_text())


def load_all(root):
    records = [json.loads(p.read_text()) for p in profiles_dir(root).glob("*.json")]
    return sorted(records, key=lambda r: (r["created_at"], r["id"]))


def save(root, record):
    validate(record["settings"], record["title"])
    profiles_dir(root).mkdir(parents=True, exist_ok=True)
    text = json.dumps(record, indent=2, ensure_ascii=False) + "\n"
    record_path(root, record["id"]).write_text(text)
    write_table(root)


def write_table(root):
    """Rebuild the table in README.md from profiles/: one row a coffee, newest first."""
    path = Path(root) / "README.md"
    text = path.read_text(encoding="utf-8") if path.exists() else f"{TABLE_START}\n{TABLE_END}\n"
    if text.count(TABLE_START) != 1 or text.count(TABLE_END) != 1:
        raise AidenError(f"README.md needs one {TABLE_START} line and one {TABLE_END} line")
    before, rest = text.split(TABLE_START)
    if TABLE_END not in rest:
        raise AidenError("README.md has the profile table markers in the wrong order")
    after = rest.split(TABLE_END)[1]
    latest = {}
    for r in load_all(root):
        key = stem(r["id"])
        if key not in latest or r["version"] > latest[key]["version"]:
            latest[key] = r
    records = sorted(latest.values(), key=lambda r: (r["created_at"], r["id"]), reverse=True)
    lines = [f"| Coffee | Process | Recipe | {' / '.join(doses(16))} | Grind | Rating | Notes | Install |",
             "|---|---|---|---|---|---|---|---|"] + [table_row(r) for r in records]
    path.write_text(before + "\n".join([TABLE_START, *lines, TABLE_END]) + after,
                    encoding="utf-8")


def md(text):
    """Make text copied off a web page safe inside a Markdown table cell."""
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    text = re.sub(r"([\\`*_\[\]|~!#])", r"\\\1", text)
    return text.replace("@", "&#64;").replace("://", "&#58;//").replace("www.", "www&#46;")


def table_row(r):
    c, s = r["coffee"], r["settings"]
    name = md(" ".join(x for x in (c.get("roaster"), c["name"]) if x))
    url = c.get("source_url") or ""
    if re.fullmatch(r"https?://[^\s<>|()\[\]\\\"`]+", url):
        name = f"[{name}]({url})"
    if r["version"] > 1:
        name += f" v{r['version']}"
    temps = [fahrenheit(t) for t in s["ssPulseTemperatures"]]
    pours = temps[0] if temps[0] == temps[-1] else f"{temps[0]}→{temps[-1]}"
    brews = r.get("brews") or []
    rated = [b for b in brews if b["rating"] is not None]
    brew = (rated or brews or [{}])[-1]
    rating = f"{brew['rating']:g}/5" if rated else "*not rated yet*"
    return "| " + " | ".join([
        name, md(c.get("process")), f"1:{s['ratio']}, {pours}°F",
        " / ".join(f"{g:g} g" for g in doses(s["ratio"]).values()),
        str(brew.get("grind") or r["grind"]["setting"]), rating, md(brew.get("notes")),
        f"[Install]({r['brew_link']})" if r["brew_link"] else "no link",
    ]) + " |"


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def new_id(root, coffee):
    base = "-".join(x for x in (date.today().isoformat(), slug(coffee.get("roaster") or ""),
                                slug(coffee["name"])) if x)[:80].strip("-")
    n, candidate = 1, base
    while record_path(root, f"{candidate}-v1").exists():
        n += 1
        candidate = f"{base}-{n}"
    return f"{candidate}-v1"


def new_record(root, coffee, settings, **extra):
    record = {
        "id": new_id(root, coffee), "action": "created", "version": 1, "parent": None,
        "created_at": now(), "title": make_title(coffee), "coffee": coffee,
        "settings": settings, "grind": grind_for(coffee.get("grind_advice")), "brew_link": None,
        "link_verified": False, "rules_version": RULES_VERSION,
        "reasons": [], "assumptions": [], "feedback": None, "brews": [],
    }
    record.update(extra)
    return record


# ------------------------------------------------------------------ brew links

def link_code(url):
    m = re.fullmatch(r"(?:https://)?brew\.link/p/([A-Za-z0-9]+)(?:/[a-z]*)?/?", url.strip())
    if not m:
        raise AidenError(f"not a brew.link address: {url}")
    return m.group(1)


def fetch_shared(url):
    req = urllib.request.Request(SHARED_URL + link_code(url), headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.load(resp)
    except urllib.error.HTTPError as e:
        raise AidenError(f"Fellow could not find that link (HTTP {e.code})") from None
    except (urllib.error.URLError, TimeoutError, ValueError) as e:
        raise AidenError(f"could not reach Fellow to read the link: {e}") from None
    if any(k not in data for k in SETTINGS):
        raise AidenError("that link is not a complete Aiden profile")
    return data


def differences(settings, shared):
    return [f"{k}: ours {settings[k]}, link {shared[k]}"
            for k in SETTINGS if settings[k] != shared[k]]


# -------------------------------------------------------------------- commands

def card(r):
    s, g = r["settings"], r["grind"]

    def pours(mode, key):
        return (f"{s[mode + 'PulsesNumber']} pours, {s[mode + 'PulsesInterval']} s apart: "
                + "/".join(map(str, s[key])) + "C ("
                + "/".join(fahrenheit(t) for t in s[key]) + "F)")

    lines = [f"PROFILE {r['title']}", f"id: {r['id']}",
             f"link: {r['brew_link'] or 'none yet'}"
             + (" (settings checked)" if r["link_verified"] else ""),
             f"ratio: 1:{s['ratio']}",
             "dose: " + ", ".join(f"{grams:g} g for {size}" for size, grams in doses(s["ratio"]).items()),
             f"bloom: {s['bloomRatio']}x for {s['bloomDuration']} s at {s['bloomTemperature']}C "
             f"({fahrenheit(s['bloomTemperature'])}F)"
             if s["bloomEnabled"] else "bloom: off",
             "single: " + pours("ss", "ssPulseTemperatures"),
             "batch: " + pours("batch", "batchPulseTemperatures"),
             f"grind: {g['setting']} on the {g['grinder']}", f"grind basis: {g['basis']}"]
    lines += [f"why: {x}" for x in r["reasons"]]
    lines += [f"assumed: {x}" for x in r["assumptions"]]
    return "\n".join(lines)


def show_with_payload(r):
    print(card(r))
    print("\nCONNECTOR INPUT (generate_brew_link)")
    print(json.dumps({"profileType": 0, "title": r["title"], **r["settings"]}))


def read_coffee(path):
    try:
        text = sys.stdin.read() if path == "-" else Path(path).read_text()
        return check_coffee(json.loads(text))
    except (OSError, json.JSONDecodeError) as e:
        raise AidenError(f"could not read the coffee facts: {e}") from None


def cmd_make(a):
    coffee = read_coffee(a.coffee)
    settings, _, reasons, assumptions = build_profile(coffee)
    r = new_record(a.root, coffee, settings, reasons=reasons, assumptions=assumptions)
    save(a.root, r)
    show_with_payload(r)


def cmd_import(a):
    coffee = read_coffee(a.coffee)
    shared = fetch_shared(a.url)
    r = new_record(a.root, coffee, {k: shared[k] for k in SETTINGS},
                   action="imported", brew_link=f"https://brew.link/p/{link_code(a.url)}",
                   link_verified=True, rules_version=None,
                   reasons=["a published Aiden profile for this coffee, unchanged"])
    save(a.root, r)
    print(card(r))


def cmd_link(a):
    r = load(a.root, a.id)
    url = f"https://brew.link/p/{link_code(a.url)}"
    if a.unchecked:
        r["link_verified"] = False
    else:
        diff = differences(r["settings"], fetch_shared(url))
        if diff:
            raise AidenError("the link does not match this profile, not saved. " + "; ".join(diff))
        r["link_verified"] = True
    r["brew_link"] = url
    save(a.root, r)
    print(card(r))


def cmd_revise(a):
    old = load(a.root, a.id)
    base = stem(old["id"])
    versions = [int(m.group(1)) for p in profiles_dir(a.root).glob(f"{base}-v*.json")
                if (m := re.fullmatch(re.escape(base) + r"-v(\d+)", p.stem))]
    version = max(versions) + 1
    r = json.loads(json.dumps(old))
    r.update(id=f"{base}-v{version}", action="revised", version=version, parent=old["id"],
             created_at=now(), title=make_title(old["coffee"], version),
             settings=adjust(old["settings"], a.said), brew_link=None, link_verified=False,
             feedback=a.said, brews=[], reasons=[f"tasted {a.said}: {FEEDBACK[a.said]}"])
    save(a.root, r)
    show_with_payload(r)
    if GRIND_TIP[a.said]:
        print("\ngrind tip: " + GRIND_TIP[a.said])


def cmd_brew(a):
    r = load(a.root, a.id)
    given = {k: v for k, v in (("grind", a.grind), ("dose_g", a.dose), ("water_ml", a.water),
                               ("rating", a.rating), ("notes", a.notes)) if v not in (None, "")}
    if not given:
        raise AidenError("give a rating, grind, dose, water or notes")
    if a.rating is not None and not 0 <= a.rating <= 5:
        raise AidenError(f"rating must be 0-5, got {a.rating:g}")
    if a.grind is not None and not 1 <= a.grind <= 40:
        raise AidenError(f"grind must be 1-40, got {a.grind}")
    if a.dose is not None and not 5 <= a.dose <= 120:
        raise AidenError(f"dose must be 5-120 g, got {a.dose:g}")
    if a.water is not None and not 100 <= a.water <= 1600:
        raise AidenError(f"water must be 100-1600 ml, got {a.water}")
    try:
        day = date.fromisoformat(a.date).isoformat() if a.date else None
    except ValueError:
        raise AidenError(f"date must look like 2026-12-29, got {a.date}") from None
    brews = r.setdefault("brews", [])
    if a.last and not brews:
        raise AidenError("this profile has no saved brew to add to")
    if not a.last:
        brews.append({"date": date.today().isoformat(), "grind": None, "dose_g": None,
                      "water_ml": None, "rating": None, "notes": None})
    brew = brews[-1]
    brew.update(given)
    if day:
        brew["date"] = day
    save(a.root, r)
    print(f"saved brew {len(r['brews'])} of {r['id']}: {json.dumps(brew, ensure_ascii=False)}")


def cmd_list(a):
    records = load_all(a.root)
    for r in reversed(records):
        print(f"{r['id']}  {r['brew_link'] or 'no link'}")
    if not records:
        print("no profiles yet")


def cmd_show(a):
    show_with_payload(load(a.root, a.id))


def cmd_table(a):
    write_table(a.root)
    print(f"README.md table rebuilt from {len(load_all(a.root))} profiles")


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--root", default=os.environ.get("AIDEN_ROOT", REPO),
                   help="folder that holds profiles/ and README.md")
    sub = p.add_subparsers(required=True)

    def command(name, func, text):
        c = sub.add_parser(name, help=text)
        c.set_defaults(func=func)
        return c

    command("make", cmd_make, "make a profile from coffee facts").add_argument(
        "coffee", help="JSON file, or - for stdin")
    c = command("import", cmd_import, "save a roaster's own brew.link profile")
    c.add_argument("coffee", help="JSON file, or - for stdin")
    c.add_argument("url")
    c = command("link", cmd_link, "check a new brew.link and save it on a profile")
    c.add_argument("id")
    c.add_argument("url")
    c.add_argument("--unchecked", action="store_true", help="save without reading the link back")
    c = command("revise", cmd_revise, "make the next version from taste feedback")
    c.add_argument("id")
    c.add_argument("said", choices=list(FEEDBACK))
    c = command("brew", cmd_brew, "record how a brew of a profile tasted")
    c.add_argument("id")
    c.add_argument("--rating", type=float, help="stars, 0-5")
    c.add_argument("--grind", type=int, help="the dial setting that was used")
    c.add_argument("--dose", type=float, help="grams of coffee")
    c.add_argument("--water", type=int, help="millilitres of water")
    c.add_argument("--last", action="store_true",
                   help="add to or correct the newest saved brew instead of saving another")
    c.add_argument("--notes", help="how it tasted, in the owner's words")
    c.add_argument("--date", help="YYYY-MM-DD, today if left out")
    command("show", cmd_show, "print one profile").add_argument("id")
    command("list", cmd_list, "list profiles, newest first")
    command("table", cmd_table, "rebuild the README.md table from profiles/")
    a = p.parse_args(argv)
    try:
        a.func(a)
    except AidenError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
