import argparse
import random
import socket
import threading
import time

from protocol import ConnectionClosed, recv_json, send_json


class BackendServer:
    def __init__(
        self,
        server_id: str,
        lb_host: str = "127.0.0.1",
        lb_port: int = 5000,
        processing_delay: tuple[float, float] = (0.4, 1.2),
    ):
        self.server_id = server_id
        self.lb_host = lb_host
        self.lb_port = lb_port
        self.service_host = "127.0.0.1"
        self.service_port = 6000 + int(server_id)
        self.processing_delay = processing_delay
        self.running = True

    def start(self) -> None:
        threading.Thread(target=self._service_listener, daemon=True).start()
        self._register_and_heartbeat_loop()

    def _service_listener(self) -> None:
        server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server_sock.bind((self.service_host, self.service_port))
        server_sock.listen(50)

        print(f"Server {self.server_id} request endpoint active on {self.service_host}:{self.service_port}")

        while self.running:
            conn, _ = server_sock.accept()
            threading.Thread(target=self._handle_service_request, args=(conn,), daemon=True).start()

    def _handle_service_request(self, conn: socket.socket) -> None:
        try:
            msg, _ = recv_json(conn, "")
            if not msg or msg.get("type") != "execute":
                send_json(conn, {"type": "response", "status": "error", "message": "Invalid request"})
                conn.close()
                return

            response = self._process_request(msg)
            send_json(conn, response)
            conn.close()
        except (ConnectionClosed, OSError):
            conn.close()

    def _register_and_heartbeat_loop(self) -> None:
        while self.running:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            try:
                sock.connect((self.lb_host, self.lb_port))
                send_json(
                    sock,
                    {
                        "role": "server",
                        "server_id": self.server_id,
                        "service_host": self.service_host,
                        "service_port": self.service_port,
                    },
                )
                ack, _ = recv_json(sock, "")
                if not ack or ack.get("type") != "registered":
                    raise OSError("Registration rejected")

                print(f"Server {self.server_id} online")

                while self.running:
                    send_json(sock, {"type": "heartbeat", "server_id": self.server_id})
                    time.sleep(2)
            except OSError as exc:
                print(f"Server {self.server_id} heartbeat channel error: {exc}")
                time.sleep(2)
            finally:
                sock.close()

    def _process_request(self, msg: dict) -> dict:
        action = msg.get("action", "generic")
        payload = msg.get("payload", {})

        # Result generation is intentionally heavier to make overload/failover easy to demonstrate.
        delay = random.uniform(2.5, 4.0) if action == "result" else random.uniform(*self.processing_delay)
        time.sleep(delay)

        if action == "login":
            username = payload.get("username", "Student")
            password = payload.get("password", "")
            ok = len(password) >= 4
            text = f"Login {'successful' if ok else 'failed'} for {username}"
            data = {"logged_in": ok, "username": username}
        elif action == "exam_form":
            student = payload.get("student_name", "Student")
            exam = payload.get("exam_name", "Semester Exam")
            subject = payload.get("subject", "General")
            center = payload.get("center", "Main Campus")
            form_id = f"FORM-{self.server_id}-{int(time.time())}"
            text = f"Exam form submitted for {student} ({exam})"
            data = {"form_id": form_id, "subject": subject, "center": center}
        elif action == "result":
            roll = payload.get("roll_no", "000")
            semester = payload.get("semester", "1")
            score = 55 + (sum(ord(ch) for ch in (roll + semester)) % 41)
            status = "PASS" if score >= 60 else "SUPPLEMENTARY"
            text = f"Result generated for roll {roll}"
            data = {"roll_no": roll, "semester": semester, "score": score, "status": status}
        else:
            text = f"Action '{action}' completed"
            data = payload

        print(f"Server {self.server_id} processing {action} request")

        return {
            "type": "response",
            "status": "ok",
            "server_id": self.server_id,
            "action": action,
            "latency_ms": int(delay * 1000),
            "message": text,
            "data": data,
            "request_id": msg.get("request_id"),
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Backend server for load balancer demo")
    parser.add_argument("--id", required=True)
    parser.add_argument("--lb-host", default="127.0.0.1")
    parser.add_argument("--lb-port", type=int, default=5000)
    args = parser.parse_args()

    server = BackendServer(server_id=args.id, lb_host=args.lb_host, lb_port=args.lb_port)
    try:
        server.start()
    except KeyboardInterrupt:
        server.running = False
        print(f"Server {args.id} stopped")
