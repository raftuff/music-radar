"""Read and write the album lists: data/lists/<year>.json (annual) and data/weekly/<year>.json (new releases)."""
from datetime import date
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
KINDS = {"lists": "annual", "weekly": "weekly"}
# Lists published before years were added keep IDs such as "guardian"; shared links depend on them.
FIRST_YEAR = 2026

def write_json(path, data):
    text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    if path.exists() and path.read_text(encoding="utf-8") == text:
        return
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)

class Catalog:
    """All list files together. Rows are shared objects, so edits to self.lists are written by save()."""
    def __init__(self, data=ROOT/"data", drafts=True):
        """drafts=False leaves out lists marked "draft": true, as on the public site."""
        self.drafts = drafts
        self.files, seen = {}, set()
        for folder, kind in KINDS.items():
            for path in sorted((data/folder).glob("*.json")):
                content = json.loads(path.read_text(encoding="utf-8"))
                name = f"data/{folder}/{path.name}"
                if not re.fullmatch(r"\d{4}", path.stem) or content.get("year") != int(path.stem):
                    raise ValueError(f"{name}: year must match the file name, e.g. 2027")
                for l in content["lists"]:
                    def check(ok, problem):
                        if not ok:
                            raise ValueError(f"{name}: list {l.get('id')!r}: {problem}")
                    check(re.fullmatch(r"[a-z0-9][a-z0-9-]*", l.get("id") or ""), "id must use a-z, 0-9 and -")
                    check(l["id"] not in seen, "id is already used")
                    check(l["kind"] == kind, f"kind must be {kind}")
                    if kind == "weekly":
                        check(re.fullmatch(rf"weekly-{path.stem}-\d\d-\d\d", l["id"]), f"id must be weekly-{path.stem}-MM-DD")
                        self.check_picks(l, check)
                    else:
                        check(not l["id"].startswith("weekly-"), "id must not start with weekly-")
                        suffix = re.search(r"-(20\d\d)$", l["id"])
                        check(suffix[1] == path.stem if suffix else content["year"] == FIRST_YEAR, f"id must end with -{path.stem}")
                    seen.add(l["id"])
                self.files[path] = (kind, content)

    @staticmethod
    def check_picks(l, check):
        """A week gathered from several publications says for every album who chose it, and where."""
        if not any("picks" in r for r in l["rows"]):
            return
        for r in l["rows"]:
            check(r.get("picks"), f"{r.get('album')!r} needs picks")
            for p in r["picks"]:
                check(p.get("publisher") and p.get("series") and str(p.get("url")).startswith("https://"), f"{r.get('album')!r}: picks need publisher, series and an https url")
                check(isinstance(p.get("reason", ""), str) and (p.get("reason") or not p.get("reasonFrom")), f"{r.get('album')!r}: reasonFrom names the source of reason, which must be text")
            # Texts for the weekly pages only. The annual pages keep using works.json.
            if r.get("artistNote") or r.get("albumNote"):
                sources = r.get("noteSources") or []
                check(sources and all(s.get("name") and str(s.get("url")).startswith("https://") for s in sources), f"{r.get('album')!r}: artistNote and albumNote need noteSources with a name and an https url")
            if r.get("releaseDate"):
                date.fromisoformat(r["releaseDate"])
        ids = [r["id"] for r in l["rows"] if r.get("id")]
        check(len(ids) == len(set(ids)), "the same album is listed twice; name both publications in one row")

    def of(self, kind, year=None):
        return [l for k, c in self.files.values() if k == kind and year in (None, c["year"]) for l in c["lists"] if self.drafts or not l.get("draft")]

    @property
    def lists(self):
        return self.of("annual") + self.of("weekly")

    @property
    def years(self):
        """Years with annual lists, newest first."""
        return sorted((c["year"] for k, c in self.files.values() if k == "annual" and c["lists"]), reverse=True)

    def save(self):
        for path, (_, content) in self.files.items():
            write_json(path, content)
