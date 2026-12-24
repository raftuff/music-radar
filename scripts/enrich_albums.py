#!/usr/bin/env python3
"""Fill missing catalog metadata using Apple's public iTunes Search API (no AI/API key)."""
import argparse
import collections
import csv
import hashlib
import json
import os
from pathlib import Path
import re
import ssl
import sys
import time
import unicodedata
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit, urlunsplit
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
ENDPOINT = "https://itunes.apple.com/"
COUNTRY = "JP"

def norm(v):
    s = unicodedata.normalize("NFKC", v or "").casefold()
    s = unicodedata.normalize("NFKD", s)
    return "".join(c for c in s if c.isalnum())

def title_key(v):
    # Only remove standard release-type suffixes; preserve deluxe/remix/edition.
    return norm(re.sub(r"\s*[-–—]\s*(?:EP|Single)\s*$", "", v or "", flags=re.I))

def direct_id(url):
    try:
        u = urlsplit(url or "")
        if u.scheme == "https" and u.hostname == "music.apple.com" and u.path.startswith("/jp/album/"):
            return re.search(r"/(\d+)/?$", u.path).group(1)
    except (ValueError, AttributeError):
        pass
    return None

def https(url):
    return isinstance(url, str) and url.startswith("https://") and bool(urlsplit(url).hostname)

def search_url(row):
    return "https://music.apple.com/jp/search?" + urlencode({"term": row["artist"] + " " + row["album"]})

def album_url(result):
    cid = str(result.get("collectionId", ""))
    u = result.get("collectionViewUrl", "")
    if direct_id(u) == cid:
        s = urlsplit(u)
        return urlunsplit((s.scheme, s.netloc, s.path, "", ""))
    # The catalog link is derived from a Japanese iTunes Store collection, not a streaming availability check.
    if cid.isdigit() and result.get("country") in ("JPN", "JP"):
        return "https://music.apple.com/jp/album/" + cid
    return ""

def artwork(result):
    u = result.get("artworkUrl100") or result.get("artworkUrl60") or ""
    return u if https(u) else ""

def large_artwork(url):
    # The original API URL is always retained as a fallback.
    return re.sub(r"/(?:60|100)x(?:60|100)bb\.(jpg|png)$", r"/300x300bb.\1", url)

def apple(row):
    return direct_id(row.get("url")) and row.get("service") == "Apple Music"

def cover(row):
    return https(row.get("cover")) or https(row.get("itunesCover"))

def assign_ids(data):
    known = {}
    rows = [r for l in data["lists"] for r in l["rows"]]
    for r in rows:
        if r.get("id"):
            known.setdefault((norm(r["artist"]), title_key(r["album"])), set()).add(r["id"])
    for l in data["lists"]:
        for i, r in enumerate(l["rows"], 1):
            if not r.get("artist") or not r.get("album"):
                raise ValueError(f"{l['id']} row {i}: artist/album required")
            key = (norm(r["artist"]), title_key(r["album"]))
            if not r.get("id"):
                cid = direct_id(r.get("url"))
                existing = known.get(key, set())
                r["id"] = next(iter(existing)) if len(existing) == 1 else ("apple:" + cid if cid else "url:music-radar.local/release/" + hashlib.sha256("\0".join(key).encode()).hexdigest()[:24])
                known.setdefault(key, set()).add(r["id"])
            r.setdefault("rank", i)
            r.setdefault("cover", "")
            if not https(r.get("url")):
                r["url"], r["service"] = search_url(r), "Apple Music検索"
            elif not r.get("service"):
                r["service"] = "Apple Music" if direct_id(r["url"]) else "配信・販売先"

def choose(results, row, cid=None):
    valid = [x for x in results if x.get("wrapperType") == "collection" and x.get("collectionType", "Album") == "Album" and album_url(x)]
    if cid:
        matches = [x for x in valid if str(x.get("collectionId")) == cid]
    else:
        matches = [x for x in valid if norm(x.get("artistName")) == norm(row["artist"]) and title_key(x.get("collectionName")) == title_key(row["album"])]
    by_id = {x["collectionId"]: x for x in matches}
    if len(by_id) == 1:
        return next(iter(by_id.values())), "matched"
    return None, "multiple_matches" if by_id else "no_exact_match"

class Client:
    def __init__(self, delay=3.2, timeout=18):
        self.delay, self.timeout, self.last, self.count = delay, timeout, 0, 0
        self.cache = {}
        cafile = os.environ.get("SSL_CERT_FILE")
        self.context = ssl.create_default_context(cafile=cafile) if cafile else ssl.create_default_context()

    def get(self, endpoint, **params):
        query = ENDPOINT + endpoint + "?" + urlencode({"country":COUNTRY, **params})
        if query in self.cache:
            return self.cache[query]
        for attempt in range(2):
            time.sleep(max(0, self.delay - (time.monotonic() - self.last)))
            self.last = time.monotonic()
            self.count += 1
            try:
                with urlopen(Request(query, headers={"Accept":"application/json","User-Agent":"MusicRadarCatalog/1.0"}), timeout=self.timeout, context=self.context) as response:
                    payload = json.load(response)
                    results = payload.get("results")
                    if not isinstance(results, list):
                        raise ValueError("invalid API response")
                self.cache[query] = results
                return results
            except (HTTPError, URLError, TimeoutError, ValueError, OSError) as err:
                if attempt == 0:
                    time.sleep(10 if isinstance(err, HTTPError) and err.code == 429 else 1)
                    continue
                raise RuntimeError(str(err)) from err

def write_json(path, data):
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)

def missing_report(groups, outcomes, path):
    output = []
    for ident, group in groups.items():
        missing = []
        if not any(cover(r) for _, r in group):
            missing.append("cover")
        if not any(apple(r) for _, r in group):
            missing.append("apple_music")
        # A requested refresh itself is optional, not a missing field.
        if not missing:
            continue
        first = group[0][1]
        output.append({"id":ident,"artist":first["artist"],"album":first["album"],
                       "missing":",".join(missing),"reason":outcomes.get(ident, "not_checked"),
                       "lists":", ".join(dict.fromkeys(l for l, _ in group)),
                       "current_url":first.get("url","")})
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        fields = ["id","artist","album","missing","reason","lists","current_url"]
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(output)
    return len(output)

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--file", type=Path, default=ROOT/"albums.json")
    p.add_argument("--report", type=Path, default=ROOT/"unmatched.csv")
    p.add_argument("--offline", action="store_true", help="Only produce a missing-data report; don't contact Apple")
    p.add_argument("--refresh-artwork", action="store_true", help="Also retrieve Apple artwork as a fallback for existing covers")
    p.add_argument("--only-list", help="Only enrich IDs present in the specified list (still update duplicate IDs across all lists)")
    p.add_argument("--timeout", type=float, default=18)
    args = p.parse_args()
    data = json.loads(args.file.read_text(encoding="utf-8"))
    assign_ids(data)
    groups = collections.defaultdict(list)
    for l in data["lists"]:
        for r in l["rows"]:
            groups[r["id"]].append((l["id"],r))
    target = {ident for ident, g in groups.items() if not args.only_list or any(l==args.only_list for l,_ in g)}
    if args.only_list and not target:
        p.error("Unknown or empty list: " + args.only_list)
    # Reuse already verified values before calling the API; do not overwrite an existing alternative or work ID.
    for ident,g in groups.items():
        preferred = next((r for _,r in g if apple(r)), None)
        known_cover = next((r.get("cover") or r.get("itunesCover") for _,r in g if cover(r)), "")
        for _,r in g:
            if preferred and not apple(r):
                if r.get("url") and r.get("service") != "Apple Music検索":
                    r.setdefault("alternateUrl",r["url"])
                r["url"],r["service"] = preferred["url"],"Apple Music"
                r.pop("searchUrl",None)
            if known_cover and not cover(r):
                r["cover"]=known_cover
    todo = {}
    for ident,g in groups.items():
        if ident not in target: continue
        has_apple=any(apple(r) for _,r in g)
        has_cover=any(cover(r) for _,r in g)
        if not has_apple or not has_cover or (args.refresh_artwork and not any(https(r.get("itunesCover")) for _,r in g)):
            todo[ident]=g
    print(f"{len(groups)} unique works, {len(todo)} need enrichment",flush=True)
    client=Client(timeout=args.timeout)
    outcomes={}
    # Preserve previous outcomes outside a scoped run, only for unchanged identity/title/missing fields.
    if args.report.exists():
        try:
            with args.report.open(encoding="utf-8-sig", newline="") as f:
                prior = {r["id"]:r for r in csv.DictReader(f)}
            for ident,g in groups.items():
                previous=prior.get(ident)
                first=g[0][1]
                fields=",".join(k for k, predicate in [("cover",cover),("apple_music",apple)] if not any(predicate(r) for _,r in g))
                if previous and previous["artist"]==first["artist"] and previous["album"]==first["album"] and previous["missing"]==fields:
                    outcomes[ident]=previous["reason"]
        except (OSError, KeyError, csv.Error):
            pass
    # Lookup up to 20 known collection IDs per call; fallback to exact artist/title search.
    lookups={}
    if not args.offline:
        pairs=[(ident,next(direct_id(r["url"]) for _,r in g if apple(r))) for ident,g in todo.items() if any(apple(r) for _,r in g)]
        for start in range(0,len(pairs),20):
            batch=pairs[start:start+20]
            try:
                results=client.get("lookup",id=",".join(dict.fromkeys(cid for _,cid in batch)),entity="album")
                for ident,cid in batch:
                    result,status=choose(results,todo[ident][0][1],cid)
                    if result: lookups[ident]=result
            except RuntimeError as err:
                print("Lookup failed; will try search:",err,file=sys.stderr,flush=True)
        for index,(ident,g) in enumerate(todo.items(),1):
            r=g[0][1]
            try:
                result=lookups.get(ident)
                status="matched" if result else ""
                if not result:
                    result,status=choose(client.get("search",term=r["artist"]+" "+r["album"],media="music",entity="album",limit=40),r)
                if result:
                    u,c=album_url(result),artwork(result)
                    existing_ids={direct_id(x["url"]) for _,x in g if apple(x)}
                    if existing_ids and direct_id(u) not in existing_ids:
                        status="existing_apple_id_conflict"
                    else:
                        for _, x in g:
                            if not apple(x) and u:
                                if x.get("url") and x.get("service")!="Apple Music検索":
                                    x.setdefault("alternateUrl",x["url"])
                                x["url"],x["service"]=u,"Apple Music"
                                x.pop("searchUrl",None)
                            if c:
                                x["itunesCover"]=c
                                if not https(x.get("cover")): x["cover"]=large_artwork(c)
                        if not c: status="no_artwork"
                outcomes[ident]=status
            except RuntimeError as err:
                outcomes[ident]="api_error"
                print("API error:",err,file=sys.stderr,flush=True)
            print(f"[{index}/{len(todo)}] {r['artist']} – {r['album']}: {outcomes[ident]}",flush=True)
            # Save incrementally in case of an interrupted run.
            write_json(args.file,data)
            missing_report(groups,outcomes,args.report)
    write_json(args.file,data)
    missing=missing_report(groups,outcomes,args.report)
    print(f"Done: {missing} unresolved works; {client.count} API requests; {args.report.name}",flush=True)

if __name__=="__main__":
    main()
