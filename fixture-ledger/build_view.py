"""Rebuild Fixture Ledger with the replay data and offline signature verifier."""
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent
SOURCES = ("manifest", "events", "pins", "schedule", "receipts")


def unique(pairs):
    mapping = dict(pairs)
    if len(mapping) != len(pairs):
        raise ValueError("Duplicate JSON key in demo input")
    return mapping


def read(name):
    return json.loads((ROOT / (name + ".json")).read_text(encoding="utf-8"), object_pairs_hook=unique)


def inline(data):
    return json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False).replace("<", r"\u003c")


def build():
    template = (ROOT / "view.template.html").read_text(encoding="utf-8")
    code = (ROOT / "signed.js").read_text(encoding="utf-8")
    code += "\n;\n" + (ROOT / "chain.js").read_text(encoding="utf-8")
    code += "\n;\n" + (ROOT / "batch.js").read_text(encoding="utf-8")
    code += "\n;\n" + (ROOT / "audit.js").read_text(encoding="utf-8")
    if re.search(r"</script", code, re.I):
        raise ValueError("Unexpected closing script tag")
    values = {
        "@@PAPER@@": (ROOT / "paper.css").read_text(encoding="utf-8"),
        "@@UTIL_CSS@@": (ROOT / "utilities.css").read_text(encoding="utf-8"),
        "@@UTIL_JS@@": (ROOT / "utilities.js").read_text(encoding="utf-8"),
        "@@WINDOW@@": inline(read("window")),
        "@@DATA@@": inline({name: read(name) for name in SOURCES}),
        "@@SIGNED_JSON@@": inline(read("devnet")),
        "@@SIGNED_JS@@": code,
    }
    for key, value in values.items():
        if template.count(key) != 1:
            raise ValueError("Unexpected template marker count for " + key)
        template = template.replace(key, value)
    return template


if __name__ == "__main__":
    (ROOT / "index.html").write_bytes(build().encode("utf-8"))
