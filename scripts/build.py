#!/usr/bin/env python3
"""Generate the public site into _site/ from templates and data (standard library only)."""
import argparse
import hashlib
import html
import json
from pathlib import Path
import re
import shutil
from urllib.parse import quote
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[1]
# Files copied as they are. Anything else in the repository is never published.
ASSETS = ["app.js", "style.css", "albums.json", "manifest.webmanifest", "icon.png", ".nojekyll", "fonts"]
PLACEHOLDER = re.compile(r"\{\{\{(\w+)\}\}\}|\{\{(\w+)\}\}")

def render(template, values):
    """{{name}} is HTML-escaped; {{{name}}} inserts ready-made HTML. Unknown names are errors."""
    def value(m):
        raw, text = m.groups()
        return str(values[raw]) if raw else html.escape(str(values[text]))
    return PLACEHOLDER.sub(value, template)

def version(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()[:10]

class Site:
    def __init__(self, source=ROOT, output=None):
        self.source, self.output = source, output or source/"_site"
        self.config = json.loads((source/"data"/"site.json").read_text(encoding="utf-8"))
        if not re.fullmatch(r"https://[^?#]+/", self.config["url"]):
            raise ValueError("data/site.json: url must start with https:// and end with /")
        self.paths = []

    def template(self, name, **values):
        return render((self.source/"templates"/name).read_text(encoding="utf-8"), values)

    def script(self, name, root):
        return f'<script defer src="{root}{name}?v={version(self.source/name)}"></script>\n'

    def page(self, path, template, *, title, description, view, header_actions="", scripts=(), og_type="website", **values):
        """Write one page. path is "" for the top page, or e.g. "playlists/2023/"."""
        if path and not re.fullmatch(r"(?:[^/\\?#\s]+/)+", path) or ".." in path.split("/"):
            raise ValueError(f"Invalid page path: {path!r}")
        if path in self.paths:
            raise ValueError(f"Duplicate page path: {path!r}")
        root = "../" * path.count("/") or "./"
        common = {"root": root, "site_name": self.config["name"]}
        page = self.template("base.html", **common, title=title, description=description, view=view,
            og_type=og_type, canonical=self.config["url"] + quote(path),
            style_version=version(self.source/"style.css"),
            scripts="".join(self.script(name, root) for name in scripts),
            header_actions=self.template(header_actions, **common) if header_actions else "",
            content=self.template(template, **common, **values))
        target = self.output/path/"index.html"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(page, encoding="utf-8")
        self.paths.append(path)

    def copy_assets(self):
        for name in ASSETS:
            source = self.source/name
            if source.is_dir():
                shutil.copytree(source, self.output/name)
            else:
                shutil.copy2(source, self.output/name)

    def sitemap(self):
        urls = "".join(f"  <url><loc>{escape(self.config['url'] + quote(p))}</loc></url>\n" for p in self.paths)
        (self.output/"sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + urls + "</urlset>\n", encoding="utf-8")

    def build(self):
        if self.output.exists():
            shutil.rmtree(self.output)
        self.output.mkdir(parents=True)
        self.copy_assets()
        self.home()
        # Future sections (years, new releases, playlists, articles) each add their
        # top page and detail pages here with self.page(...).
        self.sitemap()

    def home(self):
        self.page("", "home.html",
            title=f"{self.config['name']}｜{self.config['annualYear']}年 年間ベストアルバム・新譜まとめ",
            description=self.config["description"], view="home",
            header_actions="home_header.html", scripts=["app.js"])

def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    site = Site()
    site.build()
    print(f"{len(site.paths)} page(s) written to {site.output}")

if __name__ == "__main__":
    main()
