"""
WhisperX Simple WebSocket Interceptor for ComfyUI
Patches the WebSocket handler function directly to add WhisperX message processing
"""

import json
import logging
import threading
import time
from whisperx_comfyui_integration import get_whisperx_integration

def patch_websocket_handler():
    """Patch the WebSocket handler function directly"""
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
                    
                    # Find the WebSocket handler function
                    websocket_handler = None
                    for route in server_instance.routes:
                        if hasattr(route, 'handler') and 'websocket_handler' in str(route.handler):
                            websocket_handler = route.handler
                            break
                    
                    if websocket_handler:
                        # Store the original handler
                        original_websocket_handler = websocket_handler
                        
                        # Create a new handler that includes WhisperX processing
                        async def patched_websocket_handler(request):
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
                        
                        # Replace the handler function in the route
                        # We need to find a way to replace it without modifying the frozen object
                        # Let's try to patch it at the module level
                        
                        # Get the module that contains the handler
                        handler_module = original_websocket_handler.__module__
                        handler_name = original_websocket_handler.__name__
                        
                        # Try to replace it in the module's globals
                        try:
                            import sys
                            module = sys.modules.get(handler_module)
                            if module and hasattr(module, handler_name):
                                setattr(module, handler_name, patched_websocket_handler)
                                logging.info("[WhisperX] Successfully patched WebSocket handler at module level")
                                return
                        except Exception as e:
                            import traceback
                            logging.warning(f"[WhisperX] Could not patch at module level: {e}")
                            logging.warning(f"[WhisperX] Module level traceback: {traceback.format_exc()}")
                        
                        # Alternative approach: patch the server's websocket_handler attribute
                        if hasattr(server_instance, 'websocket_handler'):
                            server_instance.websocket_handler = patched_websocket_handler
                            logging.info("[WhisperX] Successfully patched WebSocket handler in server instance")
                            return
                        
                        # If all else fails, try to monkey patch the route handler
                        # We'll need to be more creative since the route is frozen
                        
                        # Try to replace the handler by modifying the route's __dict__ or similar
                        try:
                            # This is a bit hacky, but we'll try to replace the handler directly
                            import types
                            route.handler = types.MethodType(patched_websocket_handler, route)
                            logging.info("[WhisperX] Successfully patched WebSocket handler using types.MethodType")
                            return
                        except Exception as e:
                            import traceback
                            logging.warning(f"[WhisperX] Could not patch using types.MethodType: {e}")
                            logging.warning(f"[WhisperX] MethodType traceback: {traceback.format_exc()}")
                        
                        logging.warning("[WhisperX] Could not find a way to patch the WebSocket handler")
                    
                    logging.warning("[WhisperX] WebSocket handler not found")
                
                attempt += 1
                time.sleep(1)
                
            except Exception as e:
                import traceback
                logging.error(f"[WhisperX] Error during handler patch attempt {attempt}: {e}")
                logging.error(f"[WhisperX] Traceback: {traceback.format_exc()}")
                attempt += 1
                time.sleep(1)
        
        logging.error("[WhisperX] Failed to patch WebSocket handler after 30 attempts")
    
    # Start patching in a separate thread
    patch_thread = threading.Thread(target=patch_worker, daemon=True)
    patch_thread.start()

# Start the handler patching process
patch_websocket_handler()
