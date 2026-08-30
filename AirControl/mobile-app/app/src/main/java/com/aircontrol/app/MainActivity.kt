package com.aircontrol.app

import android.content.Context
import android.media.AudioManager
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.view.KeyEvent
import android.widget.Toast
import androidx.appcompat.app.AppCompatActivity
import com.aircontrol.app.databinding.ActivityMainBinding
import com.aircontrol.app.net.AirControlClient
import com.aircontrol.app.net.Actions
import com.aircontrol.app.net.Command
import com.aircontrol.app.service.AirControlAccessibilityService
import com.aircontrol.app.ui.PermissionsExplainer
import com.google.zxing.integration.android.IntentIntegrator
import org.json.JSONObject

class MainActivity : AppCompatActivity(), AirControlClient.Listener {

    private lateinit var binding: ActivityMainBinding
    private lateinit var client: AirControlClient
    private val mainHandler = Handler(Looper.getMainLooper())

    // Simple play/pause toggle state used to decide what a bare CLICK
    // means when a video/media surface is in the foreground — see
    // handleCommand() for the reasoning.
    private var isMediaPlaying = false

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        binding = ActivityMainBinding.inflate(layoutInflater)
        setContentView(binding.root)

        client = AirControlClient(this)

        binding.connectButton.setOnClickListener { onConnectClicked() }
        binding.scanQrButton.setOnClickListener { launchQrScanner() }

        checkAccessibilityService()
    }

    override fun onResume() {
        super.onResume()
        checkAccessibilityService()
    }

    override fun onDestroy() {
        super.onDestroy()
        client.disconnect()
    }

    // ------------------------------------------------------------------ //
    // Connection UI
    // ------------------------------------------------------------------ //

    private fun onConnectClicked() {
        if (client.isConnected) {
            client.disconnect()
            binding.connectButton.text = getString(R.string.btn_connect)
            binding.statusText.text = getString(R.string.status_disconnected)
            return
        }

        val host = binding.ipInput.text.toString().trim()
        val port = binding.portInput.text.toString().trim().toIntOrNull()
        val code = binding.codeInput.text.toString().trim()

        if (host.isEmpty() || port == null || code.length < 4) {
            Toast.makeText(this, "Enter a valid IP, port, and pairing code", Toast.LENGTH_SHORT).show()
            return
        }

        client.connect(host, port, code)
    }

    private fun launchQrScanner() {
        IntentIntegrator(this)
            .setPrompt("Scan the AirControl pairing QR code")
            .setOrientationLocked(true)
            .initiateScan()
    }

    override fun onActivityResult(requestCode: Int, resultCode: Int, data: android.content.Intent?) {
        val result = IntentIntegrator.parseActivityResult(requestCode, resultCode, data)
        if (result?.contents != null) {
            try {
                val payload = JSONObject(result.contents)
                binding.ipInput.setText(payload.optString("host"))
                binding.portInput.setText(payload.optInt("port", 8765).toString())
                binding.codeInput.setText(payload.optString("pairing_code"))
                Toast.makeText(this, "QR scanned — tap CONNECT", Toast.LENGTH_SHORT).show()
            } catch (e: Exception) {
                Toast.makeText(this, "Unrecognized QR code", Toast.LENGTH_SHORT).show()
            }
        } else {
            super.onActivityResult(requestCode, resultCode, data)
        }
    }

    private fun checkAccessibilityService() {
        val enabled = PermissionsExplainer.isAccessibilityServiceEnabled(this)
        if (!enabled) {
            binding.accessibilityWarning.visibility = android.view.View.VISIBLE
            binding.accessibilityWarning.text =
                "Accessibility Service is OFF — scroll/swipe/back/home won't work until it's enabled."
            binding.accessibilityWarning.setOnClickListener {
                PermissionsExplainer.explainAndRequest(this)
            }
        } else {
            binding.accessibilityWarning.visibility = android.view.View.GONE
        }
    }

    // ------------------------------------------------------------------ //
    // AirControlClient.Listener
    // ------------------------------------------------------------------ //

    override fun onConnected() {
        mainHandler.post {
            binding.statusText.text = getString(R.string.status_connected)
            binding.connectButton.text = getString(R.string.btn_disconnect)
        }
    }

    override fun onDisconnected(reason: String) {
        mainHandler.post {
            binding.statusText.text = getString(R.string.status_disconnected)
            binding.connectButton.text = getString(R.string.btn_connect)
        }
    }

    override fun onAuthFailed(reason: String) {
        mainHandler.post {
            Toast.makeText(this, "Pairing failed: $reason", Toast.LENGTH_LONG).show()
        }
    }

    override fun onCommand(command: Command) {
        val handled = handleCommand(command)
        client.sendAck(command.id, if (handled) "success" else "failed")
        mainHandler.post {
            binding.lastCommandValue.text = command.action
            binding.confidenceValue.text = "${(command.confidence * 100).toInt()}%"
        }
    }

    override fun onError(message: String) {
        mainHandler.post {
            Toast.makeText(this, "AirControl: $message", Toast.LENGTH_SHORT).show()
        }
    }

    // ------------------------------------------------------------------ //
    // Command dispatch
    // ------------------------------------------------------------------ //

    /**
     * Returns true if the command was actually performed. Scroll,
     * swipe, back, and home go through the Accessibility Service
     * (system-wide gesture dispatch). Click/play-pause and volume are
     * handled here directly since they don't need window-independent
     * gesture dispatch.
     */
    private fun handleCommand(command: Command): Boolean {
        return when (command.action) {
            Actions.SCROLL_UP, Actions.SCROLL_DOWN,
            Actions.SWIPE_LEFT, Actions.SWIPE_RIGHT,
            Actions.BACK, Actions.HOME -> {
                val service = AirControlAccessibilityService.instance
                service?.perform(command.action) ?: run {
                    mainHandler.post { checkAccessibilityService() }
                    false
                }
            }
            Actions.CLICK -> {
                // A bare CLICK is ambiguous: on a media/video surface
                // it should toggle play/pause; anywhere else it should
                // behave like a tap. We don't have reliable, permission-
                // free visibility into "is a video currently playing" on
                // stock Android, so AirControl treats CLICK as a
                // play/pause toggle sent via the media session key event
                // — the same signal a Bluetooth headset button sends —
                // which every standard video/audio app already handles.
                sendMediaKey(KeyEvent.KEYCODE_MEDIA_PLAY_PAUSE)
                isMediaPlaying = !isMediaPlaying
                true
            }
            Actions.PLAY_PAUSE -> {
                sendMediaKey(KeyEvent.KEYCODE_MEDIA_PLAY_PAUSE)
                true
            }
            Actions.VOLUME_UP -> {
                adjustVolume(raise = true)
                true
            }
            Actions.VOLUME_DOWN -> {
                adjustVolume(raise = false)
                true
            }
            else -> false
        }
    }

    private fun sendMediaKey(keyCode: Int) {
        val audioManager = getSystemService(Context.AUDIO_SERVICE) as AudioManager
        audioManager.dispatchMediaKeyEvent(KeyEvent(KeyEvent.ACTION_DOWN, keyCode))
        audioManager.dispatchMediaKeyEvent(KeyEvent(KeyEvent.ACTION_UP, keyCode))
    }

    private fun adjustVolume(raise: Boolean) {
        val audioManager = getSystemService(Context.AUDIO_SERVICE) as AudioManager
        val direction = if (raise) AudioManager.ADJUST_RAISE else AudioManager.ADJUST_LOWER
        audioManager.adjustStreamVolume(AudioManager.STREAM_MUSIC, direction, AudioManager.FLAG_SHOW_UI)
    }
}
