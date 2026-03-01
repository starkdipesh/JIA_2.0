package com.jia.android.receiver

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.media.AudioManager
import android.os.Build
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.os.PowerManager
import android.os.SystemClock
import android.util.Log
import androidx.core.app.NotificationCompat
import com.jia.android.service.JiaSystemScanner
import org.json.JSONObject

/**
 * JiaForegroundService - Persistent service that coordinates all JIA Android components
 * 
 * Responsibilities:
 * 1. Maintain foreground notification for persistent operation
 * 2. Monitor hardware buttons via AudioManager reflection
 * 3. Coordinate with JiaSystemScanner (AccessibilityService)
 * 4. Manage overlay UI lifecycle
 * 5. Handle IPC with JIA Core
 */
class JiaForegroundService : Service() {

    companion object {
        private const val TAG = "JiaForegroundService"
        private const val NOTIFICATION_ID = 1001
        private const val CHANNEL_ID = "jia_core_channel"
        
        const val ACTION_START = "com.jia.action.START"
        const val ACTION_STOP = "com.jia.action.STOP"
        const val ACTION_ACTIVATE = "com.jia.action.ACTIVATE"
    }

    private lateinit var hardwareReceiver: HardwareButtonReceiver
    private lateinit var audioManager: AudioManager
    private var wakeLock: PowerManager.WakeLock? = null
    
    // Volume button monitoring
    private val handler = Handler(Looper.getMainLooper())
    private var volumeMonitorRunnable: Runnable? = null
    private var lastVolumeUp = 0
    private var lastVolumeDown = 0

    override fun onCreate() {
        super.onCreate()
        Log.i(TAG, "Foreground service created")
        
        // Initialize components
        audioManager = getSystemService(Context.AUDIO_SERVICE) as AudioManager
        hardwareReceiver = HardwareButtonReceiver()
        
        // Create notification channel
        createNotificationChannel()
        
        // Register hardware receiver
        registerHardwareReceiver()
        
        // Acquire wake lock for persistent operation
        acquireWakeLock()
        
        // Start volume button monitoring
        startVolumeMonitoring()
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        when (intent?.action) {
            ACTION_START -> {
                Log.i(TAG, "Starting JIA foreground service")
                startForeground(NOTIFICATION_ID, buildNotification())
            }
            ACTION_STOP -> {
                Log.i(TAG, "Stopping JIA foreground service")
                stopSelf()
            }
            ACTION_ACTIVATE -> {
                val data = intent.getStringExtra("data")
                handleActivation(data)
            }
        }
        
        return START_STICKY // Restart if killed
    }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onDestroy() {
        super.onDestroy()
        Log.i(TAG, "Foreground service destroyed")
        
        // Cleanup
        unregisterReceiver(hardwareReceiver)
        volumeMonitorRunnable?.let { handler.removeCallbacks(it) }
        wakeLock?.release()
        
        // Restart service if it was killed (unless explicit stop)
        val restartIntent = Intent(applicationContext, JiaForegroundService::class.java).apply {
            action = ACTION_START
        }
        startService(restartIntent)
    }

    /**
     * Create notification channel for Android O+
     */
    private fun createNotificationChannel() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val channel = NotificationChannel(
                CHANNEL_ID,
                "JIA Core Service",
                NotificationManager.IMPORTANCE_LOW
            ).apply {
                description = "JIA AI Assistant persistent service"
                setShowBadge(false)
            }
            
            val notificationManager = getSystemService(NotificationManager::class.java)
            notificationManager.createNotificationChannel(channel)
        }
    }

    /**
     * Build persistent notification
     */
    private fun buildNotification(): Notification {
        val contentIntent = PendingIntent.getActivity(
            this,
            0,
            packageManager.getLaunchIntentForPackage(packageName),
            PendingIntent.FLAG_IMMUTABLE
        )

        return NotificationCompat.Builder(this, CHANNEL_ID)
            .setContentTitle("JIA Assistant")
            .setContentText("Tap to open • Triple-press Volume Up to activate")
            .setSmallIcon(android.R.drawable.ic_btn_speak_now) // Replace with actual icon
            .setContentIntent(contentIntent)
            .setOngoing(true)
            .setCategory(NotificationCompat.CATEGORY_SERVICE)
            .setPriority(NotificationCompat.PRIORITY_LOW)
            .build()
    }

    /**
     * Register hardware button receiver
     */
    private fun registerHardwareReceiver() {
        val filter = IntentFilter().apply {
            addAction(Intent.ACTION_SCREEN_ON)
            addAction(Intent.ACTION_SCREEN_OFF)
            addAction(Intent.ACTION_MEDIA_BUTTON)
            addAction("com.jia.internal.VOLUME_UP")
            addAction("com.jia.internal.VOLUME_DOWN")
            addAction("com.jia.internal.POWER_PRESS")
        }
        
        registerReceiver(hardwareReceiver, filter)
    }

    /**
     * Acquire partial wake lock to keep CPU running
     */
    private fun acquireWakeLock() {
        val powerManager = getSystemService(Context.POWER_SERVICE) as PowerManager
        wakeLock = powerManager.newWakeLock(
            PowerManager.PARTIAL_WAKE_LOCK,
            "JIA::ForegroundLock"
        ).apply {
            setReferenceCounted(false)
            acquire(24 * 60 * 60 * 1000L) // 24 hours
        }
    }

    /**
     * Monitor volume button changes (fallback method)
     * Uses polling to detect volume changes that might indicate button presses
     */
    private fun startVolumeMonitoring() {
        volumeMonitorRunnable = object : Runnable {
            override fun run() {
                try {
                    val currentVolumeUp = audioManager.getStreamVolume(AudioManager.STREAM_MUSIC)
                    val currentVolumeDown = audioManager.getStreamVolume(AudioManager.STREAM_RING)
                    
                    // Detect changes (simplified - actual implementation would track deltas)
                    if (currentVolumeUp != lastVolumeUp) {
                        handleVolumeChange("up", currentVolumeUp > lastVolumeUp)
                    }
                    if (currentVolumeDown != lastVolumeDown) {
                        handleVolumeChange("down", currentVolumeDown > lastVolumeDown)
                    }
                    
                    lastVolumeUp = currentVolumeUp
                    lastVolumeDown = currentVolumeDown
                    
                } catch (e: Exception) {
                    Log.e(TAG, "Volume monitoring error", e)
                }
                
                // Continue monitoring
                handler.postDelayed(this, 100) // 100ms polling
            }
        }
        
        handler.post(volumeMonitorRunnable!!)
    }

    /**
     * Handle detected volume changes
     */
    private var lastVolumeChangeTime = 0L
    private var volumeChangeCount = 0
    
    private fun handleVolumeChange(direction: String, isIncrease: Boolean) {
        val currentTime = SystemClock.elapsedRealtime()
        
        // Reset counter if too much time passed
        if (currentTime - lastVolumeChangeTime > 500) {
            volumeChangeCount = 0
        }
        
        lastVolumeChangeTime = currentTime
        volumeChangeCount++
        
        // Detect triple press pattern
        if (volumeChangeCount >= 3 && direction == "up") {
            Log.i(TAG, "Triple volume press detected via monitoring")
            
            val intent = Intent(HardwareButtonReceiver.ACTION_JIA_ACTIVATE).apply {
                putExtra("activation_data", JSONObject().apply {
                    put("trigger_method", "volume_monitor_triple")
                    put("timestamp", System.currentTimeMillis())
                }.toString())
            }
            sendBroadcast(intent)
            
            volumeChangeCount = 0
        }
    }

    /**
     * Handle activation request
     */
    private fun handleActivation(data: String?) {
        Log.i(TAG, "Handling activation: $data")
        
        // Show overlay UI
        val overlayIntent = Intent("com.jia.action.SHOW_OVERLAY").apply {
            putExtra("activation_data", data)
        }
        sendBroadcast(overlayIntent)
        
        // Request immediate context from AccessibilityService
        requestScreenContext()
    }

    /**
     * Request screen context from JiaSystemScanner
     */
    private fun requestScreenContext() {
        // AccessibilityService doesn't support direct binding from other services
        // We use a broadcast to request context
        val intent = Intent("com.jia.action.REQUEST_CONTEXT")
        sendBroadcast(intent)
    }
}
