"""CLI contract checks against an unmodified local dYdX Indexer response."""
import json
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parent


class WindowTests(unittest.TestCase):
    def cli(self, start="2026-12-05T11:00:00Z", hours=68, market="BTC-USD"):
        return subprocess.run(
            [sys.executable, "-B", str(ROOT / "check_window.py"),
             str(ROOT / "fixtures" / "BTC-USD.2.json"), "--market", market,
             "--start", start, "--hours", str(hours)],
            capture_output=True, text=True)

    def test_complete_offset_window(self):
        proc = self.cli(start="2026-12-05T20:00:00+09:00")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        result = json.loads(proc.stdout)
        self.assertEqual(result["missingCount"], 0)
        self.assertEqual(result["validComparisons"], 67)

    def test_extended_window_with_missing_hour(self):
        proc = self.cli(hours=69)
        self.assertEqual(proc.returncode, 1, proc.stderr)
        result = json.loads(proc.stdout)
        self.assertEqual(result["missingCount"], 1)
        self.assertEqual(result["missingHours"], ["2026-12-08T07:00:00Z"])
        self.assertEqual(result["validComparisons"], 67)
        self.assertEqual(result["withheldComparisons"], 1)

    def test_invalid_input(self):
        for kwargs in (dict(market="ETH-USD"), dict(hours=67), dict(hours=0),
                       dict(start="2026-12-05T11:01:00Z"),
                       dict(start="2026-12-05T11:00:00")):
            proc = self.cli(**kwargs)
            self.assertEqual(proc.returncode, 2)
            self.assertFalse(proc.stdout)
            self.assertIn("Invalid window:", proc.stderr)


if __name__ == "__main__":
    unittest.main()
