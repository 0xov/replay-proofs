"""Offline regression checks for the optional public SDK reader."""
import asyncio
import json
from pathlib import Path
import unittest

import sdk_overlap as sdk


class SavedPages:
    def __init__(self):
        self.calls = []

    async def get_perpetual_market_historical_funding(self, *, market, limit, **kwargs):
        data = sdk.load_rows(market, sdk.read_fixture("manifest.json", sdk.MANIFEST_SHA))[::-1]
        self.calls.append((market, limit, kwargs))
        if limit == 100 and kwargs == {"effective_before_or_at": sdk.UNTIL}:
            return {"historicalFunding": data[:100]}
        if limit == 69 and kwargs == {"effective_before_or_at_height": int(data[99]["effectiveAtHeight"])}:
            return {"historicalFunding": data[99:]}
        raise AssertionError("Unexpected SDK query")


class OverlapTest(unittest.TestCase):
    def setUp(self):
        self.rows = sdk.load_rows("BTC-USD", sdk.read_fixture("manifest.json", sdk.MANIFEST_SHA))
        self.a, self.b = self.rows[::-1][:100], self.rows[::-1][99:]

    def test_query_contract(self):
        client = SavedPages()
        result = asyncio.run(sdk.run(client))
        self.assertEqual(len(client.calls), 6)
        self.assertEqual(sum(m["distinct"] for m in result["markets"]), 504)
        self.assertEqual(sum(m["pairs"] for m in result["markets"]), 501)
        self.assertEqual(result, json.loads(Path(__file__).with_name("sdk-proof.json").read_bytes()))

    def test_conflicting_boundary(self):
        self.b[0] = dict(self.b[0], rate="0.1234567")
        with self.assertRaisesRegex(AssertionError, "boundary"):
            sdk.compare("BTC-USD", self.a, self.b, self.rows)

    def test_truncated_history(self):
        with self.assertRaisesRegex(AssertionError, "lengths"):
            sdk.compare("BTC-USD", self.a, self.b[:-1], self.rows)

    def test_reversed_page(self):
        self.a[2], self.a[3] = self.a[3], self.a[2]
        with self.assertRaisesRegex(AssertionError, "ordering"):
            sdk.compare("BTC-USD", self.a, self.b, self.rows)

    def test_later_revision(self):
        self.b[-1] = dict(self.b[-1], price="4.125")
        with self.assertRaisesRegex(AssertionError, "differ"):
            sdk.compare("BTC-USD", self.a, self.b, self.rows)
