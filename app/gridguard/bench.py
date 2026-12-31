"""Seeded latency and memory bench.

The bench builds the synthetic stream, runs it through the gate,
and reports wall time, throughput, peak resident memory, and a
checksum of the decisions. Targets: 20000 orders inside 5 seconds
with peak RSS under 128 MB, identical checksum for a fixed seed.
"""

import resource
import time

from .serialization import checksum
from .synthetic import bench_config, build_orders


def run_bench(records, seed, process_orders):
    """Run the bench through an injected process_orders callable."""
    if not isinstance(records, int) or isinstance(records, bool) \
            or records <= 0:
        raise ValueError("records must be a positive integer")
    orders = build_orders(records, seed)
    started = time.perf_counter()
    result = process_orders(orders, bench_config())
    elapsed = time.perf_counter() - started
    peak_kb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return {
        "records": records,
        "seed": seed,
        "accepted": result["summary"]["accepted"],
        "rejected": result["summary"]["rejected"],
        "seconds": round(elapsed, 6),
        "records_per_second": round(records / elapsed, 2) if elapsed else 0.0,
        "peak_rss_mb": round(peak_kb / 1024, 3),
        "checksum": checksum(result["decisions"]),
    }
