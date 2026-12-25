"""Transactional event-time processing for replayable machine telemetry."""
import argparse
import hashlib
import itertools
import math
import platform
import random
import sqlite3
import tempfile
import time
from pathlib import Path


def connect(path):
    db = sqlite3.connect(path)
    db.executescript("""
        PRAGMA journal_mode=WAL;
        PRAGMA synchronous=FULL;
        CREATE TABLE IF NOT EXISTS events(
            id INTEGER PRIMARY KEY, machine INTEGER, ts INTEGER,
            temp REAL, late INTEGER);
        CREATE TABLE IF NOT EXISTS clocks(machine INTEGER PRIMARY KEY, high INTEGER);
        CREATE TABLE IF NOT EXISTS windows(
            machine INTEGER, start INTEGER, samples INTEGER, total REAL,
            spikes INTEGER, PRIMARY KEY(machine,start));
    """)
    return db


def ingest(db, rows):
    """Single writer. Acknowledge only after the whole batch commits."""
    with db:
        for key, machine, ts, temp in rows:
            if min(key, machine, ts) < 0 or not math.isfinite(temp):
                raise ValueError("invalid event")
            previous = db.execute(
                "SELECT machine,ts,temp FROM events WHERE id=?", (key,)
            ).fetchone()
            if previous:
                if previous != (machine, ts, temp):
                    raise ValueError("event ID reused with different payload")
                continue
            clock = db.execute(
                "SELECT high FROM clocks WHERE machine=?", (machine,)
            ).fetchone()
            late = int(bool(clock and ts < clock[0] - 5))
            db.execute("INSERT INTO events VALUES(?,?,?,?,?)",
                       (key, machine, ts, temp, late))
            if late:
                continue
            db.execute("""
                INSERT INTO clocks VALUES(?,?)
                ON CONFLICT(machine) DO UPDATE SET high=max(high,excluded.high)
            """, (machine, ts))
            db.execute("""
                INSERT INTO windows VALUES(?,?,1,?,?)
                ON CONFLICT(machine,start) DO UPDATE SET
                    samples=samples+1, total=total+excluded.total,
                    spikes=spikes+excluded.spikes
            """, (machine, ts // 60 * 60, temp, int(temp > 80)))


def stream(n):
    rng = random.Random(7)
    for i in range(n):
        ts, machine = divmod(i, 8)
        lag = 12 if i % 53 == 0 else rng.randrange(4)
        row = (i, machine, max(0, ts - lag),
               round(rng.gauss(65, 3) + 22 * (i % 97 == 0), 2))
        yield row
        if i % 31 == 0:
            yield row


def digest(db):
    h = hashlib.sha256()
    for row in db.execute("SELECT * FROM windows ORDER BY machine,start"):
        h.update(repr(row).encode())
    return h.hexdigest()


def demo(path, n):
    db = connect(path)
    print(platform.platform(), platform.python_version(), sqlite3.sqlite_version)
    for label in ("first", "replay"):
        source = stream(n)
        sent = 0
        start = time.perf_counter()
        while batch := list(itertools.islice(source, 256)):
            ingest(db, batch)
            sent += len(batch)
        elapsed = time.perf_counter() - start
        unique, late = db.execute("SELECT count(*),sum(late) FROM events").fetchone()
        windows, kept, spikes = db.execute(
            "SELECT count(*),sum(samples),sum(spikes) FROM windows"
        ).fetchone()
        print(f"{label} deliveries={sent} seconds={elapsed:.4f} rate={sent/elapsed:.0f}/s")
        print(f"{unique=} {late=} {kept=} {windows=} {spikes=} digest={digest(db)}")
        if unique != n or kept + late != unique:
            raise RuntimeError("conservation check failed")
        if label == "first":
            expected = digest(db)
            db.close()
            db = connect(path)
        elif digest(db) != expected:
            raise RuntimeError("replay changed aggregates")
    print("Most spikes (machine, minute start, mean C, spike count)")
    for row in db.execute("""SELECT machine,start,round(total/samples,2),spikes
                           FROM windows ORDER BY spikes DESC,machine,start LIMIT 3"""):
        print(row)
    db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--events", type=int, default=50000)
    args = parser.parse_args()
    if args.events < 1:
        parser.error("positive count required")
    with tempfile.TemporaryDirectory() as folder:
        demo(Path(folder) / "demo.db", args.events)
