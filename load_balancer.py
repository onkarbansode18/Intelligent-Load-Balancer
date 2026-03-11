import argparse
import json
import os
import random
import socket
import threading
import time
from dataclasses import dataclass, field
from typing import Dict

from protocol import ConnectionClosed, recv_json, send_json


@dataclass
class ServerState:
    server_id: str
    host: str
    port: int
    load: int = 0
    last_heartbeat: float = 0.0
    healthy: bool = True
    request_timestamps: list[float] = field(default_factory=list)


class IntelligentLoadBalancer:
    def __init__(self, host: str = "127.0.0.1", port: int = 5000):
        self.host = host
        self.port = port
        self.max_server_load = int(os.getenv("MAX_SERVER_LOAD", "10"))
        self.rate_limit_window_sec = int(os.getenv("RATE_LIMIT_WINDOW_SEC", "60"))
        self._server_lock = threading.Lock()
        self._servers: Dict[str, ServerState] = {}
        self._running = True

    def start(self) -> None:
        lb_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        lb_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        lb_socket.bind((self.host, self.port))
        lb_socket.listen(50)

        print(f"Load Balancer started on {self.host}:{self.port}")
        print("Waiting for client and server connections...")
        print(f"Per-server concurrent load limit: {self.max_server_load}")
        print(
            f"Per-server rate limit: {self.max_server_load} requests per {self.rate_limit_window_sec} seconds"
        )

        threading.Thread(target=self._health_monitor, daemon=True).start()

        while self._running:
            conn, address = lb_socket.accept()
            threading.Thread(
                target=self._handle_connection,
                args=(conn, address),
                daemon=True,
            ).start()

    def _handle_connection(self, conn: socket.socket, address: tuple[str, int]) -> None:
        try:
            msg, _ = recv_json(conn, "")
            if not msg:
                conn.close()
                return

            role = msg.get("role")
            if role == "server":
                self._register_server(conn, address, msg)
                self._server_heartbeat_loop(conn, str(msg.get("server_id", "")))
            elif role == "client":
                self._handle_client(conn, msg)
            elif role == "dashboard":
                self._handle_dashboard(conn)
            else:
                send_json(conn, {"type": "error", "message": "Unknown role"})
                conn.close()
        except (ConnectionClosed, json.JSONDecodeError, OSError, KeyError):
            conn.close()

    def _register_server(self, conn: socket.socket, address: tuple[str, int], hello: dict) -> None:
        server_id = str(hello["server_id"])
        service_host = hello.get("service_host", address[0])
        service_port = int(hello["service_port"])

        with self._server_lock:
            self._servers[server_id] = ServerState(
                server_id=server_id,
                host=service_host,
                port=service_port,
                last_heartbeat=time.time(),
                healthy=True,
            )

        send_json(conn, {"type": "registered", "server_id": server_id})
        print(f"Server {server_id} online at {service_host}:{service_port}")

    def _server_heartbeat_loop(self, conn: socket.socket, server_id: str) -> None:
        buffer = ""
        try:
            while True:
                msg, buffer = recv_json(conn, buffer)
                if msg is None:
                    break
                if msg.get("type") == "heartbeat":
                    with self._server_lock:
                        state = self._servers.get(server_id)
                        if state:
                            state.last_heartbeat = time.time()
                            state.healthy = True
        except (ConnectionClosed, OSError, json.JSONDecodeError):
            pass
        finally:
            self._mark_server_down(server_id)
            conn.close()

    def _handle_client(self, conn: socket.socket, req: dict) -> None:
        forward_req = {
            "type": "execute",
            "request_id": req.get("request_id", f"req-{int(time.time() * 1000)}"),
            "action": req.get("action", "generic"),
            "payload": req.get("payload", {}),
        }

        candidates = self._select_candidate_servers()
        if not candidates:
            overload = self._has_overloaded_servers()
            message = (
                f"All servers are at capacity ({self.max_server_load} requests limit). "
                "Please try again after some time."
                if overload
                else "No healthy servers available"
            )
            print(f"Request rejected: {message}")
            send_json(conn, {"type": "response", "status": "error", "message": message})
            conn.close()
            return

        response = None
        previous_server_id = None
        for candidate in candidates:
            if previous_server_id:
                print(f"[FAILOVER] Redirecting request from Server {previous_server_id} to Server {candidate.server_id}")
            print(
                f"[REQUEST] Client -> Server {candidate.server_id} "
                f"(Load: {candidate.load + 1}/{self.max_server_load})"
            )
            response = self._forward_to_server(candidate.server_id, forward_req)
            if response:
                break
            previous_server_id = candidate.server_id

        if not response:
            overload = self._has_overloaded_servers()
            message = (
                f"All servers are at capacity ({self.max_server_load} requests limit). "
                "Please try again after some time."
                if overload
                else "All servers failed to process request"
            )
            response = {"type": "response", "status": "error", "message": message}

        send_json(conn, response)
        conn.close()
    def _forward_to_server(self, server_id: str, request: dict) -> dict | None:
        reserved_ts = None
        with self._server_lock:
            state = self._servers.get(server_id)
            if not state or not state.healthy:
                print(f"[REJECT] Server {server_id}: Not healthy")
                return None
            now = time.time()
            self._prune_old_requests(state, now)
            if len(state.request_timestamps) >= self.max_server_load:
                print(
                    f"[REJECT] Server {server_id}: Rate limit exceeded "
                    f"({len(state.request_timestamps)}/{self.max_server_load} in {self.rate_limit_window_sec}s)"
                )
                return None
            if state.load >= self.max_server_load:
                print(f"[REJECT] Server {server_id}: At capacity ({state.load}/{self.max_server_load})")
                return None
            state.request_timestamps.append(now)
            reserved_ts = now
            state.load += 1
            current_load = state.load
            host = state.host
            port = state.port

        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(4)
        try:
            sock.connect((host, port))
            send_json(sock, request)
            response, _ = recv_json(sock, "")
            print(f"[OK] Server {server_id}: Request completed (Load now: {current_load - 1}/{self.max_server_load})")
            return response
        except (ConnectionClosed, OSError, json.JSONDecodeError) as e:
            print(f"[ERROR] Server {server_id}: Connection failed - {e}")
            # Refund rate-limit reservation when request never reaches/finishes at server.
            with self._server_lock:
                current = self._servers.get(server_id)
                if current and reserved_ts in current.request_timestamps:
                    current.request_timestamps.remove(reserved_ts)
            self._mark_server_down(server_id)
            return None
        finally:
            sock.close()
            with self._server_lock:
                current = self._servers.get(server_id)
                if current:
                    current.load = max(current.load - 1, 0)
                    print(f"[LOAD] Server {server_id}: Load decremented to {current.load}/{self.max_server_load}")

    def _select_candidate_servers(self) -> list[ServerState]:
        with self._server_lock:
            now = time.time()
            for state in self._servers.values():
                self._prune_old_requests(state, now)
            candidates = [
                state
                for _, state in self._servers.items()
                if state.healthy
                and (now - state.last_heartbeat) < 8
                and len(state.request_timestamps) < self.max_server_load
                and state.load < self.max_server_load
            ]

            if not candidates:
                print("[SELECT] No available servers:")
                for sid, state in self._servers.items():
                    if not state.healthy:
                        print(f"  {sid}: Unhealthy")
                    elif (now - state.last_heartbeat) >= 8:
                        print(f"  {sid}: No heartbeat (last: {now - state.last_heartbeat:.1f}s ago)")
                    elif len(state.request_timestamps) >= self.max_server_load:
                        print(
                            f"  {sid}: Rate limit exceeded "
                            f"({len(state.request_timestamps)}/{self.max_server_load} in {self.rate_limit_window_sec}s)"
                        )
                    elif state.load >= self.max_server_load:
                        print(f"  {sid}: At capacity ({state.load}/{self.max_server_load})")
                return []

            ordered = sorted(candidates, key=lambda item: (len(item.request_timestamps), item.load, random.random()))
            order_text = ", ".join(
                f"{srv.server_id}(rate:{len(srv.request_timestamps)}/{self.max_server_load}, load:{srv.load})"
                for srv in ordered
            )
            print(f"[SELECT] Candidate order: {order_text}")
            return ordered

    def _prune_old_requests(self, state: ServerState, now: float) -> None:
        cutoff = now - self.rate_limit_window_sec
        state.request_timestamps = [ts for ts in state.request_timestamps if ts >= cutoff]
    def _has_overloaded_servers(self) -> bool:
        with self._server_lock:
            now = time.time()
            for state in self._servers.values():
                self._prune_old_requests(state, now)
            return any(
                state.healthy
                and (now - state.last_heartbeat) < 8
                and len(state.request_timestamps) >= self.max_server_load
                for state in self._servers.values()
            )

    def _health_monitor(self) -> None:
        while self._running:
            time.sleep(2)
            with self._server_lock:
                now = time.time()
                for server_id, server in self._servers.items():
                    if now - server.last_heartbeat > 8 and server.healthy:
                        server.healthy = False
                        print(f"Server {server_id} disconnected")

    def _mark_server_down(self, server_id: str) -> None:
        with self._server_lock:
            state = self._servers.get(server_id)
            if state and state.healthy:
                state.healthy = False
                print(f"Server {server_id} disconnected")

    def _handle_dashboard(self, conn: socket.socket) -> None:
        with self._server_lock:
            servers = [
                {
                    "server_id": server.server_id,
                    "host": server.host,
                    "port": server.port,
                    "load": server.load,
                    "healthy": server.healthy,
                    "last_heartbeat_sec": round(time.time() - server.last_heartbeat, 2),
                }
                for server in self._servers.values()
            ]

        send_json(conn, {"type": "status", "servers": servers})
        conn.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Intelligent Load Balancer")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=5000)
    args = parser.parse_args()

    balancer = IntelligentLoadBalancer(host=args.host, port=args.port)
    try:
        balancer.start()
    except KeyboardInterrupt:
        print("Shutting down load balancer")

