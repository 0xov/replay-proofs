"""Offline only. Address pages are synthetic and the saved message is public."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import unittest
from unittest.mock import patch

import window as w
from verify import read

MEMO = read("pins.json")["memo"]


def row(n=0, slot=w.SLOT, **changes):
    # Synthetic cursors are valid 64-byte Base58 strings. No other public record is used.
    sig = w.SIGNATURE if n == 0 else "1" * 62 + w.dev.BASE58[n // 58 + 5] + w.dev.BASE58[n % 58]
    return {"signature": sig, "slot": slot, "blockTime": w.BLOCK_TIME, "err": None,
            "memo": None if n else "[83] " + MEMO, "confirmationStatus": "finalized", **changes}


class Window(unittest.TestCase):
    def collect(self, pages, first=0, tip=w.HIGH, pin=w.SLOT):
        self.calls = []
        self.pages = iter(pages)

        def history(method, cursor=None):
            self.calls.append((method, cursor))
            return first if method == "getFirstAvailableBlock" else next(self.pages)

        with patch.object(w.dev, "verify_public", return_value=(pin, w.BLOCK_TIME, 0, MEMO)) as verify, \
             patch.object(w.dev, "rpc", return_value=tip) as rpc, patch.object(w, "history_rpc", history):
            report = w.observe(MEMO)
        verify.assert_called_once_with(w.SIGNATURE, w.PUBLISHER)
        rpc.assert_called_once_with("getSlot", [{"commitment": "finalized"}])
        return report

    def test_default_verifies_real_signed_message_and_reproduces_saved_counts_without_network(self):
        out, err = StringIO(), StringIO()
        with patch.object(w.dev, "HTTPSConnection") as devnet, patch.object(w, "HTTPSConnection") as rpc, \
             redirect_stdout(out), redirect_stderr(err):
            self.assertEqual(w.main([]), 0)
        devnet.assert_not_called()
        rpc.assert_not_called()
        self.assertEqual(out.getvalue(), (w.HERE / "window.json").read_text(encoding="utf8"))
        self.assertIn("SAVED COUNTS ONLY", err.getvalue())
        self.assertIn("uniqueness unproven", err.getvalue())

    def test_bad_signature_cannot_start_optional_reads(self):
        with patch.object(w.subprocess, "run") as proc, patch.object(w, "observe") as remote, \
             redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            proc.return_value.returncode = 0
            proc.return_value.stdout = '{"ok":false}'
            self.assertEqual(w.main(["--live"]), 2)
        remote.assert_not_called()

    def test_inclusive_slots_and_memo_hints_do_not_identify_signers(self):
        r = self.collect([[row(1, w.HIGH + 1), row(2, w.HIGH, memo=MEMO), row(),
                           row(3, w.LOW, memo="anything"), row(4, w.LOW, err="failure", memo=MEMO),
                           row(5, w.LOW - 1)]], tip=w.HIGH + 1)
        self.assertEqual((r["rows_read"], r["in_window"], r["successful_in_window"]), (6, 4, 3))
        self.assertEqual((r["memo_fields_in_window"], r["forecast_v1_hints"], r["pinned_matches"]), (3, 2, 1))
        self.assertEqual(w.stop_reason(r), "older slot reached")
        self.assertTrue(all(type(x) is int for x in r.values()))
        self.assertNotIn(row(2)["signature"], json.dumps(r))

    def test_same_slot_pagination_is_bounded_even_when_an_older_slot_is_not_seen(self):
        pages = [[row(i + p * w.PAGE_SIZE) for i in range(w.PAGE_SIZE)] for p in range(w.MAX_PAGES)]
        r = self.collect(pages)
        self.assertEqual(r["rows_read"], 96)
        self.assertEqual(w.stop_reason(r), "page budget exhausted")
        self.assertEqual(self.calls, [("getFirstAvailableBlock", None), ("getSignaturesForAddress", None),
                                     ("getSignaturesForAddress", pages[0][-1]["signature"]),
                                     ("getSignaturesForAddress", pages[1][-1]["signature"])])

    def test_full_page_ending_on_lower_edge_requires_another_page(self):
        page = [row()] + [row(i, w.LOW) for i in range(1, w.PAGE_SIZE)]
        r = self.collect([page, []])
        self.assertEqual(r["pages_read"], 2)
        self.assertEqual(w.stop_reason(r), "short page")

    def test_unavailable_or_inconsistent_bounds_stop_before_pages(self):
        for options in ({"first": w.LOW + 1}, {"first": True}, {"tip": w.HIGH - 1}, {"pin": w.SLOT + 1}):
            with self.subTest(options=options), self.assertRaises(w.dev.Unavailable):
                self.collect([], **options)

    def test_missing_or_inconsistent_pinned_result_fails_closed(self):
        for page in ([], [row(1)], [row(slot=w.SLOT + 1)], [row(err="failed")], [row(memo=None)],
                     [row(blockTime=None)], [row(confirmationStatus="confirmed")], [row(memo=MEMO + "!")]):
            with self.subTest(page=page), self.assertRaises(w.dev.Unavailable):
                self.collect([page])

    def test_duplicate_unordered_or_malformed_pages_fail_closed(self):
        for page in ([row(), row()], [row(), row(1, w.HIGH)], [row(), row(1, slot=True)],
                     [row(), row(1, err=False)], [row(), row(1, signature="bad")],
                     [row(i) for i in range(33)], {}, None):
            with self.subTest(page=page), self.assertRaises(w.dev.Unavailable):
                self.collect([page])

    def test_aggregate_rejects_private_fields_and_contradictions(self):
        saved = read("window.json")
        for changes in ({"other": 0}, {"in_window": False}, {"pinned_matches": 0},
                        {"first_slot": 1}, {"pages_read": 4}, {"rows_read": 0},
                        {"forecast_v1_hints": 20}, {"rows_read": 3}, {"oldest_slot": w.HIGH}):
            with self.subTest(changes=changes), self.assertRaises(w.dev.Unavailable):
                w.validate({**saved, **changes})

    def test_a_consistent_fabricated_count_cannot_be_detected_from_aggregate_alone(self):
        saved = read("window.json")
        for key in ("rows_read", "in_window", "successful_in_window"):
            saved[key] += 1
        self.assertEqual(w.validate(saved), saved)

    def test_fixed_public_endpoint_and_request_shape(self):
        with patch.object(w, "HTTPSConnection") as https:
            conn = https.return_value
            response = conn.getresponse.return_value
            response.status = 200
            response.read.return_value = b'{"jsonrpc":"2.0","id":1,"result":[]}'
            self.assertEqual(w.history_rpc("getSignaturesForAddress", w.SIGNATURE), [])
            https.assert_called_once_with("api.devnet.solana.com", timeout=10)
            method, path, data, headers = conn.request.call_args.args
            self.assertEqual((method, path, headers), ("POST", "/", {"Content-Type": "application/json"}))
            self.assertEqual(json.loads(data)["params"], [w.PUBLISHER, {
                "before": w.SIGNATURE, "commitment": "finalized", "minContextSlot": w.HIGH, "limit": 32}])
            response.read.assert_called_once_with(w.dev.LIMIT + 1)
            conn.close.assert_called_once()

    def test_unsupported_actions_and_invalid_cursor_stay_offline(self):
        with patch.object(w, "HTTPSConnection") as https:
            with self.assertRaises(ValueError):
                w.history_rpc("unknown")
            with self.assertRaises(w.dev.Unavailable):
                w.history_rpc("getSignaturesForAddress", "invalid")
            https.assert_not_called()

    def test_rpc_errors_never_supply_history(self):
        with patch.object(w, "HTTPSConnection") as https:
            response = https.return_value.getresponse.return_value
            response.status = 200
            for body in (b'{"jsonrpc":"2.0","id":1,"result":[],"error":{}}',
                         b'{"jsonrpc":"2.0","id":1,"id":1,"result":[]}', b'{}', b'x' * (w.dev.LIMIT + 1)):
                response.read.return_value = body
                with self.assertRaises(w.dev.Unavailable):
                    w.history_rpc("getFirstAvailableBlock")


if __name__ == "__main__":
    unittest.main()
