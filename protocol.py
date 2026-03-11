import json
import socket
from typing import Any, Dict, Optional


class ConnectionClosed(Exception):
    """Raised when a socket closes before a complete JSON message is received."""


def send_json(sock: socket.socket, payload: Dict[str, Any]) -> None:
    message = json.dumps(payload, separators=(",", ":")) + "\n"
    sock.sendall(message.encode("utf-8"))


def recv_json(sock: socket.socket, buffer: str = "") -> tuple[Optional[Dict[str, Any]], str]:
    while "\n" not in buffer:
        chunk = sock.recv(4096)
        if not chunk:
            if buffer:
                raise ConnectionClosed("Socket closed with partial message")
            return None, ""
        buffer += chunk.decode("utf-8")

    line, buffer = buffer.split("\n", 1)
    if not line.strip():
        return None, buffer
    return json.loads(line), buffer
