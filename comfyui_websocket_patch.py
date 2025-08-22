"""
ComfyUI WebSocket Patch for WhisperX Integration
Extends ComfyUI's existing WebSocket handler to support WhisperX audio processing
"""

import json
import logging
import base64
import numpy as np
from typing import Dict, Any
import aiohttp
from aiohttp import web

class ComfyUIWebSocketPatch:
    """Patch to extend ComfyUI's WebSocket handler with WhisperX functionality"""
    
    def __init__(self, whisperx_handler):
        self.whisperx_handler = whisperx_handler
        self.original_websocket_handler = None
        
    def patch_websocket_handler(self, server_instance):
        """Patch ComfyUI's WebSocket handler to support WhisperX messages"""
        try:
            # Store original handler
            self.original_websocket_handler = server_instance.websocket_handler
            
            # Create new handler that extends the original
            async def extended_websocket_handler(request):
                ws = web.WebSocketResponse()
                await ws.prepare(request)
                
                # Get client ID
                sid = request.rel_url.query.get('clientId', '')
                if sid:
                    server_instance.sockets.pop(sid, None)
                else:
                    sid = server_instance.uuid.uuid4().hex
                
                # Store WebSocket for backward compatibility
                server_instance.sockets[sid] = ws
                server_instance.sockets_metadata[sid] = {"feature_flags": {}}
                
                # Add to WhisperX handler
                self.whisperx_handler.add_client(ws)
                
                try:
                    # Send initial state to the new client
                    await server_instance.send("status", {"status": server_instance.get_queue_info(), "sid": sid}, sid)
                    
                    # On reconnect if we are the currently executing client send the current node
                    if server_instance.client_id == sid and server_instance.last_node_id is not None:
                        await server_instance.send("executing", { "node": server_instance.last_node_id }, sid)
                    
                    # Flag to track if we've received the first message
                    first_message = True
                    
                    async for msg in ws:
                        if msg.type == aiohttp.WSMsgType.ERROR:
                            logging.warning('ws connection closed with exception %s' % ws.exception())
                        elif msg.type == aiohttp.WSMsgType.TEXT:
                            try:
                                data = json.loads(msg.data)
                                
                                # Check if this is a WhisperX message
                                if data.get('type', '').startswith('whisperx_'):
                                    # Handle WhisperX messages
                                    await self._handle_whisperx_message(ws, data)
                                else:
                                    # Handle regular ComfyUI messages
                                    await self._handle_comfyui_message(server_instance, sid, data, first_message)
                                
                                first_message = False
                                
                            except json.JSONDecodeError:
                                logging.warning(f"Invalid JSON received from client {sid}: {msg.data}")
                            except Exception as e:
                                logging.error(f"Error processing WebSocket message: {e}")
                                
                finally:
                    server_instance.sockets.pop(sid, None)
                    server_instance.sockets_metadata.pop(sid, None)
                    self.whisperx_handler.remove_client(ws)
                    
                return ws
            
            # Replace the handler
            server_instance.websocket_handler = extended_websocket_handler
            logging.info("[WhisperX] Successfully patched ComfyUI WebSocket handler")
            
        except Exception as e:
            logging.error(f"[WhisperX] Error patching WebSocket handler: {e}")
    
    async def _handle_whisperx_message(self, websocket, data):
        """Handle WhisperX-specific WebSocket messages"""
        try:
            message_type = data.get('type')
            
            if message_type == 'whisperx_audio_chunk':
                # Handle audio data from browser
                await self._handle_audio_chunk(websocket, data)
            elif message_type == 'whisperx_ping':
                # Handle ping for connection health
                await websocket.send(json.dumps({'type': 'whisperx_pong'}))
            elif message_type == 'whisperx_start_transcription':
                # Start transcription mode
                await self._start_transcription(websocket)
            elif message_type == 'whisperx_stop_transcription':
                # Stop transcription mode
                await self._stop_transcription(websocket)
            else:
                logging.warning(f"[WhisperX] Unknown message type: {message_type}")
                
        except Exception as e:
            logging.error(f"[WhisperX] Error handling WhisperX message: {e}")
    
    async def _handle_comfyui_message(self, server_instance, sid, data, first_message):
        """Handle regular ComfyUI WebSocket messages"""
        try:
            # Check if first message is feature flags
            if first_message and data.get("type") == "feature_flags":
                # Store client feature flags
                client_flags = data.get("data", {})
                server_instance.sockets_metadata[sid]["feature_flags"] = client_flags
                
                # Send server feature flags in response
                await server_instance.send(
                    "feature_flags",
                    server_instance.feature_flags.get_server_features(),
                    sid,
                )
                
                logging.info(f"Feature flags negotiated for client {sid}: {client_flags}")
            else:
                # Handle other ComfyUI messages (this would be the original logic)
                pass
                
        except Exception as e:
            logging.error(f"[WhisperX] Error handling ComfyUI message: {e}")
    
    async def _handle_audio_chunk(self, websocket, data):
        """Process incoming audio chunk from browser"""
        try:
            # Decode base64 audio data
            audio_data = base64.b64decode(data.get('audio', ''))
            
            # Convert to numpy array
            audio_array = np.frombuffer(audio_data, dtype=np.float32)
            
            # Process with WhisperX handler
            await self.whisperx_handler._handle_audio_chunk(websocket, data)
            
        except Exception as e:
            logging.error(f"[WhisperX] Error processing audio chunk: {e}")
    
    async def _start_transcription(self, websocket):
        """Start transcription mode"""
        try:
            await websocket.send(json.dumps({
                'type': 'whisperx_transcription_started',
                'status': 'ready'
            }))
            logging.info("[WhisperX] Transcription started")
        except Exception as e:
            logging.error(f"[WhisperX] Error starting transcription: {e}")
    
    async def _stop_transcription(self, websocket):
        """Stop transcription mode"""
        try:
            await websocket.send(json.dumps({
                'type': 'whisperx_transcription_stopped',
                'status': 'stopped'
            }))
            logging.info("[WhisperX] Transcription stopped")
        except Exception as e:
            logging.error(f"[WhisperX] Error stopping transcription: {e}")
