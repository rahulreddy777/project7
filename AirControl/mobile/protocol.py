"""
mobile/protocol.py
=====================
Defines the AirControl WebSocket JSON protocol shared by the laptop
server and the Android client. Keeping this as a single source of
truth (and mirroring it exactly in the Kotlin client) prevents drift
between the two sides.

Message types
-------------
    hello           client -> server   first message after connecting
    auth            client -> server   pairing code / token
    auth_result     server -> client   success/failure
    heartbeat       either direction   keep-alive ping
    heartbeat_ack   either direction   keep-alive pong
    command         server -> client   a gesture-derived action to perform
    ack             client -> server   command received/executed
    error           either direction   protocol/validation error
    disconnect      either direction   graceful close notice

All messages are single-line JSON objects, one per WebSocket text frame.
"""

import json
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, Optional


PROTOCOL_VERSION = 1


class MessageType:
    HELLO = "hello"
    AUTH = "auth"
    AUTH_RESULT = "auth_result"
    HEARTBEAT = "heartbeat"
    HEARTBEAT_ACK = "heartbeat_ack"
    COMMAND = "command"
    ACK = "ack"
    ERROR = "error"
    DISCONNECT = "disconnect"


# Every command action the server is allowed to send. Kept as an
# explicit allow-list so command_validation (see commands.py) can
# reject anything unexpected before it ever reaches the network.
SUPPORTED_ACTIONS = {
    "SCROLL_UP",
    "SCROLL_DOWN",
    "CLICK",
    "PLAY_PAUSE",
    "SWIPE_LEFT",
    "SWIPE_RIGHT",
    "BACK",
    "HOME",
    "VOLUME_UP",
    "VOLUME_DOWN",
}


class ProtocolError(Exception):
    pass


def new_command_id() -> str:
    return f"cmd_{uuid.uuid4().hex[:12]}"


def build_command(action: str, confidence: float = 1.0, extra: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    if action not in SUPPORTED_ACTIONS:
        raise ProtocolError(f"Unsupported action: {action}")
    msg = {
        "type": MessageType.COMMAND,
        "id": new_command_id(),
        "action": action,
        "confidence": round(float(confidence), 3),
        "timestamp": int(time.time() * 1000),
        "version": PROTOCOL_VERSION,
    }
    if extra:
        msg["extra"] = extra
    return msg


def build_ack(command_id: str, status: str = "success", detail: str = "") -> Dict[str, Any]:
    return {
        "type": MessageType.ACK,
        "id": command_id,
        "status": status,   # "success" | "failed" | "unsupported"
        "detail": detail,
        "timestamp": int(time.time() * 1000),
    }


def build_error(message: str, code: str = "generic_error") -> Dict[str, Any]:
    return {
        "type": MessageType.ERROR,
        "code": code,
        "message": message,
        "timestamp": int(time.time() * 1000),
    }


def build_auth_result(success: bool, session_token: Optional[str] = None, reason: str = "") -> Dict[str, Any]:
    payload = {
        "type": MessageType.AUTH_RESULT,
        "success": success,
        "timestamp": int(time.time() * 1000),
    }
    if success:
        payload["session_token"] = session_token
    else:
        payload["reason"] = reason
    return payload


def build_heartbeat() -> Dict[str, Any]:
    return {"type": MessageType.HEARTBEAT, "timestamp": int(time.time() * 1000)}


def build_heartbeat_ack() -> Dict[str, Any]:
    return {"type": MessageType.HEARTBEAT_ACK, "timestamp": int(time.time() * 1000)}


def encode(message: Dict[str, Any]) -> str:
    return json.dumps(message, separators=(",", ":"))


def decode(raw: str) -> Dict[str, Any]:
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as e:
        raise ProtocolError(f"Invalid JSON: {e}") from e
    if not isinstance(data, dict) or "type" not in data:
        raise ProtocolError("Message missing required 'type' field")
    return data
