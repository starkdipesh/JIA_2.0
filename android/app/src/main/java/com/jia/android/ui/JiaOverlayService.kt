package com.jia.android.ui

import android.annotation.SuppressLint
import android.app.Service
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.graphics.PixelFormat
import android.os.Build
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.util.Log
import android.view.Gravity
import android.view.LayoutInflater
import android.view.MotionEvent
import android.view.View
import android.view.WindowManager
import android.widget.FrameLayout
import android.widget.ImageView
import android.widget.ProgressBar
import android.widget.TextView
import com.jia.android.R
import org.json.JSONObject

/**
 * JiaOverlayService - System Alert Window overlay for Android
 * 
 * Displays a floating UI that appears above all other apps when JIA is activated.
 * Supports:
 * - Voice input visualization
 * - Command execution feedback
 * - Draggable position
 * - Auto-dismiss with timeout
 */
class JiaOverlayService : Service() {

    companion object {
        private const val TAG = "JiaOverlayService"
        private const val AUTO_DISMISS_DELAY = 10000L // 10 seconds
        private const val FADE_ANIMATION_DURATION = 300L
    }

    private lateinit var windowManager: WindowManager
    private var overlayView: View? = null
    private var windowLayoutParams: WindowManager.LayoutParams? = null
    
    private val handler = Handler(Looper.getMainLooper())
    private var dismissRunnable: Runnable? = null
    
    // UI Components
    private var statusText: TextView? = null
    private var listeningIndicator: ProgressBar? = null
    private var jiaIcon: ImageView? = null
    private var resultContainer: FrameLayout? = null

    private val overlayReceiver = object : BroadcastReceiver() {
        override fun onReceive(context: Context, intent: Intent) {
            when (intent.action) {
                "com.jia.action.SHOW_OVERLAY" -> {
                    val data = intent.getStringExtra("activation_data")
                    showOverlay(data)
                }
                "com.jia.action.HIDE_OVERLAY" -> hideOverlay()
                "com.jia.action.UPDATE_STATUS" -> {
                    val status = intent.getStringExtra("status") ?: return
                    updateStatus(status)
                }
                "com.jia.action.SHOW_RESULT" -> {
                    val result = intent.getStringExtra("result") ?: return
                    showResult(result)
                }
            }
        }
    }

    override fun onCreate() {
        super.onCreate()
        Log.i(TAG, "Overlay service created")
        
        windowManager = getSystemService(Context.WINDOW_SERVICE) as WindowManager
        
        // Register broadcast receiver
        val filter = IntentFilter().apply {
            addAction("com.jia.action.SHOW_OVERLAY")
            addAction("com.jia.action.HIDE_OVERLAY")
            addAction("com.jia.action.UPDATE_STATUS")
            addAction("com.jia.action.SHOW_RESULT")
        }
        registerReceiver(overlayReceiver, filter)
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        return START_NOT_STICKY
    }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onDestroy() {
        super.onDestroy()
        unregisterReceiver(overlayReceiver)
        hideOverlay()
    }

    /**
     * Create and show the overlay window
     */
    @SuppressLint("InflateParams")
    private fun showOverlay(activationData: String?) {
        // Remove existing overlay if present
        hideOverlay()

        try {
            // Inflate overlay layout
            overlayView = LayoutInflater.from(this).inflate(R.layout.jia_overlay, null)
            
            // Initialize UI components
            statusText = overlayView?.findViewById(R.id.status_text)
            listeningIndicator = overlayView?.findViewById(R.id.listening_indicator)
            jiaIcon = overlayView?.findViewById(R.id.jia_icon)
            resultContainer = overlayView?.findViewById(R.id.result_container)

            // Set initial status
            updateStatus("Listening...")
            
            // Parse activation data if available
            activationData?.let { data ->
                try {
                    val json = JSONObject(data)
                    val triggerMethod = json.optString("trigger_method", "unknown")
                    Log.d(TAG, "Overlay shown for trigger: $triggerMethod")
                } catch (e: Exception) {
                    Log.e(TAG, "Failed to parse activation data", e)
                }
            }

            // Configure window parameters
            val layoutType = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY
            } else {
                @Suppress("DEPRECATION")
                WindowManager.LayoutParams.TYPE_SYSTEM_ALERT
            }

            windowLayoutParams = WindowManager.LayoutParams(
                WindowManager.LayoutParams.WRAP_CONTENT,
                WindowManager.LayoutParams.WRAP_CONTENT,
                layoutType,
                WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or
                        WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL or
                        WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN,
                PixelFormat.TRANSLUCENT
            ).apply {
                gravity = Gravity.TOP or Gravity.CENTER_HORIZONTAL
                x = 0
                y = 100 // Offset from top
                
                // Allow touch events for dragging
                flags = flags and WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE.inv()
            }

            // Add touch listener for dragging
            setupDragBehavior()

            // Add the view to window manager
            windowManager.addView(overlayView, windowLayoutParams)

            // Schedule auto-dismiss
            scheduleAutoDismiss()

            Log.i(TAG, "Overlay shown successfully")

        } catch (e: Exception) {
            Log.e(TAG, "Failed to show overlay", e)
        }
    }

    /**
     * Set up drag behavior for the overlay
     */
    private fun setupDragBehavior() {
        var initialX = 0
        var initialY = 0
        var touchX = 0f
        var touchY = 0f

        overlayView?.setOnTouchListener { _, event ->
            when (event.action) {
                MotionEvent.ACTION_DOWN -> {
                    initialX = windowLayoutParams?.x ?: 0
                    initialY = windowLayoutParams?.y ?: 0
                    touchX = event.rawX
                    touchY = event.rawY
                    true
                }
                MotionEvent.ACTION_MOVE -> {
                    val deltaX = (event.rawX - touchX).toInt()
                    val deltaY = (event.rawY - touchY).toInt()
                    
                    windowLayoutParams?.x = initialX + deltaX
                    windowLayoutParams?.y = initialY + deltaY
                    
                    // Update position
                    overlayView?.let { view ->
                        windowManager.updateViewLayout(view, windowLayoutParams)
                    }
                    true
                }
                else -> false
            }
        }
    }

    /**
     * Hide and remove the overlay
     */
    private fun hideOverlay() {
        overlayView?.let { view ->
            try {
                // Fade out animation
                view.animate()
                    .alpha(0f)
                    .setDuration(FADE_ANIMATION_DURATION)
                    .withEndAction {
                        try {
                            windowManager.removeView(view)
                        } catch (e: Exception) {
                            Log.e(TAG, "Error removing overlay view", e)
                        }
                        overlayView = null
                    }
                    .start()
            } catch (e: Exception) {
                Log.e(TAG, "Error hiding overlay", e)
                try {
                    windowManager.removeView(view)
                } catch (e2: Exception) {
                    // Ignore
                }
                overlayView = null
            }
        }

        // Cancel auto-dismiss
        dismissRunnable?.let { handler.removeCallbacks(it) }
        dismissRunnable = null
    }

    /**
     * Update status text in overlay
     */
    private fun updateStatus(status: String) {
        statusText?.text = status
        
        when (status.lowercase()) {
            "listening..." -> {
                listeningIndicator?.visibility = View.VISIBLE
                jiaIcon?.setImageResource(R.drawable.ic_jia_listening)
            }
            "processing..." -> {
                listeningIndicator?.visibility = View.VISIBLE
                jiaIcon?.setImageResource(R.drawable.ic_jia_processing)
            }
            "done" -> {
                listeningIndicator?.visibility = View.GONE
                jiaIcon?.setImageResource(R.drawable.ic_jia_ready)
            }
            else -> {
                listeningIndicator?.visibility = View.VISIBLE
            }
        }
    }

    /**
     * Show command result in overlay
     */
    private fun showResult(result: String) {
        try {
            val json = JSONObject(result)
            val action = json.getString("action")
            val success = json.optBoolean("success", true)
            val message = json.optString("message", "")

            resultContainer?.visibility = View.VISIBLE
            
            val resultText = resultContainer?.findViewById<TextView>(R.id.result_text)
            resultText?.text = message
            
            val resultIcon = resultContainer?.findViewById<ImageView>(R.id.result_icon)
            resultIcon?.setImageResource(
                if (success) android.R.drawable.ic_dialog_info
                else android.R.drawable.ic_dialog_alert
            )

            updateStatus(if (success) "Done" else "Failed")
            
            // Extend auto-dismiss time for results
            scheduleAutoDismiss(5000L)

        } catch (e: Exception) {
            Log.e(TAG, "Failed to show result", e)
        }
    }

    /**
     * Schedule auto-dismiss of overlay
     */
    private fun scheduleAutoDismiss(delayMs: Long = AUTO_DISMISS_DELAY) {
        // Cancel existing
        dismissRunnable?.let { handler.removeCallbacks(it) }
        
        // Schedule new
        dismissRunnable = Runnable {
            hideOverlay()
        }
        handler.postDelayed(dismissRunnable!!, delayMs)
    }

    /**
     * Check if overlay permission is granted
     */
    fun canDrawOverlays(): Boolean {
        return if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
            android.provider.Settings.canDrawOverlays(this)
        } else {
            true
        }
    }
}
