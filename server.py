import socket

HOST = "127.0.0.1"
PORT = 8080
ORIGIN_HOST = "127.0.0.1"
ORIGIN_PORT = 9000


def parse_request(request_text):
    lines = request_text.splitlines()
    if not lines:
        return None, None
    parts = lines[0].split()
    if len(parts) < 2:
        return None, None
    return parts[0], parts[1].split("?", 1)[0]


def bad_gateway():
    body = "<h1>502 Bad Gateway</h1><p>Relay could not reach the origin server.</p>"
    return (
        "HTTP/1.1 502 Bad Gateway\r\n"
        "Content-Type: text/html; charset=utf-8\r\n"
        f"Content-Length: {len(body.encode('utf-8'))}\r\n"
        "Connection: close\r\n"
        "\r\n"
        f"{body}"
    ).encode("utf-8")


def forward_to_origin(request_bytes):
    with socket.create_connection((ORIGIN_HOST, ORIGIN_PORT), timeout=5) as origin:
        origin.sendall(request_bytes)
        chunks = []
        while True:
            chunk = origin.recv(4096)
            if not chunk:
                break
            chunks.append(chunk)
        return b"".join(chunks)


def main():
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind((HOST, PORT))
    server.listen(5)
    server.settimeout(1.0)
    print(f"Relay proxy listening on http://{HOST}:{PORT}", flush=True)
    print(f"Forwarding to origin at http://{ORIGIN_HOST}:{ORIGIN_PORT}", flush=True)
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
                method, path = parse_request(request.decode("utf-8", errors="replace"))
                try:
                    response = forward_to_origin(request)
                    print(f"{method} {path} -> forwarded to origin", flush=True)
                except OSError:
                    response = bad_gateway()
                    print(f"{method} {path} -> 502 Bad Gateway (origin unreachable)", flush=True)
                client.sendall(response)
    except KeyboardInterrupt:
        print("\nStopping Relay proxy.", flush=True)
    finally:
        server.close()


if __name__ == "__main__":
    main()