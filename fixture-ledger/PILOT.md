# Fixture Ledger | Reader pilot protocol

**Proposed study. No reader outcomes are reported here.**

> Target at least 20 distinct testers completing a replay and 10 testers identifying a planted omission

These are two separate counts. The same person may contribute once to each. A correct answer on a complete record does not count toward the omission target.

## What a local check can establish

Open the local `index.html` and choose **Blind review**. The browser creates a fictional schedule and a shuffled forecast list. The first selection ends the round. **Download trial** is optional. A volunteer can check an export on their own device with Python 3.9+ and the standard library.

```sh
python3 -B pilot.py ~/Downloads/fixture-ledger-blind-review.json
python3 -B pilot.py trial-a.json trial-b.json --replays fixture-ledger-pass.json
python3 -B -m unittest -q test_pilot
```

Use local paths to existing files. The second command illustrates a batch. Supply blind trials first, then optional replay records. Use `-` for one JSON document on standard input. A consistent batch prints aggregate JSON and exits 0. An invalid file, incompatible schema or duplicate rejects the whole batch with exit 1 and no partial counts. Review the reported input position locally. Never discard a valid incorrect answer to improve a result.

- **Blind task.** The checker validates the v1 format, the four or five ordered slot codes, the fixed fictional team pool, distinct teams, the probability grid and zero or one omission. It recomputes the missing home/away pairing, checks the claimed key and outcome against the recorded first answer and rejects unexpected fields. A complete record yields either a correct rejection of omission or a false alarm. An omitted match yields an exact slot, a wrong slot or a missed omission. Elapsed time is checked for format only.
- **Replay reference.** The optional replay input uses `recheck.py` to reconstruct a known scenario. Only a matching PASS record reproduces both score snapshots. Identical replay exports from multiple browsers are expected. Check one reference per scenario. A reference file cannot establish a reader completed the exercise.
- **Duplicates.** Within one invocation only, the checker rejects repeated sets of fictional matchups, even if reordered, reversed or given different answers, times, percentages or missing slots. This conservative check can flag a chance repeat. It never identifies a device or a person. Repeated scenario names also fail. No fingerprints, timing data, filenames, per-answer logs or identifiers are stored by the utility.
- **Limits.** An edited answer with an inconsistent success claim fails. A coordinated rewrite of an entire coherent trial can pass. Anyone can start another round. The output deliberately leaves verified participants, observed reader completions and pilot outcome null. A technically valid file cannot establish consent, first exposure, independence, demand or learning.

## Consent and setup

Use one supervised session with two non-overlapping groups of adult volunteers, for example independent readers and people who regularly review sports data. Invite at least 10 in each group, with a fixed recruitment window and capacity decided in advance. Ten per group is a planning choice. A random draw may produce fewer than ten omissions or fewer than ten successes. Report that shortfall. Do not keep drawing until a favorable result appears.

Explain the purpose, the fictional data, the voluntary nature of the activity and what the facilitator can observe. Ask for consent before starting. People may stop without penalty. Explain when anonymous tallies can no longer be withdrawn. Do not ask for accounts, wallet addresses, emails, screen recordings or personal details. Work offline from a local copy, avoid live RPC checks, and keep downloads on the volunteer's own device. There is no requirement to share files, enable analytics or enroll in another activity.

A facilitator observes each volunteer once. Use separate seating areas or sequential supervised groups with no crossover. Give each person one unnumbered token, redeemed once at the end of the session. The token carries no identity. If independent participation or group separation cannot be established, report observed attempts only and leave the distinct-person target unverified.

## Two tasks, one first attempt per person

1. **Replay.** Ask the reader to examine the original and corrected results on the complete record, then independently report both mean losses and which match changed. Count completion only if the facilitator observes both views and receives 0.245, 0.145 and M4 without coaching. Accept equivalent numeric precision. A page view, file download or verifier PASS alone earns no completion.
2. **Blind review.** Before revealing a key, ask the reader to select the unmatched schedule slot or indicate the record is complete. Use only the first choice on the first generated round. The facilitator checks the actual pairings, records whether an omission was present and classifies that first choice. Only naming the exact omitted slot counts. Never redraw a complete example or turn a practice retry into a first response.

Use the same instructions in both groups. Counterbalance task order by alternating which exercise comes first at each seat. Start directly in the assigned view. Avoid showing other answers or giving substantive hints. Allow accessibility assistance that does not supply answers. Screen off the scoring key from readers until their tasks end.

## Separate moderator tally

Keep only totals per group, never a row per person. Record withdrawals before aggregation and remove their contributions. Exclude staff, developers, automated runs, prior exposure to the exercise, repeated attempts and ineligible or unconsented sessions. Report technical failures, interruptions and unassisted non-completion separately from wrong answers. Count every eligible start in the corresponding completion denominator. An unanswered known omission is not a successful detection.

| Facilitator measure | Group A | Group B | Combined |
| --- | --- | --- | --- |
| Distinct consenting eligible readers observed | — | — | — |
| Replay starts / independently completed replays | — | — | — |
| Blind starts / recorded first answers | — | — | — |
| Omission tasks / exact slots / wrong slots / missed / unanswered | — | — | — |
| Complete tasks / correct complete / false alarms / unanswered | — | — | — |
| Technical failures / task interruptions / excluded repeats | — | — | — |

Report replay completions divided by eligible replay starts, exact slots divided by all known omission tasks and false alarms divided by complete tasks with a recorded answer. Show each numerator and denominator. Mark an empty denominator unavailable. Only the independently supervised, distinct-reader tally can be compared to the 20 and 10 targets. Do not sum the success columns into a headcount. Suppress any subgroup breakdown that could identify a volunteer. This is a usability exercise. It does not measure demand, skill improvement or forecast quality.
