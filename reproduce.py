"""Run both demos offline in disposable copies. Python 3.9+ and Node.js 22.13+."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent
PY = (sys.executable, "-B")
# Discover additional tests, but fail if a shipped suite is missing.
SUITES = {
    "funding-replay": ("benchmark check_window incident depth watch holdout recheck restart sdk_overlap", "inspect"),
    "fixture-ledger": ("devnet pilot recheck verify window", "audit batch chain devnet_signed signed"),
}


def run(folder, *command):
    result = subprocess.run(command, cwd=folder, capture_output=True, encoding="utf-8",
                            env=dict(os.environ, PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1"))
    if result.returncode:
        raise ValueError(f"{folder.name} / {' '.join(command[1:])} failed\n"
                         + (result.stdout + result.stderr).strip())
    return result.stdout, result.stderr


def tests(folder, node):
    required = {f"test_{name}.{ext}" for ext, names in zip(("py", "js"), SUITES[folder.name])
                for name in names.split()}
    missing = required - {p.name for p in folder.glob("test*") if p.is_file()}
    if missing:
        raise ValueError("Missing tests: " + ", ".join(sorted(missing)))
    _, py = run(folder, *PY, "-m", "unittest", "discover", "-q")
    files = sorted(p.name for p in folder.glob("test*.js"))
    js, _ = run(folder, node, "--test", "--test-reporter=tap", *files)
    python_count = re.search(r"Ran (\d+) tests? ", py)
    counts = dict(re.findall(r"^# (tests|pass) (\d+)$", js, re.M))
    if not python_count or int(python_count[1]) == 0 or py.strip().splitlines()[-1] != "OK":
        raise ValueError(f"Incomplete Python suite in {folder.name}\n{py}")
    if not int(counts.get("tests", 0)) or counts.get("pass") != counts["tests"]:
        raise ValueError(f"Incomplete Node suite in {folder.name}\n{js}")
    print(f"  Tests passed    {python_count[1]} Python, {counts['tests']} Node")


def rebuild(folder):
    page = folder / "index.html"
    saved = page.read_bytes()
    page.unlink()  # Disposable copy. Never accept a build that writes nothing.
    run(folder, *PY, "build_view.py")
    if page.read_bytes() != saved:
        raise ValueError(f"{folder.name}/index.html differs from its rebuild")
    print("  Web page        index.html matches its rebuild byte for byte")


def funding(folder, node):
    print("\nFunding Replay", flush=True)
    output, _ = run(folder, *PY, "replay.py")
    if output != (folder / "expected.txt").read_text(encoding="utf-8"):
        raise ValueError("24-hour replay differs from expected.txt")
    # Each command recomputes and byte-compares its own checked-in JSON report.
    for script in ("benchmark.py", "holdout.py", "restart_demo.py"):
        run(folder, *PY, script)
    incident, _ = run(folder, *PY, "incident.py")
    print("  Historical      " + incident.splitlines()[0])
    run(folder, *PY, "depth.py", "--check")
    print("  Order book      Local depth metrics checked against saved levels")
    study = json.loads((folder / "holdout.json").read_bytes())
    restart = json.loads((folder / "restart.json").read_bytes())["summary"]
    totals = [window["totals"] for window in study["windows"].values()]
    trials = [t for window in totals for t in window["bursts"].values()]
    count = sum(t["omissions"] for t in trials)
    restored = sum(t["backfills"] for t in trials)
    print(f"  Normal weeks    {sum(t['slots'] for t in totals):,} hourly slots, "
          f"{sum(t['gaps'] for t in totals)} source gaps")
    print(f"  Simulations     {restored:,}/{count:,} backfills restored the reference pairs")
    print(f"  SQLite restart  {restart['crashes']} forced exits, {restart['attempts']} deliveries, "
          f"{restart['uniqueEffects']} distinct local effects, {restart['pending']} pending")
    print("  Scope           Historical event times, controlled omissions and local retries")
    tests(folder, node)
    rebuild(folder)


def ledger(folder, node):
    print("\nFixture Ledger", flush=True)
    run(folder, *PY, "verify.py")
    results, _ = run(folder, *PY, "-c",
                     "import json, recheck\n"
                     "print(json.dumps([recheck.reproduce(c)['report'] for c in recheck.CASES]))")
    reports = json.loads(results)
    released = [r for r in reports if r["scores"] is not None]
    if len(released) != 1 or released[0]["verdict"] != "PASS":
        raise ValueError("Unexpected score release")
    for sample in ("signed.json", "devnet.json"):
        run(folder, node, "signed.js", sample, "manifest.json")
    result, _ = run(folder, *PY, "window.py")
    if json.loads(result) != json.loads((folder / "window.json").read_bytes()):
        raise ValueError("Saved RPC summary differs")
    print(f"  Simulations     {len(reports)} cases, scores withheld in {len(reports)-1}")
    print("  Mean Brier loss " + " -> ".join(f"{v['mean']:.3f}" for v in released[0]["scores"])
          + " after a synthetic result correction")
    print("  Signatures      Offline test message and saved Devnet message verified")
    print("  Scope           No live finality check or participant results")
    tests(folder, node)
    rebuild(folder)


def snapshot(work):
    # Copy source, fixtures and expected outputs only. Leave any local runs behind.
    for directory in SUITES:
        source = ROOT / directory
        target = work / directory
        target.mkdir()
        for path in source.iterdir():
            if path.suffix in {".py", ".js", ".json", ".txt", ".html", ".css"} and path.is_file():
                shutil.copyfile(path, target / path.name)
    for directory in ("funding-replay/incident", "funding-replay/fixtures", "funding-replay/holdout", "funding-replay/ui"):
        shutil.copytree(ROOT / directory, work / directory, copy_function=shutil.copyfile)


def main():
    if sys.version_info < (3, 9):
        raise ValueError("Python 3.9 or newer is required")
    node = shutil.which("node")
    if not node:
        raise ValueError("Node.js 22.13 or newer is required on PATH")
    with TemporaryDirectory(prefix="replay-proofs-") as tmp:
        work = Path(tmp)
        version = run(work, node, "--version")[0].strip()
        if tuple(map(int, version.lstrip("v").split(".")[:2])) < (22, 13):
            raise ValueError(f"Node.js 22.13 or newer is required. Found {version}")
        print(f"Offline verification | Python {sys.version.split()[0]} | Node.js {version}")
        snapshot(work)
        funding(work / "funding-replay", node)
        ledger(work / "fixture-ledger", node)
    print("\nPASS  Both offline reproductions matched.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError) as error:
        sys.exit(f"FAIL  {error}")
