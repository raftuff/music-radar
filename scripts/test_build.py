from pathlib import Path
import json
import re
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
        self.site.page(path, "playlists.html", page_title="A & B", description="d", view="test", header_actions="section_header.html", cards="")

    def test_render_escapes_and_rejects_unknown_names(self):
        self.assertEqual(render("{{a}} {{{a}}}", {"a":"<b>"}), "&lt;b&gt; <b>")
        with self.assertRaises(KeyError):
            render("{{missing}}", {})

    def test_build_publishes_only_the_site(self):
        self.site.build()
        self.assertEqual({p.name for p in self.out.iterdir()} - {"playlists", "images"},
            set(ASSETS) | {"index.html", "404.html", "sitemap.xml", "new", "2026", "about"})
        page = self.read("index.html")
        self.assertNotIn("{{", page)
        self.assertIn('href="./style.css?v=', page)
        self.assertIn('src="../app.js?v=', self.read("2026/index.html"))
        self.assertIn(f"<loc>{self.site.config['url']}</loc>", self.read("sitemap.xml"))

    def test_every_page_has_the_shared_links_and_a_picture_for_sharing(self):
        self.site.build()
        for path in self.site.paths:
            page = self.read(path + "index.html")
            footer = re.search('<footer class="site-footer">.*?</footer>', page, re.S)[0]
            links = {(self.out/path/href).resolve() for href in re.findall('href="([^"#]*)"', footer)}
            self.assertEqual(links, {(self.out/p).resolve() for p in ("", "2026", "new", "playlists", "about")}, path)
            picture = re.search('property="og:image" content="([^"?]*)', page)[1]
            self.assertTrue((self.out/picture[len(self.site.config["url"]):]).is_file(), path)
            for data in re.findall('<script type="application/ld\\+json">(.*?)</script>', page):
                for item in json.loads(data)["itemListElement"]:
                    self.assertIn(item["item"][len(self.site.config["url"]):], self.site.paths)

    def test_contact_appears_only_once_it_is_decided(self):
        self.site.contact, self.site.about_label = "", "About"
        self.site.build()
        self.assertNotIn("お問い合わせ", self.read("about/index.html"))
        self.site = Site(output=self.out)
        self.site.contact, self.site.about_label = "name[アットマーク]example.com", "About・お問い合わせ"
        self.site.build()
        self.assertIn("name[アットマーク]example.com", self.read("about/index.html"))
        self.assertNotIn("name@example.com", self.read("about/index.html"))
        self.assertIn(">About・お問い合わせ</a>", self.read("index.html"))

    def test_analytics_and_its_notice_appear_together_on_every_page(self):
        for ident in ("", "G-TEST123"):
            self.site = Site(output=self.out)
            self.site.analytics_id = ident
            self.site.build()
            for path in self.site.paths:
                self.assertEqual(self.read(path + "index.html").count("googletagmanager.com/gtag/js?id=G-TEST123"), int(bool(ident)), path)
            self.assertEqual('id="analytics"' in self.read("about/index.html"), bool(ident))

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
