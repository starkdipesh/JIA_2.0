#!/usr/bin/env python3
"""
JIA Core IPC Bridge - gRPC and WebSocket Server

Provides unified IPC between Platform Adapters and JIA Core:
- gRPC server for high-performance streaming
- WebSocket server for browser/dashboard integration
- Message routing and protocol translation

Usage:
    python ipc_bridge.py --grpc-port 50051 --ws-port 8765
"""

import asyncio
import json
import logging
import argparse
from dataclasses import dataclass, asdict
from typing import Dict, List, Optional, Callable, Set
from datetime import datetime
import uuid

# gRPC imports
import grpc
from concurrent import futures

# WebSocket imports
import websockets
from websockets.server import WebSocketServerProtocol

# Import generated protobuf (would be auto-generated from jia_core.proto)
# For this implementation, we'll use dict-based messages matching the proto structure

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger('JiaIPCBridge')


@dataclass
class IPCConfig:
    """IPC Bridge configuration"""
    grpc_port: int = 50051
    ws_port: int = 8765
    max_workers: int = 10
    enable_grpc: bool = True
    enable_websocket: bool = True


class MessageRouter:
    """Routes messages between platform adapters, Core, and WebSocket clients"""
    
    def __init__(self):
        # Platform connections (Android, Windows, Linux)
        self.platform_adapters: Dict[str, 'PlatformConnection'] = {}
        
        # WebSocket clients (dashboards, debug tools)
        self.ws_clients: Set[WebSocketServerProtocol] = set()
        
        # Message handlers
        self.core_handler: Optional[Callable[[dict], dict]] = None
        self.platform_handlers: Dict[str, Callable[[dict], None]] = {}
        
    def register_platform(self, platform_id: str, connection: 'PlatformConnection'):
        """Register a platform adapter connection"""
        self.platform_adapters[platform_id] = connection
        logger.info(f"Platform registered: {platform_id}")
        
    def unregister_platform(self, platform_id: str):
        """Unregister a platform adapter"""
        if platform_id in self.platform_adapters:
            del self.platform_adapters[platform_id]
            logger.info(f"Platform unregistered: {platform_id}")
    
    def register_ws_client(self, ws: WebSocketServerProtocol):
        """Register WebSocket client"""
        self.ws_clients.add(ws)
        logger.info(f"WebSocket client connected. Total: {len(self.ws_clients)}")
    
    def unregister_ws_client(self, ws: WebSocketServerProtocol):
        """Unregister WebSocket client"""
        self.ws_clients.discard(ws)
        logger.info(f"WebSocket client disconnected. Total: {len(self.ws_clients)}")
    
    async def route_to_core(self, message: dict, platform_id: str) -> dict:
        """Route message from platform to Core"""
        logger.debug(f"Routing message from {platform_id} to Core: {message.get('type')}")
        
        if self.core_handler:
            response = self.core_handler(message)
            return response
        else:
            return {"error": "Core not available", "success": False}
    
    async def route_to_platform(self, message: dict, platform_id: Optional[str] = None):
        """Route message from Core to platform adapter"""
        target = platform_id or message.get('target_platform')
        
        if target and target in self.platform_adapters:
            conn = self.platform_adapters[target]
            await conn.send(message)
        else:
            # Broadcast to all platforms if no target specified
            for platform_id, conn in self.platform_adapters.items():
                await conn.send(message)
    
    async def broadcast_to_ws(self, message: dict):
        """Broadcast message to all WebSocket clients"""
        if not self.ws_clients:
            return
            
        disconnected = set()
        for ws in self.ws_clients:
            try:
                await ws.send(json.dumps(message))
            except:
                disconnected.add(ws)
        
        # Cleanup disconnected clients
        for ws in disconnected:
            self.ws_clients.discard(ws)


class PlatformConnection:
    """Represents a connection from a platform adapter"""
    
    def __init__(self, platform_id: str, platform_type: str, router: MessageRouter):
        self.platform_id = platform_id
        self.platform_type = platform_type  # android, windows, linux
        self.router = router
        self.message_queue: asyncio.Queue = asyncio.Queue()
        self.connected = False
        self.last_heartbeat = datetime.now()
        
    async def send(self, message: dict):
        """Send message to platform adapter"""
        await self.message_queue.put(message)
    
    async def receive(self) -> dict:
        """Receive message from platform adapter"""
        return await self.message_queue.get()


class GrpcServicer:
    """gRPC service implementation for Core IPC"""
    
    def __init__(self, router: MessageRouter):
        self.router = router
        
    async def StreamCommands(self, request_iterator, context):
        """Bidirectional streaming for platform communication"""
        # First message should identify the platform
        platform_id = None
        
        async for message in request_iterator:
            if platform_id is None:
                platform_id = message.get('platform_id', str(uuid.uuid4()))
                platform_type = message.get('platform_type', 'unknown')
                
                conn = PlatformConnection(platform_id, platform_type, self.router)
                self.router.register_platform(platform_id, conn)
                conn.connected = True
                
                logger.info(f"gRPC stream started: {platform_id} ({platform_type})")
            
            # Route to Core
            response = await self.router.route_to_core(message, platform_id)
            
            # Send response back to platform
            yield response
            
            # Check for any pending messages to platform
            try:
                pending = await asyncio.wait_for(conn.receive(), timeout=0.01)
                yield pending
            except asyncio.TimeoutError:
                pass
        
        # Cleanup on disconnect
        if platform_id:
            self.router.unregister_platform(platform_id)
            logger.info(f"gRPC stream ended: {platform_id}")
    
    async def ProcessCommand(self, request, context):
        """One-shot command processing"""
        platform_id = request.get('platform_id', 'unknown')
        response = await self.router.route_to_core(request, platform_id)
        return response
    
    async def UpdateScreenContext(self, request, context):
        """Receive screen context update"""
        platform_id = request.get('platform_id', 'unknown')
        
        # Broadcast to WebSocket clients for monitoring
        await self.router.broadcast_to_ws({
            'type': 'screen_context',
            'platform': platform_id,
            'timestamp': datetime.now().isoformat(),
            'data': request
        })
        
        # Route to Core
        response = await self.router.route_to_core(request, platform_id)
        return response
    
    async def NotifyHardwareEvent(self, request, context):
        """Receive hardware event notification"""
        platform_id = request.get('platform_id', 'unknown')
        
        # Broadcast to WebSocket clients
        await self.router.broadcast_to_ws({
            'type': 'hardware_event',
            'platform': platform_id,
            'timestamp': datetime.now().isoformat(),
            'data': request
        })
        
        # Route to Core
        response = await self.router.route_to_core(request, platform_id)
        return response
    
    async def HealthCheck(self, request, context):
        """Health check endpoint"""
        return {
            'healthy': True,
            'core_version': '2.0.0',
            'timestamp': datetime.now().isoformat(),
            'metrics': {
                'platforms_connected': len(self.router.platform_adapters),
                'ws_clients': len(self.router.ws_clients)
            }
        }


class IPCBridgeServer:
    """Main IPC Bridge server coordinating gRPC and WebSocket"""
    
    def __init__(self, config: IPCConfig):
        self.config = config
        self.router = MessageRouter()
        self.grpc_server = None
        self.ws_server = None
        self.running = False
        
        # gRPC servicer
        self.grpc_servicer = GrpcServicer(self.router)
        
    async def start(self):
        """Start the IPC bridge server"""
        self.running = True
        
        # Start gRPC server
        if self.config.enable_grpc:
            await self._start_grpc()
        
        # Start WebSocket server
        if self.config.enable_websocket:
            await self._start_websocket()
        
        logger.info("IPC Bridge server started")
        
        # Keep running
        while self.running:
            await asyncio.sleep(1)
    
    async def _start_grpc(self):
        """Start gRPC server"""
        self.grpc_server = grpc.aio.server(
            futures.ThreadPoolExecutor(max_workers=self.config.max_workers)
        )
        
        # Add service (would use generated code in production)
        # jia_core_pb2_grpc.add_JiaCoreServiceServicer_to_server(
        #     self.grpc_servicer, self.grpc_server
        # )
        
        listen_addr = f'[::]:{self.config.grpc_port}'
        self.grpc_server.add_insecure_port(listen_addr)
        await self.grpc_server.start()
        
        logger.info(f"gRPC server started on {listen_addr}")
    
    async def _start_websocket(self):
        """Start WebSocket server"""
        self.ws_server = await websockets.serve(
            self._handle_websocket,
            "0.0.0.0",
            self.config.ws_port
        )
        
        logger.info(f"WebSocket server started on ws://0.0.0.0:{self.config.ws_port}")
    
    async def _handle_websocket(self, ws: WebSocketServerProtocol, path: str):
        """Handle WebSocket client connection"""
        self.router.register_ws_client(ws)
        
        try:
            async for message in ws:
                try:
                    data = json.loads(message)
                    await self._handle_ws_message(ws, data)
                except json.JSONDecodeError:
                    await ws.send(json.dumps({'error': 'Invalid JSON'}))
        except websockets.exceptions.ConnectionClosed:
            pass
        finally:
            self.router.unregister_ws_client(ws)
    
    async def _handle_ws_message(self, ws: WebSocketServerProtocol, message: dict):
        """Handle message from WebSocket client"""
        msg_type = message.get('type')
        
        if msg_type == 'get_status':
            status = {
                'type': 'status',
                'platforms': list(self.router.platform_adapters.keys()),
                'ws_clients': len(self.router.ws_clients)
            }
            await ws.send(json.dumps(status))
            
        elif msg_type == 'send_command':
            # Forward command to platform
            target = message.get('target')
            await self.router.route_to_platform(message, target)
            
        elif msg_type == 'subscribe':
            # Client subscribes to events
            pass
            
        else:
            await ws.send(json.dumps({'error': f'Unknown message type: {msg_type}'}))
    
    def stop(self):
        """Stop the IPC bridge server"""
        self.running = False
        
        if self.grpc_server:
            self.grpc_server.stop(0)
        
        if self.ws_server:
            self.ws_server.close()
        
        logger.info("IPC Bridge server stopped")
    
    def set_core_handler(self, handler: Callable[[dict], dict]):
        """Set the Core message handler"""
        self.router.core_handler = handler


# Mock Core handler for testing
def mock_core_handler(message: dict) -> dict:
    """Mock Core that echoes back responses"""
    msg_type = message.get('type', 'unknown')
    
    handlers = {
        'COMMAND': lambda: {'success': True, 'action': 'execute', 'result': 'Command executed'},
        'SCREEN_CONTEXT': lambda: {'success': True, 'actions': []},
        'HARDWARE_EVENT': lambda: {'success': True, 'activate': True},
        'PING': lambda: {'success': True, 'pong': True},
    }
    
    handler = handlers.get(msg_type, lambda: {'success': False, 'error': 'Unknown type'})
    
    return {
        'type': 'RESPONSE',
        'timestamp': datetime.now().isoformat(),
        'request_id': message.get('message_id'),
        **handler()
    }


async def main():
    """Main entry point"""
    parser = argparse.ArgumentParser(description='JIA IPC Bridge Server')
    parser.add_argument('--grpc-port', type=int, default=50051, help='gRPC port')
    parser.add_argument('--ws-port', type=int, default=8765, help='WebSocket port')
    parser.add_argument('--no-grpc', action='store_true', help='Disable gRPC')
    parser.add_argument('--no-ws', action='store_true', help='Disable WebSocket')
    
    args = parser.parse_args()
    
    config = IPCConfig(
        grpc_port=args.grpc_port,
        ws_port=args.ws_port,
        enable_grpc=not args.no_grpc,
        enable_websocket=not args.no_ws
    )
    
    server = IPCBridgeServer(config)
    server.set_core_handler(mock_core_handler)
    
    try:
        await server.start()
    except KeyboardInterrupt:
        logger.info("Interrupted by user")
    finally:
        server.stop()


if __name__ == '__main__':
    asyncio.run(main())
