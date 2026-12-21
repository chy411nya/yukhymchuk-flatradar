"""Підставний HTTP-API для розробки без доступу до чужого сервісу."""

import argparse
import json
import random
import socket
import threading
import time
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlparse

CITIES = ["Київ", "Львів", "Одеса", "Харків", "Дніпро"]
DEFAULT_TOTAL = 250


def build_listings(total: int) -> list[dict[str, Any]]:
    rng = random.Random(10)
    return [
        {
            "title": f"{rng.choice(['1-кімнатна', '2-кімнатна', '3-кімнатна', 'Студія'])} {i}",
            "district": f"Район {i % 25}",
            "price": str(rng.randint(8_000, 120_000)),
            "area": str(rng.randint(20, 150)),
            "location": CITIES[i % len(CITIES)],
        }
        for i in range(total)
    ]


LISTINGS = build_listings(DEFAULT_TOTAL)
CONFIG: dict[str, float] = {"latency": 0.0}
LOCK = threading.Lock()
STATE: dict[str, Any] = {
    "routes": Counter(),
    "requests": 0,
    "connections": 0,
    "flaky": 0,
    "throttled": 0,
}


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: Any) -> None:
        pass

    def send_json(self, status: int, payload: Any, headers: dict[str, str] | None = None) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_raw(status, body, "application/json; charset=utf-8", headers)

    def send_raw(
        self, status: int, body: bytes, content_type: str, headers: dict[str, str] | None = None
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        url = urlparse(self.path)
        route = url.path
        query = parse_qs(url.query)
        if route == "/stats":
            with LOCK:
                self.send_json(
                    200,
                    {
                        "routes": dict(STATE["routes"]),
                        "requests": STATE["requests"],
                        "connections": STATE["connections"],
                    },
                )
            return
        if route == "/reset":
            with LOCK:
                STATE.update(routes=Counter(), requests=0, flaky=0, throttled=0)
            self.send_json(200, {"ok": True})
            return

        with LOCK:
            STATE["routes"][route] += 1
            STATE["requests"] += 1

        if route == "/listings":
            page = int(query.get("page", ["1"])[0])
            per_page = int(query.get("per_page", ["100"])[0])
            start = (page - 1) * per_page
            if CONFIG["latency"]:
                time.sleep(CONFIG["latency"])
            self.send_json(
                200, {"items": LISTINGS[start : start + per_page], "total": len(LISTINGS)}
            )
        elif route == "/flaky":
            with LOCK:
                STATE["flaky"] += 1
                attempt = STATE["flaky"]
            if attempt <= 2:
                self.send_json(500, {"error": "temporary failure"})
            else:
                self.send_json(200, {"items": LISTINGS[:5] if attempt == 3 else []})
        elif route == "/throttled":
            with LOCK:
                STATE["throttled"] += 1
                attempt = STATE["throttled"]
            if attempt == 1:
                self.send_json(429, {"error": "too many requests"}, {"Retry-After": "1"})
            else:
                self.send_json(200, {"items": LISTINGS[:5] if attempt == 2 else []})
        elif route == "/missing":
            self.send_json(404, {"error": "not found"})
        elif route == "/slow":
            time.sleep(5)
            self.send_json(200, {"items": []})
        elif route == "/broken":
            self.send_raw(200, b"<html>not json</html>", "text/html")
        else:
            self.send_json(404, {"error": "unknown route"})


class CountingServer(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 128

    def get_request(self) -> tuple[socket.socket, Any]:
        request = super().get_request()
        with LOCK:
            STATE["connections"] += 1
        return request


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8099)
    parser.add_argument(
        "--total", type=int, default=DEFAULT_TOTAL, help="скільки оголошень віддає /listings"
    )
    parser.add_argument(
        "--latency", type=float, default=0.0, help="затримка відповіді /listings, секунди"
    )
    args = parser.parse_args()
    LISTINGS[:] = build_listings(args.total)
    CONFIG["latency"] = args.latency
    server = CountingServer(("127.0.0.1", args.port), Handler)
    print(f"Підставний API слухає http://127.0.0.1:{args.port}")
    print(f"Оголошень у наборі: {len(LISTINGS)}")
    print(f"Затримка відповіді: {args.latency * 1000:.0f} мс", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
