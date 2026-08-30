"""
mobile/server.py
===================
Local-network-only WebSocket server. Runs in its own background
thread (with its own asyncio event loop) so it never blocks the
OpenCV/MediaPipe main loop. Exposes a small synchronous API
(`start`, `stop`, `send_command`, `is_connected`) that the rest of
AirControl calls from the main thread.

Connection lifecycle
---------------------
    connect -> hello -> auth (pairing code) -> auth_result(success)
        -> [ command / ack / heartbeat / heartbeat_ack ]* -> disconnect

Only one phone is treated as "the" active client at a time in this
reference implementation; extending to multiple simultaneous phones
just means keying `self._client` by connection id instead of holding
a single reference.
"""

import asyncio
import logging
import threading
import time
from typing import Optional

import websockets
from websockets.server import WebSocketServerProtocol

from config import CONFIG
from mobile import protocol
from mobile.pairing import PairingManager, get_local_ip

logger = logging.getLogger("aircontrol.mobile.server")


class MobileServer:
    def __init__(self, on_status_change=None, on_command_ack=None):
        self.pairing = PairingManager()
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._thread: Optional[threading.Thread] = None
        self._server = None
        self._client: Optional[WebSocketServerProtocol] = None
        self._client_authed = False
        self._last_heartbeat_recv = 0.0
        self._running = False

        # Callbacks into the rest of the app (called from the server's
        # event loop thread — keep them fast/non-blocking, or hop back
        # to the main thread via a queue if you need heavy work).
        self.on_status_change = on_status_change or (lambda connected: None)
        self.on_command_ack = on_command_ack or (lambda cmd_id, status: None)

    # ------------------------------------------------------------------ #
    # Public, thread-safe API
    # ------------------------------------------------------------------ #

    @property
    def host(self) -> str:
        return get_local_ip()

    @property
    def port(self) -> int:
        return CONFIG.network.port

    def is_connected(self) -> bool:
        return self._client is not None and self._client_authed

    def new_pairing_code(self):
        return self.pairing.generate_code()

    def start(self):
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()

    def stop(self):
        self._running = False
        if self._loop and self._server:
            asyncio.run_coroutine_threadsafe(self._shutdown(), self._loop)
        if self._thread:
            self._thread.join(timeout=3)

    def send_command(self, action: str, confidence: float = 1.0, extra: Optional[dict] = None) -> bool:
        """Fire-and-forget send from the main (gesture-processing)
        thread. Returns False immediately if no authenticated client
        is connected — callers should treat mobile delivery as
        best-effort and never block gesture processing on it."""
        if not self.is_connected() or self._loop is None:
            return False
        try:
            message = protocol.build_command(action, confidence, extra)
        except protocol.ProtocolError as e:
            logger.warning("Refused to send invalid command: %s", e)
            return False

        asyncio.run_coroutine_threadsafe(self._send_raw(message), self._loop)
        return True

    # ------------------------------------------------------------------ #
    # Event loop / server internals
    # ------------------------------------------------------------------ #

    def _run_loop(self):
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        try:
            self._loop.run_until_complete(self._serve())
        finally:
            self._loop.close()

    async def _serve(self):
        self._server = await websockets.serve(
            self._handle_client, CONFIG.network.host, CONFIG.network.port
        )
        logger.info("AirControl mobile server listening on %s:%s", CONFIG.network.host, CONFIG.network.port)
        try:
            while self._running:
                await asyncio.sleep(0.5)
        finally:
            self._server.close()
            await self._server.wait_closed()

    async def _shutdown(self):
        if self._client is not None:
            try:
                await self._client.close()
            except Exception:
                pass
        if self._server is not None:
            self._server.close()

    async def _send_raw(self, message: dict):
        if self._client is None:
            return
        try:
            await self._client.send(protocol.encode(message))
        except websockets.exceptions.ConnectionClosed:
            self._on_disconnect()

    def _on_disconnect(self):
        self._client = None
        self._client_authed = False
        self.on_status_change(False)

    # ------------------------------------------------------------------ #
    # Per-connection handler
    # ------------------------------------------------------------------ #

    async def _handle_client(self, websocket: WebSocketServerProtocol):
        remote = websocket.remote_address
        logger.info("Incoming connection from %s", remote)

        # Reject a second simultaneous phone rather than silently
        # displacing the first one.
        if self._client is not None:
            await websocket.send(protocol.encode(
                protocol.build_error("Another device is already connected", "already_connected")
            ))
            await websocket.close()
            return

        self._client = websocket
        self._client_authed = False
        self._last_heartbeat_recv = time.time()

        try:
            async for raw in websocket:
                await self._on_message(websocket, raw)
        except websockets.exceptions.ConnectionClosed:
            pass
        finally:
            if self._client is websocket:
                self._on_disconnect()
            logger.info("Connection closed for %s", remote)

    async def _on_message(self, websocket: WebSocketServerProtocol, raw: str):
        try:
            msg = protocol.decode(raw)
        except protocol.ProtocolError as e:
            await websocket.send(protocol.encode(protocol.build_error(str(e), "bad_message")))
            return

        msg_type = msg.get("type")

        if msg_type == protocol.MessageType.HELLO:
            return  # nothing required beyond logging; auth is the real gate

        if msg_type == protocol.MessageType.AUTH:
            await self._handle_auth(websocket, msg)
            return

        # Everything below requires prior authentication.
        if not self._client_authed:
            await websocket.send(protocol.encode(
                protocol.build_error("Not authenticated", "unauthenticated")
            ))
            await websocket.close()
            return

        if msg_type == protocol.MessageType.HEARTBEAT:
            self._last_heartbeat_recv = time.time()
            await websocket.send(protocol.encode(protocol.build_heartbeat_ack()))

        elif msg_type == protocol.MessageType.ACK:
            self.on_command_ack(msg.get("id"), msg.get("status"))

        elif msg_type == protocol.MessageType.DISCONNECT:
            await websocket.close()

        else:
            await websocket.send(protocol.encode(
                protocol.build_error(f"Unknown message type: {msg_type}", "unknown_type")
            ))

    async def _handle_auth(self, websocket: WebSocketServerProtocol, msg: dict):
        pairing_code = msg.get("pairing_code", "")
        session_token = msg.get("session_token")

        authed = False
        if session_token and self.pairing.verify_session_token(session_token):
            authed = True
        elif pairing_code and self.pairing.verify_code(pairing_code):
            authed = True
            session_token = self.pairing.issue_session_token()

        if authed:
            self._client_authed = True
            await websocket.send(protocol.encode(
                protocol.build_auth_result(True, session_token=session_token)
            ))
            self.on_status_change(True)
        else:
            await websocket.send(protocol.encode(
                protocol.build_auth_result(False, reason="invalid_or_expired_code")
            ))
            await websocket.close()
