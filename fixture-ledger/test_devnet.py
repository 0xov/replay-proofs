"""Every RPC response is synthetic. Running these tests never accesses Devnet."""
import unittest
from unittest.mock import patch

import verify_devnet as d
from verify import read


class Devnet(unittest.TestCase):
    def setUp(self):
        self.signature = "1" * 63 + "2"
        self.publisher = "1" * 31 + "3"
        item = read("receipts.json")[0]
        self.tx = item["getTransaction"]["result"]
        self.tx["version"] = "legacy"
        self.tx["transaction"]["signatures"] = [self.signature]
        self.msg = self.tx["transaction"]["message"]
        self.msg["accountKeys"][0]["pubkey"] = self.publisher
        self.msg["recentBlockhash"] = "1" * 31 + "4"
        self.statuses = item["getSignatureStatuses"]["result"]
        self.statuses["context"] = {"slot": 8125}
        self.status = self.statuses["value"][0]
        self.status["confirmations"] = None
        self.responses = {"getGenesisHash": d.GENESIS, "getTransaction": self.tx,
                          "getSignatureStatuses": self.statuses, "getSlot": 8126,
                          "getBlockTime": self.tx["blockTime"]}
        self.calls = []

    def fake(self, name, params):
        self.calls.append((name, params))
        return self.responses[name]

    def verify(self, cutoff=None):
        with patch.object(d, "rpc", self.fake):
            return d.verify_public(self.signature, self.publisher, cutoff)

    def rejected(self, code, cutoff=None):
        with self.assertRaisesRegex(ValueError, code):
            self.verify(cutoff)

    def uncertain(self, code):
        with self.assertRaisesRegex(d.Unavailable, code):
            self.verify()

    def test_profile_and_methods(self):
        self.assertEqual(self.verify(), (8123, 1901360700, 1901361600, read("pins.json")["memo"]))
        self.assertEqual(self.calls, [
            ("getGenesisHash", []),
            ("getTransaction", [self.signature, {"commitment": "finalized",
             "encoding": "jsonParsed", "maxSupportedTransactionVersion": 0}]),
            ("getSignatureStatuses", [[self.signature], {"searchTransactionHistory": True}]),
            ("getSlot", [{"commitment": "finalized"}]), ("getBlockTime", [8123])])

    def test_smoke_has_no_signature_queries(self):
        with patch.object(d, "rpc", self.fake):
            d.smoke()
        self.assertEqual([x[0] for x in self.calls], ["getGenesisHash", "getSlot", "getBlockTime"])

    def test_wrong_genesis_stops_before_lookup(self):
        self.responses["getGenesisHash"] = "other"
        self.rejected("WRONG_CLUSTER")
        self.assertEqual(len(self.calls), 1)

    def test_invalid_signature_stays_local(self):
        self.signature = "not base58"
        self.rejected("INVALID_PUBLIC_SIGNATURE")
        self.assertFalse(self.calls)

    def test_invalid_publisher_stays_local(self):
        self.publisher = "1" * 32
        self.rejected("INVALID_PUBLIC_PUBLISHER")
        self.assertFalse(self.calls)

    def test_utc_only(self):
        self.rejected("INVALID_UTC_CUTOFF", "2030-04-02T11:50:00")
        self.assertFalse(self.calls)

    def test_no_later_override(self):
        self.rejected("CUTOFF_MUST_NOT_RELAX_REFERENCE", "2030-04-02T12:01:00Z")
        self.assertFalse(self.calls)

    def test_strict_override(self):
        self.rejected("LATE", "2030-04-02T11:45:00Z")

    def test_earlier_deadline(self):
        self.assertEqual(self.verify("2030-04-02T11:45:01Z")[2], 1901360701)

    def test_missing_transaction(self):
        self.responses["getTransaction"] = None
        self.uncertain("MISSING_TRANSACTION")

    def test_no_versioned_transaction(self):
        self.tx["version"] = 0
        self.rejected("REQUIRE_EXPLICIT_LEGACY_VERSION")

    def test_reject_dummy_blockhash(self):
        self.msg["recentBlockhash"] = "1" * 32
        self.rejected("INVALID_RECENT_BLOCKHASH")

    def test_extra_instruction(self):
        self.msg["instructions"] *= 2
        self.rejected("AMBIGUOUS_MEMO")

    def test_unexpected_inner_instruction(self):
        self.tx["meta"]["innerInstructions"] = [{"index": 0}]
        self.rejected("UNEXPECTED_INNER_INSTRUCTION")

    def test_wrong_program(self):
        self.msg["instructions"][0]["programId"] = "other"
        self.rejected("WRONG_PROGRAM")

    def test_wrong_memo(self):
        self.msg["instructions"][0]["parsed"] = "forecast:v1:sha256:" + "0"*64
        self.rejected("WRONG_DIGEST")

    def test_wrong_publisher(self):
        self.msg["accountKeys"][0]["pubkey"] = "other"
        self.rejected("WRONG_SIGNER")

    def test_unsigned_account(self):
        self.msg["accountKeys"][0]["signer"] = False
        self.rejected("WRONG_SIGNER")

    def test_wrong_returned_signature(self):
        self.tx["transaction"]["signatures"] = ["other"]
        self.rejected("SIGNATURE_MISMATCH")

    def test_transaction_error(self):
        self.tx["meta"]["err"] = "failure"
        self.rejected("EXECUTION_FAILED")

    def test_status_error(self):
        self.status["err"] = "failure"
        self.rejected("EXECUTION_FAILED")

    def test_missing_history(self):
        self.statuses["value"] = [None]
        self.uncertain("MISSING_STATUS")

    def test_unfinalized(self):
        self.status["confirmationStatus"] = "confirmed"
        self.uncertain("NOT_FINALIZED")

    def test_mismatched_slots(self):
        self.status["slot"] += 1
        self.rejected("SLOT_MISMATCH")

    def test_stale_context(self):
        self.statuses["context"]["slot"] = 8100
        self.rejected("STALE_CONTEXT")

    def test_stale_tip(self):
        self.responses["getSlot"] = 8100
        self.uncertain("FINALIZED_TIP_BEHIND")

    def test_time_disagreement(self):
        self.responses["getBlockTime"] += 1
        self.rejected("INCONSISTENT_BLOCK_TIME")

    def test_missing_time(self):
        self.tx["blockTime"] = None
        self.uncertain("MISSING_TIME")

    def test_missing_time_corroboration(self):
        self.responses["getBlockTime"] = None
        self.uncertain("BLOCK_TIME_UNAVAILABLE")

    def test_non_allowlisted_methods_rejected_offline(self):
        with patch.object(d, "HTTPSConnection") as conn:
            with self.assertRaisesRegex(ValueError, "UNSUPPORTED_METHOD"):
                d.rpc("otherMethod", [])
            conn.assert_not_called()


if __name__ == "__main__":
    unittest.main()
