from pathlib import Path
import tempfile
import unittest

from build import ASSETS, ROOT, Site, render

class BuildTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.out = Path(self.tmp.name)/"site"
        self.site = Site(output=self.out)

    def read(self, path):
        return (self.out/path).read_text(encoding="utf-8")

    def sub_page(self, path):
        self.site.page(path, "playlists.html", page_title="A & B", description="d", view="test", cards="")

    def test_render_escapes_and_rejects_unknown_names(self):
        self.assertEqual(render("{{a}} {{{a}}}", {"a":"<b>"}), "&lt;b&gt; <b>")
        with self.assertRaises(KeyError):
            render("{{missing}}", {})

    def test_build_publishes_only_the_site(self):
        self.site.build()
        self.assertEqual({p.name for p in self.out.iterdir()} - {"playlists", "images"},
            set(ASSETS) | {"index.html", "sitemap.xml", "data", "new"} | {str(y) for y in self.site.catalog.years})
        page = self.read("index.html")
        self.assertNotIn("{{", page)
        self.assertIn('href="./style.css?v=', page)
        self.assertIn('src="./app.js?v=', page)
        self.assertIn(f"<loc>{self.site.config['url']}</loc>", self.read("sitemap.xml"))

    def test_rebuild_removes_stale_pages(self):
        (self.out/"old").mkdir(parents=True)
        self.site.build()
        self.assertFalse((self.out/"old").exists())

    def test_nested_page_links_back_to_the_root(self):
        self.sub_page("playlists/2023/")
        page = self.read("playlists/2023/index.html")
        self.assertIn('href="../../style.css?v=', page)
        self.assertIn('class="brand" href="../../"', page)
        self.assertIn(f'rel="canonical" href="{self.site.config["url"]}playlists/2023/"', page)
        self.assertIn("<title>A &amp; B</title>", page)
        self.assertNotIn("app.js", page)

    def test_bad_or_duplicate_paths_are_rejected(self):
        for path in ("/x/", "x", "../x/", "a/../b/", "a b/"):
            with self.subTest(path), self.assertRaises(ValueError):
                self.sub_page(path)
        self.sub_page("x/")
        with self.assertRaises(ValueError):
            self.sub_page("x/")

if __name__ == "__main__":
    unittest.main()
