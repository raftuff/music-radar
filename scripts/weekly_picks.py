#!/usr/bin/env python3
"""Draft one week of WEEKLY PICKS from the Pitchfork newsletter and three feeds (no AI/API key).

usage: weekly_picks.py 2027-01-02 newsletter.json

The date is a Saturday, and the week runs from the Sunday before it. newsletter.json holds the albums of
"10 Best Reviewed Albums of the Week" in order: [{"artist":"…", "album":"…", "url":"https://pitchfork.com/…"}].
Write [] when no newsletter came. The week is saved as a draft and is not published until "draft" is removed.
"""
import argparse
from datetime import date, timedelta
from difflib import SequenceMatcher
from email.utils import parsedate_to_datetime
import html
import json
from pathlib import Path
import re
import sys
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET

from catalog import ROOT, Catalog, write_json
from enrich_albums import Client, album_url, artwork, assign_ids, direct_id, https, large_artwork, norm, title_key

FEEDS = {
    "Stereogum": "https://www.stereogum.com/category/reviews/album-of-the-week/feed",
    "NPR Music": "https://feeds.npr.org/510019/podcast.xml",
    "Bandcamp Daily": "https://daily.bandcamp.com/feed",
}
MAX_AGE = 42  # days between the release and the article, except for the newsletter

def text_of(markup):
    lines = re.sub(r"<br\s*/?>|</p>", "\n", markup or "")
    return [l for l in (re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", x))).strip() for x in lines.split("\n")) if l]

def items(xml):
    for i in ET.fromstring(xml).iter("item"):
        yield {"title":html.unescape(i.findtext("title") or "").strip(), "url":(i.findtext("link") or "").strip(), "day":parsedate_to_datetime(i.findtext("pubDate")).date(),
               "text":i.findtext("description") or "", "categories":[html.unescape(c.text or "") for c in i.iter("category")]}

def plain(s):
    return s.translate(str.maketrans("‘’“”", "''\"\""))

def stereogum(feed):
    for i in feed:
        m = re.match(r"Album Of The Week:\s*(.+)", i["title"], re.I)
        if m:
            # The title is "Artist Album"; the artist is also one of the categories.
            name = plain(m[1])
            artist = max((c for c in i["categories"] if name.casefold().startswith(plain(c).casefold() + " ")), key=len, default="")
            yield {**i, "series":"Album of the Week", "artist":artist, "album":m[1][len(artist):].strip() if artist else "", "raw":m[1]}

def bandcamp(feed):
    for i in feed:
        if "Album of the Day" in i["categories"]:
            m = re.match(r"(.+?),\s*“(.+)”$", i["title"])
            yield {**i, "series":"Album of the Day", "artist":m[1] if m else "", "album":m[2] if m else "", "raw":i["title"]}

def npr(feed):
    for i in feed:
        if not i["title"].startswith("New Music Friday"):
            continue
        series, before, found = "New Music Friday", "", 0
        for line in text_of(i["text"]):
            line = plain(line)
            if re.search(r"\bThe Lightning Round$", line):
                series = "New Music Friday · Lightning Round"
                continue
            if re.match(r"(Sample the albums|Credits)", line):
                break
            # "- Artist, 'Album' (note)", or the artist on one line and 'Album' on the next.
            m = re.match(r"[-•–]\s*(.+?),?\s+(['\"])(.+)\2\s*(.*)$", line)
            if m:
                artist, album, note = m[1], m[3], m[4]
            else:
                m = re.match(r"(['\"])(.+)\1\s*(.*)$", line)
                artist, album, note = (re.sub(r"^\(\d+:\d+\)\s*", "", before), m[2], m[3]) if m else ("", "", "")
            if m:
                found += 1
                yield {**i, "series":series, "artist":"Various Artists" if artist == "V/A" else artist, "album":album, "note":note, "raw":line}
            elif re.match(r"[-•–]\s", line):
                yield {**i, "series":series, "artist":"", "album":"", "raw":line}
            before = line
        if not found:
            yield {**i, "series":series, "artist":"", "album":"", "raw":i["title"]}

READERS = {"Stereogum":stereogum, "NPR Music":npr, "Bandcamp Daily":bandcamp}

def key(row):
    """The same album under small differences: "A and B" / "A & B", "Demoed" / "Demoed EP"."""
    return norm(re.sub(r"\s+(?:and|with)\s+|\s*/\s*", " & ", row["artist"], flags=re.I)), norm(re.sub(r"\s+EP$", "", re.sub(r"\s*[-–—]\s*(?:EP|Single)\s*$", "", row["album"], flags=re.I)))

def merge(newsletter, picks):
    """One row per album: the newsletter's order first, then the others in feed order."""
    rows = {}
    for p in newsletter + picks:
        row = rows.setdefault(key(p), {"artist":p["artist"], "album":p["album"], "picks":[], "day":p["day"], "newsletter":p["publisher"] == "Pitchfork", "reissue":False})
        row["day"] = min(row["day"], p["day"])  # New enough for one of the articles is new enough.
        row["reissue"] |= "reissue" in p.get("note", "").casefold()
        if not any(x["publisher"] == p["publisher"] and x["series"] == p["series"] for x in row["picks"]):
            row["picks"].append({"publisher":p["publisher"], "series":p["series"], "url":p["url"]})
    return list(rows.values())

class Matcher:
    """Finds each album on Apple Music, more patiently than enrich_albums.py."""
    def __init__(self, client):
        self.client = client

    def albums(self, results):
        return [x for x in results if x.get("wrapperType") == "collection" and album_url(x)]

    def same_title(self, x, row):
        return key({"artist":"", "album":x.get("collectionName") or ""})[1] == key(row)[1]

    def pick(self, found):
        # A clean version is often listed beside the explicit one.
        return next((x for x in found if x.get("collectionExplicitness") != "cleaned"), found[0]) if found else None

    def find(self, row, day):
        """(result, remark). A remark means that a person should look at the match."""
        search = self.albums(self.client.get("search", term=row["artist"] + " " + row["album"], media="music", entity="album", limit=40, lang="en_us"))
        titled = [x for x in search if self.same_title(x, row)]
        artist = key(row)[0]
        same = [x for x in titled if key({"artist":x["artistName"], "album":""})[0] == artist]
        if same:
            return self.pick(same), ""
        # Search leaves out many albums, so read the artist's whole discography.
        people = self.client.get("search", term=row["artist"], media="music", entity="musicArtist", limit=25, lang="en_us") if artist != norm("Various Artists") else []
        whole = []
        ids = [str(p["artistId"]) for p in people if norm(p.get("artistName")) == norm(row["artist"])][:10]
        if ids:
            whole = self.albums(self.client.get("lookup", id=",".join(ids), entity="album", limit=200, lang="en_us"))
            same = [x for x in whole if self.same_title(x, row)]
            if same:
                return self.pick(same), ""
        # The Japanese store translates some artist names. Trust these only for a recent album.
        local = [x for x in titled if not x["artistName"].isascii() and abs((day - date.fromisoformat(x["releaseDate"][:10])).days) < 400]
        if local:
            return self.pick(local), f"アーティスト名の表記が違う：{local[0]['artistName']}"
        # A slightly different title is only suggested, never chosen.
        def near(x):
            a, b = key({"artist":"", "album":x.get("collectionName") or ""})[1], key(row)[1]
            return SequenceMatcher(None, a, b).ratio()
        by_artist = [x for x in search if key({"artist":x["artistName"], "album":""})[0] == artist] + whole
        best = max(by_artist, key=near, default=None)
        if best and near(best) > .6:
            return None, f"Apple Musicで一致なし。候補：{best['artistName']} – {best['collectionName']} {album_url(best)}"
        return None, "Apple Musicで見つからない"

def fill(row, names, apples, listed, matcher):
    """Adds the ID, link, cover and release date. Returns a remark for the report."""
    old, remark = names.get(key(row)), ""
    ident = direct_id(old.get("url")) if old else None
    if ident:
        result = listed.get(ident)
        remark = "" if result else "登録済みのApple Musicリンクを確認できない"
    else:
        result, remark = matcher.find(row, row["day"])
    if result:
        old = old or apples.get(str(result["collectionId"]))
        art = artwork(result)
        row.update(url=album_url(result), service="Apple Music", cover=large_artwork(art), itunesCover=art, releaseDate=result["releaseDate"][:10])
    if old:
        row["id"] = old["id"]
        for k in ("url", "service", "cover", "itunesCover", "alternateUrl", "genre", "releaseDate"):
            if old.get(k) and not row.get(k):
                row[k] = old[k]
    elif result:
        row["id"] = f"apple:{result['collectionId']}"
    return remark

def fetch(url):
    with urlopen(Request(url, headers={"User-Agent":"MusicRadarCatalog/1.0"}), timeout=30) as r:
        return r.read()

def main(argv=None, fetch=fetch, client=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("date", type=date.fromisoformat)
    p.add_argument("newsletter", type=Path)
    p.add_argument("--data", type=Path, default=ROOT/"data")
    args = p.parse_args(argv)
    if args.date.weekday() != 5:
        p.error("date must be a Saturday")
    ident, start, client = f"weekly-{args.date}", args.date - timedelta(days=6), client or Client()

    path = args.data/"weekly"/f"{args.date.year}.json"
    content = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"year":args.date.year, "lists":[]}
    if any(l["id"] == ident and not l.get("draft") for l in content["lists"]):
        p.error(f"{ident} is already published")
    lists = [l for l in Catalog(args.data).lists if l["id"] != ident]

    newsletter = json.loads(args.newsletter.read_text(encoding="utf-8"))
    for n in newsletter:
        if not n.get("artist") or not n.get("album") or not str(n.get("url")).startswith("https://pitchfork.com/"):
            p.error(f"newsletter entry needs artist, album and a pitchfork.com url: {n}")
        n.update(publisher="Pitchfork", series="10 Best Reviewed Albums", url=n["url"].split("?")[0], day=args.date)
    remarks, picks = [], []
    for name, url in FEEDS.items():
        try:
            feed = list(items(fetch(url)))
            if not feed:
                raise ValueError("empty feed")
        except Exception as err:  # One publication must not stop the week, but it must be reported.
            remarks.append(f"{name}: フィードを読めなかった（{err}）")
            continue
        if min(i["day"] for i in feed) > start:
            remarks.append(f"{name}: フィードが週の初めまで遡れない")
        found = [{**x, "publisher":name} for x in READERS[name](feed) if start <= x["day"] <= args.date]
        remarks += [f"{name}: 読み取れない項目「{x['raw']}」 {x['url']}" for x in found if not x["artist"] or not x["album"]]
        found = [x for x in found if x["artist"] and x["album"]]
        print(f"{name}: {len(found)}")
        picks += found
    rows = merge(newsletter, picks)

    names, apples = {}, {}
    for l in lists:
        for r in l["rows"]:
            names.setdefault(key(r), r)
            if direct_id(r.get("url")):
                apples.setdefault(direct_id(r["url"]), r)
    earlier = {r["id"]:(l["id"], r) for l in sorted(lists, key=lambda l: l["id"], reverse=True) if l["kind"] == "weekly" and l["id"] < ident for r in l["rows"] if r.get("picks")}
    kept, left_out, matcher, listed = {}, [], Matcher(client), {}
    # Albums already on the site are looked up together.
    ids = list(dict.fromkeys(i for i in (direct_id(names[key(r)].get("url")) for r in rows if key(r) in names) if i))
    try:
        for n in range(0, len(ids), 40):
            listed.update({str(x["collectionId"]):x for x in client.get("lookup", id=",".join(ids[n:n+40]), entity="album", lang="en_us") if x.get("collectionId")})
    except RuntimeError as err:
        remarks.append(f"登録済み作品の照会に失敗（{err}）")
    for n, row in enumerate(rows, 1):
        label = f"{row['artist']} – {row['album']}"
        print(f"[{n}/{len(rows)}] {label}", flush=True)
        try:
            remark = fill(row, names, apples, listed, matcher)
        except RuntimeError as err:
            remark = f"Appleへの接続エラー（{err}）"
        if remark:
            remarks.append(f"{label}: {remark}")
        if not row["newsletter"]:
            released = row.get("releaseDate")
            if row["reissue"]:
                left_out.append(f"{label}: 再発")
                continue
            if released and (row["day"] - date.fromisoformat(released)).days > MAX_AGE:
                left_out.append(f"{label}: 発売から6週間を超える（{released}）")
                continue
            if row.get("id") in earlier:
                left_out.append(f"{label}: {earlier[row['id']][0]} に掲載済み")
                continue
        elif row["reissue"]:
            row["releaseNote"] = "再発"
        if row.get("id") and row["id"] in kept:
            same = kept[row["id"]]
            same["picks"] += [x for x in row["picks"] if x not in same["picks"]]
            continue
        kept[row.get("id") or key(row)] = row
        if row.get("releaseDate") and date.fromisoformat(row["releaseDate"]) > args.date:
            remarks.append(f"{label}: 発売日が号の日付より後（{row['releaseDate']}）")

    order = ("id", "artist", "album", "genre", "url", "service", "cover", "itunesCover", "alternateUrl", "releaseDate", "releaseNote", "picks")
    week = {"id":ident, "label":str(args.date), "title":f"WEEKLY PICKS — {args.date}", "kind":"weekly", "draft":True, "rows":[{k:r[k] for k in order if r.get(k)} for r in kept.values()]}
    if week["rows"]:
        assign_ids({"lists":lists + [week]})
        content["lists"] = sorted([l for l in content["lists"] if l["id"] != ident] + [week], key=lambda l: l["id"], reverse=True)
        write_json(path, content)
    notes = json.loads((args.data/"works.json").read_text(encoding="utf-8"))
    no_genre = [f"{r['artist']} – {r['album']}" for r in week["rows"] if not r.get("genre") and not notes.get(r["id"], {}).get("genre")]
    no_cover = [f"{r['artist']} – {r['album']}" for r in week["rows"] if not https(r.get("cover"))]
    print(f"\n{ident}: {len(week['rows'])}作品（下書き）" if week["rows"] else f"\n{ident}: 掲載する作品がないため保存していません")
    for title, lines in (("要確認", remarks), ("対象外にした作品", left_out), ("ジャンル未設定", no_genre), ("ジャケットなし", no_cover)):
        print(f"\n## {title}（{len(lines)}）" + "".join(f"\n- {x}" for x in lines))

if __name__ == "__main__":
    sys.exit(main())
