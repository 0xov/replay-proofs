"""Rebuild the self-contained offline replay from the five checked-in data files."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SOURCES = ("manifest", "events", "pins", "schedule", "receipts")


def unique(pairs):
    mapping = dict(pairs)
    if len(mapping) != len(pairs):
        raise ValueError("Duplicate JSON key in demo input")
    return mapping


def build():
    template = (ROOT / "view.template.html").read_text(encoding="utf-8")
    data = {name: json.loads((ROOT / (name + ".json")).read_text(encoding="utf-8"), object_pairs_hook=unique)
            for name in SOURCES}
    raw = json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False)
    assert template.count("@@DATA@@") == 1
    return template.replace("@@DATA@@", raw.replace("<", r"\u003c"))


if __name__ == "__main__":
    (ROOT / "index.html").write_bytes(build().encode("utf-8"))
