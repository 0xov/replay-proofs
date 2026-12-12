"""Offline consistency checks for fictional review exports. No participant inference."""
import argparse
import json
from pathlib import Path
import sys

from recheck import recheck
from verify import unique

FORMAT = "fixture-ledger-blind-review-v1"
QUESTION = "Which scheduled match is missing from the forecast record, if any?"
CLUBS = ("Beacon Cove", "Raven Moor", "Cascade Hill", "Bay Alder", "Cobalt Glen",
         "Canyon Peak", "Harvest Bay", "White Cedar", "Fox Valley", "Birch Downs",
         "Eagle Point", "Frost Ridge")
MAX_TRIAL = 16384
MAX_REPLAY = 131072


class Invalid(ValueError):
    """Fixed error codes only. Do not echo filenames or uploaded content."""


def check(ok, reason):
    if not ok:
        raise Invalid(reason)


def shape(obj, keys):
    check(type(obj) is dict and set(obj) == set(keys.split()), "UNEXPECTED_FIELDS")


def reject_number(_):
    raise Invalid("NON_INTEGER_NUMBER")


def score(raw):
    """Recreate the omitted slot from ordered pairs, ignoring the claimed answer key."""
    check(isinstance(raw, bytes) and len(raw) <= MAX_TRIAL, "INVALID_SIZE")
    try:
        obj = json.loads(raw.decode("utf-8"), object_pairs_hook=unique,
                         parse_float=reject_number, parse_constant=reject_number)
    except (ValueError, RecursionError) as exc:
        raise Invalid("INVALID_JSON") from exc
    shape(obj, "format fictional task firstAnswer expectedAnswer correct elapsedMs")
    check(obj["format"] == FORMAT and obj["fictional"] is True, "UNKNOWN_FORMAT")
    task = obj["task"]
    shape(task, "question schedule record")
    check(task["question"] == QUESTION, "QUESTION_MISMATCH")
    games, record = task["schedule"], task["record"]
    check(type(games) is list and len(games) in (4, 5), "SCHEDULE_SIZE")
    check(type(record) is list and len(games) - len(record) in (0, 1), "RECORD_SIZE")
    slots, teams = {}, set()
    for code, game in zip("ABCDE", games):
        shape(game, "code home away")
        check(game["code"] == code, "INVALID_SLOT")
        pair = game["home"], game["away"]
        for name in pair:
            check(type(name) is str and name in CLUBS and name not in teams, "INVALID_TEAM")
            teams.add(name)
        slots[pair] = code
    present = set()
    for row in record:
        shape(row, "home away homeWinPercent")
        pair = row["home"], row["away"]
        check(all(type(x) is str for x in pair) and pair in slots and pair not in present,
              "INVALID_RECORD_PAIR")
        pct = row["homeWinPercent"]
        check(type(pct) is int and pct in range(20, 81, 5), "INVALID_PERCENT")
        present.add(pair)
    missing = slots.keys() - present
    expected = slots[next(iter(missing))] if missing else "COMPLETE"
    answer = obj["firstAnswer"]
    check(answer == "COMPLETE" or answer in slots.values(), "INVALID_FIRST_ANSWER")
    check(obj["expectedAnswer"] == expected, "FALSE_ANSWER_KEY")
    check(obj["correct"] is (expected == answer), "FALSE_OUTCOME")
    check(type(obj["elapsedMs"]) is int and 0 <= obj["elapsedMs"] <= 2**53-1, "BAD_ELAPSED")
    # One exposure per set of pairings. Presentation, orientation, odds, answers,
    # missing rows and elapsed time cannot turn the same pairings into a new task.
    key = frozenset(frozenset(pair) for pair in slots)
    return key, expected, answer


def summarize(trials, replays=()):
    seen, checked = set(), set()
    complete = dict(records=0, correct_complete=0, false_alarm=0)
    omission = dict(records=0, exact_slot=0, wrong_slot=0, missed=0)
    for i, raw in enumerate(trials, 1):
        try:
            key, expected, answer = score(raw)
            check(key not in seen, "REPEATED_PAIRINGS")
        except Invalid as exc:
            raise Invalid(f"trial {i}: {exc}") from exc
        seen.add(key)
        if expected == "COMPLETE":
            complete["records"] += 1
            complete["correct_complete" if answer == expected else "false_alarm"] += 1
        else:
            omission["records"] += 1
            field = "exact_slot" if answer == expected else "missed" if answer == "COMPLETE" else "wrong_slot"
            omission[field] += 1
    for i, raw in enumerate(replays, 1):
        try:
            case, _, _ = recheck(raw)
        except (ValueError, OSError, KeyError, ArithmeticError, TypeError, RecursionError) as exc:
            raise Invalid(f"replay {i}: INCONSISTENT_EXPORT") from exc
        check(case not in checked, f"replay {i}: REPEATED_EXAMPLE")
        checked.add(case)
    check(seen or checked, "EMPTY_BATCH")
    return {
        "scope": "Local record consistency only. First answers are self-reported.",
        "blind_review": {"complete": complete, "omission": omission},
        "replay_reference_checks": {"distinct_examples": len(checked),
                                    "both_score_snapshots_reproduced": "PASS" in checked},
        "verified_participants": None, "observed_reader_completions": None,
        "pilot_outcome": None,
    }


def inputs(files, limit):
    for name in files:
        if name == "-":
            yield sys.stdin.buffer.read(limit + 1)
        else:
            path = Path(name)
            check(path.is_file(), "NOT_A_REGULAR_FILE")
            with path.open("rb") as src:
                yield src.read(limit + 1)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("trials", nargs="*", help="Blind review JSON exports, or - for stdin")
    parser.add_argument("--replays", nargs="+", default=[], help="Optional score replay records")
    args = parser.parse_args()
    try:
        check((args.trials + args.replays).count("-") <= 1, "REPEATED_STDIN")
        report = summarize(inputs(args.trials, MAX_TRIAL), inputs(args.replays, MAX_REPLAY))
    except Invalid as exc:
        print("BATCH REJECTED:", exc, file=sys.stderr)
        return 1
    except OSError:
        print("BATCH REJECTED: UNREADABLE_INPUT", file=sys.stderr)
        return 1
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
