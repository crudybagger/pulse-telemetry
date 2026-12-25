# Pulse • replayable industrial telemetry

**[Explore the eight machines](https://crudybagger.github.io/pulse-telemetry/)** · [Benchmark output](results.txt) · [Window data](docs/snapshot.json)

What happens if a sensor retries a delivery after a restart? Pulse records each event ID once and updates minute windows in the same SQLite transaction. Replaying all 51,613 deliveries added zero IDs and left all 840 windows unchanged.

In the browser, choose a machine, move the minute slider and select **Compare runs** to inspect both checksums. The viewer reads a recorded snapshot; the Python code below executes the replay.

## Quick start

Run from this directory using Python 3.10+ and SQLite 3.24+.

    python3 -m unittest -v
    python3 pulse.py
    python3 pulse.py --events 1000

No external packages required. To regenerate the viewer data and preview locally:

    python3 export.py
    python3 -m http.server 8000 --bind 127.0.0.1 --directory docs

Visit http://127.0.0.1:8000. For free hosting, publish `main` → `/docs` in GitHub Settings → Pages. The snapshot contains two run summaries and rows ordered as `[machine, minute start in seconds, sample count, mean °C, spike count]`.

## How it works

The demo creates a temporary database and removes it on exit. For persistent experiments call connect(path), ingest(connection, batch) and close the connection. Each tuple contains a globally unique nonnegative integer ID, machine number, integer event time in seconds and finite temperature in °C. The generator is trusted. This is a single-writer library without a network input.

    seeded source → pull up to 256 deliveries → SQLite WAL transaction
                                               ├─ existing ID → compare or abort
                                               ├─ events ledger → mark late
                                               └─ accepted → machine clock + minute window
                         pull next batch ← commit

Per-machine high-water marks prevent one fast machine from advancing another. A reading exactly five seconds behind is accepted. Older readings remain in events with late=1 and never change aggregates. A minute covers [start,start+60). Temperatures above 80 increment spikes. This illustrative threshold has no calibrated diagnostic meaning. The output includes partial windows.

The pull loop pauses while SQLite commits. This bounds the input buffer only. Ledger storage grows with unique IDs. Retaining those IDs makes duplicate retries safe. A conflicting payload aborts its batch. The crash test exits a child after yielding an uncommitted record, then verifies committed state before retrying. This covers process loss on local disk, not disk loss or distributed delivery guarantees.

## Recorded run

[Raw output](results.txt) records one Linux run on Python 3.12.14. Seed 7, eight machines, synchronous FULL, 51,613 deliveries in 4.5559 seconds including generation and commits. 1,613 duplicates were skipped. Of 50,000 unique readings, 942 arrived late and 49,058 formed 840 windows with 502 spikes. Reopening and replaying the same stream left the ordered-window SHA-256 unchanged. Timing excludes setup, queries and hashing. Replay mostly looks up IDs, so it is cheaper. Compare hashes within the same runtime.
