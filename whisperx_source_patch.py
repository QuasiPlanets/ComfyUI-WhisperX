"""
WhisperX Source Patch for ComfyUI
Patches the WebSocket handler at its source definition
"""

import json
import logging
import threading
import time
from whisperx_comfyui_integration import get_whisperx_integration

def patch_websocket_source():
    """Patch the WebSocket handler at its source definition"""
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
                    
                    # Find the WebSocket route and get its handler
                    websocket_handler = None
                    for route in server_instance.routes:
                        if hasattr(route, 'handler') and 'websocket_handler' in str(route.handler):
                            websocket_handler = route.handler
                            break
                    
                    if websocket_handler:
                        # Store the original handler
                        original_websocket_handler = websocket_handler
                        
                        # Create a wrapper that adds WhisperX processing
                        async def wrapped_websocket_handler(request):
                            # Call the original handler but intercept messages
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
                                                logging.info(f"[WhisperX DEBUG] Processing WhisperX message: {data.get('type')}")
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
                        
                        # Try to replace the handler by modifying the route's handler attribute
                        # Since the route is frozen, we'll try a different approach
                        
                        # Try to replace the handler by modifying the function's globals
                        try:
                            # Get the function's module
                            func_module = original_websocket_handler.__module__
                            func_name = original_websocket_handler.__name__
                            
                            # Try to replace it in the module's globals
                            import sys
                            module = sys.modules.get(func_module)
                            if module and hasattr(module, func_name):
                                setattr(module, func_name, wrapped_websocket_handler)
                                logging.info("[WhisperX] Successfully patched WebSocket handler in module globals")
                                return
                        except Exception as e:
                            logging.warning(f"[WhisperX] Could not patch in module globals: {e}")
                        
                        # Alternative: try to replace the handler by modifying the function's closure
                        try:
                            # This is a bit hacky, but we'll try to replace the function's closure
                            import types
                            original_websocket_handler.__code__ = wrapped_websocket_handler.__code__
                            original_websocket_handler.__closure__ = wrapped_websocket_handler.__closure__
                            original_websocket_handler.__defaults__ = wrapped_websocket_handler.__defaults__
                            original_websocket_handler.__kwdefaults__ = wrapped_websocket_handler.__kwdefaults__
                            
                            logging.info("[WhisperX] Successfully patched WebSocket handler function closure")
                            return
                        except Exception as e:
                            logging.warning(f"[WhisperX] Could not patch function closure: {e}")
                        
                        # If all else fails, we'll use a different approach
                        # We'll create a message interceptor that processes messages before they reach the handler
                        
                        # Create a message interceptor that processes messages before they reach the handler
                        async def message_interceptor(ws, msg, sid):
                            try:
                                data = json.loads(msg.data)
                                
                                # Check if this is a WhisperX message
                                if data.get('type', '').startswith('whisperx_'):
                                    # Handle WhisperX messages
                                    await whisperx_integration.handle_whisperx_message(ws, data, sid)
                                    return True  # Message handled
                                
                                return False  # Message not handled, continue with normal processing
                                
                            except json.JSONDecodeError:
                                return False  # Not JSON, continue with normal processing
                            except Exception as e:
                                logging.error(f"Error in message interceptor: {e}")
                                return False
                        
                        # Store the interceptor in the server instance
                        server_instance.whisperx_message_interceptor = message_interceptor
                        
                        logging.info("[WhisperX] Successfully set up message interceptor")
                        return
                    
                    logging.warning("[WhisperX] WebSocket handler not found")
                
                attempt += 1
                time.sleep(1)
                
            except Exception as e:
                import traceback
                logging.error(f"[WhisperX] Error during source patch attempt {attempt}: {e}")
                logging.error(f"[WhisperX] Traceback: {traceback.format_exc()}")
                attempt += 1
                time.sleep(1)
        
        logging.error("[WhisperX] Failed to patch WebSocket source after 30 attempts")
    
    # Start patching in a separate thread
    patch_thread = threading.Thread(target=patch_worker, daemon=True)
    patch_thread.start()

# Start the source patching process
patch_websocket_source()
