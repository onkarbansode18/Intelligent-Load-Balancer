import json
import os
import socket
import threading
import time
from collections import deque
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from protocol import recv_json, send_json


LB_HOST = os.getenv("LB_HOST", "127.0.0.1")
LB_PORT = int(os.getenv("LB_PORT", "5000"))
API_HOST = os.getenv("API_HOST", "127.0.0.1")
API_PORT = int(os.getenv("API_PORT", "8000"))

_METRICS_LOCK = threading.Lock()
_METRICS = {
    "total_requests": 0,
    "success_requests": 0,
    "failed_requests": 0,
    "total_latency_ms": 0,
    "action_counts": {"login": 0, "exam_form": 0, "result": 0},
    "server_hits": {},
    "recent_events": deque(maxlen=40),
}


def _iso_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _record_event(action: str, response: dict) -> None:
    status = str(response.get("status", "error"))
    ok = status == "ok"
    latency = int(response.get("latency_ms", 0) or 0)
    server_id = str(response.get("server_id", "-"))

    with _METRICS_LOCK:
        _METRICS["total_requests"] += 1
        if ok:
            _METRICS["success_requests"] += 1
            _METRICS["total_latency_ms"] += max(latency, 0)
            _METRICS["server_hits"][server_id] = _METRICS["server_hits"].get(server_id, 0) + 1
        else:
            _METRICS["failed_requests"] += 1

        if action in _METRICS["action_counts"]:
            _METRICS["action_counts"][action] += 1

        _METRICS["recent_events"].appendleft(
            {
                "timestamp": _iso_now(),
                "action": action,
                "status": status,
                "server_id": server_id,
                "latency_ms": latency,
                "message": str(response.get("message", "")),
            }
        )


def _metrics_snapshot() -> dict:
    with _METRICS_LOCK:
        total = _METRICS["total_requests"]
        success = _METRICS["success_requests"]
        avg_latency = int(_METRICS["total_latency_ms"] / success) if success else 0

        return {
            "total_requests": total,
            "success_requests": success,
            "failed_requests": _METRICS["failed_requests"],
            "success_rate": round((success / total) * 100, 2) if total else 0.0,
            "avg_latency_ms": avg_latency,
            "action_counts": dict(_METRICS["action_counts"]),
            "server_hits": dict(_METRICS["server_hits"]),
            "recent_events": list(_METRICS["recent_events"]),
        }


def fetch_lb_servers() -> list:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(5)
    try:
        sock.connect((LB_HOST, LB_PORT))
        send_json(sock, {"role": "dashboard"})
        response, _ = recv_json(sock, "")
        if not response:
            return []
        return response.get("servers", [])
    except OSError:
        return []
    finally:
        sock.close()


def call_load_balancer(action: str, payload: dict) -> dict:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(8)
    try:
        sock.connect((LB_HOST, LB_PORT))
        send_json(
            sock,
            {
                "role": "client",
                "action": action,
                "payload": payload,
            },
        )
        response, _ = recv_json(sock, "")
        return response or {"type": "response", "status": "error", "message": "Empty response from load balancer"}
    except OSError as exc:
        return {"type": "response", "status": "error", "message": f"Load balancer connection failed: {exc}"}
    finally:
        sock.close()


class ApiHandler(BaseHTTPRequestHandler):
    def _json_response(self, status: int, data: dict) -> None:
        body = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self):
        if self.path == "/api/health":
            self._json_response(
                200,
                {
                    "ok": True,
                    "service": "student-portal-api",
                    "lb_target": f"{LB_HOST}:{LB_PORT}",
                },
            )
            return

        if self.path == "/api/dashboard/servers":
            self._json_response(200, {"servers": fetch_lb_servers()})
            return

        if self.path == "/api/dashboard/metrics":
            self._json_response(200, _metrics_snapshot())
            return

        if self.path == "/api/dashboard/overview":
            self._json_response(
                200,
                {
                    "servers": fetch_lb_servers(),
                    "metrics": _metrics_snapshot(),
                    "generated_at": _iso_now(),
                },
            )
            return

        self._json_response(404, {"error": "Not found"})

    def do_POST(self):
        if self.path not in {"/api/login", "/api/exam-form", "/api/result"}:
            self._json_response(404, {"error": "Not found"})
            return

        content_length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(content_length) if content_length > 0 else b"{}"

        try:
            body = json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            self._json_response(400, {"error": "Invalid JSON"})
            return

        if self.path == "/api/login":
            action = "login"
            payload = {
                "username": str(body.get("username", "")).strip(),
                "password": str(body.get("password", "")).strip(),
            }
        elif self.path == "/api/exam-form":
            action = "exam_form"
            payload = {
                "student_name": str(body.get("student_name", "")).strip(),
                "roll_no": str(body.get("roll_no", "")).strip(),
                "subject": str(body.get("subject", "")).strip(),
                "exam_name": str(body.get("exam_name", "")).strip(),
                "center": str(body.get("center", "")).strip(),
            }
        else:
            action = "result"
            payload = {
                "roll_no": str(body.get("roll_no", "")).strip(),
                "semester": str(body.get("semester", "")).strip(),
            }

        response = call_load_balancer(action, payload)
        _record_event(action, response)

        status_code = 200 if response.get("status") == "ok" else 503
        self._json_response(status_code, response)


if __name__ == "__main__":
    server = ThreadingHTTPServer((API_HOST, API_PORT), ApiHandler)
    print(f"API server started on http://{API_HOST}:{API_PORT}")
    print(f"Forwarding application traffic to load balancer at {LB_HOST}:{LB_PORT}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        print("API server stopped")
