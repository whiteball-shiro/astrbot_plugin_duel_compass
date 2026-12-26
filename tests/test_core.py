import math
import unittest
from unittest.mock import AsyncMock
from core import Source, audit, card_view, odds, opening, parse_ydk, strip_html

ROW = {
    "id": 12345678,
    "cid": 42,
    "cn_name": "Test Card",
    "text": {"desc": "test", "types": "[LINK-2]"},
    "data": {"type": 0x4000001, "level": 2, "atk": 1000, "def": 5},
}
YDK = "#main\n" + "\n".join(str(i) for i in range(1, 41)) + "\n#extra\n!side\n"


class CoreTests(unittest.TestCase):
    def test_link(self):
        card = card_view(ROW)
        self.assertEqual(card["link"], 2)
        self.assertNotIn("def", card)

    def test_odds(self):
        self.assertAlmostEqual(
            odds(40, 9)["probability"], 1 - math.comb(31, 5) / math.comb(40, 5)
        )
        self.assertAlmostEqual(sum(odds(40, 9)["distribution"].values()), 1)
        self.assertEqual(odds(40, 0)["probability"], 0)
        self.assertEqual(odds(40, 40)["probability"], 1)

    def test_invalid(self):
        for args in [(40, 41), (0, 0), (40, 3, 41), (40, 3, 5, 6), (40, 1.5)]:
            with self.assertRaises(ValueError):
                odds(*args)

    def test_deck(self):
        self.assertEqual(audit(YDK)["issues"], [])
        self.assertTrue(audit("#main\n1\n1\n1\n1\n")["issues"])
        self.assertEqual(len(parse_ydk(YDK)["main"]), 40)
        with self.assertRaises(ValueError):
            parse_ydk("unknown")

    def test_seed(self):
        one = opening(YDK, 5, "seed")
        self.assertEqual(one, opening(YDK, 5, "seed"))
        self.assertEqual(len(one["hand"]), 5)
        self.assertEqual(
            set(one["hand"] + one["remaining"]), set(parse_ydk(YDK)["main"])
        )

    def test_html(self):
        self.assertEqual(strip_html('<a href="/test">test</a><br>more'), "test\nmore")


class SourceTests(unittest.IsolatedAsyncioTestCase):
    async def test_card_resolution(self):
        s = Source()
        s.get = AsyncMock(return_value={"result": [ROW]})
        row, _ = await s.resolve("test card")
        self.assertEqual(row["id"], 12345678)
        row, suggestions = await s.resolve("not an exact match")
        self.assertIsNone(row)
        self.assertEqual(len(suggestions), 1)

    async def test_faq(self):
        s = Source()
        s.get = AsyncMock(
            side_effect=[
                {"result": [ROW]},
                {
                    **ROW,
                    "faqs": [
                        {
                            "fid": "123",
                            "date": "2025-01-01",
                            "question": "Q",
                            "answer": "A",
                        }
                    ],
                },
            ]
        )
        result = await s.faq("Test Card")
        self.assertEqual(result["evidence"][0]["answer"], "A")
        self.assertIn("fid=123", result["evidence"][0]["official_url"])

    async def test_banlist(self):
        s = Source()
        s.get = AsyncMock(
            side_effect=[
                {"result": [ROW]},
                {
                    "ja": {
                        "date": "2025-01-01",
                        "forbidden": {"42": "Test Card"},
                        "limited": {},
                        "semi_limited": {},
                    }
                },
            ]
        )
        self.assertEqual((await s.banlist("Test Card"))["max_copies_by_list"], 0)


if __name__ == "__main__":
    unittest.main()
