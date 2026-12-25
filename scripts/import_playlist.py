#!/usr/bin/env python3
"""Save the track order of a public Apple Music playlist as a draft in data/playlists/.

Existing files are never overwritten: running this again only reports differences.
"""
import argparse
import json
from pathlib import Path
import re
import sys
from urllib.request import Request, urlopen

from build import ROOT

PLAYLIST_URL = re.compile(r"https://music\.apple\.com/jp/playlist/[^/?#\s]+/(pl\.[\w.-]+)")
SIZES = {"": 1200, "-600": 600}

def fetch(url):
    with urlopen(Request(url, headers={"User-Agent":"Mozilla/5.0 (compatible; MusicRadarCatalog/1.0)"}), timeout=30) as response:
        return response.read()

def parse(page):
    """Return (tracks, artwork URL template). Stop on anything incomplete rather than guess."""
    found = re.search(r'id="serialized-server-data">(.*?)</script>', page, re.S)
    if not found:
        raise ValueError("Apple Musicのページ形式が変わったため、曲一覧を読み取れません")
    sections = json.loads(found.group(1))["data"][0]["data"]["sections"]
    header = next(s for s in sections if s["itemKind"] == "containerDetailHeaderLockup")["items"][0]
    items = [x for s in sections if s["itemKind"] == "trackLockup" for x in s["items"]]
    tracks = []
    for no, x in enumerate(items, 1):
        track = {"no":no, "title":x.get("title"), "artist":x.get("artistName"),
                 "album":((x.get("tertiaryLinks") or [{}])[0]).get("title"),
                 "appleId":x["contentDescriptor"]["identifiers"]["storeAdamID"],
                 "artwork":x["artwork"]["dictionary"]["url"].replace("{w}x{h}bb.{f}", "160x160bb.jpg")}
        missing = [k for k, v in track.items() if not v]
        if missing:
            raise ValueError(f"{no}曲目の情報が不足しています: {', '.join(missing)}")
        tracks.append(track)
    if header.get("trackCount") != len(tracks):
        raise ValueError(f"曲数が一致しません（表示 {header.get('trackCount')} / 取得 {len(tracks)}）")
    # The page lists the same songs a second time in its metadata; the order must agree.
    order = re.findall(r'property="music:song" content="[^"]*?(\d+)"', page)
    if order != [t["appleId"] for t in tracks]:
        raise ValueError("ページ内の2つの曲順が一致しません")
    return tracks, header["artwork"]["dictionary"]["url"]

def dump(playlist):
    """JSON with one track per line, so it can be checked and edited by eye."""
    head = json.dumps({k:v for k, v in playlist.items() if k != "tracks"}, ensure_ascii=False, indent=2)
    rows = ",\n".join("    " + json.dumps(t, ensure_ascii=False) for t in playlist["tracks"])
    return head[:-2] + ',\n  "tracks": [\n' + rows + "\n  ]\n}\n"

def fill_artwork(saved, current):
    """Add missing cover links to saved tracks, matched by Apple ID. Nothing else changes."""
    found = {t["appleId"]:t["artwork"] for t in current}
    missing = [t for t in saved if not t.get("artwork") and t.get("appleId") in found]
    for t in missing:
        t["artwork"] = found[t["appleId"]]
    return len(missing)

def differences(saved, current):
    out = []
    if len(saved) != len(current):
        out.append(f"曲数: 保存済み {len(saved)} / Apple Music {len(current)}")
    saved_ids, current_ids = [t.get("appleId") for t in saved], [t["appleId"] for t in current]
    out += [f"Apple Musicにない: {t['no']}. {t['title']} – {t['artist']}" for t in saved if t.get("appleId") not in current_ids]
    out += [f"保存データにない: {t['no']}. {t['title']} – {t['artist']}" for t in current if t["appleId"] not in saved_ids]
    if [i for i in saved_ids if i in current_ids] != [i for i in current_ids if i in saved_ids]:
        out.append("共通する曲の順番が異なります")
    return out

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("id", help="Page name, e.g. 2023 or 2016-2017")
    p.add_argument("url", help="https://music.apple.com/jp/playlist/...")
    p.add_argument("--fill-artwork", action="store_true", help="Add missing track covers to an existing file; songs and order stay as saved")
    args = p.parse_args()
    if not re.fullmatch(r"\d{4}(-\d{4})?", args.id) or not PLAYLIST_URL.fullmatch(args.url):
        p.error("IDは 2023 または 2016-2017 の形式、URLは https://music.apple.com/jp/playlist/… で指定してください")
    try:
        tracks, artwork = parse(fetch(args.url).decode("utf-8"))
    except (ValueError, KeyError, IndexError, StopIteration) as err:
        sys.exit(f"保存していません: {err!r}")
    target = ROOT/"data"/"playlists"/f"{args.id}.json"
    if target.exists():
        saved = json.loads(target.read_text(encoding="utf-8"))
        diff = differences(saved["tracks"], tracks)
        print("\n".join(diff) or f"差分なし（{len(tracks)}曲）")
        if args.fill_artwork:
            added = fill_artwork(saved["tracks"], tracks)
            target.write_text(dump(saved), encoding="utf-8")
            print(f"ジャケットのリンクを{added}曲に追加しました。曲と曲順は変更していません。")
            return
        print("保存済みのファイルは変更していません。")
        return
    covers = ROOT/"images"/"playlists"
    covers.mkdir(parents=True, exist_ok=True)
    for suffix, size in SIZES.items():
        cover = covers/f"{args.id}{suffix}.jpg"
        if not cover.exists():
            cover.write_bytes(fetch(artwork.replace("{w}x{h}bb.{f}", f"{size}x{size}bb.jpg")))
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(dump({"id":args.id, "title":args.id.replace("-", "–"), "years":[int(y) for y in args.id.split("-")],
        "appleMusicUrl":args.url, "verifiedAt":None, "tracks":tracks}), encoding="utf-8")
    print(f"{len(tracks)}曲を下書き保存しました: {target.relative_to(ROOT)}")

if __name__ == "__main__":
    main()
