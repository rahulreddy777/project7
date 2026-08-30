package com.aircontrol.app.ui

import android.content.Context
import android.content.Intent
import android.provider.Settings
import android.text.TextUtils
import androidx.appcompat.app.AlertDialog
import com.aircontrol.app.R
import com.aircontrol.app.service.AirControlAccessibilityService

/**
 * Checks whether the Accessibility Service is enabled and, if not,
 * shows an explicit, plain-language dialog before deep-linking to
 * system settings. AirControl never enables the service on its own
 * behalf — Android does not allow that, by design, and this app does
 * not try to work around it.
 */
object PermissionsExplainer {

    fun isAccessibilityServiceEnabled(context: Context): Boolean {
        val expectedComponent = "${context.packageName}/${AirControlAccessibilityService::class.java.name}"
        val enabledServices = Settings.Secure.getString(
            context.contentResolver,
            Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES
        ) ?: return false

        val splitter = TextUtils.SimpleStringSplitter(':')
        splitter.setString(enabledServices)
        while (splitter.hasNext()) {
            if (splitter.next().equals(expectedComponent, ignoreCase = true)) return true
        }
        return false
    }

    fun explainAndRequest(context: Context, onDismiss: (() -> Unit)? = null) {
        AlertDialog.Builder(context)
            .setTitle(R.string.permission_rationale_title)
            .setMessage(R.string.permission_rationale_body)
            .setPositiveButton(R.string.btn_open_settings) { _, _ ->
                context.startActivity(Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS))
                onDismiss?.invoke()
            }
            .setNegativeButton(R.string.btn_not_now) { dialog, _ ->
                dialog.dismiss()
                onDismiss?.invoke()
            }
            .setCancelable(true)
            .show()
    }
}
