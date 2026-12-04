import argparse
import json
import sys
from pathlib import Path
from src.audit import Monitor
from src.store import connect, ingest

ROOT = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("source", nargs="?", default=str(ROOT / "examples/calls.jsonl"))
    parser.add_argument("--db", default="audits.sqlite")
    args = parser.parse_args()
    db = connect(args.db)
    monitor = Monitor()
    stream = sys.stdin if args.source == "-" else open(args.source, encoding="utf8")
    try:
        for line in stream:
            with db:
                result, = ingest(db, monitor, [line])
            print(json.dumps(result), flush=True)
    finally:
        db.close()
        if stream is not sys.stdin:
            stream.close()


if __name__ == "__main__":
    main()

