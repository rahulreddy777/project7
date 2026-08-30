package com.aircontrol.app.net

import org.json.JSONObject

/**
 * Mirrors AirControl/mobile/protocol.py exactly. Keep both files in
 * sync manually — this is the Android-side single source of truth
 * for message shapes so the app and the laptop server never drift
 * apart on the wire format.
 */
object MessageType {
    const val HELLO = "hello"
    const val AUTH = "auth"
    const val AUTH_RESULT = "auth_result"
    const val HEARTBEAT = "heartbeat"
    const val HEARTBEAT_ACK = "heartbeat_ack"
    const val COMMAND = "command"
    const val ACK = "ack"
    const val ERROR = "error"
    const val DISCONNECT = "disconnect"
}

object Actions {
    const val SCROLL_UP = "SCROLL_UP"
    const val SCROLL_DOWN = "SCROLL_DOWN"
    const val CLICK = "CLICK"
    const val PLAY_PAUSE = "PLAY_PAUSE"
    const val SWIPE_LEFT = "SWIPE_LEFT"
    const val SWIPE_RIGHT = "SWIPE_RIGHT"
    const val BACK = "BACK"
    const val HOME = "HOME"
    const val VOLUME_UP = "VOLUME_UP"
    const val VOLUME_DOWN = "VOLUME_DOWN"

    val ALL = setOf(
        SCROLL_UP, SCROLL_DOWN, CLICK, PLAY_PAUSE, SWIPE_LEFT,
        SWIPE_RIGHT, BACK, HOME, VOLUME_UP, VOLUME_DOWN
    )
}

data class Command(
    val id: String,
    val action: String,
    val confidence: Double,
    val timestamp: Long
)

/** Parses an incoming "command" message. Returns null (and the
 * caller should send an "error" ack) if the action is not one we
 * recognize — never execute an unvalidated action string. */
fun parseCommand(json: JSONObject): Command? {
    val action = json.optString("action", "")
    if (action !in Actions.ALL) return null
    return Command(
        id = json.optString("id", ""),
        action = action,
        confidence = json.optDouble("confidence", 0.0),
        timestamp = json.optLong("timestamp", 0L)
    )
}

fun buildHello(): JSONObject = JSONObject().apply {
    put("type", MessageType.HELLO)
    put("timestamp", System.currentTimeMillis())
}

fun buildAuth(pairingCode: String?, sessionToken: String?): JSONObject = JSONObject().apply {
    put("type", MessageType.AUTH)
    if (!pairingCode.isNullOrBlank()) put("pairing_code", pairingCode)
    if (!sessionToken.isNullOrBlank()) put("session_token", sessionToken)
    put("timestamp", System.currentTimeMillis())
}

fun buildHeartbeat(): JSONObject = JSONObject().apply {
    put("type", MessageType.HEARTBEAT)
    put("timestamp", System.currentTimeMillis())
}

fun buildAck(commandId: String, status: String, detail: String = ""): JSONObject = JSONObject().apply {
    put("type", MessageType.ACK)
    put("id", commandId)
    put("status", status) // "success" | "failed" | "unsupported"
    put("detail", detail)
    put("timestamp", System.currentTimeMillis())
}

fun buildDisconnect(): JSONObject = JSONObject().apply {
    put("type", MessageType.DISCONNECT)
    put("timestamp", System.currentTimeMillis())
}
