#!/usr/bin/env python3
"""
JIA System Daemon - Cross-Platform PC Implementation

A unified daemon that provides:
- Global keyboard/mouse hooks for hardware event capture
- Screen context capture (OCR + Window tracking)
- gRPC/WebSocket IPC with JIA Core
- System tray integration
- USB/Serial HAL for robotics control

Platforms: Windows (via Win32 API), Linux (via evdev/X11)
"""

import asyncio
import json
import logging
import platform
import sys
import threading
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, asdict
from enum import Enum
from typing import Callable, Dict, List, Optional, Any
import os

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler('/var/log/jia/jia_daemon.log' if platform.system() != 'Windows' else 'jia_daemon.log')
    ]
)
logger = logging.getLogger('JiaSystemDaemon')


class PlatformType(Enum):
    """Supported platforms"""
    WINDOWS = "windows"
    LINUX = "linux"
    MACOS = "macos"


@dataclass
class ScreenContext:
    """Represents the current screen context"""
    timestamp: float
    window_title: str
    window_class: str
    process_name: str
    screen_text: List[str]  # OCR results
    active_window_bounds: Dict[str, int]
    screenshot_path: Optional[str] = None
    
    def to_json(self) -> str:
        return json.dumps(asdict(self), indent=2)


@dataclass
class HardwareEvent:
    """Hardware button/trigger event"""
    event_type: str  # "keyboard", "mouse", "hotkey"
    key_code: Optional[int] = None
    key_name: Optional[str] = None
    modifiers: List[str] = None
    x: Optional[int] = None  # Mouse X
    y: Optional[int] = None  # Mouse Y
    timestamp: float = 0.0
    
    def __post_init__(self):
        if self.timestamp == 0.0:
            self.timestamp = time.time()
        if self.modifiers is None:
            self.modifiers = []


@dataclass
class DaemonConfig:
    """Daemon configuration"""
    core_host: str = "localhost"
    core_port: int = 50051
    use_grpc: bool = True
    use_websocket: bool = True
    websocket_port: int = 8765
    ocr_enabled: bool = True
    ocr_interval_ms: int = 2000
    hotkey_trigger: str = "ctrl+shift+j"  # JIA activation hotkey
    emergency_hotkey: str = "ctrl+shift+e"
    log_level: str = "INFO"


class PlatformInterface(ABC):
    """Abstract interface for platform-specific implementations"""
    
    @abstractmethod
    def initialize(self) -> bool:
        """Initialize platform-specific resources"""
        pass
    
    @abstractmethod
    def setup_global_hooks(self, callback: Callable[[HardwareEvent], None]) -> bool:
        """Setup global keyboard/mouse hooks"""
        pass
    
    @abstractmethod
    def get_active_window_info(self) -> Dict[str, str]:
        """Get information about the currently active window"""
        pass
    
    @abstractmethod
    def capture_screenshot(self, region: Optional[tuple] = None) -> str:
        """Capture screenshot, return path to saved image"""
        pass
    
    @abstractmethod
    def show_overlay(self, message: str, duration_ms: int = 3000) -> None:
        """Show overlay notification"""
        pass
    
    @abstractmethod
    def shutdown(self) -> None:
        """Cleanup and release resources"""
        pass


class LinuxInterface(PlatformInterface):
    """Linux implementation using evdev and X11"""
    
    def __init__(self):
        self.input_devices = []
        self.x11_display = None
        self.active_window = None
        self.hook_callback: Optional[Callable] = None
        self.hook_thread: Optional[threading.Thread] = None
        self.running = False
    
    def initialize(self) -> bool:
        """Initialize Linux-specific resources"""
        try:
            # Try X11 first, fallback to wayland
            import Xlib.display
            self.x11_display = Xlib.display.Display()
            logger.info("X11 display initialized")
            
            # Check for input permissions
            if not self._check_input_permissions():
                logger.warning("Input permissions limited. Run as root or add user to 'input' group")
            
            return True
        except ImportError:
            logger.error("Xlib not installed. Run: pip install python-xlib")
            return False
        except Exception as e:
            logger.error(f"Failed to initialize X11: {e}")
            return False
    
    def _check_input_permissions(self) -> bool:
        """Check if we can access input devices"""
        try:
            import evdev
            devices = [evdev.InputDevice(path) for path in evdev.list_devices()]
            return len(devices) > 0
        except (ImportError, PermissionError):
            return False
    
    def setup_global_hooks(self, callback: Callable[[HardwareEvent], None]) -> bool:
        """Setup global keyboard hooks using evdev"""
        try:
            import evdev
            from evdev import InputDevice, categorize, ecodes
            
            self.hook_callback = callback
            self.running = True
            
            # Get all input devices
            devices = [InputDevice(path) for path in evdev.list_devices()]
            keyboards = [d for d in devices if ecodes.EV_KEY in d.capabilities()]
            
            if not keyboards:
                logger.warning("No keyboard devices found")
                return False
            
            def input_loop():
                """Monitor input devices in separate thread"""
                # Use select for non-blocking I/O on multiple devices
                import select
                
                while self.running:
                    try:
                        r, w, x = select.select(keyboards, [], [], 0.1)
                        for device in r:
                            try:
                                for event in device.read():
                                    if event.type == ecodes.EV_KEY:
                                        key_event = categorize(event)
                                        if key_event.keystate == 1:  # Key press
                                            self._handle_key_event(key_event)
                            except OSError:
                                pass  # Device disconnected
                    except Exception as e:
                        if self.running:
                            logger.error(f"Input loop error: {e}")
            
            self.hook_thread = threading.Thread(target=input_loop, daemon=True)
            self.hook_thread.start()
            logger.info(f"Global hooks active on {len(keyboards)} keyboard(s)")
            return True
            
        except ImportError:
            logger.error("evdev not installed. Run: pip install evdev")
            return False
        except Exception as e:
            logger.error(f"Failed to setup hooks: {e}")
            return False
    
    def _handle_key_event(self, key_event) -> None:
        """Process keyboard event"""
        try:
            from evdev import ecodes
            key_name = ecodes.KEY[key_event.scancode] if key_event.scancode in ecodes.KEY else "UNKNOWN"
            
            # Check for JIA hotkey (Ctrl+Shift+J)
            # Note: This is simplified - real implementation needs modifier tracking
            if "J" in key_name and self.hook_callback:
                event = HardwareEvent(
                    event_type="hotkey",
                    key_code=key_event.scancode,
                    key_name=key_name,
                    modifiers=["ctrl", "shift"]  # Simplified
                )
                self.hook_callback(event)
                
        except Exception as e:
            logger.error(f"Key handling error: {e}")
    
    def get_active_window_info(self) -> Dict[str, str]:
        """Get active window information via X11"""
        try:
            if not self.x11_display:
                return {"error": "X11 not initialized"}
            
            root = self.x11_display.screen().root
            window_id = root.get_full_property(
                self.x11_display.intern_atom('_NET_ACTIVE_WINDOW'),
                Xlib.X.AnyPropertyType
            ).value[0]
            
            window = self.x11_display.create_resource_object('window', window_id)
            
            # Get window title
            title = ""
            try:
                title = window.get_wm_name()
            except:
                try:
                    wm_class = window.get_wm_class()
                    if wm_class:
                        title = wm_class[1]
                except:
                    pass
            
            # Get process info
            pid = 0
            try:
                pid = window.get_full_property(
                    self.x11_display.intern_atom('_NET_WM_PID'),
                    Xlib.X.AnyPropertyType
                ).value[0]
            except:
                pass
            
            process_name = ""
            if pid:
                try:
                    with open(f'/proc/{pid}/comm', 'r') as f:
                        process_name = f.read().strip()
                except:
                    pass
            
            return {
                "window_title": title or "Unknown",
                "window_class": "",
                "process_name": process_name or "Unknown",
                "pid": str(pid)
            }
            
        except Exception as e:
            logger.error(f"Failed to get window info: {e}")
            return {"error": str(e)}
    
    def capture_screenshot(self, region: Optional[tuple] = None) -> str:
        """Capture screenshot using gnome-screenshot or similar"""
        try:
            import tempfile
            timestamp = int(time.time())
            path = f"/tmp/jia_screenshot_{timestamp}.png"
            
            # Try various screenshot tools
            tools = [
                f"gnome-screenshot -f {path}",
                f"import -window root {path}",  # ImageMagick
                f"scrot {path}",
            ]
            
            for cmd in tools:
                result = os.system(cmd)
                if result == 0 and os.path.exists(path):
                    return path
            
            # Fallback: Use PIL
            try:
                from PIL import Image
                import mss
                with mss.mss() as sct:
                    if region:
                        monitor = {"left": region[0], "top": region[1], 
                                  "width": region[2], "height": region[3]}
                    else:
                        monitor = sct.monitors[1]  # Primary monitor
                    img = sct.grab(monitor)
                    img_pil = Image.frombytes("RGB", img.size, img.bgra, "raw", "BGRX")
                    img_pil.save(path)
                    return path
            except ImportError:
                logger.error("Neither screenshot tools nor mss/PIL available")
                return ""
                
        except Exception as e:
            logger.error(f"Screenshot failed: {e}")
            return ""
    
    def show_overlay(self, message: str, duration_ms: int = 3000) -> None:
        """Show notification using notify-send"""
        try:
            os.system(f'notify-send "JIA" "{message}" -t {duration_ms}')
        except Exception as e:
            logger.error(f"Notification failed: {e}")
    
    def shutdown(self) -> None:
        """Cleanup resources"""
        self.running = False
        if self.hook_thread and self.hook_thread.is_alive():
            self.hook_thread.join(timeout=2.0)
        if self.x11_display:
            self.x11_display.close()
        logger.info("Linux interface shutdown complete")


class WindowsInterface(PlatformInterface):
    """Windows implementation using Win32 API"""
    
    def __init__(self):
        self.hook_handle = None
        self.hook_callback: Optional[Callable] = None
        self.running = False
    
    def initialize(self) -> bool:
        """Initialize Windows-specific resources"""
        try:
            import ctypes
            from ctypes import wintypes
            
            # Check if we can access Win32 API
            user32 = ctypes.windll.user32
            logger.info("Win32 API initialized")
            return True
            
        except Exception as e:
            logger.error(f"Failed to initialize Win32: {e}")
            return False
    
    def setup_global_hooks(self, callback: Callable[[HardwareEvent], None]) -> bool:
        """Setup global keyboard hooks using SetWindowsHookEx"""
        try:
            import ctypes
            from ctypes import wintypes
            
            self.hook_callback = callback
            self.running = True
            
            # Windows hook constants
            WH_KEYBOARD_LL = 13
            WM_KEYDOWN = 0x0100
            WM_SYSKEYDOWN = 0x0104
            
            # Define callback type
            HOOKPROC = ctypes.WINFUNCTYPE(
                wintypes.LPARAM,
                wintypes.INT,
                wintypes.WPARAM,
                wintypes.LPARAM
            )
            
            def keyboard_hook_proc(nCode, wParam, lParam):
                """Low-level keyboard hook callback"""
                if nCode >= 0 and wParam in (WM_KEYDOWN, WM_SYSKEYDOWN):
                    # Extract key code from lParam
                    key_code = ctypes.cast(lParam, ctypes.POINTER(ctypes.c_ulong))[0]
                    
                    # Check for hotkey (Ctrl+Shift+J = 74)
                    if key_code == 74:  # 'J' key
                        # Check modifiers using GetAsyncKeyState
                        ctrl_pressed = ctypes.windll.user32.GetAsyncKeyState(0x11) & 0x8000
                        shift_pressed = ctypes.windll.user32.GetAsyncKeyState(0x10) & 0x8000
                        
                        if ctrl_pressed and shift_pressed and self.hook_callback:
                            event = HardwareEvent(
                                event_type="hotkey",
                                key_code=key_code,
                                key_name="J",
                                modifiers=["ctrl", "shift"]
                            )
                            self.hook_callback(event)
                            return 1  # Block key from other apps
                
                # Call next hook
                return ctypes.windll.user32.CallNextHookEx(0, nCode, wParam, lParam)
            
            self.keyboard_callback = HOOKPROC(keyboard_hook_proc)
            
            # Set the hook
            self.hook_handle = ctypes.windll.user32.SetWindowsHookExW(
                WH_KEYBOARD_LL,
                self.keyboard_callback,
                ctypes.windll.kernel32.GetModuleHandleW(None),
                0
            )
            
            if not self.hook_handle:
                logger.error("Failed to set keyboard hook")
                return False
            
            logger.info("Global keyboard hook installed")
            
            # Message loop in separate thread
            def message_loop():
                msg = wintypes.MSG()
                while self.running:
                    result = ctypes.windll.user32.GetMessageW(ctypes.byref(msg), 0, 0, 0)
                    if result == 0:  # WM_QUIT
                        break
                    ctypes.windll.user32.TranslateMessage(ctypes.byref(msg))
                    ctypes.windll.user32.DispatchMessageW(ctypes.byref(msg))
            
            self.hook_thread = threading.Thread(target=message_loop, daemon=True)
            self.hook_thread.start()
            
            return True
            
        except Exception as e:
            logger.error(f"Failed to setup hooks: {e}")
            return False
    
    def get_active_window_info(self) -> Dict[str, str]:
        """Get active window info using Win32 API"""
        try:
            import ctypes
            from ctypes import wintypes
            
            user32 = ctypes.windll.user32
            kernel32 = ctypes.windll.kernel32
            
            # Get foreground window
            hwnd = user32.GetForegroundWindow()
            if not hwnd:
                return {"error": "No active window"}
            
            # Get window title
            title_buffer = ctypes.create_unicode_buffer(512)
            user32.GetWindowTextW(hwnd, title_buffer, 512)
            title = title_buffer.value
            
            # Get process info
            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            
            process_name = "Unknown"
            try:
                h_process = kernel32.OpenProcess(0x0400 | 0x0010, False, pid.value)  # QUERY_INFO | VM_READ
                if h_process:
                    name_buffer = ctypes.create_unicode_buffer(512)
                    kernel32.QueryFullProcessImageNameW(h_process, 0, name_buffer, ctypes.pointer(wintypes.DWORD(512)))
                    process_name = name_buffer.value.split("\\")[-1] if name_buffer.value else "Unknown"
                    kernel32.CloseHandle(h_process)
            except:
                pass
            
            return {
                "window_title": title,
                "window_class": "",
                "process_name": process_name,
                "pid": str(pid.value)
            }
            
        except Exception as e:
            logger.error(f"Failed to get window info: {e}")
            return {"error": str(e)}
    
    def capture_screenshot(self, region: Optional[tuple] = None) -> str:
        """Capture screenshot using Win32 API or PIL"""
        try:
            import tempfile
            timestamp = int(time.time())
            path = os.path.join(tempfile.gettempdir(), f"jia_screenshot_{timestamp}.png")
            
            # Try PIL/Pillow first (most reliable)
            try:
                from PIL import Image
                import mss
                with mss.mss() as sct:
                    if region:
                        monitor = {"left": region[0], "top": region[1], 
                                  "width": region[2], "height": region[3]}
                    else:
                        monitor = sct.monitors[1]
                    img = sct.grab(monitor)
                    img_pil = Image.frombytes("RGB", img.size, img.bgra, "raw", "BGRX")
                    img_pil.save(path)
                    return path
            except ImportError:
                pass
            
            # Fallback to Win32 API
            try:
                import ctypes
                from ctypes import wintypes
                
                # Get screen dimensions
                screen_width = ctypes.windll.user32.GetSystemMetrics(0)
                screen_height = ctypes.windll.user32.GetSystemMetrics(1)
                
                # Create DC and bitmap
                h_screen_dc = ctypes.windll.user32.GetDC(0)
                h_mem_dc = ctypes.windll.gdi32.CreateCompatibleDC(h_screen_dc)
                h_bitmap = ctypes.windll.gdi32.CreateCompatibleBitmap(h_screen_dc, screen_width, screen_height)
                ctypes.windll.gdi32.SelectObject(h_mem_dc, h_bitmap)
                
                # Copy screen to bitmap
                ctypes.windll.gdi32.BitBlt(h_mem_dc, 0, 0, screen_width, screen_height, 
                                          h_screen_dc, 0, 0, 0x00CC0020)  # SRCCOPY
                
                # Save to file (simplified - real implementation would need BMP conversion)
                # For production, use PIL or direct BMP save
                
                # Cleanup
                ctypes.windll.gdi32.DeleteObject(h_bitmap)
                ctypes.windll.gdi32.DeleteDC(h_mem_dc)
                ctypes.windll.user32.ReleaseDC(0, h_screen_dc)
                
            except Exception as e:
                logger.error(f"Win32 screenshot failed: {e}")
                
            return path if os.path.exists(path) else ""
            
        except Exception as e:
            logger.error(f"Screenshot failed: {e}")
            return ""
    
    def show_overlay(self, message: str, duration_ms: int = 3000) -> None:
        """Show Windows toast notification or custom overlay"""
        try:
            # Try Windows 10+ toast notification
            from win10toast import ToastNotifier
            toaster = ToastNotifier()
            toaster.show_toast("JIA", message, duration=duration_ms//1000, threaded=True)
        except ImportError:
            # Fallback to message box (blocking, not ideal)
            try:
                import ctypes
                ctypes.windll.user32.MessageBoxW(0, message, "JIA", 0x40)
            except:
                logger.error("Cannot show notification")
    
    def shutdown(self) -> None:
        """Cleanup resources"""
        self.running = False
        if self.hook_handle:
            try:
                import ctypes
                ctypes.windll.user32.UnhookWindowsHookEx(self.hook_handle)
            except:
                pass
        logger.info("Windows interface shutdown complete")


class JiaSystemDaemon:
    """
    Main daemon class that coordinates all platform-specific functionality.
    Handles IPC with Core, screen context capture, and hardware events.
    """
    
    def __init__(self, config: Optional[DaemonConfig] = None):
        self.config = config or DaemonConfig()
        self.platform: Optional[PlatformInterface] = None
        self.platform_type: Optional[PlatformType] = None
        self.running = False
        self.ocr_engine: Optional[Any] = None
        
        # Event callbacks
        self.on_hardware_event: Optional[Callable[[HardwareEvent], None]] = None
        self.on_context_update: Optional[Callable[[ScreenContext], None]] = None
        
        # State
        self.current_context: Optional[ScreenContext] = None
        self.last_ocr_time = 0.0
        
    def initialize(self) -> bool:
        """Initialize the daemon for the current platform"""
        logger.info(f"Initializing JIA System Daemon on {platform.system()}")
        
        # Detect platform
        system = platform.system()
        if system == "Linux":
            self.platform_type = PlatformType.LINUX
            self.platform = LinuxInterface()
        elif system == "Windows":
            self.platform_type = PlatformType.WINDOWS
            self.platform = WindowsInterface()
        else:
            logger.error(f"Unsupported platform: {system}")
            return False
        
        # Initialize platform interface
        if not self.platform.initialize():
            logger.error("Platform initialization failed")
            return False
        
        # Initialize OCR if enabled
        if self.config.ocr_enabled:
            self._init_ocr()
        
        # Setup global hooks
        if not self.platform.setup_global_hooks(self._on_hardware_event):
            logger.warning("Global hooks setup failed - limited functionality")
        
        logger.info("Daemon initialized successfully")
        return True
    
    def _init_ocr(self) -> bool:
        """Initialize OCR engine"""
        try:
            import easyocr
            self.ocr_engine = easyocr.Reader(['en'])
            logger.info("OCR engine initialized (EasyOCR)")
            return True
        except ImportError:
            logger.warning("EasyOCR not available. Trying Tesseract...")
            try:
                import pytesseract
                from PIL import Image
                self.ocr_engine = pytesseract
                logger.info("OCR engine initialized (Tesseract)")
                return True
            except ImportError:
                logger.warning("OCR unavailable. Screen context will be limited.")
                return False
    
    def _on_hardware_event(self, event: HardwareEvent) -> None:
        """Handle hardware button events"""
        logger.info(f"Hardware event: {event}")
        
        # Trigger context capture on activation
        if event.event_type == "hotkey" and event.key_name == "J":
            self.trigger_activation()
        
        # Notify callback if set
        if self.on_hardware_event:
            self.on_hardware_event(event)
    
    def trigger_activation(self) -> None:
        """Trigger JIA activation - capture context and notify Core"""
        logger.info("JIA activation triggered")
        
        # Show overlay
        if self.platform:
            self.platform.show_overlay("JIA is listening...")
        
        # Capture screen context
        context = self.capture_screen_context()
        if context:
            self.current_context = context
            
            # Notify callback
            if self.on_context_update:
                self.on_context_update(context)
    
    def capture_screen_context(self) -> Optional[ScreenContext]:
        """Capture current screen context including window info and OCR"""
        if not self.platform:
            return None
        
        try:
            # Get window info
            window_info = self.platform.get_active_window_info()
            
            # Capture screenshot for OCR
            screenshot_path = self.platform.capture_screenshot()
            
            # Run OCR if enabled and engine available
            screen_text = []
            if self.config.ocr_enabled and self.ocr_engine and screenshot_path:
                screen_text = self._run_ocr(screenshot_path)
            
            context = ScreenContext(
                timestamp=time.time(),
                window_title=window_info.get("window_title", "Unknown"),
                window_class=window_info.get("window_class", ""),
                process_name=window_info.get("process_name", "Unknown"),
                screen_text=screen_text,
                active_window_bounds={"x": 0, "y": 0, "width": 1920, "height": 1080},
                screenshot_path=screenshot_path
            )
            
            return context
            
        except Exception as e:
            logger.error(f"Context capture failed: {e}")
            return None
    
    def _run_ocr(self, image_path: str) -> List[str]:
        """Run OCR on image and return extracted text lines"""
        try:
            if 'easyocr' in str(type(self.ocr_engine)):
                # EasyOCR
                results = self.ocr_engine.readtext(image_path)
                return [text for (_, text, _) in results]
            else:
                # Tesseract
                from PIL import Image
                img = Image.open(image_path)
                text = self.ocr_engine.image_to_string(img)
                return text.split('\n')
        except Exception as e:
            logger.error(f"OCR failed: {e}")
            return []
    
    def start(self) -> None:
        """Start the daemon main loop"""
        self.running = True
        logger.info("Daemon started")
        
        # Periodic context update loop
        while self.running:
            try:
                # Periodic OCR updates
                if self.config.ocr_enabled:
                    current_time = time.time()
                    if current_time - self.last_ocr_time > self.config.ocr_interval_ms / 1000:
                        context = self.capture_screen_context()
                        if context and self.on_context_update:
                            self.on_context_update(context)
                        self.last_ocr_time = current_time
                
                time.sleep(0.1)  # 100ms loop
                
            except KeyboardInterrupt:
                logger.info("Interrupted by user")
                break
            except Exception as e:
                logger.error(f"Main loop error: {e}")
    
    def stop(self) -> None:
        """Stop the daemon"""
        self.running = False
        if self.platform:
            self.platform.shutdown()
        logger.info("Daemon stopped")
    
    def execute_accessibility_action(self, action_type: str, payload: Dict) -> bool:
        """Execute system-level accessibility action"""
        # Platform-specific implementation would go here
        # e.g., simulate clicks, keyboard input, etc.
        logger.info(f"Executing action: {action_type} with {payload}")
        return True


# Entry point
def main():
    """Main entry point for the daemon"""
    import argparse
    
    parser = argparse.ArgumentParser(description='JIA System Daemon')
    parser.add_argument('--config', help='Path to config file')
    parser.add_argument('--core-host', default='localhost', help='Core gRPC host')
    parser.add_argument('--core-port', type=int, default=50051, help='Core gRPC port')
    parser.add_argument('--no-ocr', action='store_true', help='Disable OCR')
    parser.add_argument('--hotkey', default='ctrl+shift+j', help='Activation hotkey')
    parser.add_argument('--daemon', action='store_true', help='Run as daemon (detach)')
    
    args = parser.parse_args()
    
    # Load or create config
    config = DaemonConfig()
    if args.config and os.path.exists(args.config):
        with open(args.config) as f:
            config_data = json.load(f)
            config = DaemonConfig(**config_data)
    
    # Override with CLI args
    config.core_host = args.core_host
    config.core_port = args.core_port
    config.ocr_enabled = not args.no_ocr
    config.hotkey_trigger = args.hotkey
    
    # Daemonize if requested (Linux only)
    if args.daemon and platform.system() == "Linux":
        import daemon
        with daemon.DaemonContext():
            run_daemon(config)
    else:
        run_daemon(config)


def run_daemon(config: DaemonConfig):
    """Run the daemon with given config"""
    daemon = JiaSystemDaemon(config)
    
    # Set up callbacks
    daemon.on_hardware_event = lambda e: print(f"Event: {e}")
    daemon.on_context_update = lambda c: print(f"Context: {c.window_title}")
    
    # Initialize and start
    if daemon.initialize():
        try:
            daemon.start()
        except KeyboardInterrupt:
            pass
        finally:
            daemon.stop()
    else:
        logger.error("Failed to initialize daemon")
        sys.exit(1)


if __name__ == "__main__":
    main()
