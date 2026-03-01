# JIA (Junior Intelligent Assistant) 2.0

**A Unified AI Framework - Cross-Platform Architecture**

JIA 2.0 is a modular, cross-platform AI assistant framework that operates at the System/Service level across Android, Windows, and Linux. It features a 'Core-and-Driver' architecture where the Core (Brain) handles AI and Logic, while the Drivers (Hardware Abstraction Layer) handle OS-specific interrupts.

![Architecture](ARCHITECTURE.md)

## System Architecture

```
┌─────────────────────────────────────────────────────────────────────┐
│                        JIA CORE (Brain)                             │
│     ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐             │
│     │ AI Engine│ │  Logic   │ │  State   │ │  Config  │             │
│     │(TFLite)  │ │ Processor│ │ Manager  │ │ Manager  │             │
│     └──────────┘ └──────────┘ └──────────┘ └──────────┘             │
│                                                                     │
│   ┌─────────────────────────────────────────────────────────────┐   │
│   │           UNIFIED IPC (gRPC/WebSocket)                      │   │
│   └─────────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────────┘
                                │
        ┌───────────────────────┼───────────────────────┐
        ▼                       ▼                       ▼
┌──────────────┐      ┌──────────────┐      ┌──────────────┐
│   ANDROID    │      │   WINDOWS    │      │    LINUX     │
│   HAL        │      │   HAL        │      │    HAL       │
└──────────────┘      └──────────────┘      └──────────────┘
```

## Features

- **Multi-Platform System Integration**
  - Android: Foreground/Accessibility Service with AIDL IPC
  - Windows/Linux: Background Daemon/System Service (systemd/Win32)
  - Cross-platform persistence and auto-start

- **Hardware Interrupt & Event Handling**
  - Android: Broadcast Receivers for Volume/Power button triggers
  - PC: Global keyboard/mouse hooks (Win32/evdev)
  - Hotkey and trigger pattern detection

- **Unified Screen-Aware Context**
  - Android: Accessibility API for UI tree parsing
  - PC: OCR (Tesseract/EasyOCR) + Window Title tracking
  - Real-time context capture and Core communication

- **Cross-Platform HAL**
  - USB-OTG/Serial bridge for Arduino/ESP32 robotics
  - libusb/pyserial cross-platform support
  - Unified command protocol over serial

- **Hybrid AI & IPC**
  - gRPC/WebSocket bridge for Core-Platform communication
  - Protocol Buffers for structured messaging
  - Secure local-only communication with mTLS support

## Project Structure

```
JIA_2.0/
├── ARCHITECTURE.md           # Detailed architecture documentation
├── README.md                 # This file
├── proto/
│   └── jia_core.proto       # gRPC protocol definitions
├── android/
│   └── app/src/main/
│       ├── AndroidManifest.xml          # Deep-level permissions
│       ├── aidl/
│       │   └── com/jia/core/ipc/        # AIDL interfaces
│       ├── java/com/jia/android/
│       │   ├── service/
│       │   │   ├── JiaSystemScanner.kt  # Accessibility Service
│       │   │   ├── JiaForegroundService.kt
│       │   │   └── JiaCoreService.kt
│       │   ├── receiver/
│       │   │   └── HardwareButtonReceiver.kt
│       │   ├── ui/
│       │   │   └── JiaOverlayService.kt # System Alert Window
│       │   └── hal/
│       │       └── JiaHardwareAbstractionLayer.kt
│       └── res/
│           ├── xml/
│           │   ├── jia_accessibility_config.xml
│           │   └── usb_device_filter.xml
│           ├── layout/jia_overlay.xml
│           └── values/
├── pc/
│   ├── daemon/
│   │   └── SystemDaemon.py              # Python system daemon
│   ├── service/
│   │   └── windows_service.py           # Windows service installer
│   └── hal/
│       └── JiaHardwareAbstractionLayer.py
└── core/
    └── ipc/
        └── ipc_bridge.py                # gRPC/WebSocket bridge
```

## Quick Start

### Android

**Prerequisites:**
- Android Studio Arctic Fox or later
- Android SDK 26+ (API level 26)
- Kotlin 1.5+

**Setup:**
1. Open `android/` in Android Studio
2. Sync Gradle and build project
3. Configure device permissions:
   - Settings → Accessibility → JIA Screen Scanner → Enable
   - Grant "Display over other apps" permission
   - Grant USB access for HAL

**Run:**
```bash
# Install on device
./gradlew installDebug

# Or use Android Studio run button
```

**Permissions Required:**
```xml
<!-- Critical permissions in AndroidManifest.xml -->
<uses-permission android:name="android.permission.BIND_ACCESSIBILITY_SERVICE" />
<uses-permission android:name="android.permission.SYSTEM_ALERT_WINDOW" />
<uses-permission android:name="android.permission.FOREGROUND_SERVICE" />
<uses-permission android:name="android.permission.RECORD_AUDIO" />
<uses-permission android:name="android.hardware.usb.host" />
```

### Windows

**Prerequisites:**
- Python 3.8+
- pip packages: `pywin32`, `websockets`, `grpcio`, `pyserial`, `easyocr`
- Visual Studio Build Tools (for some Python packages)

**Setup:**
```powershell
# Install dependencies
pip install pywin32 pyserial websockets grpcio easyocr pytesseract pillow

# Install Tesseract OCR (optional)
# Download from: https://github.com/UB-Mannheim/tesseract/wiki
```

**Run as Console (Testing):**
```powershell
cd pc\daemon
python SystemDaemon.py
```

**Install as Windows Service:**
```powershell
# Install service
cd pc\service
python windows_service.py install

# Start service
python windows_service.py start

# Check status
python windows_service.py status
```

**Configuration (Registry):**
```powershell
# Set configuration values
python windows_service.py set --name core_host --value localhost
python windows_service.py set --name ocr_enabled --value 1
python windows_service.py set --name hotkey_trigger --value "ctrl+shift+j"

# View configuration
python windows_service.py get --name core_host
```

### Linux

**Prerequisites:**
- Python 3.8+
- System: `evdev`, `python-xlib`, `systemd`

**Setup:**
```bash
# Install system dependencies (Ubuntu/Debian)
sudo apt-get update
sudo apt-get install -y python3-pip python3-dev python3-venv
sudo apt-get install -y libusb-1.0-0-dev libudev-dev
sudo apt-get install -y tesseract-ocr libtesseract-dev
sudo apt-get install -y libx11-dev libxtst6

# Add user to input group for keyboard access
sudo usermod -a -G input $USER
# Logout and login for group change to take effect

# Install Python dependencies
pip3 install pyserial evdev python-xlib websockets grpcio pillow easyocr pytesseract mss
```

**Run as User (Testing):**
```bash
cd pc/daemon
python3 SystemDaemon.py --hotkey ctrl+shift+j
```

**Run as Daemon:**
```bash
cd pc/daemon
python3 SystemDaemon.py --daemon
```

**Systemd Service (Production):**
```bash
# Copy systemd unit file
sudo cp systemd/jia-daemon.service /etc/systemd/system/
sudo systemctl daemon-reload

# Enable and start service
sudo systemctl enable jia-daemon
sudo systemctl start jia-daemon

# Check status
sudo systemctl status jia-daemon

# View logs
sudo journalctl -u jia-daemon -f
```

## Core IPC Bridge

The IPC Bridge enables communication between Platform Adapters and the JIA Core.

**Start Bridge Server:**
```bash
cd core/ipc
python ipc_bridge.py --grpc-port 50051 --ws-port 8765
```

**Generate gRPC Code:**
```bash
# Python
python -m grpc_tools.protoc -I../../proto --python_out=. --grpc_python_out=. jia_core.proto

# Java (in Android project)
# Add to build.gradle:
# plugins { id 'com.google.protobuf' version '0.9.4' }

# Kotlin
protoc --kotlin_out=./generated -I../../proto jia_core.proto
```

## Hardware Abstraction Layer (HAL)

The HAL provides unified USB/Serial control for Arduino/ESP32 devices.

### Supported Devices

| Vendor ID | Product ID | Device Name |
|-----------|------------|-------------|
| 0x2341 | 0x0043 | Arduino Uno |
| 0x2341 | 0x0010 | Arduino Mega 2560 |
| 0x10C4 | 0xEA60 | ESP32 DevKit (CP210x) |
| 0x1A86 | 0x7523 | ESP32 (CH340) |
| 0x0403 | 0x6001 | FT232R |

### Usage

**Python (PC):**
```python
from hal.JiaHardwareAbstractionLayer import JiaHardwareAbstractionLayer

hal = JiaHardwareAbstractionLayer()
hal.initialize()
hal.connect()  # Auto-detects device

# Control devices
hal.control_motor(0, 255, True)   # Motor 0, full speed, forward
hal.control_servo(0, 90)          # Servo 0 to 90 degrees
hal.digital_write(13, True)         # LED on

# Read sensors
value = hal.analog_read(0)
print(f"Sensor value: {value}")

hal.disconnect()
```

**Kotlin (Android):**
```kotlin
val hal = JiaHardwareAbstractionLayer(context)
hal.initialize()

// USB permission handled automatically
hal.setResponseCallback { response ->
    Log.d("HAL", "Received: $response")
}

// Control devices
hal.controlMotor(0, 255, true)
hal.controlServo(0, 90)
hal.digitalWrite(13, true)

// Read sensors
hal.readSensor(0)
```

## Firmware Example (Arduino/ESP32)

```cpp
#include <ArduinoJson.h>

void setup() {
    Serial.begin(115200);
    
    // Setup pins
    pinMode(13, OUTPUT);  // Built-in LED
    
    // Motor pins
    pinMode(2, OUTPUT);
    pinMode(3, OUTPUT);
    
    // Servo setup
    // servo.attach(9);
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
        bool direction = params["direction"];
        
        analogWrite(motorId * 2 + 2, direction ? speed : 0);
        analogWrite(motorId * 2 + 3, direction ? 0 : speed);
        
        Serial.println("{\"status\":\"ok\"}");
    }
    else if (strcmp(cmd, "SERVO") == 0) {
        int servoId = params["servo_id"];
        int angle = params["angle"];
        // servo.write(angle);
        Serial.println("{\"status\":\"ok\"}");
    }
    else if (strcmp(cmd, "ANALOG_READ") == 0) {
        int pin = params["pin"];
        int value = analogRead(pin);
        Serial.print("{\"type\":\"analog_read\",\"value\":");
        Serial.print(value);
        Serial.println("}");
    }
}
```

## Architecture Details

### Core-and-Driver Model

The architecture separates platform-agnostic AI/Logic (Core) from platform-specific OS integration (Drivers):

**Core (Brain):**
- AI Engine: TensorFlow Lite for wake-word detection, Vosk for offline speech
- Logic Processor: Decision-making and action planning
- State Manager: User context and session history
- Config Manager: Profiles and settings

**Platform Adapters (Drivers):**
- Android: AccessibilityService + BroadcastReceiver + ForegroundService
- Windows: Win32 Service + Global Hooks + System Tray
- Linux: systemd + evdev + X11/Wayland

### Global Overlay UI

**Android:**
- Uses `SYSTEM_ALERT_WINDOW` permission
- `TYPE_ACCESSIBILITY_OVERLAY` for highest priority
- Draggable floating window with voice feedback

**Windows:**
- Top-level transparent window (`WS_EX_LAYERED`)
- `WS_EX_TRANSPARENT` for click-through
- Per-pixel alpha blending

**Linux:**
- X11: `XComposite` + `XShape` extensions
- Wayland: layer-shell protocol
- Override-redirect windows

### Hardware Event Triggers

**Android:**
- Triple-press Volume Up → Activate
- Volume Up + Volume Down → Emergency
- Long-press Power + Volume Down → Force activate

**PC (Windows/Linux):**
- Ctrl+Shift+J → Activate
- Ctrl+Shift+E → Emergency

## Security Model

- **Core Sandboxing**: AI inference runs in isolated environment
- **IPC Security**: mTLS for local communication
- **Hardware Access**: USB/Serial permissions verified
- **Screen Data**: Processed locally, never transmitted externally

## Troubleshooting

### Android

**Issue:** AccessibilityService not working
- **Solution:** Settings → Accessibility → JIA Screen Scanner → Enable

**Issue:** Overlay not showing
- **Solution:** Grant "Display over other apps" permission in Settings

**Issue:** USB device not detected
- **Solution:** Add VID/PID to `usb_device_filter.xml`

### Windows

**Issue:** Service won't start
- **Solution:** Run `python windows_service.py status` and check Event Log

**Issue:** Global hooks not working
- **Solution:** Run as Administrator for some hook types

**Issue:** OCR not working
- **Solution:** Install Tesseract and ensure it's in PATH

### Linux

**Issue:** Permission denied on input devices
- **Solution:** Add user to `input` group: `sudo usermod -a -G input $USER`

**Issue:** X11 display not found
- **Solution:** Ensure `$DISPLAY` is set: `export DISPLAY=:0`

**Issue:** Can't find serial port
- **Solution:** Check `ls /dev/ttyUSB*` or `ls /dev/ttyACM*`

## Development

### Adding New Commands

1. Define command in `proto/jia_core.proto`
2. Implement handler in Platform Adapter
3. Add execution logic in Core
4. Update firmware if HAL involved

### Testing

```bash
# Run IPC bridge
python core/ipc/ipc_bridge.py

# Test with mock client
python -c "
import grpc
channel = grpc.insecure_channel('localhost:50051')
# ... test calls
"
```

## Contributing

1. Fork the repository
2. Create feature branch: `git checkout -b feature/amazing-feature`
3. Commit changes: `git commit -m 'Add amazing feature'`
4. Push to branch: `git push origin feature/amazing-feature`
5. Open Pull Request

## License

MIT License - See LICENSE file for details

## Acknowledgments

- TensorFlow Lite for on-device ML
- Vosk for offline speech recognition
- EasyOCR/Tesseract for text recognition
- Protocol Buffers for serialization

## Contact

For questions or support, please open an issue on GitHub.

---

**Built with ❤️ for cross-platform AI assistance**
