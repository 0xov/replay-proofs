# Recover a delayed observation without repeating an alert

What happens if a consumer records an alert and the producer stops before it records the acknowledgment? This offline example forces that interruption in a separate Python process. A plain append produces **15 records for 14 alerts**. A consumer with a durable event key records **14 distinct alerts**, matching the complete-data control in both identity and value.

## Reproduce the result

Run from a writable copy of this directory with Python 3.9+ and its standard SQLite module (SQLite 3.24+). No service, package installation, RPC request or credentials are required.

```sh
python3 -B restart_demo.py
python3 -B -m unittest -v test_restart
```

The first command starts six sequential worker processes, reopens both databases after each exit, compares the generated report byte for byte with [restart.json](restart.json) and removes its temporary databases. Use `python3 -B restart_demo.py --keep local-run --out local-report.json` to retain a run in new paths. The tests independently reconstruct all expected alert IDs and values from the [original benchmark](evidence.json).

## Two distinct failure modes

**Missing input.** The 168 hourly BTC-USD observations are real [public Indexer records](fixtures/manifest.json). The interruption is simulated. We withhold 10 December 2026 at 11:00 UTC. Comparing 10:00 directly with 12:00 yields just +0.00125 bp. Both underlying moves, +0.13375 and −0.13250 bp, meet the illustrative absolute threshold of 0.10 bp. A naive comparison flags 12 changes over the incomplete week. The interval check also reports 12 at first, explicitly holds back two pairs, then recovers both from the late row.

**Repeated delivery.** The producer stores accepted observations and alert rows together in `source.sqlite`. A pending alert is an existing outbox row awaiting acknowledgment. The replay sends each delivery to two tables in a separately committed `consumer.sqlite`. One simply appends. The other uses a primary key containing the rule version, market, ending UTC hour and threshold. A repeated key with a different value stops the transaction. The producer acknowledges only after the consumer commits.

| Worker | Process exit | Source rows | Valid pairs | Pending alerts | Appended | Keyed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Withhold one row, deliver unaffected alerts | 71 | 167 | 165 | 0 | 12 | 12 |
| Reopen and reread the partial input in reverse | 0 | 167 | 165 | 0 | 12 | 12 |
| Stop inside the producer transaction before commit | 72 | 167 | 165 | 0 | 12 | 12 |
| Commit the backfill, stop after the first consumer commit | 73 | 168 | 167 | 2 | 13 | 13 |
| Redeliver both pending alerts, then acknowledge | 0 | 168 | 167 | 0 | 15 | 14 |
| Reread all rows, then reject one conflicting row | 0 | 168 | 167 | 0 | 15 | 14 |

Exits 71, 72 and 73 deliberately call `os._exit` without normal interpreter cleanup. After exit 73, one pending message has reached the consumer and one has yet to be sent. The first is delivered twice. The final worker preserves the original observation and records the conflicting row's hour and digest in `rejected`.

To inspect a retained run, execute these queries against `local-run/consumer.sqlite` with a SQLite client.

```sql
SELECT event_id, COUNT(*) AS attempts
FROM naive_effects GROUP BY event_id HAVING COUNT(*) > 1;

SELECT event_id, delta_bp FROM effects
WHERE event_id LIKE '%2026-12-10T11:00:00Z%';
```

The repeated event is `funding-v1/BTC-USD/2026-12-10T11:00:00Z/abs-ge-0.10bp`. Its recorded change is +0.13375 bp. The report hashes logical records in deterministic order so different runs can be compared without relying on SQLite file layout.

## Limits

These results cover one pinned fixture, a single writer at a time and local SQLite transactions. Delivery can repeat. The keyed table demonstrates an idempotent local effect. There is no exactly-once delivery guarantee for external services. Forward collection, actual feed-delay measurement, integration with an independent consumer and power-loss testing remain separate work.
