import socket
import threading
import time

from cache import LRUCache

HOST = "127.0.0.1"
PORT = 8080

# Relay now has three origin servers to spread load across.
ORIGINS = [
    ("127.0.0.1", 9000),
    ("127.0.0.1", 9001),
    ("127.0.0.1", 9002),
]

CACHE_TTL_SECONDS = 10
cache = LRUCache(capacity=128, default_ttl=CACHE_TTL_SECONDS)

# Round-robin pointer: which origin gets the next request.
next_origin_index = 0
origin_index_lock = threading.Lock()

# Health state: port -> True/False, updated by a background
# thread that pings every origin's /health endpoint.
origin_health = {port: True for _, port in ORIGINS}
health_lock = threading.Lock()
HEALTH_CHECK_INTERVAL = 2  # seconds

# Rate limiting: token bucket per client IP.
# Each IP gets a bucket of 20 tokens, refilling 2 per second.
# Every request spends 1 token; empty bucket -> 429.
RATE_LIMIT_CAPACITY = 20
RATE_LIMIT_REFILL_PER_SECOND = 2
rate_buckets = {}  # ip -> [tokens, last_refill_time]
rate_lock = threading.Lock()


def allow_request(client_ip):
    now = time.monotonic()
    with rate_lock:
        tokens, last = rate_buckets.get(client_ip, [RATE_LIMIT_CAPACITY, now])
        tokens = min(RATE_LIMIT_CAPACITY, tokens + (now - last) * RATE_LIMIT_REFILL_PER_SECOND)
        if tokens >= 1:
            rate_buckets[client_ip] = [tokens - 1, now]
            return True
        rate_buckets[client_ip] = [tokens, now]
        return False


def too_many_requests():
    body = "<h1>429 Too Many Requests</h1><p>Slow down. Relay is rate limiting you.</p>"
    return (
        "HTTP/1.1 429 Too Many Requests\r\n"
        "Content-Type: text/html; charset=utf-8\r\n"
        f"Content-Length: {len(body.encode('utf-8'))}\r\n"
        "Retry-After: 1\r\n"
        "Connection: close\r\n"
        "\r\n"
        f"{body}"
    ).encode("utf-8")


def check_origin_health(origin):
    try:
        response = try_origin(origin, b"GET /health HTTP/1.1\r\nHost: relay\r\nConnection: close\r\n\r\n")
        return response.startswith(b"HTTP/1.1 200")
    except OSError:
        return False


def health_checker():
    while True:
        for origin in ORIGINS:
            healthy = check_origin_health(origin)
            with health_lock:
                was_healthy = origin_health[origin[1]]
                origin_health[origin[1]] = healthy
            if healthy and not was_healthy:
                print(f"[health] origin {origin[1]} is UP", flush=True)
            elif not healthy and was_healthy:
                print(f"[health] origin {origin[1]} is DOWN, removing from rotation", flush=True)
        time.sleep(HEALTH_CHECK_INTERVAL)


def parse_request(request_text):
    lines = request_text.splitlines()
    if not lines:
        return None, None
    parts = lines[0].split()
    if len(parts) < 2:
        return None, None
    return parts[0], parts[1].split("?", 1)[0]


def bad_gateway():
    body = "<h1>502 Bad Gateway</h1><p>Relay could not reach any origin server.</p>"
    return (
        "HTTP/1.1 502 Bad Gateway\r\n"
        "Content-Type: text/html; charset=utf-8\r\n"
        f"Content-Length: {len(body.encode('utf-8'))}\r\n"
        "Connection: close\r\n"
        "\r\n"
        f"{body}"
    ).encode("utf-8")


def add_header(response, name, value):
    head, separator, body = response.partition(b"\r\n\r\n")
    if not separator:
        return response
    return head + f"\r\n{name}: {value}".encode("utf-8") + separator + body


def try_origin(origin, request_bytes):
    with socket.create_connection(origin, timeout=5) as conn:
        conn.sendall(request_bytes)
        chunks = []
        while True:
            chunk = conn.recv(4096)
            if not chunk:
                break
            chunks.append(chunk)
        return b"".join(chunks)


def forward_to_origin(request_bytes):
    """Round-robin across origins, with failover.

    Start at the next origin in rotation. If it is down,
    try the following origins in order. Only if every
    origin fails do we give up and return None (-> 502).
    Returns (response_bytes, origin_port) or (None, None).
    """
    global next_origin_index
    # Lock while reading/updating the shared counter, so two
    # threads cannot both grab the same "next" origin.
    with origin_index_lock:
        start = next_origin_index
        next_origin_index = (next_origin_index + 1) % len(ORIGINS)

    for offset in range(len(ORIGINS)):
        origin = ORIGINS[(start + offset) % len(ORIGINS)]
        with health_lock:
            healthy = origin_health[origin[1]]
        if not healthy:
            continue  # health checker already knows it is down
        try:
            response = try_origin(origin, request_bytes)
        except OSError:
            print(f"  origin {origin[1]} unreachable, trying next...", flush=True)
            continue
        return response, origin[1]
    return None, None


def handle(request):
    method, path = parse_request(request.decode("utf-8", errors="replace"))

    if method == "GET" and path is not None:
        cached = cache.get(path)
        if cached is not None:
            print(f"GET {path} -> CACHE HIT {cache.stats()}", flush=True)
            return add_header(cached, "X-Relay-Cache", "HIT")

    response, origin_port = forward_to_origin(request)
    if response is None:
        print(f"{method} {path} -> 502 Bad Gateway (all origins down)", flush=True)
        return bad_gateway()

    response = add_header(response, "X-Relay-Origin", str(origin_port))

    if method == "GET" and path is not None and response.startswith(b"HTTP/1.1 200"):
        cache.put(path, response)
        print(f"GET {path} -> CACHE MISS via origin {origin_port}, stored {cache.stats()}", flush=True)
        return add_header(response, "X-Relay-Cache", "MISS")

    print(f"{method} {path} -> forwarded via origin {origin_port}, not cached", flush=True)
    return response


def handle_client(client, client_ip):
    with client:
        request = client.recv(4096)
        if not request:
            return
        if not allow_request(client_ip):
            print(f"{client_ip} -> 429 Too Many Requests (rate limited)", flush=True)
            client.sendall(too_many_requests())
            return
        client.sendall(handle(request))


def main():
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind((HOST, PORT))
    server.listen(128)
    server.settimeout(1.0)
    print(f"Relay proxy listening on http://{HOST}:{PORT}", flush=True)
    print(f"Origins: {[port for _, port in ORIGINS]} (round-robin + failover)", flush=True)
    print(f"Cache TTL: {CACHE_TTL_SECONDS} seconds", flush=True)
    print("Press Ctrl+C to stop.", flush=True)
    threading.Thread(target=health_checker, daemon=True).start()

    try:
        while True:
            try:
                client, address = server.accept()
            except socket.timeout:
                continue
            # Each user gets their own thread, so one slow
            # request no longer blocks everyone behind it.
            thread = threading.Thread(target=handle_client, args=(client, address[0]), daemon=True)
            thread.start()
    except KeyboardInterrupt:
        print("\nStopping Relay proxy.", flush=True)
    finally:
        server.close()


if __name__ == "__main__":
    main()