# JIA (Junior Intelligent Assistant) 2.0
## Unified AI Framework - Cross-Platform Architecture

### Core Design Philosophy: The 'Core-and-Driver' Model

```
┌─────────────────────────────────────────────────────────────────────────────────────┐
│                           JIA 2.0 UNIFIED ARCHITECTURE                              │
├─────────────────────────────────────────────────────────────────────────────────────┤
│                                                                                     │
│  ┌────────────────────────────────────────────────────────────────────────────-─┐   │
│  │                          JIA CORE (Brain)                                    │   │
│  │  ┌───────────────┐  ┌───────────────┐  ┌───────────────┐  ┌───────────────┐  │   │
│  │  │   AI Engine   │  │  Logic Proc   │  │  State Mgr    │  │  Config Mgr   │  │   │
│  │  │  (TFLite/     │  │  (Decision &  │  │  (User/App    │  │  (Settings &  │  │   │
│  │  │   Vosk)       │  │   Actions)    │  │   Context)    │  │   Profiles)   │  │   │
│  │  └───────────────┘  └───────────────┘  └───────────────┘  └───────────────┘  │   │
│  │                                                                              │   │
│  │  ┌─────────────────────────────────────────────────────────────────────────┐ │   │
│  │  │                    UNIFIED IPC LAYER (gRPC/WebSocket)                   │ │   │
│  │  │              Platform-agnostic communication protocol                   │ │   │
│  │  └─────────────────────────────────────────────────────────────────────────┘ │   │
│  └─────────────────────────────────────────────────────────────────────────────-┘   │
│                                          │                                          │
│                    ┌─────────────────────┼─────────────────────┐                    │
│                    │                     │                     │                    │
│                    ▼                     ▼                     ▼                    │
│  ┌──────────────────────────────────────────────────────────────────────────────┐   │
│  │                        PLATFORM ADAPTERS (Drivers)                           │   │
│  │  ┌─────────────────────-┐  ┌─────────────────────┐  ┌─────────────────────┐  │   │
│  │  │    ANDROID HAL       │  │     WINDOWS HAL     │  │      LINUX HAL      │  │   │
│  │  │  ┌──────────────┐    │  │  ┌─────────────┐    │  │  ┌─────────────┐    │  │   │
│  │  │  │ Accessibility│    │  │  │ Global Hooks│    │  │  │   evdev     │    │  │   │
│  │  │  │   Service    │    │  │  │  (Low-level)│    │  │  │  (Input)    │    │  │   │
│  │  │  └──────────────┘    │  │  └─────────────┘    │  │  └─────────────┘    │  │   │
│  │  │  ┌──────────────┐    │  │  ┌─────────────┐    │  │  ┌─────────────┐    │  │   │
│  │  │  │   AIDL IPC   │    │  │  │  Win32 API  │    │  │  │   D-Bus     │    │  │   │
│  │  │  │   (Binder)   │    │  │  │   Service   │    │  │  │  Service    │    │  │   │
│  │  │  └──────────────┘    │  │  └─────────────┘    │  │  └─────────────┘    │  │   │
│  │  │  ┌──────────────┐    │  │  ┌─────────────┐    │  │  ┌─────────────┐    │  │   │
│  │  │  │Broadcast Rcvr│    │  │  │   System    │    │  │  │   systemd   │    │  │   │
│  │  │  │ (HW Events)  │    │  │  │   Tray      │    │  │  │   Unit      │    │  │   │
│  │  │  └──────────────┘    │  │  └─────────────┘    │  │  └─────────────┘    │  │   │
│  │  │  ┌──────────────┐    │  │  ┌─────────────┐    │  │  ┌─────────────┐    │  │   │
│  │  │  │  System UI   │    │  │  │  Overlay    │    │  │  │   X11/      │    │  │   │
│  │  │  │   Overlay    │    │  │  │  Window     │    │  │  │  Wayland    │    │  │   │
│  │  │  │  (Alert Wnd) │    │  │  │(Transparent)│    │  │  │  Overlay    │    │  │   │
│  │  │  └──────────────┘    │  │  └─────────────┘    │  │  └─────────────┘    │  │   │
│  │  └─────────────────────-┘  └─────────────────────┘  └─────────────────────┘  │   │
│  └──────────────────────────────────────────────────────────────────────────────┘   │
│                                          │                                          │
│                    ┌─────────────────────┼─────────────────────┐                    │
│                    │                     │                     │                    │
│                    ▼                     ▼                     ▼                    │
│  ┌─────────────────────────────────────────────────────────────────────────────┐    │
│  │                      UNIFIED HAL (Hardware Abstraction)                     │    │
│  │  ┌─────────────────────┐  ┌─────────────────────┐  ┌─────────────────────┐  │    │
│  │  │    USB/Serial       │  │      BLE/GATT       │  │    Arduino/ESP32    │  │    │
│  │  │  (libusb/pyserial)  │  │   (Cross-platform)  │  │   (Firmware API)    │  │    │
│  │  └─────────────────────┘  └─────────────────────┘  └─────────────────────┘  │    │
│  └─────────────────────────────────────────────────────────────────────────────┘    │
│                                                                                     │
└─────────────────────────────────────────────────────────────────────────────────────┘
```

### Core Components

#### 1. **JIA Core (Brain)** - Platform Agnostic
- **AI Engine**: Local inference using TensorFlow Lite for wake-word detection, Vosk for offline speech recognition
- **Logic Processor**: Decision-making engine that processes context, user intent, and available actions
- **State Manager**: Maintains user context, application state, and session history
- **Configuration Manager**: Handles profiles, settings, and platform-specific configurations

#### 2. **Unified IPC Layer**
- **Protocol**: gRPC with Protocol Buffers for structured communication
- **Fallback**: WebSocket for real-time bidirectional streaming
- **Security**: mTLS certificates for local-only communication

#### 3. **Platform Adapters (Drivers)**
Each adapter implements the same interface but uses platform-specific APIs:

**Android HAL:**
- Foreground Service with notification
- AccessibilityService for screen parsing
- BroadcastReceiver for hardware button events
- AIDL for inter-process communication
- SYSTEM_ALERT_WINDOW for overlay UI

**Windows HAL:**
- Windows Service (Win32 API)
- Global keyboard/mouse hooks (SetWindowsHookEx)
- System tray integration
- Top-level transparent overlay window
- Registry persistence

**Linux HAL:**
- systemd service for daemon management
- evdev for low-level input capture
- D-Bus for IPC
- X11/Wayland overlay support

#### 4. **Unified Hardware Abstraction Layer (HAL)**
- **USB/Serial**: libusb (C++) / pyserial (Python) for Arduino/ESP32 communication
- **Protocol**: Standardized command protocol over serial (JSON or binary)
- **Cross-platform**: Same code works on all three platforms

### Data Flow

```
┌─────────────┐     ┌─────────────┐     ┌─────────────┐     ┌─────────────┐
│ Hardware    │────▶│  Platform   │────▶│  JIA Core   │────▶│   Action    │
│ Interrupt   │     │   Adapter   │     │  (Process)  │     │  Execution  │
└─────────────┘     └─────────────┘     └─────────────┘     └─────────────┘
                                             │
                                             ▼
                                        ┌─────────────┐
                                        │   AI/Logic  │
                                        │  Inference  │
                                        └─────────────┘
```

### Screen-Aware Context Flow

```
┌─────────────────────────────────────────────────────────┐
│                    SCREEN CONTEXT                       │
├─────────────────────────────────────────────────────────┤
│  ANDROID                    │  WINDOWS/LINUX            │
│  ─────────────────────────  │  ──────────────────────── │
│  AccessibilityService       │  Window Title Tracking    │
│  ↓                          │  ↓                        │
│  Node Tree Parsing          │  Screenshot Capture       │
│  ↓                          │  ↓                        │
│  UI Element Extraction      │  OCR (Tesseract/EasyOCR)  │
│  ↓                          │  ↓                        │
│  Context Bundle (JSON)      │  Context Bundle (JSON)    │
│  ─────────────────────────────────────────────────────  │
│                         ↓                               │
│              Unified Context Schema                     │
│         (App, Window, Text, Active Elements)            │
└─────────────────────────────────────────────────────────┘
```

### Global Overlay UI Strategy

**Android - System Alert Window:**
- Permission: `SYSTEM_ALERT_WINDOW` + `TYPE_APPLICATION_OVERLAY`
- Window type: `TYPE_ACCESSIBILITY_OVERLAY` (highest priority)
- Touch handling: `FLAG_NOT_FOCUSABLE` for passthrough, `FLAG_NOT_TOUCH_MODAL` for interactions
- Lifecycle: Bound to Foreground Service

**Windows - Top-Level Transparent Window:**
- Window style: `WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE`
- Extended: `WS_EX_TOPMOST` for always-on-top behavior
- Alpha: Per-pixel alpha for smooth transparency
- Hit testing: `HTTRANSPARENT` to allow click-through

**Linux - X11/Wayland Overlay:**
- X11: `XComposite` + `XShape` for shaped windows
- Wayland: `wl_shell` or `layer-shell` protocol
- Compositor: Override redirect windows for unmanaged overlays

### Security Model

```
┌─────────────────────────────────────────────────────────┐
│                  SECURITY ZONES                         │
├─────────────────────────────────────────────────────────┤
│  Zone 1: Core AI          │  Sandboxed inference        │
│  Zone 2: IPC Channel      │  mTLS encrypted local only  │
│  Zone 3: Platform Driver  │  OS-level permissions       │
│  Zone 4: Hardware HAL     │  Device access controls     │
└─────────────────────────────────────────────────────────┘
```

### Key Architectural Decisions

1. **Core remains pure**: No platform-specific code in the Core
2. **Adapters are thin**: Only handle OS integration, no business logic
3. **Unified protocols**: Same message format across all platforms
4. **Graceful degradation**: Core functions even if some drivers fail
5. **Hot-swappable**: Adapters can be restarted without affecting Core
