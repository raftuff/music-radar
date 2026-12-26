import json
from pathlib import Path
import shutil
import tempfile
import unittest

from build import ROOT, Site
from import_playlist import differences, dump, fill_artwork, parse

def track(no, title=None):
    return {"no":no, "title":title or f"Song {no}", "artist":"A & B", "album":"Album", "appleId":str(100 + no)}

def playlist(ident, **changes):
    return {"id":ident, "title":ident.replace("-", "–"), "years":[int(y) for y in ident.split("-")],
            "appleMusicUrl":"https://music.apple.com/jp/playlist/x/pl.x", "verifiedAt":"2026-12-25",
            "tracks":[track(1, "Zebra"), track(2, "Apple")], **changes}

class PlaylistPages(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.src = Path(tmp.name)
        shutil.copytree(ROOT/"templates", self.src/"templates")
        shutil.copytree(ROOT/"fonts", self.src/"fonts")
        for name in ("app.js", "style.css", "playlists.css", "playlist.js", "manifest.webmanifest", "icon.png", ".nojekyll"):
            shutil.copy2(ROOT/name, self.src/name)
        (self.src/"data"/"playlists").mkdir(parents=True)
        for name in ("site.json", "works.json"):
            shutil.copy2(ROOT/"data"/name, self.src/"data"/name)
        for name in ("lists", "weekly"):
            shutil.copytree(ROOT/"data"/name, self.src/"data"/name)
        (self.src/"images"/"playlists").mkdir(parents=True)

    def add(self, p):
        (self.src/"data"/"playlists"/f"{p['id']}.json").write_text(json.dumps(p), encoding="utf-8")
        for suffix in ("", "-600"):
            (self.src/"images"/"playlists"/f"{p['id']}{suffix}.jpg").write_bytes(b"x")

    def build(self, **options):
        Site(self.src, **options).build()
        return self.src/"_site"

    def test_order_neighbours_and_links(self):
        for ident in ("2016-2017", "2023", "2015"):
            self.add(playlist(ident))
        out = self.build()
        index = (out/"playlists"/"index.html").read_text(encoding="utf-8")
        positions = [index.index(f'<h2><a href="{i}/">') for i in ("2023", "2016-2017", "2015")]
        self.assertEqual(positions, sorted(positions))
        page = (out/"playlists"/"2016-2017"/"index.html").read_text(encoding="utf-8")
        self.assertLess(page.index("Zebra"), page.index("Apple</strong>"))
        self.assertIn("A &amp; B", page)
        self.assertIn('<a href="../2023/">← 2023年</a>', page)
        self.assertIn('<a href="../2015/">2015年 →</a>', page)
        self.assertIn("/playlists/2016-2017/</loc>", (out/"sitemap.xml").read_text(encoding="utf-8"))
        self.assertIn('href="./playlists/"', (out/"index.html").read_text(encoding="utf-8"))

    def test_draft_is_never_published_by_default(self):
        self.add(playlist("2023", verifiedAt=None))
        out = self.build()
        self.assertFalse((out/"playlists").exists() or (out/"images").exists())
        self.assertNotIn("playlists/", (out/"index.html").read_text(encoding="utf-8"))
        self.assertTrue((self.build(drafts=True)/"playlists"/"2023"/"index.html").exists())

    def test_bad_data_stops_the_build(self):
        for bad in ({"tracks":[track(1), track(3)]}, {"tracks":[track(2), track(1)]}, {"tracks":[]},
                    {"tracks":[{**track(1), "artist":""}]}, {"appleMusicUrl":"javascript:x"}, {"verifiedAt":"済"},
                    {"tracks":[{**track(1), "artwork":"javascript:x"}]}):
            with self.subTest(bad), self.assertRaises(ValueError):
                self.add(playlist("2023", **bad))
                self.build()

class ImportTest(unittest.TestCase):
    def page(self, count=2, order=("101", "102"), title="One"):
        items = [{"title":t, "artistName":"A", "tertiaryLinks":[{"title":"X"}],
                  "contentDescriptor":{"identifiers":{"storeAdamID":i}}, "artwork":{"dictionary":{"url":"https://x/{w}x{h}bb.{f}"}}} for t, i in ((title, "101"), ("Two", "102"))]
        data = {"data":[{"data":{"sections":[
            {"itemKind":"containerDetailHeaderLockup", "items":[{"trackCount":count, "artwork":{"dictionary":{"url":"u"}}}]},
            {"itemKind":"trackLockup", "items":items}]}}]}
        meta = "".join(f'<meta property="music:song" content="https://music.apple.com/jp/song/x/{i}">' for i in order)
        return meta + '<script type="application/json" id="serialized-server-data">' + json.dumps(data) + "</script>"

    def test_parse_keeps_order(self):
        tracks, _ = parse(self.page())
        self.assertEqual([(t["no"], t["title"]) for t in tracks], [(1, "One"), (2, "Two")])

    def test_parse_rejects_incomplete_or_inconsistent_pages(self):
        for page in (self.page(count=3), self.page(order=("102", "101")), self.page(title=""), "<html></html>"):
            with self.assertRaises(ValueError):
                parse(page)

    def test_dump_round_trips(self):
        p = playlist("2023")
        self.assertEqual(json.loads(dump(p)), p)

    def test_fill_artwork_changes_nothing_else(self):
        saved = [track(1), {**track(2), "artwork":"https://mine"}, track(3)]
        current = [{**track(n), "title":"Changed", "artwork":f"https://new/{n}"} for n in (2, 1)]
        self.assertEqual(fill_artwork(saved, current), 1)
        self.assertEqual(saved, [{**track(1), "artwork":"https://new/1"}, {**track(2), "artwork":"https://mine"}, track(3)])

    def test_differences(self):
        a, b, c = track(1), track(2), track(3)
        self.assertEqual(differences([a, b], [a, b]), [])
        self.assertEqual(differences([a, b], [b, a]), ["共通する曲の順番が異なります"])
        self.assertEqual(len(differences([a, b], [a, c])), 2)

if __name__ == "__main__":
    unittest.main()
