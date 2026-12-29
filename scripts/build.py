#!/usr/bin/env python3
"""Generate the public site into _site/ from templates and data (standard library only)."""
import argparse
from datetime import date
import hashlib
import html
import json
from pathlib import Path
import re
import shutil
from urllib.parse import quote, urlsplit
from xml.sax.saxutils import escape

from albums import AlbumPages
from catalog import ROOT
# Files copied as they are. Anything else in the repository is never published.
ASSETS = ["share.png", "app.js", "background.webp", "background-phone.webp", "hero-grain.webp", "style.css", "playlists.css", "playlist.js", "manifest.webmanifest", "icon.png", ".nojekyll", "fonts"]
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
    def __init__(self, source=ROOT, output=None, drafts=False):
        self.source, self.output, self.drafts = source, output or source/"_site", drafts
        self.config = json.loads((source/"data"/"site.json").read_text(encoding="utf-8"))
        if not re.fullmatch(r"https://[^?#]+/", self.config["url"]):
            raise ValueError("data/site.json: url must start with https:// and end with /")
        self.contact = self.config["contact"]
        if "@" in self.contact:
            raise ValueError("data/site.json: write [アットマーク] instead of @ in contact, so that the address is harder to collect")
        # Empty: no measurement and no notice about it.
        self.analytics_id = self.config["analyticsId"]
        if not re.fullmatch(r"(G-[A-Z0-9]+)?", self.analytics_id):
            raise ValueError("data/site.json: analyticsId must look like G-XXXXXXXXXX, or be empty")
        self.about_label = "About・お問い合わせ" if self.contact else "About"
        self.has_playlists = False
        self.paths, self.indexed = [], []

    def template(self, name, **values):
        return render((self.source/"templates"/name).read_text(encoding="utf-8"), values)

    def script(self, name, root):
        return f'<script defer src="{root}{name}?v={version(self.source/name)}"></script>\n'

    def page(self, path, template, *, page_title, description, view, theme_color="#101210", header_actions="", styles=(), scripts=(), image="", og_type="website", body="", media_theme="neutral", indexed=True, section="", trail=(), root="", file="", **values):
        """Write one page. path is "" for the top page, or e.g. "playlists/2023/".

        section marks the current header link (annual, new or playlists). trail lists the pages above as (name, path)."""
        if path and not re.fullmatch(r"(?:[^/\\?#\s]+/)+", path) or ".." in path.split("/"):
            raise ValueError(f"Invalid page path: {path!r}")
        if path in self.paths:
            raise ValueError(f"Duplicate page path: {path!r}")
        root = root or "../" * path.count("/") or "./"
        common = {"root": root, "site_name": self.config["name"], "home_year": self.config["annualYear"], "about_label": self.about_label}
        current = lambda name, value: f' aria-current="{value}"' if section == name else ""
        # A list inside a section is not the section's own page, so it is marked "true" rather than "page".
        header_nav = self.template("header_nav.html", **common, nav_class="header-period" if header_actions == "albums_header.html" else "section-links",
            annual_current=current("annual", "true"), weekly_current=current("new", "true"),
            playlists_link=f'      <a class="to-playlists" href="{root}playlists/"{current("playlists", "page" if path == "playlists/" else "true")}>プレイリスト</a>\n' if self.has_playlists else "")
        page = self.template("base.html", **common, title=page_title, description=description, view=view, theme_color=theme_color, body=body, media_theme=media_theme,
            robots="" if indexed else '<meta name="robots" content="noindex">\n',
            og_type=og_type, canonical=self.config["url"] + quote(path),
            style_version=version(self.source/"style.css"),
            styles="".join(f'<link rel="stylesheet" href="{root}{name}?v={version(self.source/name)}">\n' for name in styles),
            image=self.config["url"] + (image or f"share.png?v={version(self.source/'share.png')}"), card="summary" if image else "summary_large_image",
            breadcrumbs=self.breadcrumbs([*trail, (page_title.split("｜")[0], path)]) if trail else "",
            analytics=self.template("analytics.html", id=self.analytics_id, host=urlsplit(self.config["url"]).hostname) if self.analytics_id else "",
            footer=self.template("site_footer.html", **common, playlists_link=f'    <a href="{root}playlists/">プレイリスト</a>\n' if self.has_playlists else ""),
            scripts="".join(self.script(name, root) for name in scripts),
            # The top page has none: it starts with its own large name and links.
            site_header=self.template("site_header.html", **common, header_actions=self.template(header_actions, **{**values, **common}, header_nav=header_nav)) if header_actions else "",
            content=self.template(template, **common, **values))
        target = self.output/(file or path + "index.html")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(page, encoding="utf-8")
        if file:
            return
        self.paths.append(path)
        if indexed:
            self.indexed.append(path)

    def breadcrumbs(self, trail):
        """Tells search engines where the page sits in the site."""
        items = [{"@type":"ListItem", "position":n, "name":name, "item":self.config["url"] + quote(path)}
                 for n, (name, path) in enumerate([(self.config["name"], ""), *trail], 1)]
        data = json.dumps({"@context":"https://schema.org", "@type":"BreadcrumbList", "itemListElement":items}, ensure_ascii=False)
        return '<script type="application/ld+json">' + data.replace("<", "\\u003c") + "</script>\n"

    def cover(self, p, suffix=""):
        name = f"images/playlists/{p['id']}{suffix}.jpg"
        return f"{name}?v={version(self.source/name)}"

    def copy_assets(self):
        for name in ASSETS:
            source = self.source/name
            if source.is_dir():
                shutil.copytree(source, self.output/name)
            else:
                shutil.copy2(source, self.output/name)

    def sitemap(self):
        urls = "".join(f"  <url><loc>{escape(self.config['url'] + quote(p))}</loc></url>\n" for p in self.indexed)
        (self.output/"sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + urls + "</urlset>\n", encoding="utf-8")

    def build(self):
        if self.output.exists():
            shutil.rmtree(self.output)
        self.output.mkdir(parents=True)
        self.copy_assets()
        playlists = self.load_playlists()
        self.has_playlists = bool(playlists)
        AlbumPages(self, playlists).build()
        if playlists:
            self.playlists(playlists)
        # GitHub Pages shows this for any missing address, at any depth, so its links start from the site's root.
        self.page("404/", "404.html", page_title=f"ページが見つかりません｜{self.config['name']}", view="about", header_actions="section_header.html", indexed=False,
            description="お探しのページは見つかりませんでした。", root=urlsplit(self.config["url"]).path, file="404.html")
        # Articles will add their top page and detail pages here with self.page(...).
        self.sitemap()

    def load_playlists(self):
        """Newest first. Playlists without verifiedAt are drafts, and are never published."""
        found = []
        for path in sorted((self.source/"data"/"playlists").glob("*.json")):
            p = json.loads(path.read_text(encoding="utf-8"))
            def check(ok, problem):
                if not ok:
                    raise ValueError(f"data/playlists/{path.name}: {problem}")
            check(re.fullmatch(r"\d{4}(-\d{4})?", path.stem) and p["id"] == path.stem, "id must match the file name, e.g. 2023 or 2016-2017")
            check(p["title"] and p["years"], "title and years are required")
            check(p["appleMusicUrl"].startswith("https://music.apple.com/"), "appleMusicUrl must be an Apple Music link")
            check(p["tracks"] and [t["no"] for t in p["tracks"]] == list(range(1, len(p["tracks"]) + 1)), "track numbers must run 1, 2, 3… in order")
            for t in p["tracks"]:
                check(t["title"] and t["artist"] and "album" in t, f"track {t['no']}: title, artist and album are required")
                check(t.get("artwork", "https://").startswith("https://"), f"track {t['no']}: artwork must be an https link")
            for name in (f"{p['id']}.jpg", f"{p['id']}-600.jpg"):
                check((self.source/"images"/"playlists"/name).is_file(), f"images/playlists/{name} is missing")
            if p["verifiedAt"] is not None:
                date.fromisoformat(p["verifiedAt"])
            if p["verifiedAt"] or self.drafts:
                found.append(p)
        return sorted(found, key=lambda p: max(p["years"]), reverse=True)

    def playlists(self, playlists):
        target = self.output/"images"/"playlists"
        target.mkdir(parents=True)
        cards = ""
        for i, p in enumerate(playlists):
            covers = {"cover":self.cover(p), "cover_small":self.cover(p, "-600")}
            for name in (f"{p['id']}.jpg", f"{p['id']}-600.jpg"):
                shutil.copy2(self.source/"images"/"playlists"/name, target/name)
            common = {"id":p["id"], "title":p["title"], "count":len(p["tracks"]), "apple_url":p["appleMusicUrl"]}
            cards += self.template("playlist_card.html", **common, loading=' loading="lazy"' if i > 2 else "",
                **{k:"../" + v for k, v in covers.items()})
            def neighbour(index, text):
                if not 0 <= index < len(playlists):
                    return ""
                return f'<a href="../{playlists[index]["id"]}/">{html.escape(text.format(playlists[index]["title"]))}</a>'
            artists = "、".join(list(dict.fromkeys(t["artist"] for t in p["tracks"]))[:3])
            links = neighbour(i - 1, "← {}年") + neighbour(i + 1, "{}年 →")
            self.page(f"playlists/{p['id']}/", "playlist.html",
                page_title=f"{p['title']}年のプレイリスト（{len(p['tracks'])}曲）｜{self.config['name']}",
                description=f"MUSIC RADARが独自に選んだ{p['title']}年のプレイリスト、全{len(p['tracks'])}曲。{artists}など、ジャンルを横断して選曲。作業中や移動中など、さまざまなシーンのBGMに。全曲の曲順を掲載、Apple Musicで聴ける。",
                section="playlists", trail=[("年間プレイリスト", "playlists/")], view="playlist", theme_color="#ffffff", header_actions="section_header.html", styles=["playlists.css"], scripts=["playlist.js"], image=covers["cover"],
                pager=f'  <nav class="playlist-pager" aria-label="前後の年">{links}</nav>\n' if links else "",
                tracks="".join(self.template("track.html", **{k:t[k] for k in ("no", "title", "artist", "album")},
                    cover=f'<img src="{html.escape(t["artwork"])}" width="48" height="48" alt="" loading="lazy">' if t.get("artwork") else "") for t in p["tracks"]),
                cover="../../" + covers["cover"], **common)
        first = playlists[0]
        years = [y for p in playlists for y in p["years"]]
        self.page("playlists/", "playlists.html", page_title=f"年間プレイリスト｜{self.config['name']}",
            description=f"MUSIC RADARが独自に選んだ{min(years)}年から{max(years)}年の年間プレイリスト。ヒップホップ、R&B、インディーロック、エレクトロニック、アンビエント、実験音楽、日本の音楽までジャンルを横断。作業中や移動中など、さまざまなシーンのBGMに。",
            section="playlists", view="playlists", theme_color="#ffffff", header_actions="section_header.html", styles=["playlists.css"],
            image=self.cover(first), cards=cards)

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--drafts", action="store_true", help="Also build unverified playlists and draft weeks, for local preview only")
    site = Site(drafts=p.parse_args().drafts)
    site.build()
    print(f"{len(site.paths)} page(s) written to {site.output}")

if __name__ == "__main__":
    main()
