"""Serve the dashboard (web/) on PORT, default 127.0.0.1:8090."""
import functools, http.server, os

ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")


class H(http.server.SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "8090"))
    http.server.ThreadingHTTPServer((host, port), functools.partial(H, directory=ROOT)).serve_forever()
