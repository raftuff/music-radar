import json
from pathlib import Path
import shutil
import tempfile
import unittest

from build import ASSETS, ROOT, Site
from catalog import Catalog

def annual(ident, ids, **changes):
    return {"id":ident, "label":"X", "publisher":"X", "kind":"annual", "title":"T", "sourceUrl":"https://e.org/",
            "rows":[{"id":i, "rank":n, "artist":"A", "album":i, "url":"https://e.org/", "cover":"", "service":"S"} for n, i in enumerate(ids, 1)], **changes}

class YearPages(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.src = Path(tmp.name)
        for name in ASSETS + ["templates", "data/lists", "data/weekly"]:
            (shutil.copytree if (ROOT/name).is_dir() else shutil.copy2)(ROOT/name, self.src/name)
        for name in ("site.json", "works.json"):
            shutil.copy2(ROOT/"data"/name, self.src/"data"/name)

    def add(self, year, lists, folder="lists"):
        (self.src/"data"/folder/f"{year}.json").write_text(json.dumps({"year":year, "lists":lists}), encoding="utf-8")

    def build(self):
        Site(self.src).build()
        return self.src/"_site"

    def read(self, path):
        return (self.src/"_site"/path).read_text(encoding="utf-8")

    def test_one_year_has_no_year_links(self):
        self.build()
        self.assertNotIn('class="year-nav"', self.read("index.html"))
        page = self.read("2026/index.html")
        self.assertIn('data-page="year" data-year="2026"', page)
        self.assertIn('data-catalog="../data/2026.json?v=', page)
        self.assertIn('data-page="new"', self.read("new/index.html"))

    def test_years_are_kept_apart_and_the_top_page_does_not_switch_by_itself(self):
        shared = Catalog(self.src/"data").of("annual")[0]["rows"][0]
        self.add(2027, [annual("overall-2027", [shared["id"], "apple:1"])])
        out = self.build()
        self.assertIn('data-year="2026" data-years="2027 2026"', self.read("index.html"))
        self.assertIn('<a href="../2027/" class="current" aria-current="page">2027</a><a href="../2026/">2026</a>', self.read("2027/index.html"))
        self.assertIn("/2027/</loc>", self.read("sitemap.xml"))
        data = json.loads((out/"data"/"2027.json").read_text(encoding="utf-8"))
        self.assertEqual([l["id"] for l in data["lists"]], ["overall-2027"])
        self.assertEqual({r["id"] for r in data["extra"]}, {shared["id"]})
        self.assertEqual(set(data["editorial"]), {shared["id"]})
        old = json.loads((out/"data"/"2026.json").read_text(encoding="utf-8"))
        self.assertNotIn("overall-2027", [l["id"] for l in old["lists"]])

    def test_mistakes_in_ids_and_years_stop_the_build(self):
        week = annual("weekly-2027-01-08", ["apple:1"], kind="weekly")
        for lists, folder in (([annual("guardian-x", ["apple:1"])], "lists"), ([annual("guardian-2026", ["apple:1"])], "lists"),
                              ([annual("a-2027", ["apple:1"]), annual("a-2027", ["apple:1"])], "lists"), ([week], "lists"),
                              ([{**week, "id":"weekly-2026-01-08"}], "weekly"), ([annual("a-2027", [None])], "lists")):
            with self.subTest(lists[0]["id"]), self.assertRaises(ValueError):
                self.add(2027, lists, folder)
                self.build()
            (self.src/"data"/folder/"2027.json").unlink()

    def test_the_shown_year_needs_lists(self):
        config = json.loads((self.src/"data"/"site.json").read_text(encoding="utf-8"))
        (self.src/"data"/"site.json").write_text(json.dumps({**config, "annualYear":2030}), encoding="utf-8")
        with self.assertRaises(ValueError):
            self.build()

    def test_save_writes_only_what_changed(self):
        catalog = Catalog(self.src/"data")
        before = {p: (p.stat().st_mtime_ns, p.read_bytes()) for p in catalog.files}
        catalog.save()
        self.assertEqual(before, {p: (p.stat().st_mtime_ns, p.read_bytes()) for p in catalog.files})
        catalog.of("weekly")[0]["rows"][0]["album"] = "変更"
        catalog.save()
        self.assertEqual([p.parent.name for p in before if p.read_bytes() != before[p][1]], ["weekly"])

if __name__ == "__main__":
    unittest.main()
