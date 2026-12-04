"""Decode durable retry receipts to stdout; pipe into run.py - after recovery.

The source spool is never deleted or rewritten. Downstream receipts are
at-least-once. Oversized-prefix records cannot reconstruct the full source.
"""
import argparse
import hashlib
import json
import sys
from .store import MAX_LINE_BYTES


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('spool')
    args = parser.parse_args()
    with open(args.spool, 'rb') as stream:
        while True:
            line = stream.readline(MAX_LINE_BYTES * 2 + 4096)
            if not line:
                break
            if not line.endswith(b'\n'):
                raise ValueError('truncated or oversized spool receipt')
            item = json.loads(line)
            if item['oversized_prefix']:
                raise ValueError('oversized input needs replay from the original source')
            raw = bytes.fromhex(item['raw_hex'])
            if len(raw) > MAX_LINE_BYTES or hashlib.sha256(raw).hexdigest() != item['sha256']:
                raise ValueError('retry receipt integrity mismatch')
            sys.stdout.buffer.write(raw.rstrip(b'\n') + b'\n')
            sys.stdout.buffer.flush()


if __name__ == '__main__':
    main()
