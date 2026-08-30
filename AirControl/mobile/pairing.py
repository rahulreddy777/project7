"""
mobile/pairing.py
====================
Handles device pairing: generates a short numeric pairing code and a
short-lived session token, renders a QR code for fast phone-side
connect, and validates authentication attempts from clients.

Security notes
--------------
* The pairing code is single-use and time-boxed (see
  NetworkConfig.pairing_token_ttl_seconds). After it expires, the
  laptop must display a new one.
* The QR payload intentionally contains ONLY connection info + the
  short-lived pairing code — never a permanent credential — so a
  captured QR image is useless after it expires.
* Once a phone authenticates with the pairing code, the server issues
  a session_token used for the rest of that connection (heartbeats,
  reconnects) instead of re-sending the pairing code around.
"""

import io
import secrets
import socket
import string
import time
from dataclasses import dataclass
from typing import Optional

from config import CONFIG

try:
    import qrcode
except ImportError:  # pragma: no cover - optional at runtime
    qrcode = None


def get_local_ip() -> str:
    """Best-effort discovery of the laptop's LAN IP (no packets are
    actually sent — this just asks the OS which interface would be
    used to reach an external address)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
    except OSError:
        ip = socket.gethostbyname(socket.gethostname())
    finally:
        s.close()
    return ip


@dataclass
class PairingSession:
    code: str
    created_at: float
    ttl_seconds: int
    consumed: bool = False

    def is_expired(self, now: Optional[float] = None) -> bool:
        now = now if now is not None else time.time()
        return (now - self.created_at) > self.ttl_seconds


class PairingManager:
    def __init__(self):
        self._current: Optional[PairingSession] = None
        self._session_tokens: dict[str, float] = {}  # token -> issued_at

    # --- Pairing code lifecycle -------------------------------------------------

    def generate_code(self) -> PairingSession:
        length = CONFIG.network.pairing_code_length
        code = "".join(secrets.choice(string.digits) for _ in range(length))
        self._current = PairingSession(
            code=code,
            created_at=time.time(),
            ttl_seconds=CONFIG.network.pairing_token_ttl_seconds,
        )
        return self._current

    def verify_code(self, submitted_code: str) -> bool:
        if self._current is None:
            return False
        if self._current.consumed or self._current.is_expired():
            return False
        if not secrets.compare_digest(submitted_code, self._current.code):
            return False
        self._current.consumed = True
        return True

    # --- Session tokens (post-pairing) ------------------------------------------

    def issue_session_token(self) -> str:
        token = secrets.token_urlsafe(24)
        self._session_tokens[token] = time.time()
        return token

    def verify_session_token(self, token: str) -> bool:
        issued_at = self._session_tokens.get(token)
        if issued_at is None:
            return False
        # Session tokens live for the life of the app run; laptop
        # restart invalidates all of them since the dict is in-memory.
        return True

    def revoke_session_token(self, token: str) -> None:
        self._session_tokens.pop(token, None)

    # --- QR ---------------------------------------------------------------------

    def build_qr_payload(self, host: str, port: int, pairing_code: str) -> str:
        import json
        return json.dumps({"host": host, "port": port, "pairing_code": pairing_code})

    def render_qr_png_bytes(self, payload: str) -> Optional[bytes]:
        if qrcode is None:
            return None
        img = qrcode.make(payload)
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return buf.getvalue()

    def render_qr_ascii(self, payload: str) -> str:
        """Terminal-friendly QR fallback when no display/GUI is present."""
        if qrcode is None:
            return "(install `qrcode` package to render a QR code)"
        qr = qrcode.QRCode(border=1)
        qr.add_data(payload)
        qr.make(fit=True)
        buf = io.StringIO()
        qr.print_ascii(out=buf, tty=False)
        return buf.getvalue()
