import unittest
from check_links import check, collect, report

def row(ident, album="Album"):
    return {"artist":"A|B","album":album,"url":f"https://music.apple.com/jp/album/x/{ident}"}

class FakeClient:
    def __init__(self, alive): self.alive = alive
    def get(self, endpoint, **params):
        return [{"collectionId":int(i)} for i in params["id"].split(",") if i in self.alive]

class LinkTests(unittest.TestCase):
    def test_collect_merges_lists_and_skips_other_services(self):
        other = {"artist":"C","album":"D","url":"https://example.bandcamp.com/album/d"}
        found = collect({"lists":[{"id":"one","rows":[row(1),other]},{"id":"two","rows":[row(1)]}]})
        self.assertEqual(list(found), ["1"])
        self.assertEqual(found["1"]["lists"], ["one","two"])
    def test_only_confirmed_404_is_dead(self):
        albums = collect({"lists":[{"id":"one","rows":[row(i) for i in (1,2,3,4)]}]})
        codes = {"2":404,"3":200,"4":429}
        dead, unknown = check(albums, FakeClient({"1"}), lambda u: codes[u.rsplit("/",1)[1]])
        self.assertEqual([x["url"][-1] for x in dead], ["2"])
        self.assertEqual([x["url"][-1] for x in unknown], ["4"])
    def test_report_escapes_table_cells(self):
        albums = collect({"lists":[{"id":"one","rows":[row(1)]}]})
        self.assertIn("A\\|B", report(1, list(albums.values()), [], "2026-01-01"))

if __name__ == "__main__":
    unittest.main()
