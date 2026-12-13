"""Embed both weeks and the local file reader in one portable web page."""
from pathlib import Path
import hashlib
import json

root = Path(__file__).resolve().parent
reference = (root / "evidence.json").read_bytes()
holdout = (root / "holdout.json").read_bytes()
report = json.loads(reference)
study = json.loads(holdout)
if report["schema"] != 2 or study["schema"] != 3:
    raise ValueError("Unsupported source data")
data = dict(incident=json.loads((root/"incident.json").read_bytes()),
            depth=json.loads((root/"depth.json").read_bytes()),
            recovery=json.loads((root/"restart.json").read_bytes()),
            sha256=hashlib.sha256(reference).hexdigest(),
            holdoutSha=hashlib.sha256(holdout).hexdigest(),
            rows={m: obj["rows"] for m, obj in report["markets"].items()},
            prior={m: obj["rows"] for m, obj in study["windows"]["holdout"]["markets"].items()},
            example=json.loads((root/"funding.json").read_bytes()))
source = (root/"view.template.html").read_text()
for tag, value in (("DATA", json.dumps(data, separators=(",", ":")).replace("<", r"\u003c")),
                   ("INSPECT", (root/"inspect.js").read_text()),
                   ("OBSERVATIONS", (root/"observations.js").read_text()),
                   ("LAB", (root/"lab.js").read_text())):
    token = "@@" + tag + "@@"
    if source.count(token) != 1:
        raise ValueError(token)
    source = source.replace(token, value)
(root/"index.html").write_bytes(source.encode("utf-8"))
