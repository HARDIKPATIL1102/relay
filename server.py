import socket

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
    with socket.create_connection(origin, timeout=2) as conn:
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
    start = next_origin_index
    next_origin_index = (next_origin_index + 1) % len(ORIGINS)

    for offset in range(len(ORIGINS)):
        origin = ORIGINS[(start + offset) % len(ORIGINS)]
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


def main():
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind((HOST, PORT))
    server.listen(5)
    server.settimeout(1.0)
    print(f"Relay proxy listening on http://{HOST}:{PORT}", flush=True)
    print(f"Origins: {[port for _, port in ORIGINS]} (round-robin + failover)", flush=True)
    print(f"Cache TTL: {CACHE_TTL_SECONDS} seconds", flush=True)
    print("Press Ctrl+C to stop.", flush=True)

    try:
        while True:
            try:
                client, address = server.accept()
            except socket.timeout:
                continue
            with client:
                request = client.recv(4096)
                if not request:
                    continue
                client.sendall(handle(request))
    except KeyboardInterrupt:
        print("\nStopping Relay proxy.", flush=True)
    finally:
        server.close()


if __name__ == "__main__":
    main()