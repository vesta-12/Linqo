"""Isolated HTTP test upstream. This is deliberately not the Linqo REST API."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import socket
import threading

IDENTITY = os.environ["FIXTURE_ID"]
LOCK = threading.Lock()
COUNTS = {"dropped_posts": 0}


class Fixture(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def reply(self, value):
        body = json.dumps(value, sort_keys=True).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Test-Upstream", IDENTITY)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/fixture/stats":
            with LOCK:
                self.reply({"fixture_id": IDENTITY, "test_only": True, **COUNTS})
        elif self.path == "/fixture":
            self.reply({"fixture_id": IDENTITY, "test_only": True,
                        "forwarded_host": self.headers.get("X-Forwarded-Host"),
                        "forwarded_proto": self.headers.get("X-Forwarded-Proto"),
                        "forwarded_for": self.headers.get("X-Forwarded-For")})
        else:
            self.send_error(404)

    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length", "0")))
        if self.path == "/drop-response":
            with LOCK:
                COUNTS["dropped_posts"] += 1
            self.connection.shutdown(socket.SHUT_RDWR)
            self.connection.close()
            self.close_connection = True
        else:
            self.send_error(404)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8000), Fixture).serve_forever()
