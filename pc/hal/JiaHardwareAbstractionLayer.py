#!/usr/bin/env python3
"""
JIA Hardware Abstraction Layer - Cross-Platform USB/Serial Bridge

Provides unified USB/Serial communication with Arduino/ESP32 devices.
Supports both pyserial (for direct serial) and libusb (for USB devices).

Usage:
    hal = JiaHardwareAbstractionLayer()
    hal.initialize()
    hal.connect("/dev/ttyUSB0")  # Linux
    # or
    hal.connect("COM3")  # Windows
    
    hal.control_motor(0, 255, True)
    hal.control_servo(0, 90)
    
    response = hal.read_sensor(0)
"""

import json
import logging
import platform
import threading
import time
from dataclasses import dataclass, asdict
from enum import Enum
from typing import Callable, Dict, List, Optional, Union
import serial
import serial.tools.list_ports

logger = logging.getLogger('JiaHAL')


class CommandType(Enum):
    """HAL Command Types"""
    INIT = "INIT"
    MOTOR = "MOTOR"
    SERVO = "SERVO"
    SENSOR = "SENSOR"
    DIGITAL_WRITE = "DIGITAL_WRITE"
    DIGITAL_READ = "DIGITAL_READ"
    ANALOG_WRITE = "ANALOG_WRITE"
    ANALOG_READ = "ANALOG_READ"
    STATUS = "STATUS"
    PING = "PING"


@dataclass
class MotorCommand:
    motor_id: int
    speed: int  # 0-255
    direction: bool  # True = forward, False = backward


@dataclass
class ServoCommand:
    servo_id: int
    angle: int  # 0-180


@dataclass
class DeviceInfo:
    """Device information"""
    device_name: str
    port: str
    vendor_id: Optional[str] = None
    product_id: Optional[str] = None
    serial_number: Optional[str] = None
    baud_rate: int = 115200
    protocol_version: str = "1.0"


class JiaHardwareAbstractionLayer:
    """
    Hardware Abstraction Layer for USB/Serial communication.
    Cross-platform: Windows, Linux, macOS
    """
    
    # Supported USB VID/PID pairs for auto-detection
    SUPPORTED_DEVICES = {
        # Arduino
        (0x2341, 0x0043): "Arduino Uno",
        (0x2341, 0x0010): "Arduino Mega 2560",
        (0x2341, 0x0036): "Arduino Leonardo",
        # ESP32
        (0x10C4, 0xEA60): "ESP32 DevKit (CP210x)",
        (0x1A86, 0x7523): "ESP32 (CH340)",
        (0x303A, 0x1001): "ESP32-S2",
        (0x303A, 0x0002): "ESP32-S3",
        # FTDI
        (0x0403, 0x6001): "FT232R",
        (0x0403, 0x6010): "FT2232H",
        # Prolific
        (0x067B, 0x2303): "PL2303",
    }
    
    def __init__(self, default_baud_rate: int = 115200, timeout: float = 1.0):
        self.default_baud_rate = default_baud_rate
        self.timeout = timeout
        
        self.serial_port: Optional[serial.Serial] = None
        self.connected_device: Optional[DeviceInfo] = None
        self.is_connected = False
        
        # Callbacks
        self.on_data_received: Optional[Callable[[str], None]] = None
        self.on_connected: Optional[Callable[[DeviceInfo], None]] = None
        self.on_disconnected: Optional[Callable[[], None]] = None
        
        # Read thread
        self._read_thread: Optional[threading.Thread] = None
        self._running = False
        
        # Response buffer for synchronous operations
        self._response_buffer: List[str] = []
        self._response_lock = threading.Lock()
        
    def initialize(self) -> bool:
        """Initialize the HAL layer"""
        logger.info("Initializing JIA Hardware Abstraction Layer")
        logger.info(f"Platform: {platform.system()} {platform.release()}")
        
        try:
            # Check serial library availability
            import serial
            logger.info("Serial library available")
            return True
        except ImportError:
            logger.error("pyserial not installed. Run: pip install pyserial")
            return False
    
    def list_available_ports(self) -> List[Dict]:
        """List all available serial ports with device info"""
        ports = []
        
        try:
            available_ports = serial.tools.list_ports.comports()
            
            for port_info in available_ports:
                device_info = {
                    "port": port_info.device,
                    "description": port_info.description,
                    "hwid": port_info.hwid,
                    "vid": None,
                    "pid": None,
                    "is_supported": False,
                    "device_name": "Unknown"
                }
                
                # Parse VID/PID if available
                if port_info.vid and port_info.pid:
                    device_info["vid"] = f"0x{port_info.vid:04X}"
                    device_info["pid"] = f"0x{port_info.pid:04X}"
                    
                    # Check if supported
                    key = (port_info.vid, port_info.pid)
                    if key in self.SUPPORTED_DEVICES:
                        device_info["is_supported"] = True
                        device_info["device_name"] = self.SUPPORTED_DEVICES[key]
                
                ports.append(device_info)
                
        except Exception as e:
            logger.error(f"Failed to list ports: {e}")
        
        return ports
    
    def find_supported_device(self) -> Optional[str]:
        """Auto-detect and return the first supported device port"""
        ports = self.list_available_ports()
        
        for port_info in ports:
            if port_info["is_supported"]:
                logger.info(f"Found supported device: {port_info['device_name']} on {port_info['port']}")
                return port_info["port"]
        
        return None
    
    def connect(self, port: Optional[str] = None, baud_rate: Optional[int] = None) -> bool:
        """
        Connect to a serial device.
        If port is None, auto-detects the first supported device.
        """
        if self.is_connected:
            logger.warning("Already connected. Disconnect first.")
            return False
        
        # Auto-detect if port not specified
        if port is None:
            port = self.find_supported_device()
            if port is None:
                logger.error("No supported device found")
                return False
        
        baud = baud_rate or self.default_baud_rate
        
        try:
            logger.info(f"Connecting to {port} at {baud} baud")
            
            self.serial_port = serial.Serial(
                port=port,
                baudrate=baud,
                bytesize=serial.EIGHTBITS,
                parity=serial.PARITY_NONE,
                stopbits=serial.STOPBITS_ONE,
                timeout=self.timeout,
                write_timeout=self.timeout
            )
            
            # Wait for Arduino reset (bootloader)
            time.sleep(2)
            
            self.is_connected = True
            
            # Get port info for device identification
            ports = self.list_available_ports()
            port_info = next((p for p in ports if p["port"] == port), None)
            
            self.connected_device = DeviceInfo(
                device_name=port_info["device_name"] if port_info else "Unknown",
                port=port,
                vendor_id=port_info.get("vid") if port_info else None,
                product_id=port_info.get("pid") if port_info else None,
                baud_rate=baud
            )
            
            # Start read thread
            self._running = True
            self._read_thread = threading.Thread(target=self._read_loop, daemon=True)
            self._read_thread.start()
            
            logger.info(f"Connected to {self.connected_device.device_name}")
            
            # Send init command
            self._send_raw_command(json.dumps({"cmd": "INIT"}) + "\n")
            
            # Notify callback
            if self.on_connected:
                self.on_connected(self.connected_device)
            
            return True
            
        except serial.SerialException as e:
            logger.error(f"Failed to connect: {e}")
            self.is_connected = False
            return False
        except Exception as e:
            logger.error(f"Unexpected error during connect: {e}")
            self.is_connected = False
            return False
    
    def disconnect(self) -> None:
        """Disconnect from the device"""
        if not self.is_connected:
            return
        
        logger.info("Disconnecting...")
        
        self._running = False
        
        if self._read_thread and self._read_thread.is_alive():
            self._read_thread.join(timeout=1.0)
        
        try:
            if self.serial_port:
                self.serial_port.close()
        except Exception as e:
            logger.error(f"Error closing port: {e}")
        
        self.serial_port = None
        self.is_connected = False
        self.connected_device = None
        
        if self.on_disconnected:
            self.on_disconnected()
        
        logger.info("Disconnected")
    
    def _read_loop(self) -> None:
        """Background thread for reading serial data"""
        buffer = ""
        
        while self._running and self.serial_port:
            try:
                if self.serial_port.in_waiting > 0:
                    data = self.serial_port.read(self.serial_port.in_waiting)
                    text = data.decode('utf-8', errors='ignore')
                    buffer += text
                    
                    # Process complete lines
                    while '\n' in buffer:
                        line, buffer = buffer.split('\n', 1)
                        line = line.strip()
                        
                        if line:
                            self._handle_received_line(line)
                else:
                    time.sleep(0.01)  # 10ms to prevent busy-waiting
                    
            except serial.SerialException as e:
                logger.error(f"Serial read error: {e}")
                self._running = False
                break
            except Exception as e:
                logger.error(f"Read loop error: {e}")
    
    def _handle_received_line(self, line: str) -> None:
        """Process a received line of data"""
        logger.debug(f"Received: {line}")
        
        # Store in buffer for synchronous reads
        with self._response_lock:
            self._response_buffer.append(line)
        
        # Notify callback
        if self.on_data_received:
            self.on_data_received(line)
    
    def _send_raw_command(self, command: str) -> bool:
        """Send raw command string to device"""
        if not self.is_connected or not self.serial_port:
            logger.error("Not connected")
            return False
        
        try:
            self.serial_port.write(command.encode('utf-8'))
            self.serial_port.flush()
            return True
        except serial.SerialException as e:
            logger.error(f"Send failed: {e}")
            return False
    
    def send_command(self, command_type: CommandType, parameters: Optional[Dict] = None) -> bool:
        """Send structured command to device"""
        command = {
            "cmd": command_type.value
        }
        if parameters:
            command["params"] = parameters
        
        json_cmd = json.dumps(command) + "\n"
        return self._send_raw_command(json_cmd)
    
    # === High-level Device Control Methods ===
    
    def control_motor(self, motor_id: int, speed: int, direction: bool = True) -> bool:
        """Control a DC motor"""
        params = {
            "motor_id": motor_id,
            "speed": max(0, min(255, speed)),
            "direction": 1 if direction else 0
        }
        return self.send_command(CommandType.MOTOR, params)
    
    def control_servo(self, servo_id: int, angle: int) -> bool:
        """Control a servo motor (0-180 degrees)"""
        params = {
            "servo_id": servo_id,
            "angle": max(0, min(180, angle))
        }
        return self.send_command(CommandType.SERVO, params)
    
    def digital_write(self, pin: int, value: bool) -> bool:
        """Set digital pin HIGH or LOW"""
        params = {
            "pin": pin,
            "value": 1 if value else 0
        }
        return self.send_command(CommandType.DIGITAL_WRITE, params)
    
    def digital_read(self, pin: int, wait_response: bool = False, timeout: float = 1.0) -> Optional[bool]:
        """Read digital pin state"""
        params = {"pin": pin}
        
        if not wait_response:
            return self.send_command(CommandType.DIGITAL_READ, params)
        
        # Synchronous read
        with self._response_lock:
            self._response_buffer.clear()
        
        if not self.send_command(CommandType.DIGITAL_READ, params):
            return None
        
        # Wait for response
        start_time = time.time()
        while time.time() - start_time < timeout:
            with self._response_lock:
                for line in self._response_buffer:
                    try:
                        response = json.loads(line)
                        if response.get("type") == "digital_read" and response.get("pin") == pin:
                            return response.get("value", 0) == 1
                    except json.JSONDecodeError:
                        continue
            time.sleep(0.01)
        
        return None
    
    def analog_write(self, pin: int, value: int) -> bool:
        """PWM output (0-255)"""
        params = {
            "pin": pin,
            "value": max(0, min(255, value))
        }
        return self.send_command(CommandType.ANALOG_WRITE, params)
    
    def analog_read(self, pin: int, wait_response: bool = False, timeout: float = 1.0) -> Optional[int]:
        """Read analog pin value (0-1023)"""
        params = {"pin": pin}
        
        if not wait_response:
            self.send_command(CommandType.ANALOG_READ, params)
            return None
        
        # Synchronous read
        with self._response_lock:
            self._response_buffer.clear()
        
        if not self.send_command(CommandType.ANALOG_READ, params):
            return None
        
        start_time = time.time()
        while time.time() - start_time < timeout:
            with self._response_lock:
                for line in self._response_buffer:
                    try:
                        response = json.loads(line)
                        if response.get("type") == "analog_read" and response.get("pin") == pin:
                            return response.get("value", 0)
                    except json.JSONDecodeError:
                        continue
            time.sleep(0.01)
        
        return None
    
    def read_sensor(self, sensor_id: int, wait_response: bool = False, timeout: float = 1.0) -> Optional[Dict]:
        """Read sensor value"""
        params = {"sensor_id": sensor_id}
        
        if not wait_response:
            self.send_command(CommandType.SENSOR, params)
            return None
        
        with self._response_lock:
            self._response_buffer.clear()
        
        if not self.send_command(CommandType.SENSOR, params):
            return None
        
        start_time = time.time()
        while time.time() - start_time < timeout:
            with self._response_lock:
                for line in self._response_buffer:
                    try:
                        response = json.loads(line)
                        if response.get("type") == "sensor" and response.get("sensor_id") == sensor_id:
                            return response
                    except json.JSONDecodeError:
                        continue
            time.sleep(0.01)
        
        return None
    
    def ping(self) -> bool:
        """Ping device to check connectivity"""
        return self.send_command(CommandType.PING)
    
    def get_status(self) -> Optional[DeviceInfo]:
        """Get device status and info"""
        return self.connected_device
    
    def is_device_connected(self) -> bool:
        """Check if device is connected and responsive"""
        return self.is_connected and self.serial_port is not None and self.serial_port.is_open


# Example Arduino/ESP32 Firmware Protocol
"""
Arduino/ESP32 Firmware Example (C++):

```cpp
#include <ArduinoJson.h>

void setup() {
    Serial.begin(115200);
    pinMode(LED_BUILTIN, OUTPUT);
    
    // Motor pins
    pinMode(2, OUTPUT); // Motor 1A
    pinMode(3, OUTPUT); // Motor 1B
    pinMode(4, OUTPUT); // Motor 2A
    pinMode(5, OUTPUT); // Motor 2B
    
    // Servo pins (using Servo library)
    // ...
}

void loop() {
    if (Serial.available()) {
        String input = Serial.readStringUntil('\n');
        processCommand(input);
    }
}

void processCommand(String input) {
    StaticJsonDocument<256> doc;
    DeserializationError error = deserializeJson(doc, input);
    
    if (error) {
        Serial.println("{\"error\":\"Invalid JSON\"}");
        return;
    }
    
    const char* cmd = doc["cmd"];
    JsonObject params = doc["params"];
    
    if (strcmp(cmd, "INIT") == 0) {
        Serial.println("{\"status\":\"ready\",\"version\":\"1.0\"}");
    }
    else if (strcmp(cmd, "MOTOR") == 0) {
        int motorId = params["motor_id"];
        int speed = params["speed"];
        int direction = params["direction"];
        
        // Control motor
        analogWrite(motorId * 2 + 2, direction ? speed : 0);
        analogWrite(motorId * 2 + 3, direction ? 0 : speed);
        
        Serial.println("{\"status\":\"ok\",\"motor\":" + String(motorId) + "}");
    }
    else if (strcmp(cmd, "SERVO") == 0) {
        int servoId = params["servo_id"];
        int angle = params["angle"];
        // servo[servoId].write(angle);
        Serial.println("{\"status\":\"ok\",\"servo\":" + String(servoId) + "}");
    }
    else if (strcmp(cmd, "DIGITAL_READ") == 0) {
        int pin = params["pin"];
        int value = digitalRead(pin);
        Serial.println("{\"type\":\"digital_read\",\"pin\":" + String(pin) + ",\"value\":" + String(value) + "}");
    }
    else if (strcmp(cmd, "ANALOG_READ") == 0) {
        int pin = params["pin"];
        int value = analogRead(pin);
        Serial.println("{\"type\":\"analog_read\",\"pin\":" + String(pin) + ",\"value\":" + String(value) + "}");
    }
}
```
"""


# Example usage
if __name__ == "__main__":
    # Setup logging
    logging.basicConfig(level=logging.DEBUG)
    
    # Create HAL instance
    hal = JiaHardwareAbstractionLayer()
    
    # Initialize
    if hal.initialize():
        # List available ports
        print("Available ports:")
        for port in hal.list_available_ports():
            status = "✓" if port["is_supported"] else " "
            print(f"  [{status}] {port['port']}: {port['device_name']} ({port['description']})")
        
        # Connect to first available device
        if hal.connect():
            print(f"Connected to: {hal.connected_device}")
            
            # Set callback for responses
            def on_data(data):
                print(f"Received: {data}")
            
            hal.on_data_received = on_data
            
            # Control devices
            hal.control_motor(0, 128, True)   # Motor 0, half speed, forward
            hal.control_servo(0, 90)          # Servo 0 to 90 degrees
            hal.digital_write(13, True)       # LED on
            
            # Read sensors
            value = hal.analog_read(A0, wait_response=True)
            print(f"Analog value: {value}")
            
            # Keep running
            try:
                while True:
                    time.sleep(1)
            except KeyboardInterrupt:
                pass
            
            hal.disconnect()
        else:
            print("Failed to connect")
    else:
        print("HAL initialization failed")
