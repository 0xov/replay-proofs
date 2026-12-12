"""Refresh the browser's self-contained data block after running benchmark.py."""
from pathlib import Path
import hashlib
import json

root = Path(__file__).resolve().parent
source = (root / "evidence.json").read_bytes()
report = json.loads(source)
assert report["schema"] == 2
data = dict(sha256=hashlib.sha256(source).hexdigest(),
            rows={m: obj["rows"] for m, obj in report["markets"].items()})
encoded = json.dumps(data, separators=(",", ":")).replace("<", r"\u003c")
target = root / "index.html"
start = '<script type="application/json" id="data">'
prefix, rest = target.read_text().split(start)
_, suffix = rest.split('</script>', 1)
target.write_text(prefix + start + encoded + '</script>' + suffix)
