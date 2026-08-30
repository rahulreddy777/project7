package com.aircontrol.app.net

import android.os.Handler
import android.os.Looper
import okhttp3.*
import okio.ByteString
import org.json.JSONObject
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean

/**
 * Owns the connection to the laptop's AirControl WebSocket server:
 * connect -> auth (pairing code, then session token on future
 * reconnects) -> heartbeat -> command handling -> auto-reconnect on
 * drop. Never crashes the app on connection loss — callbacks just
 * report status changes so the UI (and any active AccessibilityService
 * action dispatch) can react.
 */
class AirControlClient(
    private val listener: Listener
) {
    interface Listener {
        fun onConnected()
        fun onDisconnected(reason: String)
        fun onAuthFailed(reason: String)
        fun onCommand(command: Command)
        fun onError(message: String)
    }

    private val client = OkHttpClient.Builder()
        .readTimeout(0, TimeUnit.MILLISECONDS) // WebSocket: no read timeout
        .build()

    private var webSocket: WebSocket? = null
    private val mainHandler = Handler(Looper.getMainLooper())
    private val heartbeatRunnable = object : Runnable {
        override fun run() {
            send(buildHeartbeat())
            mainHandler.postDelayed(this, HEARTBEAT_INTERVAL_MS)
        }
    }

    private var host: String = ""
    private var port: Int = 0
    private var pairingCode: String? = null
    private var sessionToken: String? = null
    private val shouldReconnect = AtomicBoolean(false)
    private var reconnectAttempt = 0

    val isConnected get() = webSocket != null

    fun connect(host: String, port: Int, pairingCode: String) {
        this.host = host
        this.port = port
        this.pairingCode = pairingCode
        this.sessionToken = null
        shouldReconnect.set(true)
        reconnectAttempt = 0
        openSocket()
    }

    fun disconnect() {
        shouldReconnect.set(false)
        mainHandler.removeCallbacks(heartbeatRunnable)
        webSocket?.let {
            send(buildDisconnect())
            it.close(1000, "client_disconnect")
        }
        webSocket = null
    }

    fun sendAck(commandId: String, status: String, detail: String = "") {
        send(buildAck(commandId, status, detail))
    }

    private fun openSocket() {
        val url = "ws://$host:$port"
        val request = Request.Builder().url(url).build()
        webSocket = client.newWebSocket(request, object : WebSocketListener() {
            override fun onOpen(ws: WebSocket, response: Response) {
                reconnectAttempt = 0
                ws.send(buildHello().toString())
                ws.send(buildAuth(pairingCode, sessionToken).toString())
            }

            override fun onMessage(ws: WebSocket, text: String) {
                handleMessage(text)
            }

            override fun onMessage(ws: WebSocket, bytes: ByteString) {
                handleMessage(bytes.utf8())
            }

            override fun onClosing(ws: WebSocket, code: Int, reason: String) {
                ws.close(1000, null)
            }

            override fun onClosed(ws: WebSocket, code: Int, reason: String) {
                webSocket = null
                mainHandler.removeCallbacks(heartbeatRunnable)
                listener.onDisconnected(reason)
                maybeReconnect()
            }

            override fun onFailure(ws: WebSocket, t: Throwable, response: Response?) {
                webSocket = null
                mainHandler.removeCallbacks(heartbeatRunnable)
                listener.onDisconnected(t.message ?: "connection_failed")
                maybeReconnect()
            }
        })
    }

    private fun maybeReconnect() {
        if (!shouldReconnect.get()) return
        reconnectAttempt++
        val delayMs = (RECONNECT_BASE_MS * reconnectAttempt).coerceAtMost(MAX_RECONNECT_MS)
        mainHandler.postDelayed({
            if (shouldReconnect.get()) openSocket()
        }, delayMs)
    }

    private fun handleMessage(text: String) {
        val json = try {
            JSONObject(text)
        } catch (e: Exception) {
            listener.onError("Malformed message from laptop")
            return
        }

        when (json.optString("type")) {
            MessageType.AUTH_RESULT -> {
                val success = json.optBoolean("success", false)
                if (success) {
                    sessionToken = json.optString("session_token", null)
                    mainHandler.post(heartbeatRunnable)
                    listener.onConnected()
                } else {
                    listener.onAuthFailed(json.optString("reason", "unknown"))
                    disconnect()
                }
            }
            MessageType.COMMAND -> {
                val command = parseCommand(json)
                if (command == null) {
                    val id = json.optString("id", "")
                    if (id.isNotEmpty()) sendAck(id, "unsupported")
                } else {
                    listener.onCommand(command)
                }
            }
            MessageType.HEARTBEAT_ACK -> {
                // liveness confirmed, nothing else to do
            }
            MessageType.ERROR -> {
                listener.onError(json.optString("message", "server_error"))
            }
        }
    }

    private fun send(payload: JSONObject) {
        webSocket?.send(payload.toString())
    }

    companion object {
        private const val HEARTBEAT_INTERVAL_MS = 5000L
        private const val RECONNECT_BASE_MS = 2000L
        private const val MAX_RECONNECT_MS = 20000L
    }
}
