import unittest
from enrich_albums import choose, direct_id, assign_ids, title_key, norm

def result(artist, album, ident):
    return dict(wrapperType="collection", collectionType="Album", artistName=artist, collectionName=album,
                collectionId=ident, collectionViewUrl=f"https://music.apple.com/jp/album/test/{ident}?uo=4",
                country="JPN", artworkUrl100="https://example.org/100x100bb.jpg")

class MetadataTests(unittest.TestCase):
    def test_ep_title(self):
        row={"artist":"Cancer House","album":"The Moth"}
        self.assertEqual(choose([result("Cancer House","The Moth - EP",1879551240)],row)[0]["collectionId"],1879551240)
    def test_wrong_artist_or_version(self):
        row={"artist":"Artist","album":"Album"}
        self.assertEqual(choose([result("Other","Album",1),result("Artist","Album (Deluxe Edition)",2)],row)[1],"no_exact_match")
    def test_ambiguous(self):
        row={"artist":"Artist","album":"Album"}
        self.assertEqual(choose([result("Artist","Album",1),result("Artist","Album",2)],row)[1],"multiple_matches")
    def test_id_lookup(self):
        row={"artist":"Artist","album":"Album"}
        self.assertEqual(choose([result("Artist","Album",1),result("Artist","Album",2)],row,"2")[0]["collectionId"],2)
    def test_stable_id(self):
        row={"artist":"Artist","album":"Album"}
        data={"lists":[{"id":"test","rows":[row]}]}
        assign_ids(data); first=row["id"]
        row["url"]="https://music.apple.com/jp/album/test/1"
        row["service"]="Apple Music"
        assign_ids(data); self.assertEqual(first,row["id"])
    def test_existing_identity(self):
        row={"artist":"Artist","album":"Album","id":"url:a.example/album"}
        other={"artist":"Artist","album":"Album"}
        assign_ids({"lists":[{"id":"one","rows":[row]},{"id":"two","rows":[other]}]})
        self.assertEqual(row["id"],other["id"])
    def test_only_direct_japanese_album(self):
        self.assertEqual(direct_id("https://music.apple.com/jp/album/test/123?uo=4"),"123")
        self.assertIsNone(direct_id("https://music.apple.com/us/album/test/123"))
        self.assertIsNone(direct_id("https://music.apple.com/jp/search?term=test"))

if __name__=="__main__":
    unittest.main()
