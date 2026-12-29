"""Relay benchmark: latency and throughput, cached vs uncached.

Run with the 3 origins up and Relay started with rate limiting off,
otherwise the token bucket (correctly) blocks the benchmark itself:

    $env:RELAY_RATE_LIMIT = "off"; py server.py
    py benchmark.py
"""

import http.client
import statistics
import threading
import time

RELAY = ("127.0.0.1", 8080)
ORIGIN = ("127.0.0.1", 9000)


def fetch(host, path):
    """One GET request. Returns (status, cache_header, latency_ms)."""
    conn = http.client.HTTPConnection(host[0], host[1], timeout=10)
    start = time.perf_counter()
    conn.request("GET", path)
    response = conn.getresponse()
    response.read()
    latency_ms = (time.perf_counter() - start) * 1000
    cache_header = response.getheader("X-Relay-Cache")
    conn.close()
    return response.status, cache_header, latency_ms


def percentile(values, pct):
    ordered = sorted(values)
    index = min(len(ordered) - 1, int(len(ordered) * pct / 100))
    return ordered[index]


def report_latency(name, latencies):
    print(f"{name:<28} median {statistics.median(latencies):6.2f} ms   "
          f"p95 {percentile(latencies, 95):6.2f} ms   "
          f"mean {statistics.mean(latencies):6.2f} ms")
    return statistics.median(latencies)


def latency_test():
    print("== Latency (100 sequential requests each) ==")

    direct = [fetch(ORIGIN, "/bench-direct")[2] for _ in range(100)]
    direct_median = report_latency("Direct to origin", direct)

    miss = [fetch(RELAY, f"/bench-miss-{i}")[2] for i in range(100)]
    miss_median = report_latency("Through Relay (MISS)", miss)

    fetch(RELAY, "/bench-hit")  # warm the cache
    hit_results = [fetch(RELAY, "/bench-hit") for _ in range(100)]
    hits = sum(1 for _, header, _ in hit_results if header == "HIT")
    hit_median = report_latency("Through Relay (HIT)", [r[2] for r in hit_results])

    print(f"Cache hits confirmed: {hits}/100")
    if hit_median > 0:
        print(f"HIT is {miss_median / hit_median:.1f}x faster than MISS, "
              f"{direct_median / hit_median:.1f}x faster than direct")
    print()


def throughput_test(name, path_for, total=300, workers=20):
    """Fire `total` requests from `workers` threads, report requests/sec."""
    statuses = []
    lock = threading.Lock()

    def worker(start):
        for i in range(start, total, workers):
            status, _, _ = fetch(RELAY, path_for(i))
            with lock:
                statuses.append(status)

    threads = [threading.Thread(target=worker, args=(w,)) for w in range(workers)]
    start = time.perf_counter()
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    elapsed = time.perf_counter() - start

    ok = sum(1 for s in statuses if s == 200)
    print(f"{name:<28} {total / elapsed:7.1f} req/sec   "
          f"({ok}/{total} OK in {elapsed:.2f}s)")
    return total / elapsed


def main():
    print("Relay benchmark (localhost)\n")
    latency_test()

    print("== Throughput (300 requests, 20 concurrent clients) ==")
    fetch(RELAY, "/bench-popular")  # warm the cache
    cached_rps = throughput_test("Cached page (all HIT)", lambda i: "/bench-popular")
    uncached_rps = throughput_test("Unique pages (all MISS)", lambda i: f"/bench-unique-{i}")
    if uncached_rps > 0:
        print(f"Cached throughput is {cached_rps / uncached_rps:.1f}x uncached")


if __name__ == "__main__":
    main()