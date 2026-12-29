# Relay — Mini CDN & Reverse Proxy from Scratch

A CDN edge node built from raw TCP sockets in pure Python — no web
framework, no cache library, no load-balancer library. Relay sits between
users and origin servers and does what a real edge node does at small
scale: caches popular pages in memory, spreads load across origins,
detects dead origins by itself, blocks abusive traffic, and shows all of
it live on a dashboard.

```
Browser ──► Relay :8080 ──► Origin-9000
                │       ──► Origin-9001
                │       ──► Origin-9002
                └── /dashboard  (live metrics, served by Relay itself)
```

## Why

When 2,000 students open the same results page, the origin should not
build that page 2,000 times. The first request is a cache **MISS** and
goes to an origin; the next 1,999 are **HITs** served from Relay's
memory. Relay also survives origin failure: kill an origin and traffic
reroutes automatically — users never see an error.

## Features

| Feature | How it works |
|---|---|
| Raw socket HTTP server | Parses the HTTP request line by hand; no framework |
| LRU cache from scratch | Hash map + doubly linked list, O(1) get/put, evicts least-recently-used |
| TTL expiry | Entries expire after 10s so stale pages are refetched; expirations counted separately from evictions |
| Reverse proxy | Relay is a server to the browser and a client to the origin; `X-Relay-Cache: HIT/MISS` and `X-Relay-Origin` headers on every response |
| Load balancing | Round-robin across 3 origins with failover to the next origin on connection failure |
| Health checks | Background thread pings each origin's `/health` every 2s; dead origins leave rotation and rejoin on recovery |
| Rate limiting | Per-IP token bucket (20 tokens, refill 2/sec); excess traffic gets `429` + `Retry-After` |
| Concurrency | One thread per request; cache and counters protected by locks (race-condition safe) |
| Live dashboard | `/dashboard` polls `/api/stats` every second: hit ratio, origin health lights, cache contents, recent requests with latency, demo buttons |
| Benchmarks | `benchmark.py` measures latency and throughput, cached vs uncached |

## Benchmarks

Measured on localhost (Windows laptop, Python, rate limiting disabled
via `RELAY_RATE_LIMIT=off` so the token bucket doesn't block the test):

**Latency — 100 sequential requests each**

| Path | Median | p95 |
|---|---|---|
| Direct to origin | 5.16 ms | 27.01 ms |
| Through Relay (MISS) | 17.15 ms | 41.62 ms |
| Through Relay (HIT) | **4.62 ms** | 27.33 ms |

Cache HIT is **3.7× faster than MISS** (100/100 hits confirmed).

**Throughput — 300 requests, 20 concurrent clients**

| Workload | Throughput |
|---|---|
| Cached page (all HIT) | **785.9 req/sec** |
| Unique pages (all MISS) | 385.8 req/sec |

Cached throughput is **2.0× uncached**, with 300/300 requests OK in both.

> Honest note: on localhost the origin does almost no work, so these
> ratios *understate* the real win. Against a real origin doing database
> work, a HIT saves that entire cost, not just a network hop.

## Run it

You need Python 3 and 4 terminals:

```powershell
py origin.py 9000
py origin.py 9001
py origin.py 9002
py server.py
```

Then open:

- `http://127.0.0.1:8080/dashboard` — live dashboard
- `http://127.0.0.1:8080/anything` — proxied page (watch `X-Relay-Cache`)

Tests and tools:

```powershell
py cache_test.py    # LRU eviction + TTL expiry checks
py burst_test.py    # 30 rapid requests -> {200: 20, 429: 10}
$env:RELAY_RATE_LIMIT = "off"; py server.py   # for benchmarking
py benchmark.py
```

## 60-second demo

1. Open `/dashboard`. Click **Send test request** a few times — first
   MISS (amber), then HITs (green), hit ratio climbing.
2. Click **Burst 30 requests** — exactly 10 get rate-limited (429),
   blocked in under a millisecond at the door.
3. Kill an origin terminal (Ctrl+C). Within 2 seconds its dashboard
   card flips red **DOWN** and traffic keeps flowing through the other
   two. Restart it and it rejoins automatically.

## Design decisions

- **Hash map + doubly linked list for LRU** — the classic O(1) design:
  the map finds a node instantly, the list keeps recency order, sentinel
  head/tail nodes remove edge cases.
- **Only GET 200 responses are cached** — caching errors or POST results
  would serve wrong data to everyone.
- **Dashboard traffic is not counted** — `/dashboard` and `/api/stats`
  are served by Relay itself and bypass cache, rate limiting and
  metrics, so polling never pollutes the numbers it displays.
- **Health checks + failover together** — failover handles the request
  that discovers a death; health checks stop later requests from trying
  the dead origin at all.
- **Token bucket over fixed window** — allows short bursts (real users)
  while capping sustained abuse, with smooth refill instead of a hard
  per-minute reset.

## Limitations (known, deliberate)

- HTTP/1.1 only, no TLS, no keep-alive connection reuse
- Cache is in-memory and single-node; a restart starts cold
- Thread-per-request instead of async I/O — fine at this scale, would
  not survive 100k concurrent connections
- Rate limiting is per-IP only; no distributed/global limits

## Files

| File | Role |
|---|---|
| `server.py` | Relay itself: proxy, load balancing, health checks, rate limiting, metrics |
| `cache.py` | From-scratch LRU cache with TTL |
| `origin.py` | Demo origin server (port from CLI arg, `/health`, `/slow`) |
| `dashboard.py` | Live dashboard page |
| `cache_test.py` | Cache eviction + expiry tests |
| `burst_test.py` | Rate-limit proof (30 rapid requests) |
| `benchmark.py` | Latency + throughput benchmark |

Built checkpoint by checkpoint — see the pull requests for the build
history: raw sockets → routing → proxy → LRU cache → TTL → load
balancing → concurrency → health checks + rate limiting → dashboard →
benchmarks.