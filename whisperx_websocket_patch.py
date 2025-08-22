"""
WhisperX WebSocket Patch for ComfyUI
Monkey patches ComfyUI's WebSocket handler to support WhisperX messages
"""

import json
import logging
import asyncio
from whisperx_comfyui_integration import get_whisperx_integration

def patch_comfyui_websocket():
    """Patch ComfyUI's WebSocket handler to support WhisperX messages"""
    try:
        # Import ComfyUI server
        import server
        
        # Wait for server instance to be created
        if not hasattr(server.PromptServer, 'instance') or server.PromptServer.instance is None:
            logging.info("[WhisperX] Waiting for ComfyUI server instance to be created...")
            return False
        
        # Get the server instance
        server_instance = server.PromptServer.instance
        
        # Get WhisperX integration
        whisperx_integration = get_whisperx_integration()
        
        # Create new WebSocket handler that extends the original
        async def extended_websocket_handler(request):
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
        
        # Replace the WebSocket handler in the routes
        for route in server_instance.routes:
            if hasattr(route, 'handler') and 'websocket_handler' in str(route.handler):
                route.handler = extended_websocket_handler
                logging.info("[WhisperX] Successfully patched ComfyUI WebSocket handler")
                return True
        
        logging.info("[WhisperX] Successfully patched ComfyUI WebSocket handler")
        return True
        
    except Exception as e:
        logging.error(f"[WhisperX] Error patching WebSocket handler: {e}")
        return False

# Auto-patch when module is imported
try:
    patch_comfyui_websocket()
except Exception as e:
    logging.error(f"[WhisperX] Auto-patch failed: {e}")
