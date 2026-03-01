package com.jia.android.receiver

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.media.AudioManager
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.util.Log
import android.view.KeyEvent
import org.json.JSONObject

/**
 * HardwareButtonReceiver - Captures Volume and Power button triggers
 * 
 * This receiver detects specific button patterns to trigger JIA activation:
 * - Triple-press Volume Up: Activate JIA voice mode
 * - Volume Up + Volume Down simultaneous: Emergency trigger
 * - Long-press Volume Down + Power: Force activation even in Doze mode
 * 
 * Note: Power button events require special permissions and may not be fully
 * reliable on all Android versions due to security restrictions.
 */
class HardwareButtonReceiver : BroadcastReceiver() {

    companion object {
        private const val TAG = "HardwareButtonReceiver"
        
        // Timing constants (milliseconds)
        private const val MULTI_PRESS_INTERVAL = 500L
        private const val LONG_PRESS_THRESHOLD = 800L
        
        // Action commands
        const val ACTION_JIA_ACTIVATE = "com.jia.action.ACTIVATE"
        const val ACTION_JIA_EMERGENCY = "com.jia.action.EMERGENCY"
        const val ACTION_JIA_FORCE_ACTIVATE = "com.jia.action.FORCE_ACTIVATE"
        
        // Button state tracking
        private var volumeUpPressCount = 0
        private var lastVolumeUpTime = 0L
        private var volumeDownPressed = false
        private var volumeUpPressed = false
        private var powerPressed = false
        
        private val handler = Handler(Looper.getMainLooper())
        private var resetRunnable: Runnable? = null
    }

    override fun onReceive(context: Context, intent: Intent) {
        when (intent.action) {
            // Volume button events (via AudioManager reflection or ordered broadcasts)
            Intent.ACTION_MEDIA_BUTTON -> handleMediaButton(context, intent)
            
            // Custom actions from internal capture
            "com.jia.internal.VOLUME_UP" -> handleVolumeUp(context)
            "com.jia.internal.VOLUME_DOWN" -> handleVolumeDown(context)
            "com.jia.internal.POWER_PRESS" -> handlePowerPress(context)
            
            // Screen on/off for context
            Intent.ACTION_SCREEN_ON -> handleScreenOn(context)
            Intent.ACTION_SCREEN_OFF -> handleScreenOff(context)
        }
    }

    /**
     * Handle media button events (headset controls)
     */
    private fun handleMediaButton(context: Context, intent: Intent) {
        val keyEvent = if (android.os.Build.VERSION.SDK_INT >= android.os.Build.VERSION_CODES.TIRAMISU) {
            intent.getParcelableExtra(Intent.EXTRA_KEY_EVENT, KeyEvent::class.java)
        } else {
            @Suppress("DEPRECATION")
            intent.getParcelableExtra(Intent.EXTRA_KEY_EVENT)
        } ?: return

        when (keyEvent.keyCode) {
            KeyEvent.KEYCODE_MEDIA_PLAY_PAUSE,
            KeyEvent.KEYCODE_HEADSETHOOK -> {
                if (keyEvent.action == KeyEvent.ACTION_DOWN) {
                    detectHeadsetPattern(context)
                }
            }
        }
    }

    /**
     * Volume Up button handler
     */
    private fun handleVolumeUp(context: Context) {
        val currentTime = SystemClock.elapsedRealtime()
        volumeUpPressed = true
        
        // Check for simultaneous Volume Down press (emergency)
        if (volumeDownPressed) {
            triggerEmergency(context)
            resetState()
            return
        }

        // Triple-press detection
        if (currentTime - lastVolumeUpTime < MULTI_PRESS_INTERVAL) {
            volumeUpPressCount++
        } else {
            volumeUpPressCount = 1
        }
        lastVolumeUpTime = currentTime

        // Schedule reset
        resetRunnable?.let { handler.removeCallbacks(it) }
        resetRunnable = Runnable { resetState() }
        handler.postDelayed(resetRunnable!!, MULTI_PRESS_INTERVAL + 100)

        // Check for triple press
        if (volumeUpPressCount >= 3) {
            triggerActivation(context, "triple_volume_up")
            resetState()
        }
    }

    /**
     * Volume Down button handler
     */
    private fun handleVolumeDown(context: Context) {
        volumeDownPressed = true
        
        // Check for simultaneous Volume Up press (emergency)
        if (volumeUpPressed) {
            triggerEmergency(context)
            resetState()
            return
        }

        // Check for Power button combination
        if (powerPressed) {
            triggerForceActivate(context)
            resetState()
            return
        }

        // Schedule reset
        handler.postDelayed({ volumeDownPressed = false }, MULTI_PRESS_INTERVAL)
    }

    /**
     * Power button handler
     */
    private fun handlePowerPress(context: Context) {
        powerPressed = true
        
        // Check for Volume Down combination
        if (volumeDownPressed) {
            triggerForceActivate(context)
            resetState()
            return
        }

        // Schedule reset
        handler.postDelayed({ powerPressed = false }, MULTI_PRESS_INTERVAL)
    }

    /**
     * Handle headset button patterns
     */
    private var headsetPressCount = 0
    private var lastHeadsetPressTime = 0L

    private fun detectHeadsetPattern(context: Context) {
        val currentTime = SystemClock.elapsedRealtime()
        
        if (currentTime - lastHeadsetPressTime < MULTI_PRESS_INTERVAL) {
            headsetPressCount++
        } else {
            headsetPressCount = 1
        }
        lastHeadsetPressTime = currentTime

        // Double-tap headset to activate
        if (headsetPressCount >= 2) {
            triggerActivation(context, "headset_double_tap")
            headsetPressCount = 0
        }

        // Reset after interval
        handler.postDelayed({ headsetPressCount = 0 }, MULTI_PRESS_INTERVAL + 100)
    }

    /**
     * Trigger standard JIA activation
     */
    private fun triggerActivation(context: Context, triggerMethod: String) {
        Log.i(TAG, "JIA activation triggered: $triggerMethod")
        
        val activationData = JSONObject().apply {
            put("trigger_method", triggerMethod)
            put("timestamp", System.currentTimeMillis())
            put("type", "standard_activation")
        }

        val intent = Intent(ACTION_JIA_ACTIVATE).apply {
            setPackage(context.packageName)
            putExtra("activation_data", activationData.toString())
        }
        
        context.sendBroadcast(intent)
        
        // Also notify the service directly
        val serviceIntent = Intent(context, JiaForegroundService::class.java).apply {
            action = "ACTIVATE"
            putExtra("data", activationData.toString())
        }
        context.startService(serviceIntent)
    }

    /**
     * Trigger emergency mode
     */
    private fun triggerEmergency(context: Context) {
        Log.i(TAG, "JIA emergency triggered")
        
        val emergencyData = JSONObject().apply {
            put("trigger_method", "volume_combo")
            put("timestamp", System.currentTimeMillis())
            put("type", "emergency")
        }

        val intent = Intent(ACTION_JIA_EMERGENCY).apply {
            setPackage(context.packageName)
            putExtra("emergency_data", emergencyData.toString())
        }
        
        context.sendBroadcast(intent)
    }

    /**
     * Trigger force activation (bypass Doze mode)
     */
    private fun triggerForceActivate(context: Context) {
        Log.i(TAG, "JIA force activation triggered")
        
        val forceData = JSONObject().apply {
            put("trigger_method", "power_volume_combo")
            put("timestamp", System.currentTimeMillis())
            put("type", "force_activation")
        }

        val intent = Intent(ACTION_JIA_FORCE_ACTIVATE).apply {
            setPackage(context.packageName)
            putExtra("force_data", forceData.toString())
        }
        
        context.sendBroadcast(intent)
    }

    /**
     * Handle screen on event
     */
    private fun handleScreenOn(context: Context) {
        val intent = Intent("com.jia.action.SCREEN_STATE").apply {
            putExtra("state", "on")
        }
        context.sendBroadcast(intent)
    }

    /**
     * Handle screen off event
     */
    private fun handleScreenOff(context: Context) {
        val intent = Intent("com.jia.action.SCREEN_STATE").apply {
            putExtra("state", "off")
        }
        context.sendBroadcast(intent)
    }

    /**
     * Reset button state
     */
    private fun resetState() {
        volumeUpPressCount = 0
        volumeUpPressed = false
        volumeDownPressed = false
        powerPressed = false
        lastVolumeUpTime = 0L
        resetRunnable = null
    }
}
