import sys
import unittest

from mcp import Client, StdioServerParameters

import server as kjv
from bible import ROOT, parse


class BibleTests(unittest.TestCase):
    def test_source(self):
        with self.assertRaises(ValueError):
            list(parse(b"changed"))
        self.assertEqual(len(kjv.get_chapter("Psalm", 119)["verses"]), 176)
        self.assertIn("heading", kjv.get_verse("Psalm 3:1"))
        self.assertEqual(kjv.search_phrase("when he fled from Absalom", "Psalms")["occurrences"], 0)

    def test_ranges(self):
        self.assertEqual(len(kjv.get_passage("Genesis 1:31-2:3")["verses"]), 4)
        self.assertEqual(len(kjv.get_context("Revelation 22:21")["verses"]), 4)
        for ref in ["John 3:99", "John 3:18-16", "Unknown 1:1"]:
            with self.assertRaises(ValueError):
                kjv.get_passage(ref)

    def test_search(self):
        first = kjv.search_word("love", limit=1)
        second = kjv.search_word("love", offset=first["next_offset"], limit=1)
        self.assertNotEqual(first["results"], second["results"])
        self.assertEqual((first["occurrences"], first["matching_verses"]), (311, 281))
        self.assertEqual(kjv.count_word("LOVE", "Genesis", True)["occurrences"], 0)
        self.assertEqual(kjv.search_phrase(".*")["matching_verses"], 0)

    def test_quote(self):
        self.assertTrue(kjv.verify_quote("John 11:35", "Jesus wept.")["exact_match"])
        self.assertFalse(kjv.verify_quote("John 11:35", "Jesus cried.")["contains_exact_quote"])


class TransportTests(unittest.IsolatedAsyncioTestCase):
    async def test_stdio(self):
        params = StdioServerParameters(command=sys.executable, args=[str(ROOT / "server.py")])
        async with Client(params) as client:
            tools = await client.list_tools()
            self.assertEqual(len(tools.tools), 10)
            result = await client.call_tool("compare_passages", {
                "references": ["1 John 4:8", "John 11:35"]})
            self.assertFalse(result.is_error)
            self.assertIn("Jesus wept.", result.content[0].text)
