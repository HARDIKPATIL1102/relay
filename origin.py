import socket
import sys
import threading
import time

HOST = "127.0.0.1"
# Port comes from the command line: py origin.py 9001
# No argument means the old default, 9000.
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 9000
NAME = f"Origin-{PORT}"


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


def handle_client(client):
    with client:
        request = client.recv(4096)
        path = parse_path(request.decode("utf-8", errors="replace"))
        if path == "/health":
            status = "200 OK"
            body = "ok"
        elif path == "/favicon.ico":
            status = "404 Not Found"
            body = "<h1>404 Not Found</h1>"
        elif path == "/slow":
            # Deliberately slow page: proves Relay can serve
            # other users while this request is still waiting.
            time.sleep(3)
            status = "200 OK"
            body = f"<h1>Slow page from {NAME}</h1><p>I took 3 seconds.</p>"
        else:
            status = "200 OK"
            body = (
                f"<h1>Hello from {NAME}</h1>"
                f"<p>You asked for {path} and reached me through Relay.</p>"
            )
        print(f"{NAME} received {path} -> {status}", flush=True)
        client.sendall(build_response(status, body).encode("utf-8"))


def main():
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind((HOST, PORT))
    server.listen(128)
    server.settimeout(1.0)
    print(f"{NAME} listening on http://{HOST}:{PORT}", flush=True)
    print("Press Ctrl+C to stop.", flush=True)

    try:
        while True:
            try:
                client, address = server.accept()
            except socket.timeout:
                continue
            thread = threading.Thread(target=handle_client, args=(client,), daemon=True)
            thread.start()
    except KeyboardInterrupt:
        print(f"\nStopping {NAME}.", flush=True)
    finally:
        server.close()


if __name__ == "__main__":
    main()