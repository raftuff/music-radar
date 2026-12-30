"""Album pages: the top page, one page per list, genre and ranking of each year, and the new releases."""
import hashlib
import html
import json
import re
import unicodedata

from catalog import FIRST_YEAR, Catalog

UNSORTED = "未分類"
RESERVED = {"albums", "consensus", "genre"}
HOME_COVERS = 5  # albums shown in each part of the top page
# Publications named on the top page, if they have a list that year.
TOP_MEDIA = ("Pitchfork", "Rolling Stone", "The Guardian", "NME", "Bandcamp Daily", "Resident Advisor", "The Wire")
# Weeks linked directly below the albums. Older ones are folded by year.
RECENT_WEEKS = 8
# The introduction stays within three lines of 40 characters on wide screens.
MAX_LEAD = 200
# Pages with only a few albums stay reachable, but are not offered to search engines.
MIN_INDEXED = 10

def publisher(l):
    return l.get("publisher", "Pitchfork")

def is_picks(l):
    """A week gathered from several publications, rather than one publication's list."""
    return any(r.get("picks") for r in l["rows"])

def publishers_of(l):
    return [p["publisher"] for r in l["rows"] for p in r["picks"]] if is_picks(l) else [publisher(l)]

def week_path(l):
    return f"new/{l['id'][len('weekly-'):]}/"

def base_id(l):
    return re.sub(r"-20\d\d$", "", l["id"])

def list_slug(l):
    """guardian-2027 -> guardian, overall-2026 -> pitchfork, rap -> pitchfork-rap."""
    base = base_id(l)
    return base if l.get("publisher") else "pitchfork" if base == "overall" else "pitchfork-" + base

def alphabetical(text):
    """Dictionary order: spaces, marks, digits, then letters regardless of case and accents."""
    def group(c):
        return 0 if c.isspace() else 3 if c.isdigit() else 4 if c.isalpha() else 1 if unicodedata.category(c)[0] == "P" else 2
    plain = unicodedata.normalize("NFKD", text).casefold()
    return [(group(c), c) for c in plain if not unicodedata.combining(c)]

def anchor(ident):
    """The place of an album on a page. It follows the work, not its position, so that a link never shows another album."""
    kind, _, value = ident.partition(":")
    return "album-" + (value if kind == "apple" else hashlib.sha256(ident.encode()).hexdigest()[:10])

def by_name(row):
    return alphabetical(row["artist"]), alphabetical(row["album"])

def ranked(rows):
    return [{**r, "rank":n} for n, r in enumerate(rows, 1)]

def script_json(ident, value):
    text = json.dumps(value, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    return f'<script type="application/json" id="{ident}">{text}</script>\n'

class Works:
    """Completes a row with what the other lists know about the same work."""
    def __init__(self, lists, notes, genres):
        self.notes, self.genres, self.apple, self.covers = notes, genres, {}, {}
        for l in lists:
            for r in l["rows"]:
                if not r.get("id"):
                    raise ValueError(f"list {l['id']}: {r.get('album')!r} has no id; run scripts/enrich_albums.py --offline first")
                if r["service"] == "Apple Music":
                    self.apple[r["id"]] = r["url"]
                self.covers.setdefault(r["id"], []).extend(self.own_covers(r))

    @staticmethod
    def own_covers(r):
        return [r[k] for k in ("cover", "itunesCover") if (r.get(k) or "").startswith("https://")]

    def complete(self, r, source=""):
        note = self.notes.get(r["id"], {})
        genre = note.get("genre") or r.get("genre") or UNSORTED
        if genre not in self.genres:
            raise ValueError(f"{r['id']}: add the genre {genre!r} to data/site.json")
        out = {k:r[k] for k in ("id", "rank", "artist", "album", "url", "service", "alternateUrl", "searchUrl", "picks", "releaseDate", "releaseNote") if r.get(k)}
        if "picks" in out:  # Reasons belong to the weekly pages; see weekly().
            out["picks"] = [{k:v for k, v in p.items() if not k.startswith("reason")} for p in out["picks"]]
        if r["service"] != "Apple Music" and r["id"] in self.apple:
            out.update(url=self.apple[r["id"]], service="Apple Music", alternateUrl=r["url"])
            out.pop("searchUrl", None)
        out.update(genre=genre, genreLabel=self.genres[genre]["label"], covers=list(dict.fromkeys(self.own_covers(r) + self.covers[r["id"]])))
        for key in ("artistInfo", "albumInfo"):
            if note.get(key) or r.get(key):
                out[key] = note.get(key) or r[key]
        link = note.get("sourceUrl") or r.get("noteSource") or (source if r.get("albumInfo") else "")
        return {**out, "noteSource":link} if link else out

    def rows(self, l):
        """The rows of one list, in rank order."""
        rows = [self.complete(r, l.get("sourceUrl", "")) for r in l["rows"]]
        return ranked(rows) if l["kind"] == "weekly" or l.get("ranked") is False else sorted(rows, key=lambda r: r["rank"])

    def weekly(self, l):
        """The rows of a Weekly Picks page, with its own texts; the short annual texts stand in where there are none."""
        rows = []
        for r, own in zip(self.rows(l), l["rows"]):
            short = [r.pop(k, "") for k in ("artistInfo", "albumInfo", "noteSource")]
            artist, album, sources = (own.get(k) for k in ("artistNote", "albumNote", "noteSources"))
            if not artist and not album:
                artist, album, sources = short[0], short[1], [{"name":"紹介の参照先", "url":short[2]}] if short[2] else []
            if artist or album:
                r["notes"] = {"artist":artist or "", "album":album or "", "sources":sources}
            rows.append({**r, "picks":own["picks"]})
        return rows

    def unique(self, lists):
        """One row per work. Prefers an entry with a cover and an Apple Music link."""
        best = {}
        for r in (r for l in lists for r in l["rows"]):
            old = best.get(r["id"])
            if not old or (not old.get("cover") and r.get("cover")) or (old["service"] != "Apple Music" and r["service"] == "Apple Music"):
                best[r["id"]] = r
        return {ident:self.complete(r) for ident, r in best.items()}

    def chosen(self, lists):
        """All works of the annual lists, by how many publications chose them (each counts once)."""
        publishers = {}
        for l in lists:
            for r in l["rows"]:
                publishers.setdefault(r["id"], set()).add(publisher(l))
        rows = [{**r, "publicationCount":len(publishers[i]), "publishers":sorted(publishers[i], key=alphabetical)} for i, r in self.unique(lists).items()]
        return sorted(rows, key=lambda r: (-r["publicationCount"], by_name(r)))

class AlbumPages:
    def __init__(self, site, playlists=()):
        self.site, self.config, self.playlists = site, site.config, playlists
        self.catalog = Catalog(site.source/"data", site.drafts)
        self.genres, self.groups = self.config["genres"], self.config["mediaGroups"]
        self.works = Works(self.catalog.lists, json.loads((site.source/"data"/"works.json").read_text(encoding="utf-8")), self.genres)
        self.years, self.shown = self.catalog.years, self.config["annualYear"]
        if self.shown not in self.years:
            raise ValueError(f"data/site.json: annualYear {self.shown} has no lists in data/lists/{self.shown}.json")

    def build(self):
        self.data = {y:self.year_data(y) for y in self.years}
        # The top page shows the chosen year. Lists shared before the year pages are from the first year.
        moved = {k:v for y in self.years for k, v in self.data[y]["moved"].items() if ":" not in k and k not in RESERVED | {"library"}}
        moved.update({k:v for k, v in self.data.get(FIRST_YEAR, self.data[self.shown])["moved"].items()})
        self.top(moved)
        for y in self.years:
            self.year(y)
        weekly = sorted(self.catalog.of("weekly"), key=lambda l: l["id"], reverse=True)
        if weekly:
            self.new_releases(weekly)
        self.about()

    def year_data(self, year):
        lists = self.catalog.of("annual", year)
        chosen = self.works.chosen(lists)
        genres = {}
        for r in chosen:
            genres.setdefault(r["genre"], []).append(r)
        genres = dict(sorted(genres.items(), key=lambda g: (g[0] == UNSORTED, -len(g[1]), g[0])))
        slugs = {}
        for l in lists:
            if list_slug(l) in RESERVED or list_slug(l) in slugs:
                raise ValueError(f"list {l['id']}: the page /{year}/{list_slug(l)}/ already exists")
            slugs[list_slug(l)] = l
        data = {"lists":lists, "chosen":chosen, "all":ranked(chosen), "genres":genres,
                "consensus":ranked([r for r in chosen if r["publicationCount"] > 1])}
        data["moved"] = {**{l["id"]:f"{year}/{slug}/" for slug, l in slugs.items()}, **{f"genre:{g}":f"{year}/{self.genre_path(g)}" for g in genres},
                         "library":f"{year}/albums/", **({"consensus":f"{year}/consensus/"} if data["consensus"] else {})}
        return data

    def genre_path(self, genre):
        return f"genre/{self.genres[genre]['slug']}/"

    def group(self, name):
        return next((g for g in self.groups if name in g["members"]), self.groups[-1])

    def publication(self, l):
        """The part of the label after the publication's name, e.g. Overall or Rap."""
        label = l["label"]
        if l.get("publisher"):
            label = label.replace(l["publisher"] + " · ", "").replace(l["publisher"], "総合")
        return self.config["listLabels"].get(label, label)

    def of_publisher(self, year, name):
        return [l for l in self.data[year]["lists"] if publisher(l) == name]

    @staticmethod
    def link(href, label, current=False, count=None, cls=""):
        counter = f'<span class="nav-count">{html.escape(str(count))}</span>' if count is not None else ""
        return f'<a href="{html.escape(href)}"' + (f' class="{cls}"' if cls else "") + (' aria-current="page"' if current else "") + f"><span>{html.escape(label)}</span>{counter}</a>"

    def media_nav(self, base, year, current):
        lists = self.data[year]["lists"]
        names = list(dict.fromkeys(publisher(l) for l in lists))
        active = publisher(current) if current else None
        out = ""
        for g in self.groups:
            members = [n for n in (names if g is self.groups[-1] else g["members"]) if n in names and self.group(n) is g]
            if not members:
                continue
            buttons = "".join(self.link(f"{base}{list_slug(self.of_publisher(year, n)[0])}/", n, n == active,
                f"{len(self.of_publisher(year, n))}企画" if len(self.of_publisher(year, n)) > 1 else None) for n in members)
            details = ""
            if active in members and len(self.of_publisher(year, active)) > 1:
                items = "".join(self.link(f"{base}{list_slug(l)}/", self.publication(l), l is current, len(l["rows"])) for l in self.of_publisher(year, active))
                details = (f'<div class="selected-media" aria-label="{html.escape(active)}の年間リスト"><div class="selected-publications">'
                           f'<div class="collection-label">年間リスト</div><div class="collection-buttons">{items}</div></div></div>')
            out += (f'<section class="publisher-group" data-group="{g["id"]}" aria-label="{html.escape(g["label"])}"' + (' data-selected="true"' if active in members else "")
                    + f'><div class="publisher-group-heading"><h3>{html.escape(g["label"])}</h3></div><div class="collection-buttons publisher-buttons">{buttons}</div>{details}</section>\n')
        guide = "".join(f'<div class="media-entry"><strong>{html.escape(n)}</strong><p>{html.escape(self.config["media"].get(n, ""))}</p></div>' for n in names)
        return out, guide, f"{len(names)}媒体"

    def genre_nav(self, base, year, current):
        groups = self.data[year]["genres"]
        buttons = "".join(f'<a class="genre-button{" selected" if g == current else ""}" href="{base}{self.genre_path(g)}"' + (' aria-current="page"' if g == current else "")
            + f'><span>{html.escape(self.genres[g]["label"])}</span><strong>{len(rows)}</strong></a>' for g, rows in groups.items())
        related = ""
        for ident in self.genres[current].get("sources", []) if current else []:
            for l in self.data[year]["lists"]:
                if base_id(l) == ident:
                    label = "年間ベスト" if l.get("publisher") == l["label"] else self.publication(l)
                    related += self.link(f"{base}{list_slug(l)}/", f"{publisher(l)} · {label}", count=len(l["rows"]))
        return buttons, related, f"{sum(map(len, groups.values()))}作品"

    def cards(self, rows, mark, story=False):
        """Plain cards for search engines and slow connections; app.js replaces them with interactive ones."""
        out = ""
        for r in rows:
            label = mark(r)
            out += self.site.template("album_card.html", anchor=anchor(r["id"]), artist=r["artist"], album=r["album"], url=r["url"],
                rank=f'<span class="album-rank">{html.escape(label)}</span>' if label else "",
                tags=f'<div class="album-tags"><span class="genre-tag">{html.escape(r["genreLabel"])}</span></div>' if r["genre"] != UNSORTED else "",
                release=self.release(r) + ("" if story else self.picks(r)), story=self.story(r) if story else "",
                notes="".join(f'<p><span class="editorial-label">{name}</span>{html.escape(r[key])}</p>' for key, name in (("artistInfo", "人物"), ("albumInfo", "作品")) if r.get(key)))
        return out

    @staticmethod
    def release(r):
        released = "".join([f'<span class="release-date">発売 {r["releaseDate"].replace("-", ".")}</span>' if r.get("releaseDate") else "",
            f'<span class="release-note">{html.escape(r["releaseNote"])}</span>' if r.get("releaseNote") else ""])
        return f'<p class="release">{released}</p>' if released else ""

    @staticmethod
    def reason_from(p):
        """Says so when the reason was read in a review rather than given for the choice itself."""
        return f'<strong>{html.escape(p["reasonFrom"])}：</strong>' if p.get("reasonFrom") else ""

    def picks(self, r):
        """Which publications chose the album, and on weekly pages why."""
        links = "".join(f'<li><a href="{html.escape(p["url"])}" target="_blank" rel="noopener noreferrer"><strong>{html.escape(p["publisher"])}</strong><span>{html.escape(p["series"])}</span></a>'
            + (f'<p class="reason">{self.reason_from(p)}{html.escape(p["reason"])}</p>' if p.get("reason") else "") + "</li>" for p in r.get("picks", ()))
        return f'<ul class="picks" aria-label="選出した媒体">{links}</ul>' if links else ""

    def story(self, r):
        """Why the album was chosen, then the artist and the album. app.js folds the notes on phones."""
        notes, text = r.get("notes"), ""
        if notes:
            body = "".join(f'<p><span class="editorial-label">{name}</span>{html.escape(notes[key])}</p>' for key, name in (("artist", "アーティスト"), ("album", "作品")) if notes[key])
            sources = "、".join(f'<a href="{html.escape(s["url"])}" target="_blank" rel="noopener noreferrer">{html.escape(s["name"])}</a>' for s in notes["sources"])
            text = f'<details class="notes" open><summary>アーティスト・作品について</summary>{body}' + (f'<p class="note-sources">参照先：{sources}</p>' if sources else "") + "</details>"
        return f'<div class="album-story">{self.picks(r)}{text}</div>'

    def page(self, path, *, kind, year, view="list", axis="media", context, heading, subtitle, summary, source=None, media_text="",
             note="", active="", rows=(), mark=lambda r: "", data="", current=None, genre=None, weeks="", week_links="", media_filter="", lead="", top_note="", week_index="", story=False, **values):
        root = "../" * path.count("/") or "./"
        base = f"{root}{year}/"
        is_new, is_list = kind == "new", view == "list"
        publishers, guide, media_total = self.media_nav(base, year, current)
        genres, related, genre_total = self.genre_nav(base, year, genre)
        panel = "" if is_new else axis
        def hidden(show):
            return "" if show else " hidden"
        def axis_link(name, label, text):
            """Each way to browse starts afresh: from a list it leads back to the year's own page, which switches in place."""
            inner = f"<strong>{label}</strong><span>{text}</span>"
            if name == "library" or kind != "year":
                current = ' aria-current="true"' if name == panel else ""
                return f'<a href="{base}{"albums/" if name == "library" else f"#{name}"}"{current}>{inner}</a>'
            words = "".join(f' data-{key}="{html.escape(value)}"' for key, value in self.intro(year, name).items())
            return f'<button type="button" data-axis="{name}" aria-pressed="{str(name == panel).lower()}"{words}>{inner}</button>'
        # These browse the annual lists, so the weekly pages do without them.
        axes = "" if is_new else self.site.template("browse_axes.html", axes="".join(axis_link(*a) for a in (("media", "BY MEDIA", "媒体から探す"), ("genre", "BY GENRE", "ジャンルから探す"), ("library", "ALL ALBUMS", "全作品から探す"))))
        has_consensus = bool(self.data[year]["consensus"])
        link = lambda key: html.escape(source[key]) if source and source.get(key) else root
        self.site.page(path, "albums.html", view=view, header_actions="albums_header.html", scripts=["app.js"],
            body=f' data-page="{kind}" data-year="{year}" data-root="{root}"', year=year, base=base,
            hero_context=context, hero_title=heading, hero_subtitle=subtitle, hero_description=summary,
            media_text=media_text, media_text_hidden=hidden(media_text), source_url=link("sourceUrl"), source_hidden=hidden(source and source.get("sourceUrl")),
            footer_source=f"{publisher(source)} – {source['title']}" if source else "", index_url=link("verificationUrl"), index_hidden=hidden(source and source.get("verificationUrl")),
            footer_note=note, footer_note_hidden=hidden(note), axes=axes,
            annual_hidden=hidden(not is_new), weekly_hidden=hidden(is_new), media_hidden=hidden(panel == "media"), genre_hidden=hidden(panel == "genre"), library_hidden=hidden(panel == "library"),
            media_total=media_total, publishers=publishers, media_guide=guide, genre_total=genre_total, genres=genres, related=related, related_hidden=hidden(related),
            library=self.link(f"{base}albums/", "全作品一覧", kind == "list" and path.endswith("/albums/")) + (self.link(f"{base}consensus/", "複数媒体選出ランキング", path.endswith("/consensus/")) if has_consensus else ""),
            weeks=weeks, week_links=week_links, media_filter=media_filter, list_hidden=hidden(is_list), active_list=active, count=len(rows), cards=self.cards(rows, mark, story), data=data, lead=lead, week_index=week_index,
            top_note=f'    <p class="list-note">{html.escape(top_note)}</p>\n' if top_note else "",
            consensus_menu=f'    <a href="{base}consensus/">複数媒体選出ランキング</a>\n' if has_consensus else "",
            section="new" if is_new else "annual", filters_label="絞り込み" if is_new else "検索・絞り込み・並び順",
            year_nav=self.year_nav(root, year) if not is_new else "",
            playlists_menu=f'    <a href="{root}playlists/">プレイリスト</a>\n' if self.playlists else "", **values)

    def album_cover(self, row):
        """The cover with its names. If the publication's picture is gone, Apple Music's takes its place."""
        cover, *others = [re.sub(r"/100x100bb\.(jpg|png)$", r"/600x600bb.\1", c) for c in row["covers"]]
        fallback = f' data-fallback="{html.escape(others[0])}" onerror="this.onerror=null;this.src=this.dataset.fallback"' if others else ""
        return self.site.template("home_cover.html", cover=cover, fallback=fallback, album=row["album"], artist=row["artist"]).strip()

    def example_albums(self, year):
        """The albums named in topAlbums. A year without an entry shows those that most publications chose."""
        rows = [r for r in self.data[year]["chosen"] if r["covers"]]
        named = self.config["topAlbums"].get(str(year))
        if not named:
            return rows[:HOME_COVERS]
        known = {r["id"]:r for r in rows}
        missing = [i for i in named if i not in known]
        if missing:
            raise ValueError(f"data/site.json: topAlbums {year}: no annual list has {', '.join(missing)} with a cover")
        return [known[i] for i in named]

    def top(self, moved):
        """The way in to the three parts of the site. Every number and date comes from the data."""
        year, data, root = self.shown, self.data[self.shown], "./"
        names = list(dict.fromkeys(publisher(l) for l in data["lists"]))
        some = [n for n in TOP_MEDIA if n in names] or names[:len(TOP_MEDIA)]
        jumps = [("annual", "年間ベスト")]
        areas = {"annual":self.site.template("home_annual.html", root=root, year=year, media=len(names), works=len(data["chosen"]),
            names="".join(f'<a href="{root}{year}/{list_slug(self.of_publisher(year, n)[0])}/">{html.escape(n)}</a>' for n in some) + (f'<a href="{root}{year}/#media">ほか{len(names) - len(some)}媒体</a>' if len(names) > len(some) else ""),
            covers="".join(f"<li>{self.album_cover(r)}</li>" for r in self.example_albums(year)))}
        weekly = self.catalog.of("weekly")
        if weekly:
            newest = max(weekly, key=lambda l: l["id"])
            date = newest["id"][len("weekly-"):]
            jumps.append(("weekly", "毎週の新譜"))
            areas["weekly"] = self.site.template("home_weekly.html", root=root, date=date, day=date.replace("-", "."), count=len(newest["rows"]),
                covers="".join(f'<li><a href="{root}new/#{anchor(r["id"])}">{self.album_cover(r)}</a></li>' for r in [r for r in self.works.rows(newest) if r["covers"]][:HOME_COVERS]))
        if self.playlists:
            jumps.append(("playlists", "プレイリスト"))
            areas["playlists"] = self.site.template("home_playlists.html", root=root, covers="".join(
                self.site.template("home_playlist_cover.html", root=root, id=p["id"], title=p["title"], cover=self.site.cover(p, "-600")).strip() for p in self.playlists[:HOME_COVERS]))
        self.site.page("", "top.html", page_title=f"{self.config['name']}｜海外メディアの年間ベストアルバム・新譜・プレイリスト", description=self.config["description"],
            view="top", body=' data-page="top"', moved=script_json("movedLists", moved), **{"weekly":"", "playlists":"", **areas},
            jumps="".join(f'<a href="#{ident}">{label}</a>' for ident, label in jumps))

    def about(self):
        def items(lists):
            return "".join(f'<li>{html.escape(publisher(l))}：<a href="{html.escape(l["sourceUrl"])}" target="_blank" rel="noopener noreferrer">{html.escape(l["title"])}</a></li>' for l in lists)
        sources = "".join(f'    <details{" open" if y == self.shown else ""}><summary>{y}年の年間ベスト</summary><ul>{items(self.data[y]["lists"])}</ul></details>\n' for y in self.years)
        weekly = "、".join(dict.fromkeys(p for l in self.catalog.of("weekly") for p in publishers_of(l)))
        if weekly:
            sources += f"    <p>毎週の新譜は、{html.escape(weekly)}の新譜紹介をもとにしています。</p>\n"
        contact = self.site.contact
        self.site.page("about/", "about.html", page_title=f"{self.site.about_label}｜{self.config['name']}", view="about", header_actions="section_header.html",
            description="MUSIC RADARの目的、年間ベストと新譜の参照元、ジャンル分類の考え方、視聴記録の保存について。",
            playlists_text="    <p>運営者が年ごとに選んだ楽曲プレイリストも公開しています。</p>\n" if self.playlists else "", sources=sources,
            analytics=self.site.template("about_analytics.html") if self.site.analytics_id else "",
            contact=f'\n  <section id="contact"><h2>お問い合わせ</h2>\n    <p>掲載内容の誤りやご連絡は、次のメールアドレスへお願いします。</p>\n    <p class="contact-address">{html.escape(contact)}</p>\n    <p>迷惑メール対策のため、「@」を[アットマーク]と表記しています。送信の際は「@」に置き換えてください。</p>\n  </section>\n' if contact else "")

    def year_nav(self, root, year):
        if len(self.years) < 2:
            return ""
        links = "".join(f'<a href="{root}{y}/"' + (' class="current" aria-current="true"' if y == year else "") + f">{y}</a>" for y in self.years)
        return f'  <nav class="year-nav" aria-label="年を選択">{links}</nav>\n'

    def intro(self, year, axis):
        """What the heading of the year's page says for each way to browse."""
        data = self.data[year]
        media, works = len({publisher(l) for l in data["lists"]}), len(data["chosen"])
        genres = sum(g != UNSORTED for g in data["genres"])
        return {"media":{"subtitle":"音楽メディアの年間ベストを、媒体から探す。", "summary":f"{media}媒体 · {works}作品",
                         "text":f"総合誌からインディー、ジャンル特化型まで、\n{media}媒体の年間リストを個別に見られます。"},
                "genre":{"subtitle":"音楽メディアの年間ベストを、ジャンルから探す。", "summary":f"{genres}ジャンル · {works}作品",
                         "text":f"{media}媒体が選んだ作品を{genres}ジャンルに分け、\n選出した媒体の多い順に並べています。"}}[axis]

    def home(self, path, year, moved, **values):
        data, intro = self.data[year], self.intro(year, "media")
        self.page(path, kind="year", year=year, view="home", context=f"ANNUAL {year}", heading=f"Best Albums of {year}",
            subtitle=intro["subtitle"], summary=intro["summary"], media_text=intro["text"],
            data=script_json("movedLists", moved), **values)

    def year(self, year):
        data, name = self.data[year], self.config["name"]
        media = len({publisher(l) for l in data["lists"]})
        def examples(rows, mark=lambda r: ""):
            return "、".join(f"{r['artist']}『{r['album']}』{mark(r)}" for r in rows[:3])
        self.home(f"{year}/", year, data["moved"], page_title=f"{year}年 年間ベストアルバム｜{name}",
            description=f"{media}の音楽メディアが選んだ{year}年の年間ベストアルバムを、媒体・ジャンル・複数媒体の選出数から探す。")

        trail = [(f"{year}年 年間ベストアルバム", f"{year}/")]
        for l in data["lists"]:
            rows, who, several = self.works.rows(l), publisher(l), len(self.of_publisher(year, publisher(l))) > 1
            part, group = self.publication(l), self.group(who)
            full = who if part == "Overall" else f"{who} {part}"
            numbered = l.get("ranked") is not False
            self.page(f"{year}/{list_slug(l)}/", trail=trail, kind="list", year=year, context=f"ANNUAL {year} / {group['label']}", heading=who, subtitle=l["title"],
                summary=(f"{part} · " if several else "") + f"{len(rows)}作品", source=l, media_text=self.config["media"].get(who, ""),
                note=l.get("note", "") if l.get("showNote") else "", top_note=l.get("topNote", ""), active=who + (f" · {part}" if several else ""), current=l,
                rows=rows, mark=lambda r: f"{r['rank']}位" if numbered else "",
                data=script_json("albumData", {"lists":[{"id":l["id"], "kind":"annual", "ranked":numbered, "rows":rows}]}),
                page_title=f"{full} {year}年 年間ベストアルバム（{len(rows)}作品）｜{name}",
                description=f"{who}が選んだ{year}年の年間ベスト「{l['title']}」の{len(rows)}作品。{examples(rows)}など、ジャケットから探してApple Musicで聴く。")

        def combined(slug, ident, kind, axis, heading, subtitle, active, note, rows, **values):
            self.page(f"{year}/{slug}", trail=trail, kind="list", year=year, axis=axis, context=f"ANNUAL {year} / {'BY GENRE' if axis == 'genre' else 'ALL ALBUMS'}",
                heading=heading, subtitle=subtitle, summary=f"{len(rows)}作品", note=note, active=active, rows=rows,
                mark=lambda r: f"{r['publicationCount']}媒体" if r.get("publicationCount") else "",
                data=script_json("albumData", {"lists":[{"id":ident, "kind":kind, "rows":rows}]}), **values)
        count = lambda r: f"（{r['publicationCount']}媒体）"
        for g, rows in data["genres"].items():
            label, rows = self.genres[g]["label"], ranked(rows)
            combined(self.genre_path(g), f"genre:{g}", "genre", "genre", label, f"{year} Best Albums · Across Publications", label,
                "作品の選出は各媒体、ジャンルの分類はMUSIC RADAR独自です。同じ作品・同じ媒体は重複カウントせず、年間リストでの選出媒体数順。週次リストは集計対象外です。", rows, genre=g, indexed=len(rows) >= MIN_INDEXED,
                media_text=f"{media}の音楽メディアの年間ベストから、\n{g}の{len(rows)}作品を選出数順に。",
                page_title=f"{label}（{g}）{year}年 年間ベストアルバム {len(rows)}作品｜{name}" if label != g else f"{label} {year}年 年間ベストアルバム {len(rows)}作品｜{name}",
                description=f"{media}の音楽メディアが選んだ{year}年の年間ベストから、{g}の{len(rows)}作品を選出媒体数の多い順に掲載。{examples(rows, count)}など。ジャンル分類はMUSIC RADAR独自。")
        rows = data["consensus"]
        if rows:
            combined("consensus/", "consensus", "consensus", "library", "MEDIA PICKS", f"{year}年 複数媒体選出ランキング", "複数媒体選出ランキング",
                "年間ベストで2媒体以上に選ばれた作品を掲載媒体数順に表示。ジャンル別リストを含め、同一媒体は1回のみ集計します。週次の新譜リストは集計対象外です。", rows,
                media_text=f"2媒体以上が年間ベストに選んだ{len(rows)}作品を、\n選出した媒体の多い順に掲載。",
                page_title=f"{year}年 年間ベスト 複数媒体選出ランキング（{len(rows)}作品）｜{name}",
                description=f"{media}の音楽メディアの{year}年 年間ベストを横断集計。2媒体以上が選んだ{len(rows)}作品を選出媒体数順に掲載。{examples(rows, count)}など。")
        rows = data["all"]
        combined("albums/", "library", "library", "library", "ALL ALBUMS", f"{year}年 年間ベスト 全作品一覧", "全作品一覧",
            "年間ベストに入った全作品を、選出媒体数の多い順に表示します。同じ媒体は1回のみ数えます。週次の新譜リストは含みません。", rows,
            media_text=f"{media}媒体の年間ベストに入った{len(rows)}作品を、\n選出した媒体の多い順に掲載。",
            page_title=f"{year}年 年間ベスト 全作品一覧（{len(rows)}作品）｜{name}",
            description=f"{media}の音楽メディアが選んだ{year}年の年間ベスト、全{len(rows)}作品。アーティスト・作品・ジャンルで検索してApple Musicで聴く。")

    def new_releases(self, weekly):
        """One page per week, newest first. /new/ shows the newest week."""
        for l in weekly:
            self.week(week_path(l), weekly, l, trail=[("毎週の新譜", "new/")])
        self.week("new/", weekly, weekly[0])

    def check_lead(self, l, rows):
        """The introduction may only name publications and genres that the week really has."""
        lead, present = l.get("lead", ""), "／".join(r["genre"] for r in rows)
        if len(lead) > MAX_LEAD:
            raise ValueError(f"list {l['id']}: the lead has {len(lead)} characters; use at most {MAX_LEAD}")
        for name in (n for g in self.groups for n in g["members"]):
            if name in lead and name not in publishers_of(l):
                raise ValueError(f"list {l['id']}: the lead names {name}, which chose nothing this week")
        for word in {w for g in self.genres for w in g.split("／")}:
            if word in lead and word not in present:
                raise ValueError(f"list {l['id']}: the lead names the genre {word}, which no album has this week")
        return lead

    def week_index(self, root, weekly, current):
        """Plain links to every week, so that visitors and search engines can reach them all."""
        def links(lists):
            return "<p>" + "".join(f'<a href="{root}{week_path(w)}"' + (' aria-current="page"' if w is current else "") + f'>{w["id"][len("weekly-"):].replace("-", ".")}</a>' for w in lists) + "</p>"
        def fold(label, lists, inner):
            return f'<details{" open" if current in lists else ""}><summary>{label}</summary>{inner}</details>' if lists else ""
        picks, before = [w for w in weekly if is_picks(w)], [w for w in weekly if not is_picks(w)]
        older, years = picks[RECENT_WEEKS:], {}
        for w in older:
            years.setdefault(w["id"][len("weekly-"):][:4], []).append(w)
        return ('  <nav class="week-index" aria-label="これまでの週"><h2>これまでのWeekly Picks</h2>' + links(picks[:RECENT_WEEKS])
                + fold("過去の週をすべて見る", older, "".join(f"<h3>{y}年</h3>{links(lists)}" for y, lists in years.items()))
                + fold("以前の新譜リスト（Pitchfork）", before, links(before)) + "</nav>\n")

    def week(self, path, weekly, l, **values):
        root, name, newest = "../" * path.count("/"), self.config["name"], path == "new/"
        day = l["id"][len("weekly-"):].replace("-", ".")
        rows = self.works.weekly(l) if is_picks(l) else self.works.rows(l)
        examples = "、".join(f"{r['artist']}『{r['album']}』" for r in rows[:3])
        # Lists from before Weekly Picks are reached from the menu and the index, not by stepping week by week.
        steps = [w for w in weekly if is_picks(w) == is_picks(l)]
        n = steps.index(l)
        def neighbour(i, text):
            return f'<a href="{root}{week_path(steps[i])}">{text.format(steps[i]["id"][-5:].replace("-", "."))}</a>' if 0 <= i < len(steps) else ""
        if is_picks(l):
            who = "、".join(dict.fromkeys(publishers_of(l)))
            counts = [("all", "全媒体", len(rows)), ("Pitchfork", "Pitchfork", sum(any(p["publisher"] == "Pitchfork" for p in r["picks"]) for r in rows)),
                      ("others", "その他のメディア", sum(any(p["publisher"] != "Pitchfork" for p in r["picks"]) for r in rows))]
            buttons = "".join(f'<button type="button" data-media="{v}" class="{"active" if v == "all" else ""}" aria-pressed="{str(v == "all").lower()}">{label} <span>{count}</span></button>' for v, label, count in counts)
            lead = self.check_lead(l, rows)
            shown = dict(context="Weekly Picks", heading="Weekly Picks", subtitle=day, media_text="海外の音楽メディアがこの週に取り上げたアルバムを紹介。新作のほか、過去の作品や再発盤も含みます。", active=f"Weekly Picks · {day}", story=True,
                lead=f'  <section class="week-lead" aria-label="この週の特徴"><h2>この週の特徴</h2><p>{html.escape(lead)}</p></section>\n' if lead else "",
                note="Pitchforkの週間メルマガの掲載順、続いてその他のメディアの推薦作品。メルマガの作品は発売時期を問わず、その他は記事公開前6週間以内の新作が対象です。選出理由と紹介文は、元記事などをもとにMUSIC RADARがまとめたものです。ジャンル分類はMUSIC RADAR独自です。",
                mark=lambda r: f"{len({p['publisher'] for p in r['picks']})}媒体" if len({p["publisher"] for p in r["picks"]}) > 1 else "",
                media_filter=f'    <div class="control-line"><div class="tabs media-tabs" role="group" aria-label="選出した媒体で絞り込み">{buttons}</div></div>\n' if all(c for _, _, c in counts) else "")
            title = f"Weekly Picks {day}｜海外メディアが選んだおすすめアルバム{len(rows)}作品｜{name}"
            told = "を、選出理由や作品紹介とともに掲載" if any(p.get("reason") for r in rows for p in r["picks"]) else ""
            description = f"{who}が{day}の週に選んだアルバム{len(rows)}作品{told}。{examples}など。Apple Musicで聴けます。"
        else:
            who = publisher(l)
            shown = dict(context="WEEKLY / NEW MUSIC FRIDAY", heading=who, subtitle=l["title"], source=l, media_text=self.config["media"].get(who, ""),
                note=l.get("note", ""), active=f"{who} · {l['label']}", mark=lambda r: "NEW")
            title = f"{who} {l['title']}（{len(rows)}作品）｜{name}"
            description = f"{who}が紹介した{day}の新譜{len(rows)}作品。{examples}など、ジャケットから探してApple Musicで聴く。"
        if newest:
            if is_picks(l):  # The section's own page, unlike the page of the same week.
                shown.update(subtitle=f"毎週の新譜・注目アルバム {day}")
            title = f"毎週の新譜・おすすめアルバム｜海外メディアが選ぶWeekly Picks｜{name}"
            description = "Pitchforkをはじめ、海外の音楽メディアが注目したアルバムを毎週紹介。新作のほか、過去の作品や再発盤も含みます。選出理由と作品の特徴を読んで、Apple Musicで聴けます。"
        self.page(path, kind="new", year=self.shown, summary=f"{len(rows)}作品", rows=rows, **shown,
            data=script_json("albumData", {"lists":[{"id":l["id"], "kind":"weekly", "picks":is_picks(l), "rows":rows}]}),
            weeks="".join(f'<option value="{w["id"]}"{" selected" if w is l else ""}>{w["id"][len("weekly-"):].replace("-", ".")} · {len(w["rows"])}作品</option>' for w in weekly),
            week_links=neighbour(n + 1, "← 前の週 {}") + neighbour(n - 1, "次の週 {} →"), week_index=self.week_index(root, weekly, None if newest else l),
            page_title=title, description=description, **values)
