#!/usr/bin/env python3
"""Report Apple Music album links that no longer open (no AI/API key). Never edits the lists."""
import argparse
from datetime import datetime, timedelta, timezone
from pathlib import Path
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from catalog import ROOT, Catalog
from enrich_albums import Client, direct_id

def collect(data):
    """One entry per distinct Apple Music album link, with every list that uses it."""
    found = {}
    for l in data["lists"]:
        for r in l["rows"]:
            cid = direct_id(r.get("url"))
            if cid:
                item = found.setdefault(cid, {"artist":r["artist"],"album":r["album"],"url":r["url"],"lists":[]})
                if l["id"] not in item["lists"]:
                    item["lists"].append(l["id"])
    return found

def page_status(url):
    for attempt in range(2):
        time.sleep(1)
        try:
            with urlopen(Request(url, headers={"User-Agent":"Mozilla/5.0 (compatible; MusicRadarLinkCheck/1.0)"}), timeout=20) as response:
                return response.status
        except HTTPError as err:
            if err.code in (404, 410):
                return err.code
            status = err.code
        except (URLError, TimeoutError, OSError):
            status = 0
        if attempt == 0:
            time.sleep(5)
    return status

def check(albums, client, status=page_status):
    """The API lookup is only a filter: a link is dead only if its page is really gone."""
    missing, ids = [], list(albums)
    for start in range(0, len(ids), 20):
        batch = ids[start:start+20]
        results = client.get("lookup", id=",".join(batch), entity="album")
        alive = {str(x.get("collectionId")) for x in results}
        missing += [cid for cid in batch if cid not in alive]
    dead, unknown = [], []
    for cid in missing:
        code = status(albums[cid]["url"])
        if code in (404, 410):
            dead.append(albums[cid])
        elif code != 200:
            unknown.append(albums[cid])
    return dead, unknown

def cell(v):
    return str(v).replace("\\", "\\\\").replace("|", "\\|").replace("\n", " ")

def table(items):
    lines = ["| アーティスト | アルバム | 掲載リスト | 現在のURL |", "|---|---|---|---|"]
    return lines + [f"| {cell(x['artist'])} | {cell(x['album'])} | {', '.join(x['lists'])} | {x['url']} |" for x in items]

def report(total, dead, unknown, today):
    lines = ["# Apple Music リンク切れチェック", "", f"最終確認日：{today}　／　確認したリンク：{total}件　／　リンク切れ：{len(dead)}件", ""]
    if dead:
        lines += ["## リンク切れ", "", "`data/lists/` か `data/weekly/` の該当作品の `url` を正しいURLに差し替えてください（`id` は変更しない）。", ""] + table(dead) + [""]
    else:
        lines += ["リンク切れはありません。", ""]
    if unknown:
        lines += ["## 確認できなかったリンク", "", "一時的なエラーの可能性があります。次回の実行で再確認します。", ""] + table(unknown) + [""]
    return "\n".join(lines)

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--data", type=Path, default=ROOT/"data", help="Folder with lists/ and weekly/")
    p.add_argument("--report", type=Path, default=ROOT/"link_check.md")
    p.add_argument("--github-output", type=Path, help="Append dead=<count> for the workflow")
    args = p.parse_args()
    albums = collect({"lists": Catalog(args.data).lists})
    dead, unknown = check(albums, Client())
    today = datetime.now(timezone(timedelta(hours=9))).strftime("%Y-%m-%d")
    args.report.write_text(report(len(albums), dead, unknown, today), encoding="utf-8")
    if args.github_output:
        with args.github_output.open("a") as f:
            f.write(f"dead={len(dead)}\n")
    print(f"{len(albums)} links checked, {len(dead)} dead, {len(unknown)} unverified")
    for x in dead:
        print("DEAD", x["artist"], "–", x["album"], x["url"])

if __name__ == "__main__":
    main()
