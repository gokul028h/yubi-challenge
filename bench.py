"""Time generation, wire encoding, policy checks and durable batch commits."""
import argparse
import json
import platform
import random
import statistics
import tempfile
import time
from pathlib import Path
from src.audit import Monitor
from src.store import connect, ingest


def workload(rng, index):
    options = ["verify", "invalidate_identity", "opt_in_recording", "revoke_recording",
               "stop_contact", "greeting", "disclose_balance", "request_payment", "start_recording"]
    turns = ["start"] + rng.choices(options, k=rng.randint(8, 28)) + ["end"]
    events = list(enumerate(turns))
    rng.shuffle(events)
    return json.dumps({"id": str(index), "events": events})


def run(count, batch):
    rng = random.Random(41)
    monitor = Monitor()
    with tempfile.TemporaryDirectory() as directory:
        db = connect(Path(directory) / "bench.sqlite")
        durations = []
        start = time.perf_counter()
        for first in range(0, count, batch):
            tick = time.perf_counter()
            with db:
                ingest(db, monitor, (workload(rng, i) for i in range(first, min(count, first+batch))))
            durations.append(1000 * (time.perf_counter()-tick))
        seconds = time.perf_counter()-start
        assert db.execute("SELECT COUNT(*) FROM audits").fetchone()[0] == count
        db.close()
    print(platform.platform(), platform.python_version(), platform.machine())
    print(f"{count} calls, batch {batch}, {seconds:.2f}s, {count/seconds:.1f} calls/s, "
          f"batch median {statistics.median(durations):.2f} ms, "
          f"p95 {sorted(durations)[(95*len(durations)+99)//100-1]:.2f} ms")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--calls", type=int, default=100000)
    parser.add_argument("--batch", type=int, default=100)
    args = parser.parse_args()
    if min(args.calls, args.batch) < 1:
        parser.error("calls and batch must be positive")
    run(args.calls, args.batch)

