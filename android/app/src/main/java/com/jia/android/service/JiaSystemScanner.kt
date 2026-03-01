package com.jia.android.service

import android.accessibilityservice.AccessibilityService
import android.accessibilityservice.AccessibilityServiceInfo
import android.content.Intent
import android.graphics.Rect
import android.os.Build
import android.os.Bundle
import android.os.IBinder
import android.os.RemoteException
import android.util.Log
import android.view.accessibility.AccessibilityEvent
import android.view.accessibility.AccessibilityNodeInfo
import com.jia.core.ipc.IJiaCoreCallback
import com.jia.core.ipc.IJiaCoreInterface
import org.json.JSONArray
import org.json.JSONObject

/**
 * JiaSystemScanner - Android Accessibility Service
 * 
 * Core responsibilities:
 * 1. Capture screen context via Accessibility API
 * 2. Parse UI node tree for semantic understanding
 * 3. Forward screen context to JIA Core via AIDL
 * 4. Receive Core commands and execute accessibility actions
 */
class JiaSystemScanner : AccessibilityService() {

    companion object {
        private const val TAG = "JiaSystemScanner"
        private const val MAX_NODE_DEPTH = 5
        private const val MAX_NODES = 50

        // Command types
        const val CMD_WAKE_WORD = "WAKE_WORD"
        const val CMD_SCREEN_CONTEXT = "SCREEN_CONTEXT"
        const val CMD_HW_EVENT = "HW_EVENT"
        const val CMD_VOICE_INPUT = "VOICE_INPUT"
        const val CMD_EXECUTE_ACTION = "EXECUTE_ACTION"
    }

    private var coreInterface: IJiaCoreInterface? = null
    private var isCoreConnected = false
    private val screenContextBuffer = StringBuilder()

    /**
     * AIDL Callback implementation for receiving Core responses
     */
    private val coreCallback = object : IJiaCoreCallback.Stub() {
        override fun onCoreResponse(actionType: String, payload: String) {
            Log.d(TAG, "Core response: $actionType - $payload")
            handleCoreAction(actionType, payload)
        }

        override fun onWakeWordDetected(confidence: Float) {
            Log.d(TAG, "Wake word detected: $confidence")
            // Trigger overlay UI activation
            sendBroadcast(Intent("com.jia.action.SHOW_OVERLAY"))
        }

        override fun onRequestUserInput(prompt: String) {
            Log.d(TAG, "Requesting user input: $prompt")
            // Show voice input dialog
            val intent = Intent("com.jia.action.REQUEST_VOICE_INPUT").apply {
                putExtra("prompt", prompt)
            }
            sendBroadcast(intent)
        }

        override fun onError(errorCode: Int, errorMessage: String) {
            Log.e(TAG, "Core error $errorCode: $errorMessage")
        }
    }

    override fun onServiceConnected() {
        super.onServiceConnected()
        Log.i(TAG, "JiaSystemScanner connected")

        // Configure accessibility service info
        serviceInfo = AccessibilityServiceInfo().apply {
            eventTypes = AccessibilityEvent.TYPE_WINDOW_STATE_CHANGED or
                    AccessibilityEvent.TYPE_WINDOW_CONTENT_CHANGED or
                    AccessibilityEvent.TYPE_VIEW_CLICKED or
                    AccessibilityEvent.TYPE_VIEW_FOCUSED
            feedbackType = AccessibilityServiceInfo.FEEDBACK_GENERIC
            flags = AccessibilityServiceInfo.FLAG_REPORT_VIEW_IDS or
                    AccessibilityServiceInfo.FLAG_RETRIEVE_INTERACTIVE_WINDOWS
            notificationTimeout = 100
        }

        // Bind to Core service
        bindToCoreService()
    }

    override fun onAccessibilityEvent(event: AccessibilityEvent) {
        when (event.eventType) {
            AccessibilityEvent.TYPE_WINDOW_STATE_CHANGED -> {
                // New window/app opened
                captureFullContext(event)
            }
            AccessibilityEvent.TYPE_WINDOW_CONTENT_CHANGED -> {
                // Content changed, do partial update
                if (shouldCapture()) {
                    captureFullContext(event)
                }
            }
            AccessibilityEvent.TYPE_VIEW_CLICKED,
            AccessibilityEvent.TYPE_VIEW_FOCUSED -> {
                // Track user interaction
                trackInteraction(event)
            }
        }
    }

    override fun onInterrupt() {
        Log.w(TAG, "Service interrupted")
    }

    override fun onBind(intent: Intent): IBinder? {
        return super.onBind(intent)
    }

    /**
     * Bind to the Core Service via AIDL
     */
    private fun bindToCoreService() {
        val intent = Intent().apply {
            setClassName("com.jia.core", "com.jia.core.service.JiaCoreService")
        }
        
        try {
            // In production, this would bind to the actual Core service
            // For now, we'll simulate the connection
            Log.i(TAG, "Binding to Core service...")
            
            // Note: In actual implementation, use:
            // bindService(intent, coreServiceConnection, Context.BIND_AUTO_CREATE)
        } catch (e: Exception) {
            Log.e(TAG, "Failed to bind to Core service", e)
        }
    }

    /**
     * Capture complete screen context
     */
    private fun captureFullContext(event: AccessibilityEvent) {
        val rootNode = rootInActiveWindow ?: return
        
        try {
            val context = buildContextJson(rootNode, event)
            sendContextToCore(context)
            
            // Recycle node to prevent memory leaks
            rootNode.recycle()
        } catch (e: Exception) {
            Log.e(TAG, "Error capturing context", e)
        }
    }

    /**
     * Build comprehensive context JSON from node tree
     */
    private fun buildContextJson(rootNode: AccessibilityNodeInfo, event: AccessibilityEvent): JSONObject {
        return JSONObject().apply {
            put("timestamp", System.currentTimeMillis())
            put("package_name", event.packageName?.toString() ?: "unknown")
            put("class_name", event.className?.toString() ?: "unknown")
            put("window_id", event.windowId)
            
            // Build UI tree
            val uiTree = JSONArray()
            traverseNodeTree(rootNode, uiTree, 0)
            put("ui_tree", uiTree)
            
            // Extract actionable elements
            val actionableElements = extractActionableElements(rootNode)
            put("actionable_elements", actionableElements)
            
            // Current window bounds
            val bounds = Rect()
            rootNode.getBoundsInScreen(bounds)
            put("window_bounds", JSONObject().apply {
                put("left", bounds.left)
                put("top", bounds.top)
                put("right", bounds.right)
                put("bottom", bounds.bottom)
            })
            
            // Screen dimensions
            put("screen_width", resources.displayMetrics.widthPixels)
            put("screen_height", resources.displayMetrics.heightPixels)
        }
    }

    /**
     * Recursively traverse node tree
     */
    private fun traverseNodeTree(
        node: AccessibilityNodeInfo,
        tree: JSONArray,
        depth: Int
    ) {
        if (depth > MAX_NODE_DEPTH || tree.length() >= MAX_NODES) return

        val nodeJson = JSONObject().apply {
            put("class", node.className?.toString() ?: "unknown")
            put("text", node.text?.toString() ?: "")
            put("content_description", node.contentDescription?.toString() ?: "")
            put("view_id_resource_name", node.viewIdResourceName ?: "")
            put("is_clickable", node.isClickable)
            put("is_focusable", node.isFocusable)
            put("is_editable", node.isEditable)
            put("is_visible", node.isVisibleToUser)
            put("depth", depth)
            
            val bounds = Rect()
            node.getBoundsInScreen(bounds)
            put("bounds", JSONObject().apply {
                put("left", bounds.left)
                put("top", bounds.top)
                put("right", bounds.right)
                put("bottom", bounds.bottom)
            })
            
            // Check for input type (EditText)
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                put("input_type", node.inputType)
            }
        }
        
        tree.put(nodeJson)

        // Recurse through children
        for (i in 0 until node.childCount) {
            val child = node.getChild(i) ?: continue
            traverseNodeTree(child, tree, depth + 1)
            child.recycle()
        }
    }

    /**
     * Extract actionable elements for quick reference
     */
    private fun extractActionableElements(rootNode: AccessibilityNodeInfo): JSONArray {
        val elements = JSONArray()
        findActionableElements(rootNode, elements, 0)
        return elements
    }

    private fun findActionableElements(
        node: AccessibilityNodeInfo,
        elements: JSONArray,
        depth: Int
    ) {
        if (depth > 3 || elements.length() >= 20) return

        if (node.isClickable || node.isFocusable || node.isEditable) {
            val element = JSONObject().apply {
                put("type", node.className?.toString() ?: "unknown")
                put("text", node.text?.toString() ?: "")
                put("content_description", node.contentDescription?.toString() ?: "")
                put("action", when {
                    node.isEditable -> "input"
                    node.isClickable -> "click"
                    node.isFocusable -> "focus"
                    else -> "none"
                })
                
                val bounds = Rect()
                node.getBoundsInScreen(bounds)
                put("center_x", (bounds.left + bounds.right) / 2)
                put("center_y", (bounds.top + bounds.bottom) / 2)
            }
            elements.put(element)
        }

        for (i in 0 until node.childCount) {
            val child = node.getChild(i) ?: continue
            findActionableElements(child, elements, depth + 1)
            child.recycle()
        }
    }

    /**
     * Send context to Core via AIDL
     */
    private fun sendContextToCore(context: JSONObject) {
        if (!isCoreConnected || coreInterface == null) {
            Log.w(TAG, "Core not connected, buffering context")
            screenContextBuffer.append(context.toString())
            return
        }

        try {
            coreInterface?.processCommand(CMD_SCREEN_CONTEXT, context.toString())
        } catch (e: RemoteException) {
            Log.e(TAG, "Failed to send context to Core", e)
            isCoreConnected = false
        }
    }

    /**
     * Handle actions received from Core
     */
    private fun handleCoreAction(actionType: String, payload: String) {
        when (actionType) {
            "CLICK_ELEMENT" -> executeClick(payload)
            "INPUT_TEXT" -> executeInput(payload)
            "SCROLL" -> executeScroll(payload)
            "NAVIGATE_BACK" -> performGlobalAction(GLOBAL_ACTION_BACK)
            "NAVIGATE_HOME" -> performGlobalAction(GLOBAL_ACTION_HOME)
            "SHOW_OVERLAY" -> {
                sendBroadcast(Intent("com.jia.action.SHOW_OVERLAY"))
            }
            "HARDWARE_CTRL" -> {
                // Forward to HAL service
                val intent = Intent("com.jia.action.HARDWARE_COMMAND").apply {
                    putExtra("payload", payload)
                }
                sendBroadcast(intent)
            }
        }
    }

    /**
     * Execute click action on specified element
     */
    private fun executeClick(payload: String) {
        try {
            val data = JSONObject(payload)
            val x = data.getInt("x")
            val y = data.getInt("y")
            
            // Use gesture API for precise clicking
            val path = android.graphics.Path().apply {
                moveTo(x.toFloat(), y.toFloat())
            }
            
            val gesture = android.accessibilityservice.GestureDescription.Builder()
                .addStroke(android.accessibilityservice.GestureDescription.StrokeDescription(
                    path, 0, 100
                ))
                .build()
            
            dispatchGesture(gesture, null, null)
        } catch (e: Exception) {
            Log.e(TAG, "Failed to execute click", e)
        }
    }

    /**
     * Execute text input action
     */
    private fun executeInput(payload: String) {
        try {
            val data = JSONObject(payload)
            val text = data.getString("text")
            
            val focusedNode = rootInActiveWindow?.findFocus(
                AccessibilityNodeInfo.FOCUS_INPUT
            ) ?: return

            val arguments = Bundle().apply {
                putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE, text)
            }
            
            focusedNode.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT, arguments)
            focusedNode.recycle()
        } catch (e: Exception) {
            Log.e(TAG, "Failed to execute input", e)
        }
    }

    /**
     * Execute scroll action
     */
    private fun executeScroll(payload: String) {
        try {
            val data = JSONObject(payload)
            val direction = data.getString("direction") // "up", "down", "left", "right"
            
            val action = when (direction) {
                "up" -> AccessibilityNodeInfo.ACTION_SCROLL_BACKWARD
                "down" -> AccessibilityNodeInfo.ACTION_SCROLL_FORWARD
                else -> AccessibilityNodeInfo.ACTION_SCROLL_FORWARD
            }
            
            val scrollableNode = findScrollableNode(rootInActiveWindow)
            scrollableNode?.performAction(action)
            scrollableNode?.recycle()
        } catch (e: Exception) {
            Log.e(TAG, "Failed to execute scroll", e)
        }
    }

    private fun findScrollableNode(node: AccessibilityNodeInfo?): AccessibilityNodeInfo? {
        if (node == null) return null
        if (node.isScrollable) return node
        
        for (i in 0 until node.childCount) {
            val child = node.getChild(i)
            val result = findScrollableNode(child)
            if (result != null) {
                return result
            }
            child?.recycle()
        }
        return null
    }

    /**
     * Track user interactions for context
     */
    private fun trackInteraction(event: AccessibilityEvent) {
        val interaction = JSONObject().apply {
            put("type", event.eventType)
            put("package_name", event.packageName?.toString())
            put("class_name", event.className?.toString())
            put("timestamp", System.currentTimeMillis())
        }
        
        // Send interaction event to Core
        try {
            coreInterface?.processCommand("USER_INTERACTION", interaction.toString())
        } catch (e: RemoteException) {
            Log.e(TAG, "Failed to send interaction", e)
        }
    }

    /**
     * Rate limiting for context capture
     */
    private var lastCaptureTime = 0L
    private fun shouldCapture(): Boolean {
        val now = System.currentTimeMillis()
        return if (now - lastCaptureTime > 500) { // Min 500ms between captures
            lastCaptureTime = now
            true
        } else {
            false
        }
    }

    /**
     * Public method for other services to request context
     */
    fun requestImmediateContext(): JSONObject? {
        val rootNode = rootInActiveWindow ?: return null
        return try {
            val event = AccessibilityEvent.obtain(AccessibilityEvent.TYPE_WINDOW_STATE_CHANGED)
            val context = buildContextJson(rootNode, event)
            rootNode.recycle()
            context
        } catch (e: Exception) {
            Log.e(TAG, "Error requesting context", e)
            null
        }
    }
}
