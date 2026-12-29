import contextlib
import io
import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / ".claude/skills/aiden-profile"))
import aiden

TODAY = date(2026, 12, 29)


def build(**coffee):
    return aiden.build_profile(coffee, TODAY)


class Rules(unittest.TestCase):
    def test_light_natural(self):
        s, *_ = build(roast="Light", process="Natural")
        self.assertEqual(s["ssPulseTemperatures"], [95.5, 94.5, 93.5])
        self.assertEqual(s["batchPulseTemperatures"], [95.5, 94, 92.5])
        self.assertEqual((s["ratio"], s["bloomRatio"], s["bloomDuration"], s["bloomTemperature"]),
                         (15.5, 2.5, 35, 95.5))

    def test_dark_decaf(self):
        s, *_ = build(roast="Dark", process="Washed", decaf=True)
        self.assertEqual(s["batchPulseTemperatures"], [87, 85.5, 84])
        self.assertEqual((s["ratio"], s["bloomTemperature"]), (16, 96))

    def test_unknown_facts_are_reported(self):
        s, roast, _, assumed = build()
        self.assertEqual(roast, "medium")
        self.assertEqual(s["ssPulseTemperatures"], [95.5, 94.5, 93.5])
        self.assertEqual(s["ratio"], 16)
        self.assertEqual(len(assumed), 2)

    def test_roast_date(self):
        base = build(roast="Light")[0]
        fresh = build(roast="Light", roast_date="2026-12-26")[0]
        old = build(roast="Light", roast_date="2026-10-01")[0]
        self.assertEqual(fresh["bloomDuration"], base["bloomDuration"] + 10)
        self.assertEqual(old["ssPulseTemperatures"][0], base["ssPulseTemperatures"][0] + 1)
        with self.assertRaises(aiden.AidenError):
            build(roast_date="Dec 1")

    def test_roaster_recipe_wins(self):
        s, _, reasons, _ = build(roast="Light", process="Washed",
                                 roaster_recipe={"ratio": 16.67, "temp_c": 96})
        self.assertNotIn("95.5", " ".join(reasons))
        self.assertEqual(s["ratio"], 16.5)
        self.assertEqual(s["ssPulseTemperatures"], [97, 96, 95])

    def test_roaster_recipe_is_kept_in_range(self):
        s, *_ = build(roaster_recipe={"ratio": 25, "temp_c": 100})
        aiden.validate(s, "x")
        self.assertEqual((s["ratio"], max(s["ssPulseTemperatures"])), (20, 99))

    def test_every_combination_is_valid(self):
        for roast in [None, *aiden.ROASTS]:
            for process in [None, "washed", "natural", "honey", "anaerobic"]:
                for day in [None, "2026-12-28", "2026-01-01"]:
                    s, *_ = build(roast=roast, process=process, roast_date=day)
                    aiden.validate(s, "x")

    def test_classify(self):
        roasts = {"Light": "light", "Light - Medium": "medium-light", "Medium/Dark": "medium-dark",
                  "Expressive light": "light", "Moderate": "medium", "Full City": None, "": None}
        for text, want in roasts.items():
            self.assertEqual(aiden.classify_roast(text), want, text)
        processes = {"Washed (Double Fermentation)": "washed", "Semi-washed": "honey",
                     "Anaerobic Natural": "fermented", "Strawberry co-ferment": "fermented",
                     "Natural and Washed": "natural", "Wet-hulled": "washed", "Mystery": None}
        for text, want in processes.items():
            self.assertEqual(aiden.classify_process(text), want, text)


class Validation(unittest.TestCase):
    def test_rejects_bad_values(self):
        good = build()[0]
        aiden.validate(good, "ok")
        for key, value in [("ratio", 13.5), ("ratio", 16.2), ("bloomRatio", 3.5), ("bloomDuration", 0),
                           ("bloomTemperature", 99.5), ("ssPulsesNumber", 4), ("ssPulsesInterval", 61),
                           ("ssPulseTemperatures", [94, 93, 49]), ("batchPulseTemperatures", "x"),
                           ("bloomEnabled", 1), ("ratio", "16"), ("ratio", True)]:
            with self.subTest(key=key, value=value), self.assertRaises(aiden.AidenError):
                aiden.validate({**good, key: value}, "ok")

    def test_titles(self):
        for title in ["", "x" * 46, "em — dash"]:
            with self.assertRaises(aiden.AidenError):
                aiden.validate(build()[0], title)
        t = aiden.make_title({"roaster": "Café Łódź", "name": "Finca Inés — Géisha “A’s” " + "x" * 60}, 2)
        self.assertTrue(t.startswith("Cafe Lodz Finca Ines - Geisha As") and t.endswith(" v2"))
        aiden.validate(build()[0], t)


class Grind(unittest.TestCase):
    def grind(self, **advice):
        return aiden.grind_for(advice)

    def test_owner_guide_pairs(self):
        for ode, encore in [("6-7", 26), ("6.1-7.1", 26), ("7.1-8.1", 27), ("8-9", 28)]:
            self.assertEqual(self.grind(grinder="Ode Gen 2", range=ode)["setting"], encore, ode)

    def test_pour_over_and_aiden_advice_agree(self):
        # Same coffee, two kinds of advice: Fellow's pour-over 4-5 and Aiden 6-7.
        self.assertEqual(self.grind(grinder="Ode Gen 2", range="4-5", brew="pour-over")["setting"], 26)
        self.assertEqual(self.grind(grinder="Ode Gen 2", range="5-6")["setting"], 25)

    def test_other_sources(self):
        self.assertEqual(self.grind(grinder="Ode Gen 2", range="4–9")["setting"], 26)
        self.assertEqual(self.grind(grinder="Ode + SSP", range="7.1-8.1")["setting"], 26)
        self.assertEqual(self.grind(grinder="Encore", range="24-26")["setting"], 25)
        self.assertEqual(self.grind(grinder="Encore", range="23", brew="pour-over")["setting"], 25)
        self.assertEqual(self.grind(words="Medium Fine")["setting"], 24)
        self.assertEqual(self.grind(grinder="Opus", range="5-7", words="medium-coarse")["setting"], 28)

    def test_falls_back_to_usual_and_says_so(self):
        for advice in (None, {}, {"grinder": "Encore ESP", "range": "30"}, {"range": "650 microns"}):
            g = aiden.grind_for(advice)
            self.assertEqual(g["setting"], 26)
            self.assertIn("usual", g["basis"])

    def test_too_fine_is_held(self):
        g = self.grind(grinder="Encore", range="15", brew="pour-over")
        self.assertEqual(g["setting"], 22)
        self.assertIn("held to 22", g["basis"])

    def test_bad_advice(self):
        for advice in ({"words": "sandy"}, {"brew": "espresso"}, {"size": 3},
                       {"grinder": "Encore", "range": "coarse"}):
            with self.assertRaises(aiden.AidenError):
                aiden.grind_for(advice)


class Feedback(unittest.TestCase):
    def setUp(self):
        self.s = build(roast="Light", process="Washed")[0]

    def test_changes(self):
        sour = aiden.adjust(self.s, "sour")
        self.assertEqual(sour["ssPulseTemperatures"], [96.5, 95.5, 94.5])
        self.assertEqual(sour["bloomDuration"], 45)
        self.assertEqual(aiden.adjust(self.s, "bitter")["bloomTemperature"], 94.5)
        self.assertEqual(aiden.adjust(self.s, "weak")["ratio"], 16)
        self.assertEqual(aiden.adjust(self.s, "strong")["ratio"], 17)
        harsh = aiden.adjust(self.s, "harsh")
        self.assertEqual(harsh["ssPulseTemperatures"], [95.5, 93.5])
        for word in aiden.FEEDBACK:
            aiden.validate(aiden.adjust(self.s, word), "x")

    def test_stops_at_the_limit(self):
        with self.assertRaises(aiden.AidenError):
            aiden.adjust({**self.s, "ratio": 14}, "weak")


class Commands(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.coffee = self.root / "coffee.json"
        self.coffee.write_text(json.dumps({"roaster": "Onyx", "name": "Ginimao", "roast": "Light",
                                           "process": "Washed", "origin": "=HYPERLINK(1)"}))

    def run_cmd(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = aiden.main(["--root", str(self.root), *map(str, args)])
        return code, out.getvalue(), err.getvalue()

    def ids(self):
        return [r["id"] for r in aiden.load_all(self.root)]

    def rows(self):
        lines = (self.root / "README.md").read_text().splitlines()
        return [x for x in lines if x.startswith("| ")][1:]

    def test_make_link_revise(self):
        code, out, _ = self.run_cmd("make", self.coffee)
        self.assertEqual(code, 0)
        pid = self.ids()[0]
        payload = json.loads(out.strip().splitlines()[-1])
        self.assertEqual(payload["profileType"], 0)

        with mock.patch.object(aiden, "fetch_shared", return_value=dict(payload)):
            self.assertEqual(self.run_cmd("link", pid, "https://brew.link/p/AbC1")[0], 0)
        self.assertIn("[Install](https://brew.link/p/AbC1)", self.rows()[0])

        self.assertEqual(self.run_cmd("revise", pid, "sour")[0], 0)
        self.assertEqual(self.run_cmd("revise", pid, "bitter")[0], 0)
        r = {x["version"]: x for x in aiden.load_all(self.root)}
        self.assertEqual(sorted(r), [1, 2, 3])
        self.assertEqual((r[2]["parent"], r[2]["brew_link"]), (pid, None))
        self.assertTrue(r[3]["title"].endswith("v3"))
        self.assertEqual(len(self.rows()), 1)  # only the latest version is shown
        self.assertIn("Onyx Ginimao v3 |", self.rows()[0])

    def test_mismatched_link_is_not_saved(self):
        self.run_cmd("make", self.coffee)
        pid = self.ids()[0]
        wrong = {**aiden.load(self.root, pid)["settings"], "ratio": 18}
        with mock.patch.object(aiden, "fetch_shared", return_value=wrong):
            code, _, err = self.run_cmd("link", pid, "https://brew.link/p/AbC1")
        self.assertEqual(code, 1)
        self.assertIn("ratio", err)
        self.assertIsNone(aiden.load(self.root, pid)["brew_link"])

    def test_same_coffee_twice_keeps_both(self):
        self.run_cmd("make", self.coffee)
        self.run_cmd("make", self.coffee)
        self.assertEqual(len(set(self.ids())), 2)

    def test_import(self):
        shared = {**build(roast="Light")[0], "ratio": 17, "title": "x"}
        with mock.patch.object(aiden, "fetch_shared", return_value=shared):
            code, *_ = self.run_cmd("import", self.coffee, "https://brew.link/p/DCCk/drip")
        self.assertEqual(code, 0)
        self.assertEqual(aiden.load_all(self.root)[0]["action"], "imported")
        self.assertIn("1:17, ", self.rows()[0])
        self.assertIn("(https://brew.link/p/DCCk)", self.rows()[0])

    def test_doses(self):
        self.assertEqual(aiden.doses(16.5), {"32 oz": 57.6, "15 oz": 27.3})
        self.assertEqual(aiden.doses(16), {"32 oz": 59.4, "15 oz": 28.1})
        out = self.run_cmd("make", self.coffee)[1]
        self.assertIn("dose: 57.6 g for 32 oz, 27.3 g for 15 oz", out)
        self.assertIn("| 57.6 g / 27.3 g |", self.rows()[0])

    def test_brews(self):
        self.run_cmd("make", self.coffee)
        pid = self.ids()[0]
        self.assertIn("| 26 | *not rated yet* |", self.rows()[0])
        self.assertEqual(self.run_cmd("brew", pid, "--rating", 3.5, "--grind", 27,
                                      "--notes", "juicy | dry")[0], 0)
        self.assertIn("| 27 | 3.5/5 | juicy \\| dry |", self.rows()[0])
        self.assertEqual(self.run_cmd("brew", pid, "--last", "--rating", 4, "--dose", 56,
                                      "--water", 946)[0], 0)
        brew, = aiden.load(self.root, pid)["brews"]
        self.assertEqual((brew["rating"], brew["grind"], brew["dose_g"], brew["water_ml"], brew["notes"]),
                         (4, 27, 56, 946, "juicy | dry"))
        self.run_cmd("brew", pid, "--last", "--rating", 3.5)
        self.run_cmd("brew", pid, "--notes", "again")  # no stars, so the rated brew stays shown
        self.assertIn("3.5/5", self.rows()[0])
        self.assertEqual(len(aiden.load(self.root, pid)["brews"]), 2)
        self.run_cmd("revise", pid, "sour")
        self.assertEqual(aiden.load(self.root, pid[:-1] + "2")["brews"], [])
        self.assertIn("not rated yet", self.rows()[0])
        for bad in (["--rating", 6], ["--rating", "nan"], ["--grind", 41], ["--date", "today"], ["--dose", 500],
                    ["--water", 32], ["--last"], []):
            self.assertEqual(self.run_cmd("brew", pid, *bad)[0], 1, bad)
        self.assertEqual(len(aiden.load(self.root, pid)["brews"]), 2)

    def test_table_keeps_the_rest_of_the_readme(self):
        readme = self.root / "README.md"
        readme.write_text(f"# Top\n{aiden.TABLE_START}\nold\n{aiden.TABLE_END}\nbottom\n")
        self.run_cmd("make", self.coffee)
        text = readme.read_text()
        self.assertTrue(text.startswith("# Top\n") and text.endswith("\nbottom\n"))
        self.assertNotIn("old", text)
        readme.write_text("no markers")
        self.assertEqual(self.run_cmd("table")[0], 1)
        self.assertEqual(readme.read_text(), "no markers")

    def test_page_text_cannot_add_markup(self):
        self.coffee.write_text(json.dumps({
            "name": "a|b [x](http://evil.example) <img src=x>\n@someone",
            "process": "Washed", "source_url": "javascript:alert(1)"}))
        self.run_cmd("make", self.coffee)
        self.assertEqual(len(self.rows()), 1)
        row = self.rows()[0]
        for bad in ("a|b", "[x]", "://", "<img", "@", "javascript"):
            self.assertNotIn(bad, row)

    def test_plain_errors(self):
        self.coffee.write_text('{"name": "x", "colour": 1}')
        self.assertIn("colour", self.run_cmd("make", self.coffee)[2])
        self.assertEqual(self.run_cmd("show", "../secrets")[0], 1)
        self.assertEqual(self.run_cmd("show", "nope")[0], 1)
        with self.assertRaises(aiden.AidenError):
            aiden.link_code("https://evil.example/p/abc")


if __name__ == "__main__":
    unittest.main()
