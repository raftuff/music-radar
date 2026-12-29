import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from catalog import Catalog
from weekly_picks import FEEDS, main

def item(title, day, text="", categories=(), url="https://e.org/a"):
    cats = "".join(f"<category><![CDATA[{c}]]></category>" for c in categories)
    return f"<item><title><![CDATA[{title}]]></title><link>{url}</link><pubDate>{day} 2027 12:00:00 +0000</pubDate><description><![CDATA[{text}]]></description>{cats}</item>"

NPR = """Intro.<br/><br/>The Starting 5<br>(02:22) Album No. 1<br>- One, 'First'<br/><br/>(03:00) Two &amp; Co<br>'Second' Original Soundtrack<br/><br/>
(36:56) The Lightning Round<br/><br/>- V/A, 'It's Third'<br>• Old, 'Again' (vinyl reissue)<br>- Late, 'Early'<br>- unreadable<br/><br/>Sample the albums via our playlist<br>- Not, 'Read'"""

def album(ident, artist, title, day="2027-01-08", **more):
    return {"wrapperType":"collection", "collectionType":"Album", "collectionId":ident, "artistName":artist, "collectionName":title, "releaseDate":day + "T08:00:00Z",
            "collectionViewUrl":f"https://music.apple.com/jp/album/x/{ident}?uo=4", "artworkUrl100":f"https://a.org/{ident}/100x100bb.jpg", **more}

class FakeApple:
    def __init__(self, albums, only_by_artist=()):
        self.found, self.hidden = albums, only_by_artist

    def get(self, endpoint, **q):
        if endpoint == "lookup":
            wanted = q["id"].split(",")
            return [x for x in self.found if str(x["collectionId"]) in wanted or f"9{x['collectionId']}" in wanted]
        if q["entity"] == "musicArtist":
            return [{"artistName":x["artistName"], "artistId":f"9{x['collectionId']}"} for x in self.found if x["artistName"] == q["term"]]
        return [x for x in self.found if x["collectionId"] not in self.hidden and (x["collectionName"].split(" - ")[0].casefold() in q["term"].casefold() or x["artistName"] in q["term"])]

class WeeklyPicks(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data = Path(tmp.name)
        for name in ("lists", "weekly"):
            (self.data/name).mkdir()
        (self.data/"works.json").write_text("{}", encoding="utf-8")
        self.newsletter = [{"artist":"One", "album":"First EP", "url":"https://pitchfork.com/reviews/albums/one/?utm=x"}, {"artist":"Old Star", "album":"Classic", "url":"https://pitchfork.com/reviews/albums/old/"}]
        self.feeds = {
            "Stereogum": item("Album Of The Week: Star&#8217;s Star Album", "Tue, 05 Jan", categories=["Album Of The Week", "Star", "Star's"]) + item("Album Of The Week: Past Week", "Tue, 29 Dec", categories=["Past"]),
            "NPR Music": item("New Music Friday: The best", "Fri, 08 Jan", NPR) + item("Another show", "Thu, 07 Jan", "- No, 'No'") + item("Older", "Fri, 01 Jan"),
            "Bandcamp Daily": item("Two and Co, “Second”", "Wed, 06 Jan", categories=["Album of the Day"]) + item("Best of", "Wed, 06 Jan", categories=["Lists"]) + item("Older", "Fri, 01 Jan"),
        }
        self.apple = [album(1, "One", "First - EP"), album(2, "Old Star", "Classic", "1990-01-01"), album(3, "Star's", "Star Album"), album(4, "Two & Co", "Second"),
                      album(5, "Late", "Early", "2026-10-01"), album(6, "Late", "Other"), album(7, "Various Artists", "Its Thirds")]

    def add(self, folder, year, lists):
        (self.data/folder/f"{year}.json").write_text(json.dumps({"year":year, "lists":lists}), encoding="utf-8")

    def run_week(self, day="2027-01-09", hidden=(), broken=()):
        path = self.data/"newsletter.json"
        path.write_text(json.dumps(self.newsletter), encoding="utf-8")
        def fetch(url):
            name = next(n for n, u in FEEDS.items() if u == url)
            if name in broken:
                raise OSError("down")
            return f"<rss><channel>{self.feeds[name]}</channel></rss>".encode()
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            main([day, str(path), "--data", str(self.data)], fetch, FakeApple(self.apple, hidden))
        found = [l for l in Catalog(self.data).of("weekly") if l["id"] == f"weekly-{day}"]
        return found[0] if found else None, out.getvalue()

    def test_gathers_one_row_per_album_with_every_publication(self):
        week, report = self.run_week()
        self.assertTrue(week["draft"])
        self.assertEqual([(r["artist"], r["album"], [p["publisher"] for p in r["picks"]]) for r in week["rows"]],
            [("One", "First EP", ["Pitchfork", "NPR Music"]), ("Old Star", "Classic", ["Pitchfork"]), ("Star's", "Star Album", ["Stereogum"]),
             ("Two & Co", "Second", ["NPR Music", "Bandcamp Daily"]), ("Various Artists", "It's Third", ["NPR Music"])])
        self.assertEqual(week["rows"][0]["picks"][0]["url"], "https://pitchfork.com/reviews/albums/one/")
        self.assertEqual((week["rows"][0]["id"], week["rows"][0]["releaseDate"]), ("apple:1", "2027-01-08"))
        for text in ("Old – Again: 再発", "Late – Early: 発売から6週間を超える", "読み取れない項目「- unreadable」", "It's Third: Apple Musicで一致なし。候補：Various Artists – Its Thirds https://music.apple.com/jp/album/x/7"):
            self.assertIn(text, report)

    def test_albums_missing_from_search_are_found_through_the_artist(self):
        week, _ = self.run_week(hidden=(1, 3))
        self.assertEqual([r["id"] for r in week["rows"]][:3], ["apple:1", "apple:2", "apple:3"])

    def test_known_albums_keep_their_id_and_extras_appear_only_once(self):
        row = lambda ident, artist, title, **more: {"id":ident, "rank":1, "artist":artist, "album":title, "url":"https://music.apple.com/jp/album/x/" + ident[-1], "cover":"", "service":"Apple Music", **more}
        picks = [{"publisher":"NPR Music", "series":"S", "url":"https://e.org/"}]
        self.add("weekly", 2026, [{"id":"weekly-2026-12-19", "label":"x", "title":"x", "kind":"weekly", "rows":[row("apple:71", "One", "First", picks=picks), row("apple:4", "Two & Co", "Second", picks=picks)]},
            {"id":"weekly-2026-12-11", "label":"y", "title":"y", "kind":"weekly", "rows":[row("apple:73", "Star", "Renamed")]}])
        week, report = self.run_week()
        self.assertEqual([r["id"] for r in week["rows"]][:3], ["apple:71", "apple:2", "apple:73"])
        self.assertNotIn("Second", [r["album"] for r in week["rows"]])
        self.assertIn("weekly-2026-12-19 に掲載済み", report)

    def test_a_broken_feed_is_reported_and_drafts_can_be_redone(self):
        week, report = self.run_week(broken=["NPR Music"])
        self.assertIn("NPR Music: フィードを読めなかった", report)
        self.assertEqual(len(week["rows"]), 4)
        self.assertEqual(len(self.run_week()[0]["rows"]), 5)
        self.assertEqual(len(Catalog(self.data).of("weekly")), 1)

    def test_published_weeks_other_days_and_bad_newsletters_are_refused(self):
        self.run_week()
        saved = json.loads((self.data/"weekly"/"2027.json").read_text(encoding="utf-8"))
        del saved["lists"][0]["draft"]
        self.add("weekly", 2027, saved["lists"])
        with contextlib.redirect_stderr(io.StringIO()):
            for day in ("2027-01-09", "2027-01-08"):
                with self.subTest(day), self.assertRaises(SystemExit):
                    self.run_week(day)
            self.newsletter[0]["url"] = "https://links.example/x"
            with self.assertRaises(SystemExit):
                self.run_week("2027-01-16")

    def test_an_empty_week_saves_nothing(self):
        self.newsletter = []
        week, report = self.run_week("2027-02-06")
        self.assertIsNone(week)
        self.assertIn("保存していません", report)

if __name__ == "__main__":
    unittest.main()
