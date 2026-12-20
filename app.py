"""Start the local LearnCenter web app with python3 app.py."""
import argparse
import json
import os
import sqlite3
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from coach import notebook

ROOT = Path(__file__).resolve().parent
WEB = ROOT / "web"
PAGES = {"/", "/admin", "/study", "/review"}
TYPES = {".html": "text/html", ".css": "text/css", ".js": "text/javascript"}


class Handler(BaseHTTPRequestHandler):
    def allowed(self):
        port = self.server.server_port
        hosts = (f"127.0.0.1:{port}", f"localhost:{port}")
        host = self.headers.get("Host")
        origin = self.headers.get("Origin")
        return host in hosts and (not origin or origin == "http://" + host)

    def respond(self, body, mime="application/json", status=200):
        if not isinstance(body, bytes):
            body = notebook.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; object-src 'none'")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if not self.allowed():
            return self.send_error(403)
        route = urlsplit(self.path).path
        name = "index.html" if route in PAGES else route[1:]
        path = WEB / name
        if name != path.name or path.suffix not in TYPES or not path.is_file():
            return self.send_error(404)
        self.respond(path.read_bytes(), TYPES[path.suffix])

    def do_POST(self):
        if not self.allowed() or self.headers.get_content_type() != "application/json":
            return self.send_error(403)
        try:
            size = int(self.headers["Content-Length"])
            if not 0 < size <= 2_000_000 or not self.path.startswith("/api/"):
                raise ValueError("请求有误或内容过长。")
            data = json.loads(self.rfile.read(size))
            result = notebook.request(self.server.db, self.path[5:], data)
        except ValueError as exc:
            return self.respond({"error": str(exc)}, status=400)
        except (KeyError, TypeError, AttributeError, IndexError):
            return self.respond({"error": "请检查提交的内容。"}, status=400)
        except (OSError, sqlite3.Error):
            return self.respond({"error": "无法执行本地操作，请检查文件权限、数据库或 CLI。"}, status=500)
        self.respond(result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--db", type=Path, default=ROOT / "data" / "learn.sqlite3")
    args = parser.parse_args()
    os.umask(0o077)
    args.db.parent.mkdir(parents=True, exist_ok=True)
    notebook.initialize(args.db)
    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        server.db = args.db
        print(f"LearnCenter  http://127.0.0.1:{server.server_port}/admin", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
