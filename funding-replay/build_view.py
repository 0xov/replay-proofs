"""Embed both weeks and the local file reader in one portable web page."""
from pathlib import Path
import base64
import hashlib
import html
import re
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
# Keep the saved row intact so the reader can compare the displayed rate with the API value.
data["raw"] = {}
for window, series in data["incident"].items():
    for ticker, sample in series.items():
        path = root / "incident" / f"{window}-{ticker}-24.json"
        rows = json.loads(path.read_bytes())["historicalFunding"]
        by_height = {int(r["effectiveAtHeight"]): r for r in rows}
        for hour in sample["hours"]:
            for event in hour["records"]:
                row = by_height[event["height"]]
                if row["effectiveAt"] != event["at"] or row["ticker"] != ticker:
                    raise ValueError("Unexpected timestamp or market")
                data["raw"][f'{ticker}/{event["height"]}'] = row
source = (root/"view.template.html").read_text()
for tag, value in (("DATA", json.dumps(data, separators=(",", ":")).replace("<", r"\u003c")),
                   ("INSPECT", (root/"inspect.js").read_text()),
                   ("OBSERVATIONS", (root/"observations.js").read_text()),
                   ("DESK", (root/"desk.css").read_text()),
                   ("UTIL_CSS", (root/"utilities.css").read_text()),
                   ("UTIL_JS", (root/"utilities.js").read_text()),
                   ("PERPS", (root/"perps.css").read_text()),
                   ("TOOLS", (root/"perps-tools.css").read_text()),
                   ("TERMINAL", (root/"terminal.js").read_text()),
                   ("NOTICES", html.escape((root/"ui"/"LICENSES.txt").read_text())),
                   ("LAB", (root/"lab.js").read_text())):
    token = "@@" + tag + "@@"
    if source.count(token) != 1:
        raise ValueError(token)
    source = source.replace(token, value)
# Keep the standalone artifact offline, including type and third-party notices.
def asset(match):
    path = root / "ui" / match[1]
    mime = {".woff2": "font/woff2", ".svg": "image/svg+xml"}[path.suffix]
    return f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode("ascii")


source = re.sub(r"@@UI:([a-z0-9-]+\.(?:woff2|svg))@@", asset, source)
if "@@UI:" in source:
    raise ValueError("Unresolved asset")
(root/"index.html").write_bytes(source.encode("utf-8"))
