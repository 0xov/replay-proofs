"""Offline reproducibility check, Python 3.9+ and standard library only."""
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def unique(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "duplicate JSON key")
    return obj


def read(name):
    return json.loads((HERE / name).read_text(encoding="utf8"), object_pairs_hook=unique)


def digest(obj):
    payload = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                         allow_nan=False).encode("ascii")
    return hashlib.sha256(payload).hexdigest()


def memo(manifest):
    return "forecast:v1:sha256:" + digest(manifest)


def checkpoints(manifest, events):
    # Freeze the forecast and each result revision separately.
    root = head = memo(manifest)
    revisions = []
    for event in events:
        head = digest([head, event])
        revisions.append(head)
    return {"memo": root, "result_revisions": revisions}


def audit(manifest, events, pins):
    require(memo(manifest) == pins["memo"], "forecast commitment mismatch")
    require(manifest["version"] == 1 and manifest["rule"] == "brier-home-win-permille-v1",
            "unsupported scoring rule")
    fixtures = manifest["fixtures"]
    p = {f["id"]: f["home_win"] for f in fixtures}
    require(p and len(p) == len(fixtures), "empty or duplicate fixture")
    require(all(type(v) is int and 0 <= v <= 1000 for v in p.values()), "bad probability")
    state, last, snapshots = {}, {}, []
    for n, e in enumerate(events, 1):
        key, score = e["id"], e["score"]
        require(key in p, "unknown fixture")
        require(len(score) == 2 and all(type(x) is int and x >= 0 for x in score), "bad score")
        if key in state:
            require(len(state) == len(p) and set(e) == {"id", "score", "replaces", "reason"}
                    and type(e["replaces"]) is int and e["replaces"] == last[key]
                    and isinstance(e["reason"], str) and e["reason"].strip()
                    and score != state[key], "invalid correction or duplicate result")
        else:
            require(set(e) == {"id", "score"}, "unexpected replacement")
        state[key], last[key] = score, n
        if len(state) == len(p):
            # Integer squared errors avoid early rounding. A draw is not a home win.
            loss = sum((p[k] - 1000 * (a > b)) ** 2 for k, (a, b) in state.items())
            snapshots.append((n, loss / (1_000_000 * len(p))))
    require(set(state) == set(p), "missing result")
    require(checkpoints(manifest, events) == pins, "result history mismatch")
    return len(state), snapshots


if __name__ == "__main__":
    try:
        m, events, pins = map(read, ("manifest.json", "events.json", "pins.json"))
        covered, snapshots = audit(m, events, pins)
    except (KeyError, TypeError, ValueError, OSError) as exc:
        raise SystemExit(f"REJECTED: {exc}")
    print("SYNTHETIC | OFFLINE | No on-chain timestamp")
    print("Proposed memo:", pins["memo"])
    print("Coverage: %d/%d" % (covered, len(m["fixtures"])))
    for n, score in snapshots:
        label = "initial" if n == len(m["fixtures"]) else "corrected " + events[n-1]["id"]
        print(f"Event {n} ({label}) | mean Brier loss {score:.6f}")
    print("PASS: manifest and result history match the supplied local checkpoints.")
