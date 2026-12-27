import socket

HOST = "127.0.0.1"
PORT = 8080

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
                print("\n--- Request from", address, "---", flush=True)
                print(request.decode("utf-8", errors="replace"), flush=True)
                body = "<h1>Hello from Relay</h1><p>You just talked to a raw Python socket server.</p>"
                response = (
                    "HTTP/1.1 200 OK\r\n"
                    "Content-Type: text/html; charset=utf-8\r\n"
                    f"Content-Length: {len(body.encode('utf-8'))}\r\n"
                    "Connection: close\r\n"
                    "\r\n"
                    f"{body}"
                )
                client.sendall(response.encode("utf-8"))
    except KeyboardInterrupt:
        print("\nStopping Relay raw server.", flush=True)
    finally:
        server.close()

if __name__ == "__main__":
    main()