import socket

HOST = "127.0.0.1"
PORT = 8080

PAGES = {
    "/": "<h1>Hello from Relay</h1><p>This is the home page.</p>",
    "/about": "<h1>About Relay</h1><p>Relay is a mini CDN and reverse proxy built from scratch.</p>",
}


def parse_request(request_text):
    lines = request_text.splitlines()
    if not lines:
        return None, None
    parts = lines[0].split()
    if len(parts) < 2:
        return None, None
    method = parts[0]
    path = parts[1].split("?", 1)[0]
    return method, path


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
    print(f"Relay raw server listening on http://{HOST}:{PORT}", flush=True)
    print("Press Ctrl+C to stop.", flush=True)

    try:
        while True:
            client, address = server.accept()
            with client:
                request = client.recv(4096)
                request_text = request.decode("utf-8", errors="replace")
                method, path = parse_request(request_text)

                if path in PAGES:
                    status = "200 OK"
                    body = PAGES[path]
                else:
                    status = "404 Not Found"
                    body = "<h1>404 Not Found</h1><p>Relay does not know this page.</p>"

                print(f"{method} {path} -> {status}", flush=True)
                client.sendall(build_response(status, body).encode("utf-8"))
    except KeyboardInterrupt:
        print("\nStopping Relay raw server.", flush=True)
    finally:
        server.close()


if __name__ == "__main__":
    main()  