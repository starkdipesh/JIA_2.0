# JIA 2.0 - Architecture Delivery Summary

## Executive Summary

JIA (Junior Intelligent Assistant) 2.0 has been architected as a unified, cross-platform AI framework implementing the **Core-and-Driver** design pattern. The system operates at the System/Service level across Android, Windows, and Linux platforms.

---

## Architecture Highlights

### Core-and-Driver Model

| Component | Responsibility | Platform Agnostic |
|-----------|----------------|-------------------|
| **Core (Brain)** | AI inference, Logic processing, State management | ✅ Yes |
| **Android HAL** | Accessibility API, AIDL IPC, BroadcastReceivers | ❌ Android only |
| **Windows HAL** | Win32 API, Global Hooks, System Service | ❌ Windows only |
| **Linux HAL** | evdev, X11/Wayland, systemd | ❌ Linux only |
| **Unified HAL** | USB/Serial robotics control | ✅ Yes |

### Key Architectural Decisions

1. **Separation of Concerns**: Core contains pure AI/Logic; Adapters handle OS-specific integration
2. **Unified IPC**: gRPC/WebSocket bridge enables platform-agnostic communication
3. **Hot-Swappable**: Adapters can restart without affecting Core operations
4. **Graceful Degradation**: System functions even if some drivers fail

---

## Deliverables

### 1. System Architecture Documentation
**File:** `ARCHITECTURE.md`

- ASCII architecture diagrams
- Component interaction flows
- Security model documentation
- Data flow specifications

### 2. Android Implementation

| File | Purpose |
|------|---------|
| `JiaSystemScanner.kt` | AccessibilityService for screen parsing |
| `JiaForegroundService.kt` | Persistent foreground service with notification |
| `JiaOverlayService.kt` | System Alert Window overlay UI |
| `HardwareButtonReceiver.kt` | BroadcastReceiver for volume/power triggers |
| `JiaHardwareAbstractionLayer.kt` | USB-OTG/Serial HAL for robotics |
| `IJiaCoreInterface.aidl` | AIDL interface for Core IPC |
| `AndroidManifest.xml` | Deep-level permissions declaration |

**Key Permissions:**
- `BIND_ACCESSIBILITY_SERVICE` - Screen context capture
- `SYSTEM_ALERT_WINDOW` - Overlay UI
- `FOREGROUND_SERVICE` - Persistent operation
- `USB_PERMISSION` - HAL device access

### 3. PC Implementation (Python)

| File | Purpose |
|------|---------|
| `SystemDaemon.py` | Main daemon with platform abstraction |
| `JiaHardwareAbstractionLayer.py` | Cross-platform USB/Serial HAL |
| `windows_service.py` | Windows service installer with registry config |
| `jia-daemon.service` | systemd unit file for Linux |

**Features:**
- Global keyboard/mouse hooks (Win32/evdev)
- OCR integration (Tesseract/EasyOCR)
- Window title tracking
- Auto-start capability

### 4. IPC Infrastructure

| File | Purpose |
|------|---------|
| `jia_core.proto` | Protocol Buffers schema |
| `ipc_bridge.py` | gRPC/WebSocket bridge server |

**Protocol Support:**
- Bidirectional streaming for real-time communication
- One-shot command processing
- Voice input streaming
- Health check/heartbeat

### 5. Documentation

| File | Content |
|------|---------|
| `README.md` | Complete setup instructions for all platforms |
| `ARCHITECTURE.md` | Technical architecture specification |
| `DELIVERY.md` | This summary document |

---

## Platform-Specific Features

### Android
- **Trigger:** Triple-press Volume Up
- **Overlay:** `TYPE_ACCESSIBILITY_OVERLAY` with drag support
- **Context:** Accessibility node tree parsing
- **Persistence:** ForegroundService + notification

### Windows
- **Trigger:** Ctrl+Shift+J (global hotkey)
- **Overlay:** `WS_EX_LAYERED | WS_EX_TRANSPARENT` window
- **Context:** OCR + Win32 window tracking
- **Persistence:** Windows Service with auto-start

### Linux
- **Trigger:** Ctrl+Shift+J (evdev input capture)
- **Overlay:** X11 composite overlay
- **Context:** OCR + X11 window properties
- **Persistence:** systemd user service

---

## Hardware Abstraction Layer

### Supported Devices

| Platform | Connection | Protocol |
|----------|-----------|----------|
| Android | USB-OTG | USB Host mode |
| Windows | USB/Serial | COM port |
| Linux | USB/Serial | /dev/ttyUSB* |

### Unified Command Protocol (JSON over Serial)

```json
{"cmd": "MOTOR", "params": {"motor_id": 0, "speed": 255, "direction": 1}}
{"cmd": "SERVO", "params": {"servo_id": 0, "angle": 90}}
{"cmd": "ANALOG_READ", "params": {"pin": 0}}
```

---

## Security Architecture

| Zone | Protection |
|------|-----------|
| Core AI | Sandboxed inference, local only |
| IPC Channel | mTLS encryption, localhost only |
| Platform Driver | OS-level permissions |
| Hardware HAL | Device access controls |

---

## Installation Commands

### Android
```bash
./gradlew installDebug
# Grant Accessibility permission manually
```

### Windows (Service)
```powershell
python windows_service.py install
python windows_service.py start
```

### Linux (systemd)
```bash
sudo cp jia-daemon.service /etc/systemd/system/
sudo systemctl enable jia-daemon
sudo systemctl start jia-daemon
```

### Core IPC Bridge
```bash
python ipc_bridge.py --grpc-port 50051 --ws-port 8765
```

---

## Project Structure

```
JIA_2.0/
├── ARCHITECTURE.md
├── README.md
├── DELIVERY.md (this file)
├── proto/
│   └── jia_core.proto
├── android/app/src/main/
│   ├── AndroidManifest.xml
│   ├── aidl/com/jia/core/ipc/
│   │   ├── IJiaCoreInterface.aidl
│   │   └── IJiaCoreCallback.aidl
│   ├── java/com/jia/android/
│   │   ├── service/
│   │   │   ├── JiaSystemScanner.kt
│   │   │   ├── JiaForegroundService.kt
│   │   │   └── JiaCoreService.kt
│   │   ├── receiver/
│   │   │   └── HardwareButtonReceiver.kt
│   │   ├── ui/
│   │   │   └── JiaOverlayService.kt
│   │   └── hal/
│   │       └── JiaHardwareAbstractionLayer.kt
│   └── res/
│       ├── xml/
│       │   ├── jia_accessibility_config.xml
│       │   └── usb_device_filter.xml
│       └── layout/
│           └── jia_overlay.xml
├── pc/
│   ├── daemon/
│   │   └── SystemDaemon.py
│   ├── service/
│   │   ├── windows_service.py
│   │   └── jia-daemon.service
│   └── hal/
│       └── JiaHardwareAbstractionLayer.py
└── core/
    └── ipc/
        └── ipc_bridge.py
```

---

## Next Steps for Implementation

1. **Generate gRPC Code**: Run protoc to generate language-specific stubs
2. **Implement Core AI**: Add TFLite/Vosk models to Core component
3. **Build UI Components**: Create overlay layouts for each platform
4. **Test Hardware HAL**: Verify with actual Arduino/ESP32 devices
5. **Security Hardening**: Add mTLS certificates and authentication

---

## Deliverables Checklist

- [x] System Architecture Diagrams (ASCII)
- [x] Core-and-Driver Architecture Documentation
- [x] AndroidManifest.xml with Deep-Level Permissions
- [x] Global Overlay UI Specifications
- [x] Kotlin JiaSystemScanner.kt (Android)
- [x] Python SystemDaemon.py (PC)
- [x] USB/Serial HAL Implementation (Both Platforms)
- [x] Windows Service Installer with Registry Config
- [x] Linux systemd Service Configuration
- [x] gRPC Protocol Definitions (proto)
- [x] WebSocket/gRPC IPC Bridge
- [x] Comprehensive README with Setup Instructions

---

**Architecture Delivery Complete**  
*All requested components have been designed and documented.*
