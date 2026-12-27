import socket

HOST = "127.0.0.1"
PORT = 9000

PAGES = {
    "/": "<h1>Hello from the Origin</h1><p>You reached me through Relay.</p>",
    "/about": "<h1>About page from the Origin</h1><p>Relay forwarded this request.</p>",
}


def parse_path(request_text):
    lines = request_text.splitlines()
    if not lines:
        return None
    parts = lines[0].split()
    if len(parts) < 2:
        return None
    return parts[1].split("?", 1)[0]


def build_response(status, body):
    return (
        f"HTTP/1.1 {status}\r\n"
        "Content-Type: text/html; charset=utf-8\r\n"
        f"Content-Length: {len(body.encode('utf-8'))}\r\n"
        "Connection: close\r\n"
        "\r\n"
        f"{body}"
    )


def main():
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind((HOST, PORT))
    server.listen(5)
    server.settimeout(1.0)
    print(f"Origin server listening on http://{HOST}:{PORT}", flush=True)
    print("Press Ctrl+C to stop.", flush=True)

    try:
        while True:
            try:
                client, address = server.accept()
            except socket.timeout:
                continue
            with client:
                request = client.recv(4096)
                path = parse_path(request.decode("utf-8", errors="replace"))
                if path in PAGES:
                    status, body = "200 OK", PAGES[path]
                else:
                    status, body = "404 Not Found", "<h1>404 Not Found</h1><p>The origin does not know this page.</p>"
                print(f"Origin received {path} -> {status}", flush=True)
                client.sendall(build_response(status, body).encode("utf-8"))
    except KeyboardInterrupt:
        print("\nStopping origin server.", flush=True)
    finally:
        server.close()


if __name__ == "__main__":
    main()