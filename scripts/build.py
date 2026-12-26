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
from urllib.parse import quote
from xml.sax.saxutils import escape

from catalog import ROOT, Catalog
# Files copied as they are. Anything else in the repository is never published.
ASSETS = ["app.js", "style.css", "playlists.css", "playlist.js", "manifest.webmanifest", "icon.png", ".nojekyll", "fonts"]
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
        self.paths = []

    def template(self, name, **values):
        return render((self.source/"templates"/name).read_text(encoding="utf-8"), values)

    def script(self, name, root):
        return f'<script defer src="{root}{name}?v={version(self.source/name)}"></script>\n'

    def page(self, path, template, *, page_title, description, view, theme_color="#101210", header_actions="", styles=(), scripts=(), image="", og_type="website", body="", **values):
        """Write one page. path is "" for the top page, or e.g. "playlists/2023/"."""
        if path and not re.fullmatch(r"(?:[^/\\?#\s]+/)+", path) or ".." in path.split("/"):
            raise ValueError(f"Invalid page path: {path!r}")
        if path in self.paths:
            raise ValueError(f"Duplicate page path: {path!r}")
        root = "../" * path.count("/") or "./"
        common = {"root": root, "site_name": self.config["name"]}
        page = self.template("base.html", **common, title=page_title, description=description, view=view, theme_color=theme_color, body=body,
            og_type=og_type, canonical=self.config["url"] + quote(path),
            style_version=version(self.source/"style.css"),
            styles="".join(f'<link rel="stylesheet" href="{root}{name}?v={version(self.source/name)}">\n' for name in styles),
            social_image=f'<meta property="og:image" content="{html.escape(self.config["url"] + image)}">\n' if image else "",
            scripts="".join(self.script(name, root) for name in scripts),
            header_actions=self.template(header_actions, **{**values, **common}, current=' aria-current="page"' if path.count("/") == 1 else "") if header_actions else "",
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
        playlists = self.load_playlists()
        self.albums(playlists)
        if playlists:
            self.playlists(playlists)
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
            covers = {}
            for key, name in (("cover", f"{p['id']}.jpg"), ("cover_small", f"{p['id']}-600.jpg")):
                source = self.source/"images"/"playlists"/name
                shutil.copy2(source, target/name)
                covers[key] = f"images/playlists/{name}?v={version(source)}"
            common = {"id":p["id"], "title":p["title"], "count":len(p["tracks"]), "apple_url":p["appleMusicUrl"]}
            cards += self.template("playlist_card.html", **common, loading=' loading="lazy"' if i > 2 else "",
                **{k:"../" + v for k, v in covers.items()})
            def neighbour(index, text):
                if not 0 <= index < len(playlists):
                    return ""
                return f'<a href="../{playlists[index]["id"]}/">{html.escape(text.format(playlists[index]["title"]))}</a>'
            links = neighbour(i - 1, "← {}年") + neighbour(i + 1, "{}年 →")
            self.page(f"playlists/{p['id']}/", "playlist.html",
                page_title=f"{p['title']}年のプレイリスト（{len(p['tracks'])}曲）｜{self.config['name']}",
                description=f"MUSIC RADARが選んだ{p['title']}年のプレイリスト。全{len(p['tracks'])}曲の曲順・曲名・アーティスト・アルバムを掲載。",
                view="playlist", theme_color="#ffffff", header_actions="section_header.html", styles=["playlists.css"], scripts=["playlist.js"], image=covers["cover"],
                pager=f'  <nav class="playlist-pager" aria-label="前後の年">{links}</nav>\n' if links else "",
                tracks="".join(self.template("track.html", **{k:t[k] for k in ("no", "title", "artist", "album")},
                    cover=f'<img src="{html.escape(t["artwork"])}" width="48" height="48" alt="" loading="lazy">' if t.get("artwork") else "") for t in p["tracks"]),
                cover="../../" + covers["cover"], **common)
        first = playlists[0]
        self.page("playlists/", "playlists.html", page_title=f"年間プレイリスト｜{self.config['name']}",
            description="MUSIC RADARが選んだ、年間の楽曲プレイリスト。各年のジャケットと曲順を掲載。",
            view="playlists", theme_color="#ffffff", header_actions="section_header.html", styles=["playlists.css"],
            image=f"images/playlists/{first['id']}.jpg?v={version(target/(first['id'] + '.jpg'))}", cards=cards)

    def album_data(self, name, lists):
        """Write the lists one page needs, with only the notes for their works. Returns the versioned path."""
        ids = {r["id"] for l in lists for r in l["rows"]}
        used = {l["id"] for l in lists}
        # Rows for the same works in other lists: spare artwork and Apple Music links only.
        extra = [{k:r[k] for k in ("id", "url", "service", "cover", "itunesCover") if k in r}
                 for l in self.catalog.lists if l["id"] not in used for r in l["rows"] if r["id"] in ids]
        target = self.output/"data"/f"{name}.json"
        target.parent.mkdir(exist_ok=True)
        target.write_text(json.dumps({"lists":lists, "extra":extra, "media":self.config["media"],
            "editorial":{k:v for k, v in self.works.items() if k in ids}}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        return f"data/{name}.json?v={version(target)}"

    def albums(self, playlists=()):
        """Top page, one page per year of annual lists, and the new releases."""
        self.catalog = Catalog(self.source/"data")
        self.works = json.loads((self.source/"data"/"works.json").read_text(encoding="utf-8"))
        for l in self.catalog.lists:
            for r in l["rows"]:
                if not r.get("id"):
                    raise ValueError(f"list {l['id']}: {r.get('album')!r} has no id; run scripts/enrich_albums.py --offline first")
        years, shown, name = self.catalog.years, self.config["annualYear"], self.config["name"]
        if shown not in years:
            raise ValueError(f"data/site.json: annualYear {shown} has no lists in data/lists/{shown}.json")
        data = {y: self.album_data(str(y), self.catalog.of("annual", y) + self.catalog.of("weekly", y)) for y in years}
        weekly = self.catalog.of("weekly")
        annual_text = "音楽メディアが選んだ年間ベストを、媒体・ジャンルから探す。"

        def page(path, kind, year, source, context, heading, subtitle, **values):
            root = "../" if path else "./"
            is_new = kind == "new"
            links = "".join(f'<a href="{root}{y}/"' + (' class="current" aria-current="page"' if y == year else "") + f">{y}</a>" for y in years)
            self.page(path, "albums.html", view="list" if is_new else "home", header_actions="albums_header.html", scripts=["app.js"],
                body=f' data-page="{kind}" data-year="{year}" data-years="{" ".join(map(str, years))}" data-root="{root}" data-catalog="{root}{source}"',
                year=year, hero_context=context, hero_title=heading, hero_subtitle=subtitle,
                annual_current="" if is_new else ' aria-current="true"', weekly_current=' aria-current="true"' if is_new else "",
                media_pressed=str(not is_new).lower(), annual_hidden=" hidden" if is_new else "", weekly_hidden="" if is_new else " hidden",
                year_nav=f'  <nav class="year-nav" aria-label="年を選択">{links}</nav>\n' if len(years) > 1 and not is_new else "",
                playlists_banner=self.template("home_playlists_banner.html", root=root) if playlists else "",
                playlists_menu=f'    <a href="{root}playlists/">プレイリスト</a>\n' if playlists else "", **values)

        page("", "top", shown, data[shown], f"ANNUAL {shown}", f"Best Albums of {shown}", annual_text,
            page_title=f"{name}｜{shown}年 年間ベストアルバム・新譜まとめ", description=self.config["description"])
        for y in years:
            media = len({l.get("publisher", "Pitchfork") for l in self.catalog.of("annual", y)})
            page(f"{y}/", "year", y, data[y], f"ANNUAL {y}", f"Best Albums of {y}", annual_text,
                page_title=f"{y}年 年間ベストアルバム｜{name}",
                description=f"{media}の音楽メディアが選んだ{y}年の年間ベストアルバムを、媒体・ジャンル・複数媒体の選出数から探す。")
        if weekly:
            page("new/", "new", shown, self.album_data("new", weekly), "WEEKLY / NEW MUSIC FRIDAY", "New Music", "毎週の新譜",
                page_title=f"毎週の新譜｜{name}", description="音楽メディアが毎週紹介する注目の新譜を、ジャケットから探してApple Musicで聴く。")

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--drafts", action="store_true", help="Also build unverified playlists, for local preview only")
    site = Site(drafts=p.parse_args().drafts)
    site.build()
    print(f"{len(site.paths)} page(s) written to {site.output}")

if __name__ == "__main__":
    main()
