import contextlib
import http.server
import socket
import socketserver
import threading
from pathlib import Path

import webview


ROOT = Path(__file__).resolve().parent
SERVE_DIR = ROOT
GAME_PATH = "exact-unity/index.html"
PORT_CANDIDATES = [8000, 8001, 8080, 8765]


def find_port():
    for port in PORT_CANDIDATES:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(0.2)
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return port
    raise RuntimeError("No free port available in candidates.")


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        return


def start_server(port):
    handler = lambda *args, **kwargs: QuietHandler(*args, directory=str(SERVE_DIR), **kwargs)
    httpd = socketserver.ThreadingTCPServer(("127.0.0.1", port), handler)
    httpd.daemon_threads = True
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    return httpd


def main():
    index_file = ROOT / GAME_PATH
    if not index_file.exists():
        raise FileNotFoundError(f"Missing file: {index_file}")

    port = find_port()
    server = start_server(port)
    url = f"http://127.0.0.1:{port}/{GAME_PATH}"

    try:
        webview.create_window(
            "Ragdoll Hit",
            url,
            width=1280,
            height=760,
            resizable=True,
        )
        webview.start()
    finally:
        with contextlib.suppress(Exception):
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    main()
