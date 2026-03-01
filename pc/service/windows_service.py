#!/usr/bin/env python3
"""
JIA Windows Service Installer

Installs the JIA System Daemon as a Windows Service using Win32 API.
Provides automatic startup, service management, and registry configuration.

Requirements:
    pip install pywin32

Usage:
    # Install service
    python windows_service.py install
    
    # Start service
    python windows_service.py start
    
    # Stop service
    python windows_service.py stop
    
    # Remove service
    python windows_service.py remove
"""

import os
import sys
import json
import logging
import argparse
from pathlib import Path

# Win32 imports
import win32service
import win32serviceutil
import win32api
import win32con
import win32event
import win32evtlog
import win32evtlogutil
import servicemanager
import winerror

# Service configuration
SERVICE_NAME = "JIASystemDaemon"
SERVICE_DISPLAY_NAME = "JIA System Daemon"
SERVICE_DESCRIPTION = "JIA (Junior Intelligent Assistant) 2.0 - Unified AI Framework System Service"
SERVICE_START_TYPE = win32service.SERVICE_AUTO_START  # Automatic startup

# Registry keys
REGISTRY_BASE = r"SOFTWARE\JIA"
REGISTRY_SERVICE = rf"SYSTEM\CurrentControlSet\Services\{SERVICE_NAME}"


class JiaService(win32serviceutil.ServiceFramework):
    """
    Windows Service implementation for JIA System Daemon.
    Wraps the main daemon functionality as a Windows service.
    """
    
    _svc_name_ = SERVICE_NAME
    _svc_display_name_ = SERVICE_DISPLAY_NAME
    _svc_description_ = SERVICE_DESCRIPTION
    
    def __init__(self, args):
        win32serviceutil.ServiceFramework.__init__(self, args)
        
        # Stop event for service control
        self.hWaitStop = win32event.CreateEvent(None, 0, 0, None)
        
        # Service state
        self.is_running = False
        self.daemon = None
        
        # Setup logging
        self._setup_logging()
        
    def _setup_logging(self):
        """Setup service logging to Windows Event Log"""
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
        )
        self.logger = logging.getLogger('JIA-Windows-Service')
        
    def SvcStop(self):
        """Called when service is being stopped"""
        self.ReportServiceStatus(win32service.SERVICE_STOP_PENDING)
        win32event.SetEvent(self.hWaitStop)
        self.is_running = False
        
        if self.daemon:
            self.daemon.stop()
            
        self.logger.info("Service stopping...")
        self.log_event("Service stopped", servicemanager.EVENTLOG_INFORMATION_TYPE)
    
    def SvcDoRun(self):
        """Main service execution loop"""
        self.ReportServiceStatus(win32service.SERVICE_START_PENDING)
        self.logger.info("Service starting...")
        
        try:
            # Load configuration from registry
            config = self._load_registry_config()
            
            # Initialize and start daemon
            from SystemDaemon import JiaSystemDaemon, DaemonConfig
            
            daemon_config = DaemonConfig(
                core_host=config.get('core_host', 'localhost'),
                core_port=config.get('core_port', 50051),
                ocr_enabled=config.get('ocr_enabled', True),
                hotkey_trigger=config.get('hotkey_trigger', 'ctrl+shift+j'),
                log_level=config.get('log_level', 'INFO')
            )
            
            self.daemon = JiaSystemDaemon(daemon_config)
            
            if not self.daemon.initialize():
                self.logger.error("Daemon initialization failed")
                self.log_event("Daemon initialization failed", servicemanager.EVENTLOG_ERROR_TYPE)
                return
            
            self.is_running = True
            self.ReportServiceStatus(win32service.SERVICE_RUNNING)
            self.log_event("Service started successfully", servicemanager.EVENTLOG_INFORMATION_TYPE)
            
            # Run daemon in separate thread
            import threading
            daemon_thread = threading.Thread(target=self.daemon.start)
            daemon_thread.daemon = True
            daemon_thread.start()
            
            # Wait for stop signal
            win32event.WaitForSingleObject(self.hWaitStop, win32event.INFINITE)
            
        except Exception as e:
            self.logger.error(f"Service error: {e}")
            self.log_event(f"Service error: {str(e)}", servicemanager.EVENTLOG_ERROR_TYPE)
    
    def _load_registry_config(self) -> dict:
        """Load configuration from Windows Registry"""
        try:
            import winreg
            key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, REGISTRY_BASE)
            
            config = {}
            try:
                i = 0
                while True:
                    name, value, _ = winreg.EnumValue(key, i)
                    config[name] = value
                    i += 1
            except WindowsError:
                pass
            
            winreg.CloseKey(key)
            return config
            
        except Exception as e:
            self.logger.warning(f"Failed to load registry config: {e}")
            return {}
    
    def log_event(self, message: str, event_type=servicemanager.EVENTLOG_INFORMATION_TYPE):
        """Log event to Windows Event Log"""
        try:
            servicemanager.LogMsg(
                servicemanager.EVENTLOG_INFORMATION_TYPE,
                0xF000,  # General event ID
                (message, '')
            )
        except:
            pass


class ServiceManager:
    """Manages Windows Service installation and configuration"""
    
    @staticmethod
    def install_service():
        """Install the service"""
        try:
            if ServiceManager._is_service_installed():
                print(f"Service {SERVICE_NAME} is already installed")
                return True
            
            # Install service using pywin32 utility
            win32serviceutil.InstallService(
                JiaService._svc_class_,
                SERVICE_NAME,
                SERVICE_DISPLAY_NAME,
                startType=win32service.SERVICE_AUTO_START,
                description=SERVICE_DESCRIPTION
            )
            
            print(f"Service {SERVICE_NAME} installed successfully")
            
            # Create registry configuration
            ServiceManager._create_registry_config()
            
            return True
            
        except Exception as e:
            print(f"Failed to install service: {e}")
            return False
    
    @staticmethod
    def remove_service():
        """Remove the service"""
        try:
            if not ServiceManager._is_service_installed():
                print(f"Service {SERVICE_NAME} is not installed")
                return True
            
            # Stop service first
            ServiceManager.stop_service()
            
            # Remove service
            win32serviceutil.RemoveService(SERVICE_NAME)
            
            print(f"Service {SERVICE_NAME} removed successfully")
            
            # Clean up registry
            ServiceManager._remove_registry_config()
            
            return True
            
        except Exception as e:
            print(f"Failed to remove service: {e}")
            return False
    
    @staticmethod
    def start_service():
        """Start the service"""
        try:
            win32serviceutil.StartService(SERVICE_NAME)
            print(f"Service {SERVICE_NAME} started")
            return True
        except Exception as e:
            print(f"Failed to start service: {e}")
            return False
    
    @staticmethod
    def stop_service():
        """Stop the service"""
        try:
            win32serviceutil.StopService(SERVICE_NAME)
            print(f"Service {SERVICE_NAME} stopped")
            return True
        except Exception as e:
            print(f"Failed to stop service: {e}")
            return False
    
    @staticmethod
    def restart_service():
        """Restart the service"""
        ServiceManager.stop_service()
        import time
        time.sleep(2)
        return ServiceManager.start_service()
    
    @staticmethod
    def query_service_status():
        """Query service status"""
        try:
            status = win32serviceutil.QueryServiceStatus(SERVICE_NAME)
            state_map = {
                win32service.SERVICE_STOPPED: "Stopped",
                win32service.SERVICE_START_PENDING: "Start Pending",
                win32service.SERVICE_STOP_PENDING: "Stop Pending",
                win32service.SERVICE_RUNNING: "Running",
                win32service.SERVICE_CONTINUE_PENDING: "Continue Pending",
                win32service.SERVICE_PAUSE_PENDING: "Pause Pending",
                win32service.SERVICE_PAUSED: "Paused",
            }
            state = state_map.get(status[1], "Unknown")
            print(f"Service {SERVICE_NAME} status: {state}")
            return state
        except Exception as e:
            print(f"Failed to query service status: {e}")
            return None
    
    @staticmethod
    def _is_service_installed() -> bool:
        """Check if service is installed"""
        try:
            win32serviceutil.QueryServiceStatus(SERVICE_NAME)
            return True
        except:
            return False
    
    @staticmethod
    def _create_registry_config():
        """Create default registry configuration"""
        try:
            import winreg
            
            # Create base key
            key = winreg.CreateKey(winreg.HKEY_LOCAL_MACHINE, REGISTRY_BASE)
            
            # Set default values
            winreg.SetValueEx(key, "core_host", 0, winreg.REG_SZ, "localhost")
            winreg.SetValueEx(key, "core_port", 0, winreg.REG_DWORD, 50051)
            winreg.SetValueEx(key, "ocr_enabled", 0, winreg.REG_DWORD, 1)
            winreg.SetValueEx(key, "hotkey_trigger", 0, winreg.REG_SZ, "ctrl+shift+j")
            winreg.SetValueEx(key, "log_level", 0, winreg.REG_SZ, "INFO")
            winreg.SetValueEx(key, "install_path", 0, winreg.REG_SZ, str(Path(__file__).parent))
            
            winreg.CloseKey(key)
            print("Registry configuration created")
            
        except Exception as e:
            print(f"Failed to create registry config: {e}")
    
    @staticmethod
    def _remove_registry_config():
        """Remove registry configuration"""
        try:
            import winreg
            winreg.DeleteKey(winreg.HKEY_LOCAL_MACHINE, REGISTRY_BASE)
            print("Registry configuration removed")
        except Exception as e:
            print(f"Failed to remove registry config: {e}")
    
    @staticmethod
    def set_registry_value(name: str, value):
        """Set a registry value"""
        try:
            import winreg
            key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, REGISTRY_BASE, 0, winreg.KEY_SET_VALUE)
            
            if isinstance(value, int):
                winreg.SetValueEx(key, name, 0, winreg.REG_DWORD, value)
            else:
                winreg.SetValueEx(key, name, 0, winreg.REG_SZ, str(value))
            
            winreg.CloseKey(key)
            print(f"Set {name} = {value}")
            return True
            
        except Exception as e:
            print(f"Failed to set registry value: {e}")
            return False
    
    @staticmethod
    def get_registry_value(name: str):
        """Get a registry value"""
        try:
            import winreg
            key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, REGISTRY_BASE, 0, winreg.KEY_READ)
            
            value, type_ = winreg.QueryValueEx(key, name)
            winreg.CloseKey(key)
            
            return value
            
        except Exception as e:
            print(f"Failed to get registry value: {e}")
            return None


def main():
    """Main entry point"""
    parser = argparse.ArgumentParser(description='JIA Windows Service Manager')
    parser.add_argument('command', choices=[
        'install', 'remove', 'start', 'stop', 'restart', 'status',
        'set', 'get', 'run'  # 'run' for debugging as console app
    ], help='Command to execute')
    parser.add_argument('--name', help='Registry value name (for set/get)')
    parser.add_argument('--value', help='Registry value (for set)')
    parser.add_argument('--debug', action='store_true', help='Run in debug mode')
    
    args = parser.parse_args()
    
    if args.command == 'install':
        if ServiceManager.install_service():
            ServiceManager.start_service()
    
    elif args.command == 'remove':
        ServiceManager.remove_service()
    
    elif args.command == 'start':
        ServiceManager.start_service()
    
    elif args.command == 'stop':
        ServiceManager.stop_service()
    
    elif args.command == 'restart':
        ServiceManager.restart_service()
    
    elif args.command == 'status':
        ServiceManager.query_service_status()
    
    elif args.command == 'set':
        if args.name and args.value:
            # Try to parse as int
            try:
                value = int(args.value)
            except ValueError:
                value = args.value
            ServiceManager.set_registry_value(args.name, value)
        else:
            print("Usage: python windows_service.py set --name KEY --value VALUE")
    
    elif args.command == 'get':
        if args.name:
            value = ServiceManager.get_registry_value(args.name)
            print(f"{args.name} = {value}")
        else:
            print("Usage: python windows_service.py get --name KEY")
    
    elif args.command == 'run':
        # Run as console application (for debugging)
        print("Running JIA Daemon in console mode (Ctrl+C to stop)...")
        
        from SystemDaemon import JiaSystemDaemon, DaemonConfig
        
        config = DaemonConfig(
            core_host='localhost',
            core_port=50051,
            ocr_enabled=True,
            hotkey_trigger='ctrl+shift+j',
            log_level='DEBUG' if args.debug else 'INFO'
        )
        
        daemon = JiaSystemDaemon(config)
        
        if daemon.initialize():
            try:
                daemon.start()
            except KeyboardInterrupt:
                print("\nStopping...")
            finally:
                daemon.stop()
        else:
            print("Failed to initialize daemon")


if __name__ == '__main__':
    # Check if running as service or command line
    if len(sys.argv) == 1:
        # Service mode - no arguments passed
        servicemanager.Initialize()
        servicemanager.PrepareToHostSingle(JiaService)
        servicemanager.StartServiceCtrlDispatcher()
    else:
        # Command line mode
        main()
