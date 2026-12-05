#!/usr/bin/env python
"""Bounded load test for TBC MAX API.

This is a development/staging smoke load generator, not a production capacity
claim. Run against an approved test environment with realistic data volumes.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import statistics
import sys
import time

import httpx


def _percentile(values: list[float], pct: float) -> float:
    ordered = sorted(values)
    if not ordered:
        return 0.0
    k = (len(ordered) - 1) * pct
    floor = int(k)
    ceil = min(floor + 1, len(ordered) - 1)
    if floor == ceil:
        return ordered[floor]
    return ordered[floor] + (ordered[ceil] - ordered[floor]) * (k - floor)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", required=True, help="Endpoint to GET, e.g. http://127.0.0.1:8000/api/v1/health")
    parser.add_argument("--requests", type=int, default=100)
    parser.add_argument("--concurrency", type=int, default=10)
    parser.add_argument("--timeout", type=float, default=10.0)
    args = parser.parse_args()
    if args.requests < 1 or args.concurrency < 1:
        parser.error("--requests and --concurrency must be positive")
    if args.concurrency > args.requests:
        parser.error("--concurrency cannot exceed --requests")

    def one() -> tuple[int, float, str | None]:
        start = time.perf_counter()
        try:
            with httpx.Client(timeout=args.timeout, follow_redirects=False) as client:
                resp = client.get(args.url)
            return resp.status_code, (time.perf_counter() - start) * 1000, None
        except Exception as exc:  # noqa: BLE001 - record network failures honestly
            return 0, (time.perf_counter() - start) * 1000, str(exc)

    started = time.perf_counter()
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.concurrency) as pool:
        results = list(pool.map(lambda _: one(), range(args.requests)))
    elapsed = time.perf_counter() - started
    latencies = [r[1] for r in results]
    errors = [r for r in results if r[0] == 0 or r[0] >= 500]
    status_counts: dict[str, int] = {}
    for status, _, _ in results:
        status_counts[str(status)] = status_counts.get(str(status), 0) + 1
    report = {
        "url": args.url,
        "requests": args.requests,
        "concurrency": args.concurrency,
        "elapsed_seconds": round(elapsed, 3),
        "throughput_rps": round(args.requests / elapsed, 2) if elapsed else 0,
        "latency_ms": {"min": round(min(latencies), 2), "p50": round(statistics.median(latencies), 2),
                       "p95": round(_percentile(latencies, 0.95), 2), "p99": round(_percentile(latencies, 0.99), 2),
                       "max": round(max(latencies), 2)},
        "status_counts": status_counts,
        "error_rate": round(len(errors) / len(results), 4),
        "sample_failures": [r[2] for r in errors[:5]],
        "note": "Development/staging smoke result only; not a production capacity certification.",
    }
    print(json.dumps(report, indent=2))
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())
