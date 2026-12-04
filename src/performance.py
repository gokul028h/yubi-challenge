"""Repeated end-to-end verifier/storage benchmarks; excludes speech and delivery."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
import math
import os
from pathlib import Path
import platform
import random
import statistics
import tempfile
import time
from .audit import Monitor
from .store import connect, ingest


def worker(path, start, count, batch, seed):
    from bench import workload
    monitor = Monitor()
    rng = random.Random(seed)
    db = connect(path, timeout=30)
    durations = []
    tick = time.perf_counter()
    for first in range(start, start+count, batch):
        if count >= 100000 and (first-start) % 100000 == 0:
            print(json.dumps({'stress_completed_calls': first-start, 'elapsed_seconds': time.perf_counter()-tick}), flush=True)
        began = time.perf_counter()
        with db:
            ingest(db, monitor, (workload(rng, i) for i in range(first, min(start+count, first+batch))))
        durations.append(time.perf_counter()-began)
    db.close()
    return {'seconds': time.perf_counter()-tick, 'batch_seconds': durations}


def trial(count, batch, writers, seed):
    with tempfile.TemporaryDirectory() as tmp:
        path = str(Path(tmp)/'bench.sqlite')
        db = connect(path)
        db.close()
        tick = time.perf_counter()
        if writers == 1:
            output = [worker(path, 0, count, batch, seed)]
        else:
            with ProcessPoolExecutor(max_workers=writers) as pool:
                futures = []
                for i in range(writers):
                    first, last = count*i//writers, count*(i+1)//writers
                    futures.append(pool.submit(worker, path, first, last-first, batch, seed+i))
                output = [future.result() for future in futures]
        seconds = time.perf_counter()-tick
        db = connect(path)
        assert db.execute('SELECT COUNT(*) FROM audits').fetchone()[0] == count
        assert db.execute('SELECT COUNT(*) FROM attempts').fetchone()[0] == count
        assert db.execute('SELECT COUNT(*) FROM outbox').fetchone()[0] == count
        db.close()
        batches = sorted(t for row in output for t in row['batch_seconds'])
        disk = sum(p.stat().st_size for p in Path(tmp).glob('bench.sqlite*'))
        return {'seconds': seconds, 'calls_per_second': count/seconds,
                'batch_p95_ms': batches[math.ceil(.95*len(batches))-1]*1000,
                'batch_p99_ms': batches[math.ceil(.99*len(batches))-1]*1000,
                'database_bytes': disk}


def interval(values):
    mean = statistics.mean(values)
    if len(values) < 2:
        return [mean, mean]
    # Student t for common run counts; normal approximation only above 30 df.
    df = len(values)-1
    critical = {1:12.706,2:4.303,3:3.182,4:2.776,5:2.571,6:2.447,7:2.365,8:2.306,9:2.262}.get(df, 2.262 if df < 30 else 1.96)
    margin = critical*statistics.stdev(values)/math.sqrt(len(values))
    return [max(0,mean-margin), mean+margin]


def burst_trial(count=10000):
    from bench import workload
    rng = random.Random(122)
    queue = [workload(rng, i) for i in range(count)]
    with tempfile.TemporaryDirectory() as tmp:
        db = connect(Path(tmp)/'burst.sqlite')
        monitor = Monitor()
        completed = []
        tick = time.perf_counter()
        for first in range(0,count,100):
            with db:
                ingest(db,monitor,queue[first:first+100])
            completed.extend([time.perf_counter()-tick] * len(queue[first:first+100]))
        assert db.execute('SELECT COUNT(*) FROM attempts').fetchone()[0] == count
        db.close()
        return {'calls': count, 'batch': 100, 'seconds_to_drain': completed[-1],
                'p95_commit_delay_ms': completed[math.ceil(.95*count)-1]*1000,
                'p99_commit_delay_ms': completed[math.ceil(.99*count)-1]*1000,
                'scope': 'pre-generated in-memory burst, all arrivals at time zero; excludes generation, network and notification delivery'}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--calls', type=int, default=1000)
    parser.add_argument('--repeats', type=int, default=5)
    parser.add_argument('--batches', default='1,10,100,1000')
    parser.add_argument('--writers', default='1,2,4')
    parser.add_argument('--stress-calls', type=int, default=0)
    parser.add_argument('--output', default='performance.json')
    args = parser.parse_args()
    batches, writers = [int(v) for v in args.batches.split(',')], [int(v) for v in args.writers.split(',')]
    if args.calls < 1 or args.repeats < 2 or min(batches+writers) < 1 or args.stress_calls < 0:
        parser.error('positive calls/batches/writers, >=2 repeats and nonnegative stress calls required')
    configurations = [(b,1) for b in batches] + [(100,w) for w in writers if w != 1]
    results = []
    for batch, writer_count in configurations:
        runs = [trial(args.calls,batch,writer_count,41+i) for i in range(args.repeats)]
        rates = [run['calls_per_second'] for run in runs]
        row = {'calls': args.calls, 'batch': batch, 'writers': writer_count,
               'runs': runs, 'mean_calls_per_second': statistics.mean(rates), 'ci95': interval(rates)}
        results.append(row)
        print(json.dumps({'completed': {'batch': batch, 'writers': writer_count},
                          'mean_calls_per_second': row['mean_calls_per_second']}), flush=True)
    result = {'environment': {'platform': platform.platform(), 'python': platform.python_version(),
                              'machine': platform.machine(), 'logical_cpus': os.cpu_count(),
                              'processor': platform.processor(),
                              'cgroup_memory_limit': Path('/sys/fs/cgroup/memory.max').read_text().strip() if Path('/sys/fs/cgroup/memory.max').exists() else 'not available'},
              'scope': 'generation, JSON encoding/parsing, monitor, evidence/attempt/outbox storage and commits; excludes transcript extraction and output delivery; multiwriter includes process startup',
              'method': 'fresh temporary database per run; seeds 41 onward; 95% Student-t interval over run throughput; no warmup; single-host measurements',
              'configurations': results}
    result['burst'] = burst_trial()
    if args.stress_calls:
        print(json.dumps({'starting_sustained_replay_calls': args.stress_calls}), flush=True)
        result['sustained_replay'] = {'calls': args.stress_calls, 'batch': 1000,
                                      'measurement': trial(args.stress_calls,1000,1,91)}
    Path(args.output).write_text(json.dumps(result,indent=2), encoding='utf8')
    # Standalone SVG curve; labels and intervals are generated from measured data.
    points = [row for row in results if row['writers'] == 1]
    maximum = max(row['ci95'][1] for row in points)
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="760" height="400" viewBox="0 0 760 400"><rect width="760" height="400" fill="white"/><g font-family="sans-serif" fill="#172638"><text x="35" y="28" font-size="20">Verifier/storage throughput by batch size (95% CI)</text><text x="35" y="55">Single writer; calls/sec; fresh database per run</text>']
    for i,row in enumerate(points):
        x = 100+i*550/max(1,len(points)-1)
        y = 330-row['mean_calls_per_second']/maximum*240
        high, low = [330-v/maximum*240 for v in row['ci95']]
        svg.append(f'<path d="M{x},{high} V{low}" stroke="#2865ba" stroke-width="3"/><circle cx="{x}" cy="{y}" r="5" fill="#2865ba"/><text x="{x-25}" y="{y-12}">{row["mean_calls_per_second"]:.0f}</text><text x="{x-20}" y="360">{row["batch"]}</text>')
    svg.append('<text x="295" y="390">Batch size (categorical spacing)</text></g></svg>')
    Path(args.output).with_suffix('.svg').write_text(''.join(svg), encoding='utf8')


if __name__ == '__main__':
    main()
