"""HTTP interface over a real TCP server.

The handler is built by a factory that receives the service context
as an injected dependency. It never imports the gate engine
directly; the context carries a late bound callback into whichever
engine build is installed, so HTTP behavior always matches the
library behavior of the same build.

Routes:
    GET  /health            store and cache round trip report
    GET  /summary           metrics and last batch summary
    GET  /decisions         paginated recent decisions
    GET  /decisions/<id>    one decision by order identifier
    POST /dispatch          JSON body with orders and optional config
"""

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

from .pagination import parse_page
from .serialization import dumps_canonical

ROUTES = (
    ("GET", "/health"),
    ("GET", "/summary"),
    ("GET", "/decisions"),
    ("GET", "/decisions/<order_id>"),
    ("POST", "/dispatch"),
)

MAX_BODY_BYTES = 8 * 1024 * 1024


def route_table():
    return [{"method": method, "path": path} for method, path in ROUTES]


def make_handler(context):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        server_version = "gridguard/3.0"

        def log_message(self, fmt, *args):
            pass

        def _send(self, status, payload):
            body = (dumps_canonical(payload) + "\n").encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _read_json(self):
            length = int(self.headers.get("Content-Length") or 0)
            if length <= 0 or length > MAX_BODY_BYTES:
                raise ValueError("request body size out of bounds")
            raw = self.rfile.read(length)
            return json.loads(raw.decode("utf-8"))

        def do_GET(self):
            parsed = urlparse(self.path)
            path = parsed.path.rstrip("/") or "/"
            try:
                if path == "/health":
                    report = context.health()
                    self._send(200 if report["status"] == "ok" else 503,
                               report)
                elif path == "/summary":
                    self._send(200, context.summary())
                elif path == "/decisions":
                    page = parse_page(parse_qs(parsed.query))
                    self._send(200, context.list_decisions(page))
                elif path.startswith("/decisions/"):
                    order_id = unquote(path[len("/decisions/"):])
                    row = context.get_decision(order_id)
                    if row is None:
                        self._send(404, {"error": "not_found",
                                         "order_id": order_id})
                    else:
                        self._send(200, row)
                else:
                    self._send(404, {"error": "not_found", "path": path})
            except ValueError as exc:
                self._send(400, {"error": "bad_request",
                                 "detail": str(exc)})
            except Exception as exc:
                self._send(500, {"error": "internal",
                                 "detail": type(exc).__name__})

        def do_POST(self):
            parsed = urlparse(self.path)
            path = parsed.path.rstrip("/") or "/"
            try:
                body = self._read_json()
                if path == "/dispatch":
                    if not isinstance(body, dict):
                        raise ValueError("body must be one JSON object")
                    orders = body.get("orders")
                    if not isinstance(orders, list):
                        raise ValueError("body must carry an orders list")
                    config = body.get("config")
                    if config is not None and not isinstance(config, dict):
                        raise ValueError("config must be one JSON object")
                    self._send(200, context.dispatch(orders, config))
                else:
                    self._send(404, {"error": "not_found", "path": path})
            except ValueError as exc:
                self._send(400, {"error": "bad_request",
                                 "detail": str(exc)})
            except Exception as exc:
                self._send(500, {"error": "internal",
                                 "detail": type(exc).__name__})

    return Handler


def make_server(host, port, context):
    """Build a ThreadingHTTPServer bound to host and port."""
    server = ThreadingHTTPServer((host, port), make_handler(context))
    server.daemon_threads = True
    return server


def serve(host, port, context):
    """Serve until interrupted, closing the socket in finally."""
    server = make_server(host, port, context)
    try:
        server.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0
