"""
WhisperX Message Handler for ComfyUI
Adds WhisperX message processing to ComfyUI's WebSocket handler
"""

import json
import logging
import threading
import time
from whisperx_comfyui_integration import get_whisperx_integration

def add_whisperx_message_handling():
    """Add WhisperX message handling to ComfyUI's WebSocket handler"""
    def patch_worker():
        max_attempts = 30  # Wait up to 30 seconds
        attempt = 0
        
        while attempt < max_attempts:
            try:
                import server
                
                # Check if server instance exists
                if hasattr(server.PromptServer, 'instance') and server.PromptServer.instance is not None:
                    server_instance = server.PromptServer.instance
                    
                    # Get WhisperX integration
                    whisperx_integration = get_whisperx_integration()
                    
                    # Store the original WebSocket handler
                    original_websocket_handler = None
                    
                    # Find the WebSocket handler in the routes
                    for route in server_instance.routes:
                        # Check multiple ways to identify the WebSocket route
                        is_websocket_route = False
                        
                        # Method 1: Check if handler name contains websocket_handler
                        if hasattr(route, 'handler') and 'websocket_handler' in str(route.handler):
                            is_websocket_route = True
                        
                        # Method 2: Check if route path is /ws
                        elif hasattr(route, 'resource') and route.resource == '/ws':
                            is_websocket_route = True
                        
                        # Method 3: Check if route path is /ws
                        elif hasattr(route, 'path') and route.path == '/ws':
                            is_websocket_route = True
                        
                        # Method 4: Check if route path is /ws
                        elif hasattr(route, '_path') and route._path == '/ws':
                            is_websocket_route = True
                        
                        # Method 5: Check if route has GET method and path contains ws
                        elif hasattr(route, 'method') and route.method == 'GET' and hasattr(route, 'resource') and 'ws' in str(route.resource):
                            is_websocket_route = True
                        
                        if is_websocket_route:
                            original_websocket_handler = route.handler
                            logging.info(f"[WhisperX DEBUG] Found WebSocket route: {route}")
                            break
                    
                    if original_websocket_handler:
                        # Create a wrapper that adds WhisperX handling
                        async def wrapped_websocket_handler(request):
                            ws = server.web.WebSocketResponse()
                            await ws.prepare(request)
                            
                            # Get client ID
                            sid = request.rel_url.query.get('clientId', '')
                            if sid:
                                server_instance.sockets.pop(sid, None)
                            else:
                                import uuid
                                sid = uuid.uuid4().hex
                            
                            # Store WebSocket for backward compatibility
                            server_instance.sockets[sid] = ws
                            server_instance.sockets_metadata[sid] = {"feature_flags": {}}
                            
                            try:
                                # Send initial state to the new client
                                await server_instance.send("status", {"status": server_instance.get_queue_info(), "sid": sid}, sid)
                                
                                # On reconnect if we are the currently executing client send the current node
                                if server_instance.client_id == sid and server_instance.last_node_id is not None:
                                    await server_instance.send("executing", { "node": server_instance.last_node_id }, sid)
                                
                                # Flag to track if we've received the first message
                                first_message = True
                                
                                async for msg in ws:
                                    if msg.type == server.aiohttp.WSMsgType.ERROR:
                                        logging.warning('ws connection closed with exception %s' % ws.exception())
                                    elif msg.type == server.aiohttp.WSMsgType.TEXT:
                                        try:
                                            data = json.loads(msg.data)
                                            
                                            # Check if this is a WhisperX message
                                            if data.get('type', '').startswith('whisperx_'):
                                                # Handle WhisperX messages
                                                await whisperx_integration.handle_whisperx_message(ws, data, sid)
                                            else:
                                                # Handle regular ComfyUI messages (original logic)
                                                if first_message and data.get("type") == "feature_flags":
                                                    # Store client feature flags
                                                    client_flags = data.get("data", {})
                                                    server_instance.sockets_metadata[sid]["feature_flags"] = client_flags
                                                    
                                                    # Send server feature flags in response
                                                    await server_instance.send(
                                                        "feature_flags",
                                                        server.feature_flags.get_server_features(),
                                                        sid,
                                                    )
                                                    
                                                    logging.info(f"Feature flags negotiated for client {sid}: {client_flags}")
                                                
                                                first_message = False
                                                
                                        except json.JSONDecodeError:
                                            logging.warning(f"Invalid JSON received from client {sid}: {msg.data}")
                                        except Exception as e:
                                            logging.error(f"Error processing WebSocket message: {e}")
                                            
                            finally:
                                server_instance.sockets.pop(sid, None)
                                server_instance.sockets_metadata.pop(sid, None)
                                whisperx_integration.cleanup_client(sid)
                                
                            return ws
                        
                        # Replace the route handler
                        for route in server_instance.routes:
                            if hasattr(route, 'handler') and 'websocket_handler' in str(route.handler):
                                route.handler = wrapped_websocket_handler
                                logging.info("[WhisperX] Successfully added WhisperX message handling to WebSocket")
                                return
                    
                    logging.warning("[WhisperX] WebSocket handler not found")
                
                attempt += 1
                time.sleep(1)
                
            except Exception as e:
                import traceback
                logging.error(f"[WhisperX] Error during message handler patch attempt {attempt}: {e}")
                logging.error(f"[WhisperX] Traceback: {traceback.format_exc()}")
                # Add more detailed debugging
                try:
                    import server
                    if hasattr(server.PromptServer, 'instance') and server.PromptServer.instance is not None:
                        server_instance = server.PromptServer.instance
                        logging.info(f"[WhisperX DEBUG] Server instance found: {server_instance}")
                        logging.info(f"[WhisperX DEBUG] Routes count: {len(server_instance.routes) if hasattr(server_instance, 'routes') else 'No routes'}")
                        if hasattr(server_instance, 'routes'):
                            for i, route in enumerate(server_instance.routes):
                                logging.info(f"[WhisperX DEBUG] Route {i}: {route}")
                                if hasattr(route, 'handler'):
                                    logging.info(f"[WhisperX DEBUG] Route {i} handler: {route.handler}")
                except Exception as debug_e:
                    logging.error(f"[WhisperX DEBUG] Error during debugging: {debug_e}")
                attempt += 1
                time.sleep(1)
        
        logging.error("[WhisperX] Failed to add WhisperX message handling after 30 attempts")
    
    # Start patching in a separate thread
    patch_thread = threading.Thread(target=patch_worker, daemon=True)
    patch_thread.start()

# Start the message handling patching process
add_whisperx_message_handling()
