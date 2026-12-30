import json
from pathlib import Path
import re
import shutil
import tempfile
import unittest

from albums import Works, script_json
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

    def data(self, path, ident="albumData"):
        found = re.search(rf'<script type="application/json" id="{ident}">(.*?)</script>', self.read(path + "index.html"))
        return json.loads(found[1])

    def test_one_year_has_no_year_links(self):
        self.build()
        self.assertNotIn('class="year-nav"', self.read("index.html"))
        self.assertIn('data-page="year" data-year="2026" data-root="../"', self.read("2026/index.html"))
        self.assertIn('data-page="new"', self.read("new/index.html"))

    def test_every_list_has_a_page_that_reads_without_javascript(self):
        self.build()
        moved = self.data("", "movedLists")
        catalog = Catalog(self.src/"data")
        self.assertLessEqual({l["id"] for l in catalog.of("annual", 2026)} | {"library", "consensus", "genre:ヒップホップ"}, set(moved))
        titles = set()
        for ident, path in moved.items():
            page = self.read(path + "index.html")
            titles.add(re.search("<title>(.*?)</title>", page)[1])
            rows = self.data(path)["lists"][0]["rows"]
            self.assertEqual(page.count('<article class="album" '), len(rows), ident)
            self.assertIn(f'rel="canonical" href="https://raftuff.github.io/music-radar/{path}"', page)
            for href in re.findall(r'href="(\.\./[^"?#]*)', page):
                target = (self.src/"_site"/path/href).resolve()
                self.assertTrue(target.exists(), f"{path}: {href}")
        self.assertEqual(len(titles), len(moved))

    def test_every_genre_page_opens_with_a_visible_lead(self):
        self.build()
        for path in (self.src/"_site"/"2026"/"genre").glob("*/index.html"):
            lead = re.search(r'<p id="mediaDescription"([^>]*)>([^<]+)</p>', path.read_text(encoding="utf-8"))
            self.assertIsNotNone(lead, path)
            self.assertNotIn("hidden", lead[1])
            self.assertIn("の音楽メディアの年間ベストから", lead[2])

    def test_small_genres_are_not_offered_to_search_engines(self):
        self.build()
        sitemap = self.read("sitemap.xml")
        self.assertIn("/2026/genre/hip-hop/</loc>", sitemap)
        self.assertNotIn("/2026/genre/soundtrack/", sitemap)
        self.assertIn('content="noindex"', self.read("2026/genre/soundtrack/index.html"))
        self.assertNotIn('content="noindex"', self.read("2026/genre/hip-hop/index.html"))

    def test_years_are_kept_apart_and_the_top_page_does_not_switch_by_itself(self):
        shared = Catalog(self.src/"data").of("annual")[0]["rows"][0]
        self.add(2027, [annual("overall-2027", [shared["id"], "apple:1"], publisher="Y"), annual("guardian-2027", ["apple:1"])])
        self.build()
        self.assertIn("Best Albums of 2026", self.read("index.html"))
        self.assertIn('<a href="../2027/" class="current" aria-current="true">2027</a><a href="../2026/">2026</a>', self.read("2027/index.html"))
        self.assertIn("/2027/guardian/</loc>", self.read("sitemap.xml"))
        self.assertEqual({r["id"]:r["publicationCount"] for r in self.data("2027/albums/")["lists"][0]["rows"]}, {"apple:1":2, shared["id"]:1})
        self.assertEqual([r["id"] for r in self.data("2027/consensus/")["lists"][0]["rows"]], ["apple:1"])
        self.assertNotIn("apple:1", {r["id"] for r in self.data("2026/albums/")["lists"][0]["rows"]})
        moved = self.data("", "movedLists")
        self.assertEqual((moved["guardian"], moved["guardian-2027"], moved["library"]), ("2026/guardian/", "2027/guardian/", "2026/albums/"))
        self.assertEqual(self.data("2027/", "movedLists")["library"], "2027/albums/")

    def test_a_row_is_completed_from_other_lists(self):
        a = {"id":"apple:1", "rank":1, "artist":"A", "album":"B", "url":"https://shop.example/", "service":"Shop", "cover":"https://e.org/1.jpg"}
        b = {**a, "url":"https://music.apple.com/jp/album/b/1", "service":"Apple Music", "cover":"https://e.org/2.jpg"}
        lists = [{"id":"x", "kind":"annual", "publisher":"X", "rows":[a]}, {"id":"y", "kind":"annual", "publisher":"Y", "rows":[b]}, {"id":"z", "kind":"annual", "publisher":"Y", "rows":[b]}]
        works = Works(lists, {"apple:1":{"genre":"G"}}, {"G":{"label":"g"}})
        row = works.rows(lists[0])[0]
        self.assertEqual((row["url"], row["alternateUrl"], row["covers"]), (b["url"], a["url"], [a["cover"], b["cover"]]))
        self.assertEqual(works.chosen(lists)[0]["publishers"], ["X", "Y"])
        with self.assertRaises(ValueError):
            Works(lists, {}, {}).rows(lists[0])

    def test_embedded_data_cannot_close_the_script(self):
        self.assertNotIn("</script><", script_json("x", "</script><b>")[:-10])

    def test_mistakes_in_ids_and_years_stop_the_build(self):
        week = annual("weekly-2027-01-08", ["apple:1"], kind="weekly")
        for lists, folder in (([annual("guardian-x", ["apple:1"])], "lists"), ([annual("guardian-2026", ["apple:1"])], "lists"),
                              ([annual("a-2027", ["apple:1"]), annual("a-2027", ["apple:1"])], "lists"), ([week], "lists"),
                              ([{**week, "id":"weekly-2026-01-08"}], "weekly"), ([annual("a-2027", [None])], "lists")):
            with self.subTest(lists[0]["id"]), self.assertRaises(ValueError):
                self.add(2027, lists, folder)
                self.build()
            (self.src/"data"/folder/"2027.json").unlink()

    def picks_week(self, **changes):
        week = annual("weekly-2027-01-09", ["apple:1", "apple:2"], kind="weekly", label="2027-01-09")
        for r, names in zip(week["rows"], (["Pitchfork", "Stereogum"], ["Stereogum"])):
            r.update(releaseDate="2027-01-08", picks=[{"publisher":n, "series":"Album of the Week", "url":"https://e.org/"} for n in names])
        return {**week, **changes}

    def test_ways_to_browse_start_from_the_years_page(self):
        self.build()
        def ways(path):
            return re.search(r'id="annualAxis".*?</nav>', self.read(path), re.S)[0]
        for path, base, current in (("2026/pitchfork/index.html", "../../2026/", "#media"), ("2026/genre/hip-hop/index.html", "../../../2026/", "#genre"),
                                    ("2026/albums/index.html", "../../2026/", "albums/"), ("2026/consensus/index.html", "../../2026/", "albums/")):
            self.assertEqual(re.findall('href="([^"]*)"', ways(path)), [base + p for p in ("#media", "#genre", "albums/")])
            self.assertEqual(re.findall('href="([^"]*)" aria-current', ways(path)), [base + current])
        year = self.read("2026/index.html")
        self.assertEqual(ways("2026/index.html").count("data-subtitle="), 2)
        self.assertIn(re.search(r'data-axis="media"[^>]* data-text="([^"]*)"', year)[1], re.search(r'<p id="mediaDescription"[^>]*>([^<]*)</p>', year)[1])

    def test_all_albums_are_those_of_the_annual_lists(self):
        self.add(2026, [self.picks_week(id="weekly-2026-12-26")], "weekly")
        self.build()
        annual = {r["id"] for l in Catalog(self.src/"data").of("annual", 2026) for r in l["rows"]}
        self.assertEqual({r["id"] for r in self.data("2026/albums/")["lists"][0]["rows"]}, annual)

    def test_each_week_has_a_page_and_new_shows_the_newest(self):
        before = max(l["id"] for l in Catalog(self.src/"data", drafts=False).of("weekly"))[len("weekly-"):]
        self.add(2027, [self.picks_week()], "weekly")
        self.build()
        for path in ("new/", "new/2027-01-09/"):
            page = self.read(path + "index.html")
            title = re.sub(r"<[^>]+>|\s+", " ", re.search(r'<h1 id="heroTitle">(.*?)</h1>', page, re.S)[1]).split()
            self.assertEqual(" ".join(title), "Weekly Picks 毎週の新譜・注目アルバム 2027.01.09" if path == "new/" else "Weekly Picks 2027.01.09")
            self.assertIn('data-media="others"', page)
            self.assertNotIn("BY MEDIA", page)
            for part in ('class="control-line second"', 'id="mobileMedia"', 'id="mobileGenre"'):
                self.assertIn(part + " hidden", page)
                self.assertNotIn(part + " hidden", self.read("2026/albums/index.html"))
            self.assertIn('<span class="album-rank">2媒体</span>', page)
            self.assertIn("発売 2027.01.08", page)
            self.assertEqual(self.data(path)["lists"][0]["id"], "weekly-2027-01-09")
        self.assertIn(f'<a href="../../new/{before}/">← 前の週', self.read("new/2027-01-09/index.html"))
        self.assertNotIn("次の週", self.read("new/index.html") + self.read("new/2027-01-09/index.html"))
        self.assertIn("次の週 01.09 →", self.read(f"new/{before}/index.html"))
        # Lists from before WEEKLY PICKS stay reachable, but are not steps between its weeks.
        steps = re.search(r'<span class="week-links">(.*?)</span>', self.read("new/2026-12-05/index.html"))[1]
        self.assertNotIn("2026-12-11", steps)
        for path in ("2026-12-11", "2026-12-04", "2026-11-21", "2027-01-09"):
            self.assertIn(f'<a href="../new/{path}/">', self.read("new/index.html"))
        self.assertIn("NEW MUSIC FRIDAY", self.read("new/2026-12-11/index.html").upper())
        self.assertRegex(self.read("about/index.html"), "毎週の新譜は、[^<]*Stereogum[^<]*の新譜紹介")

    def test_the_top_page_shows_the_newest_week(self):
        rows = annual("x", [f"w{n}" for n in range(7)])["rows"]
        for n, row in enumerate(rows):
            row["cover"] = f"https://e.org/{n}.jpg" if n else ""
        week = lambda day, rows, **more: annual(f"weekly-{day}", [], kind="weekly", **more) | {"rows":rows}
        self.add(2026, [week("2026-12-19", rows[:2]), week("2026-12-26", rows)], "weekly")
        self.build()
        top, year = self.read("index.html"), self.read("2026/index.html")
        self.assertIn('最新：<time datetime="2026-12-26">2026.12.26</time>', top)
        self.assertIn("最新の7作品を見る", top)
        self.assertEqual(re.findall(r"https://e\.org/(\d)\.jpg", top), list("12345"))
        self.assertNotIn('id="weekly"', year)

    def test_the_top_page_leads_to_the_three_parts(self):
        self.build()
        top = self.read("index.html")
        self.assertEqual([re.sub("<[^>]+>", "", h) for h in re.findall(r"<h2[^>]*>(.*?)</h2>", top)][:2], ["Best Albums of 2026", "Weekly Picks"])
        for ident in re.findall(r'href="#(\w+)"', re.search('<nav class="top-jumps".*?</nav>', top, re.S)[0]):
            self.assertRegex(top, f'<section class="area[^"]*" id="{ident}"')
        # Each part of the annual area opens its own page; there is no site header.
        annual_area = re.search(r'<section class="area" id="annual".*?</section>', top, re.S)[0]
        links = re.findall('<a [^>]*href="([^"]*)"', annual_area)
        self.assertEqual(links[:5], ["./2026/", "./2026/#media", "./2026/#genre", "./2026/albums/", "./2026/pitchfork/"])
        # The covers are examples, not links; the button below them leads on.
        self.assertEqual(links[-2:], ["./2026/#media", "./2026/"])
        self.assertNotIn("<a", re.search('<ul class="area-covers">.*?</ul>', annual_area, re.S)[0])
        # Each cover of the week leads to that album on the page of new releases.
        weekly_area, new = re.search(r'<section class="area area-weekly".*?</section>', top, re.S)[0], self.read("new/index.html")
        covers = re.findall(r'<a href="\./new/#(album-\w+)"><img.*?<strong>(.*?)</strong>', weekly_area)
        self.assertEqual(len(covers), 5)
        for ident, album in covers:
            card = re.search(f'<article class="album" id="{ident}">.*?</article>', new, re.S)[0]
            self.assertRegex(card, f'<h2 class="album-title"><a [^>]*>{re.escape(album)}</a>')
        for link in links:
            page, _, part = link.partition("#")
            self.assertIn(f'data-axis="{part}"' if part else "<h1", self.read(page + "index.html"))
        self.assertNotIn('<header class="top">', top)
        self.assertIn('<header class="top">', self.read("new/index.html"))
        rows = {r["id"] for l in Catalog(self.src/"data").of("annual", 2026) for r in l["rows"]}
        self.assertIn(f"<strong>{len(rows)}</strong>作品", annual_area)
        self.assertEqual(re.findall('alt="" loading="lazy"><strong>(.*?)</strong>', annual_area),
            ["Popstar", "you seem pretty sad for a girl so in love", "Lost Weekend", "U", "OCTANE"])

    def test_the_example_albums_follow_the_year(self):
        path = self.src/"data"/"site.json"
        config = json.loads(path.read_text(encoding="utf-8"))
        rows = annual("overall-2027", ["apple:1"], publisher="Y")
        rows["rows"][0]["cover"] = "https://e.org/new.jpg"
        self.add(2027, [rows])
        path.write_text(json.dumps({**config, "annualYear":2027}), encoding="utf-8")
        self.build()
        top = self.read("index.html")
        self.assertIn("<span>最新は2027年版です。</span>", top)
        self.assertIn("https://e.org/new.jpg", top)
        self.assertNotIn("Best Albums of 2026", top)
        path.write_text(json.dumps({**config, "topAlbums":{"2026":["apple:0"]}}), encoding="utf-8")
        with self.assertRaises(ValueError):
            self.build()

    def test_weekly_texts_stay_on_the_weekly_pages(self):
        week = self.picks_week(lead="PitchforkとStereogumの2作品。")
        week["rows"][0].update(artistNote="週の人物文", albumNote="週の作品文", noteSources=[{"name":"元記事", "url":"https://e.org/n"}])
        week["rows"][0]["picks"][0].update(reason="週の選出理由", reasonFrom="元記事のレビューより")
        known = Catalog(self.src/"data").of("annual", 2026)[0]["rows"][0]
        week["rows"][1] = {**known, "picks":week["rows"][1]["picks"], "artistNote":"年間にない文", "noteSources":[{"name":"元記事", "url":"https://e.org/n"}]}
        self.add(2027, [week], "weekly")
        self.build()
        page = self.read("new/2027-01-09/index.html")
        for text in ("週の人物文", "週の作品文", "週の選出理由", "元記事のレビューより：", "年間にない文", "PitchforkとStereogumの2作品。", 'href="https://e.org/n"'):
            self.assertIn(text, page)
        for path in (self.src/"_site").glob("20*/**/index.html"):
            for text in ("週の人物文", "週の選出理由", "年間にない文"):
                self.assertNotIn(text, path.read_text(encoding="utf-8"), path)

    def test_a_lead_names_only_what_the_week_has(self):
        for lead in ("NMEが選んだ作品。", "ジャズを中心に紹介。", "あ" * 201):
            with self.subTest(lead), self.assertRaises(ValueError):
                self.add(2027, [self.picks_week(lead=lead)], "weekly")
                self.build()

    def test_old_weeks_are_folded_by_year(self):
        self.add(2027, [{**self.picks_week(), "id":f"weekly-2027-{n:02d}-02", "label":str(n)} for n in range(1, 11)], "weekly")
        self.build()
        page = self.read("new/index.html")
        index = re.search('<nav class="week-index".*?</nav>', page, re.S)[0]
        recent, older = index.split("過去の週をすべて見る", 1)
        self.assertEqual(recent.count("<a "), 8)
        self.assertIn("<h3>2027年</h3>", older)
        self.assertIn("2027-01-02", older.split("<h3>2026年</h3>")[0])
        self.assertIn("2026-12-19", older)
        self.assertNotIn("<details open>", index)
        self.assertIn("<details open><summary>過去の週をすべて見る", self.read("new/2027-01-02/index.html"))

    def test_missing_pages_link_back_from_any_depth(self):
        self.build()
        page = self.read("404.html")
        self.assertIn('href="/music-radar/new/"', page)
        self.assertIn('href="/music-radar/style.css', page)
        self.assertNotIn("404", self.read("sitemap.xml"))

    def test_draft_weeks_are_never_published(self):
        self.add(2027, [self.picks_week(draft=True)], "weekly")
        self.build()
        self.assertFalse((self.src/"_site"/"new"/"2027-01-09").exists())
        self.assertNotIn("2027-01-09", self.read("new/index.html") + self.read("sitemap.xml"))
        self.assertNotIn("apple:2", {r["id"] for r in self.data("2026/albums/")["lists"][0]["rows"]})
        Site(self.src, drafts=True).build()
        self.assertTrue((self.src/"_site"/"new"/"2027-01-09"/"index.html").exists())
        self.assertIn("weekly-2027-01-09", [l["id"] for l in Catalog(self.src/"data").of("weekly")])

    def test_mistakes_in_picks_stop_the_build(self):
        rows = self.picks_week()["rows"]
        for bad in ([rows[0], {**rows[1], "picks":[]}], [rows[0], {**rows[1], "id":rows[0]["id"]}], [{**rows[0], "releaseDate":"2027"}],
                    [{**rows[0], "picks":[{"publisher":"X", "series":"S", "url":"javascript:x"}]}], [{**rows[0], "artistNote":"参照先がない"}]):
            with self.subTest(bad), self.assertRaises(ValueError):
                self.add(2027, [self.picks_week(rows=bad)], "weekly")
                self.build()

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
