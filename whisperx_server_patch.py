"""
WhisperX Server Patch for ComfyUI
Patches the server's WebSocket message handling at the server level
"""

import json
import logging
import threading
import time
from whisperx_comfyui_integration import get_whisperx_integration

def patch_server_websocket():
    """Patch the server's WebSocket handling at the server level"""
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
                    
                    # Store the original send method
                    original_send = server_instance.send
                    
                    # Create a patched send method that handles WhisperX messages
                    async def patched_send(message_type, data, sid=None):
                        # Check if this is a WhisperX message
                        if message_type == 'whisperx_audio_chunk':
                            # This is a WhisperX audio chunk - process it
                            if sid and sid in server_instance.sockets:
                                await whisperx_integration.handle_whisperx_message(
                                    server_instance.sockets[sid], 
                                    data, 
                                    sid
                                )
                            return
                        else:
                            # Use original send method for regular messages
                            await original_send(message_type, data, sid)
                    
                    # Replace the send method
                    server_instance.send = patched_send
                    
                    # Also patch the WebSocket message processing by intercepting the message loop
                    # We'll add a message interceptor to the existing WebSocket handler
                    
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
                        
                        # Since we can't modify the frozen route, we'll replace the handler function itself
                        # by patching it in the server module
                        
                        # Get the module that contains the handler
                        handler_module = original_websocket_handler.__module__
                        
                        # Try to replace it in the server module
                        try:
                            # Replace the handler in the server module
                            setattr(server, 'websocket_handler', patched_websocket_handler)
                            logging.info("[WhisperX] Successfully patched WebSocket handler in server module")
                            return
                        except Exception as e:
                            logging.warning(f"[WhisperX] Could not patch in server module: {e}")
                        
                        # Alternative: try to replace it in the PromptServer class
                        try:
                            setattr(server.PromptServer, 'websocket_handler', patched_websocket_handler)
                            logging.info("[WhisperX] Successfully patched WebSocket handler in PromptServer class")
                            return
                        except Exception as e:
                            logging.warning(f"[WhisperX] Could not patch in PromptServer class: {e}")
                        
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
                logging.error(f"[WhisperX] Error during server patch attempt {attempt}: {e}")
                logging.error(f"[WhisperX] Traceback: {traceback.format_exc()}")
                attempt += 1
                time.sleep(1)
        
        logging.error("[WhisperX] Failed to patch server after 30 attempts")
    
    # Start patching in a separate thread
    patch_thread = threading.Thread(target=patch_worker, daemon=True)
    patch_thread.start()

# Start the server patching process
patch_server_websocket()
