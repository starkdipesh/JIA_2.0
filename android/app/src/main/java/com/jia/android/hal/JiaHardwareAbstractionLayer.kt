package com.jia.android.hal

import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.hardware.usb.UsbDevice
import android.hardware.usb.UsbDeviceConnection
import android.hardware.usb.UsbManager
import android.util.Log
import com.felhr.usbserial.UsbSerialDevice
import com.felhr.usbserial.UsbSerialInterface
import org.json.JSONObject
import java.util.concurrent.ConcurrentLinkedQueue
import java.util.concurrent.atomic.AtomicBoolean

/**
 * JiaHardwareAbstractionLayer - Unified USB/Serial HAL for Android
 *
 * Provides cross-platform USB communication with Arduino/ESP32 devices.
 * Handles device detection, connection management, and protocol translation.
 */
class JiaHardwareAbstractionLayer(private val context: Context) {

    companion object {
        private const val TAG = "JiaHAL"
        private const val ACTION_USB_PERMISSION = "com.jia.android.USB_PERMISSION"
        private const val DEFAULT_BAUD_RATE = 115200
        private const val DATA_BITS = UsbSerialInterface.DATA_BITS_8
        private const val STOP_BITS = UsbSerialInterface.STOP_BITS_1
        private const val PARITY = UsbSerialInterface.PARITY_NONE
    }

    // USB Manager
    private val usbManager: UsbManager = context.getSystemService(Context.USB_SERVICE) as UsmManager

    // Device state
    private var connectedDevice: UsbDevice? = null
    private var usbConnection: UsbDeviceConnection? = null
    private var serialPort: UsbSerialDevice? = null

    // Communication
    private val commandQueue = ConcurrentLinkedQueue<String>()
    private val isRunning = AtomicBoolean(false)
    private var responseCallback: ((String) -> Unit)? = null

    // Supported vendor/product ID pairs
    private val supportedDevices = mapOf(
        // Arduino Uno
        Pair(0x2341, 0x0043) to "Arduino Uno",
        // Arduino Mega
        Pair(0x2341, 0x0010) to "Arduino Mega",
        // ESP32 DevKit (CP210x)
        Pair(0x10C4, 0xEA60) to "ESP32 DevKit",
        // FT232R
        Pair(0x0403, 0x6001) to "FT232R",
        // CH340
        Pair(0x1A86, 0x7523) to "CH340"
    )

    /**
     * USB Device receiver for attach/detach events
     */
    private val usbReceiver = object : BroadcastReceiver() {
        override fun onReceive(context: Context, intent: Intent) {
            when (intent.action) {
                UsbManager.ACTION_USB_DEVICE_ATTACHED -> {
                    val device = if (android.os.Build.VERSION.SDK_INT >= android.os.Build.VERSION_CODES.TIRAMISU) {
                        intent.getParcelableExtra(UsbManager.EXTRA_DEVICE, UsbDevice::class.java)
                    } else {
                        @Suppress("DEPRECATION")
                        intent.getParcelableExtra(UsbManager.EXTRA_DEVICE)
                    }
                    device?.let { onDeviceAttached(it) }
                }
                UsbManager.ACTION_USB_DEVICE_DETACHED -> {
                    val device = if (android.os.Build.VERSION.SDK_INT >= android.os.Build.VERSION_CODES.TIRAMISU) {
                        intent.getParcelableExtra(UsbManager.EXTRA_DEVICE, UsbDevice::class.java)
                    } else {
                        @Suppress("DEPRECATION")
                        intent.getParcelableExtra(UsbManager.EXTRA_DEVICE)
                    }
                    device?.let { onDeviceDetached(it) }
                }
                ACTION_USB_PERMISSION -> {
                    val granted = intent.getBooleanExtra(UsbManager.EXTRA_PERMISSION_GRANTED, false)
                    val device = if (android.os.Build.VERSION.SDK_INT >= android.os.Build.VERSION_CODES.TIRAMISU) {
                        intent.getParcelableExtra(UsbManager.EXTRA_DEVICE, UsbDevice::class.java)
                    } else {
                        @Suppress("DEPRECATION")
                        intent.getParcelableExtra(UsbManager.EXTRA_DEVICE)
                    }
                    if (granted && device != null) {
                        connectToDevice(device)
                    } else {
                        Log.w(TAG, "USB permission denied")
                    }
                }
            }
        }
    }

    /**
     * Initialize HAL and register USB receiver
     */
    fun initialize() {
        val filter = IntentFilter().apply {
            addAction(UsbManager.ACTION_USB_DEVICE_ATTACHED)
            addAction(UsbManager.ACTION_USB_DEVICE_DETACHED)
            addAction(ACTION_USB_PERMISSION)
        }
        context.registerReceiver(usbReceiver, filter)

        // Check for already connected devices
        checkExistingDevices()
    }

    /**
     * Check for already connected USB devices
     */
    private fun checkExistingDevices() {
        val deviceList = usbManager.deviceList
        for (device in deviceList.values) {
            if (isSupportedDevice(device)) {
                Log.i(TAG, "Found existing device: ${device.deviceName}")
                requestPermission(device)
                break
            }
        }
    }

    /**
     * Check if device is in supported list
     */
    private fun isSupportedDevice(device: UsbDevice): Boolean {
        val key = Pair(device.vendorId, device.productId)
        return supportedDevices.containsKey(key)
    }

    /**
     * Get device name from VID/PID
     */
    private fun getDeviceName(device: UsbDevice): String {
        val key = Pair(device.vendorId, device.productId)
        return supportedDevices[key] ?: "Unknown Device"
    }

    /**
     * Handle USB device attachment
     */
    private fun onDeviceAttached(device: UsbDevice) {
        Log.i(TAG, "USB device attached: ${device.deviceName} (VID: ${device.vendorId}, PID: ${device.productId})")

        if (isSupportedDevice(device)) {
            requestPermission(device)
        }
    }

    /**
     * Handle USB device detachment
     */
    private fun onDeviceDetached(device: UsbDevice) {
        Log.i(TAG, "USB device detached: ${device.deviceName}")

        if (connectedDevice?.deviceId == device.deviceId) {
            disconnect()
        }
    }

    /**
     * Request USB permission from user
     */
    private fun requestPermission(device: UsbDevice) {
        val permissionIntent = PendingIntent.getBroadcast(
            context,
            0,
            Intent(ACTION_USB_PERMISSION),
            PendingIntent.FLAG_IMMUTABLE
        )
        usbManager.requestPermission(device, permissionIntent)
    }

    /**
     * Connect to USB device and initialize serial port
     */
    private fun connectToDevice(device: UsbDevice) {
        try {
            val connection = usbManager.openDevice(device)
            if (connection == null) {
                Log.e(TAG, "Failed to open USB device")
                return
            }

            this.usbConnection = connection
            this.connectedDevice = device

            // Find serial interface
            val serialPort = UsbSerialDevice.createUsbSerialDevice(device, connection)
            if (serialPort == null) {
                Log.e(TAG, "Failed to create serial device")
                connection.close()
                return
            }

            this.serialPort = serialPort

            // Open serial port
            val opened = serialPort.open()
            if (!opened) {
                Log.e(TAG, "Failed to open serial port")
                return
            }

            // Configure serial parameters
            serialPort.setBaudRate(DEFAULT_BAUD_RATE)
            serialPort.setDataBits(DATA_BITS)
            serialPort.setStopBits(STOP_BITS)
            serialPort.setParity(PARITY)
            serialPort.setFlowControl(UsbSerialInterface.FLOW_CONTROL_OFF)

            // Set read callback
            serialPort.read(object : UsbSerialInterface.UsbReadCallback {
                override fun onReceivedData(data: ByteArray) {
                    val received = String(data, Charsets.UTF_8)
                    handleReceivedData(received)
                }
            })

            isRunning.set(true)

            Log.i(TAG, "Connected to ${getDeviceName(device)}")

            // Send initialization command
            sendCommand("INIT")

        } catch (e: Exception) {
            Log.e(TAG, "Connection error", e)
            disconnect()
        }
    }

    /**
     * Handle incoming serial data
     */
    private fun handleReceivedData(data: String) {
        Log.d(TAG, "Received: $data")

        // Parse JSON response from device
        try {
            // Handle line-buffered data (may receive partial lines)
            val lines = data.split("\n")
            for (line in lines) {
                val trimmed = line.trim()
                if (trimmed.isNotEmpty()) {
                    try {
                        val json = JSONObject(trimmed)
                        responseCallback?.invoke(trimmed)
                    } catch (e: Exception) {
                        // Not JSON, treat as raw response
                        responseCallback?.invoke(trimmed)
                    }
                }
            }
        } catch (e: Exception) {
            Log.e(TAG, "Error handling received data", e)
        }
    }

    /**
     * Send command to connected device
     */
    fun sendCommand(command: String, parameters: JSONObject? = null): Boolean {
        if (!isRunning.get() || serialPort == null) {
            Log.w(TAG, "Cannot send command - not connected")
            return false
        }

        return try {
            val message = if (parameters != null) {
                JSONObject().apply {
                    put("cmd", command)
                    put("params", parameters)
                }.toString()
            } else {
                JSONObject().apply {
                    put("cmd", command)
                }.toString()
            }

            val data = (message + "\n").toByteArray(Charsets.UTF_8)
            serialPort?.write(data)

            Log.d(TAG, "Sent: $message")
            true
        } catch (e: Exception) {
            Log.e(TAG, "Failed to send command", e)
            false
        }
    }

    /**
     * Send motor control command
     */
    fun controlMotor(motorId: Int, speed: Int, direction: Boolean): Boolean {
        val params = JSONObject().apply {
            put("motor_id", motorId)
            put("speed", speed.coerceIn(0, 255))
            put("direction", if (direction) 1 else 0)
        }
        return sendCommand("MOTOR", params)
    }

    /**
     * Send servo control command
     */
    fun controlServo(servoId: Int, angle: Int): Boolean {
        val params = JSONObject().apply {
            put("servo_id", servoId)
            put("angle", angle.coerceIn(0, 180))
        }
        return sendCommand("SERVO", params)
    }

    /**
     * Read sensor value
     */
    fun readSensor(sensorId: Int): Boolean {
        val params = JSONObject().apply {
            put("sensor_id", sensorId)
        }
        return sendCommand("SENSOR", params)
    }

    /**
     * Set pin mode and value
     */
    fun digitalWrite(pin: Int, value: Boolean): Boolean {
        val params = JSONObject().apply {
            put("pin", pin)
            put("value", if (value) 1 else 0)
        }
        return sendCommand("DIGITAL_WRITE", params)
    }

    /**
     * Read digital pin
     */
    fun digitalRead(pin: Int): Boolean {
        val params = JSONObject().apply {
            put("pin", pin)
        }
        return sendCommand("DIGITAL_READ", params)
    }

    /**
     * Set analog output (PWM)
     */
    fun analogWrite(pin: Int, value: Int): Boolean {
        val params = JSONObject().apply {
            put("pin", pin)
            put("value", value.coerceIn(0, 255))
        }
        return sendCommand("ANALOG_WRITE", params)
    }

    /**
     * Read analog pin
     */
    fun analogRead(pin: Int): Boolean {
        val params = JSONObject().apply {
            put("pin", pin)
        }
        return sendCommand("ANALOG_READ", params)
    }

    /**
     * Set callback for device responses
     */
    fun setResponseCallback(callback: (String) -> Unit) {
        this.responseCallback = callback
    }

    /**
     * Check if device is connected
     */
    fun isConnected(): Boolean {
        return isRunning.get() && serialPort != null
    }

    /**
     * Get connected device info
     */
    fun getDeviceInfo(): JSONObject? {
        val device = connectedDevice ?: return null

        return JSONObject().apply {
            put("device_name", getDeviceName(device))
            put("vendor_id", device.vendorId)
            put("product_id", device.productId)
            put("device_id", device.deviceId)
            put("serial_number", device.serialNumber ?: "N/A")
            put("manufacturer", device.manufacturerName ?: "N/A")
            put("product_name", device.productName ?: "N/A")
        }
    }

    /**
     * Disconnect from device
     */
    fun disconnect() {
        isRunning.set(false)

        try {
            serialPort?.close()
            usbConnection?.close()
        } catch (e: Exception) {
            Log.e(TAG, "Error during disconnect", e)
        }

        serialPort = null
        usbConnection = null
        connectedDevice = null

        Log.i(TAG, "Disconnected")
    }

    /**
     * Cleanup and release resources
     */
    fun shutdown() {
        disconnect()
        try {
            context.unregisterReceiver(usbReceiver)
        } catch (e: Exception) {
            // Already unregistered
        }
    }
}
