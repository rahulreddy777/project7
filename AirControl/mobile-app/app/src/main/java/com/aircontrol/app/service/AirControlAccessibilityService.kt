package com.aircontrol.app.service

import android.accessibilityservice.AccessibilityService
import android.accessibilityservice.GestureDescription
import android.graphics.Path
import android.util.DisplayMetrics
import android.view.accessibility.AccessibilityEvent
import com.aircontrol.app.net.Actions

/**
 * Executes commands that require system-wide interaction — scrolling,
 * swiping, BACK, and HOME — using Android's gesture dispatch API,
 * which is only available to an enabled Accessibility Service. This
 * is the same mechanism used by screen readers and switch-access
 * tools; there is no private/undocumented API involved.
 *
 * Explicitly NOT implemented here: CLICK and PLAY_PAUSE are handled
 * in MainActivity/foreground app context instead, because a location-
 * less "tap" dispatched blindly by an accessibility service is far
 * less reliable than performGlobalAction or a foreground media-session
 * call — see MainActivity.handleCommand() for that logic.
 *
 * What this service can and cannot do:
 *   CAN:  scroll up/down, swipe left/right, go back, go home
 *   CANNOT: read what's on screen (canRetrieveWindowContent=false),
 *           tap specific on-screen elements, or act when disabled
 *           in Settings > Accessibility.
 */
class AirControlAccessibilityService : AccessibilityService() {

    companion object {
        // Set by MainActivity once the service is confirmed running,
        // so we have a single, simple way to check "is the service
        // actually available right now" from the rest of the app.
        var instance: AirControlAccessibilityService? = null
            private set

        private const val SCROLL_DURATION_MS = 260L
        private const val SWIPE_DURATION_MS = 220L
    }

    override fun onServiceConnected() {
        super.onServiceConnected()
        instance = this
    }

    override fun onDestroy() {
        super.onDestroy()
        instance = null
    }

    override fun onAccessibilityEvent(event: AccessibilityEvent?) {
        // We deliberately don't inspect window content — see
        // canRetrieveWindowContent="false" in accessibility_service_config.xml.
    }

    override fun onInterrupt() {}

    fun perform(action: String): Boolean {
        return when (action) {
            Actions.SCROLL_UP -> dispatchScroll(up = true)
            Actions.SCROLL_DOWN -> dispatchScroll(up = false)
            Actions.SWIPE_LEFT -> dispatchSwipe(leftward = true)
            Actions.SWIPE_RIGHT -> dispatchSwipe(leftward = false)
            Actions.BACK -> performGlobalAction(GLOBAL_ACTION_BACK)
            Actions.HOME -> performGlobalAction(GLOBAL_ACTION_HOME)
            else -> false // CLICK / PLAY_PAUSE / VOLUME_* handled elsewhere
        }
    }

    private fun screenSize(): Pair<Int, Int> {
        val dm: DisplayMetrics = resources.displayMetrics
        return dm.widthPixels to dm.heightPixels
    }

    private fun dispatchScroll(up: Boolean): Boolean {
        val (w, h) = screenSize()
        val startY = if (up) h * 0.75f else h * 0.25f
        val endY = if (up) h * 0.25f else h * 0.75f
        val x = w * 0.5f

        val path = Path().apply {
            moveTo(x, startY)
            lineTo(x, endY)
        }
        val gesture = GestureDescription.Builder()
            .addStroke(GestureDescription.StrokeDescription(path, 0, SCROLL_DURATION_MS))
            .build()
        return dispatchGesture(gesture, null, null)
    }

    private fun dispatchSwipe(leftward: Boolean): Boolean {
        val (w, h) = screenSize()
        val y = h * 0.5f
        val startX = if (leftward) w * 0.8f else w * 0.2f
        val endX = if (leftward) w * 0.2f else w * 0.8f

        val path = Path().apply {
            moveTo(startX, y)
            lineTo(endX, y)
        }
        val gesture = GestureDescription.Builder()
            .addStroke(GestureDescription.StrokeDescription(path, 0, SWIPE_DURATION_MS))
            .build()
        return dispatchGesture(gesture, null, null)
    }
}
