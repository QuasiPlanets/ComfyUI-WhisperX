"""
WhisperX WebSocket Handler for ComfyUI Integration
Handles real-time audio transcription through ComfyUI's existing WebSocket infrastructure
"""

import asyncio
import json
import logging
import base64
import numpy as np
from typing import Dict, Set, Optional
import websockets
from websockets.server import WebSocketServerProtocol

class WhisperXWebSocketHandler:
    """Handles WhisperX WebSocket connections and audio processing"""
    
    def __init__(self, whisperx_node):
        self.whisperx_node = whisperx_node
        self.clients: Set[WebSocketServerProtocol] = set()
        self.is_running = False
        self.audio_buffer = []
        self.sample_rate = 16000
        self.buffer_duration = 3.0  # Process audio every 3 seconds
        
    async def handle_websocket_message(self, websocket: WebSocketServerProtocol, message: str):
        """Handle incoming WebSocket messages from the browser"""
        try:
            data = json.loads(message)
            message_type = data.get('type')
            
            if message_type == 'audio_chunk':
                # Handle audio data from browser
                await self._handle_audio_chunk(websocket, data)
            elif message_type == 'ping':
                # Handle ping for connection health
                await websocket.send(json.dumps({'type': 'pong'}))
            elif message_type == 'start_transcription':
                # Start transcription mode
                await self._start_transcription(websocket)
            elif message_type == 'stop_transcription':
                # Stop transcription mode
                await self._stop_transcription(websocket)
            else:
                logging.warning(f"[WhisperX] Unknown message type: {message_type}")
                
        except json.JSONDecodeError:
            logging.error(f"[WhisperX] Invalid JSON received: {message}")
        except Exception as e:
            logging.error(f"[WhisperX] Error handling WebSocket message: {e}")
    
    async def _handle_audio_chunk(self, websocket: WebSocketServerProtocol, data: Dict):
        """Process incoming audio chunk from browser"""
        try:
            # Decode base64 audio data
            audio_data = base64.b64decode(data.get('audio', ''))
            
            # Convert to numpy array
            audio_array = np.frombuffer(audio_data, dtype=np.float32)
            
            # Add to buffer
            self.audio_buffer.extend(audio_array)
            
            # Check if we have enough audio for processing
            buffer_length = len(self.audio_buffer) / self.sample_rate
            if buffer_length >= self.buffer_duration:
                # Process the audio buffer
                await self._process_audio_buffer(websocket)
                
        except Exception as e:
            logging.error(f"[WhisperX] Error processing audio chunk: {e}")
    
    async def _process_audio_buffer(self, websocket: WebSocketServerProtocol):
        """Process accumulated audio buffer with WhisperX"""
        try:
            if not self.audio_buffer:
                return
                
            # Convert buffer to numpy array
            audio_array = np.array(self.audio_buffer, dtype=np.float32)
            
            # Process with WhisperX
            if hasattr(self.whisperx_node, 'process_audio'):
                result = await self.whisperx_node.process_audio(audio_array)
                
                # Send transcription result back to client
                await websocket.send(json.dumps({
                    'type': 'transcription_result',
                    'text': result.get('text', ''),
                    'confidence': result.get('confidence', 0.0),
                    'segments': result.get('segments', [])
                }))
            
            # Clear buffer
            self.audio_buffer = []
            
        except Exception as e:
            logging.error(f"[WhisperX] Error processing audio buffer: {e}")
    
    async def _start_transcription(self, websocket: WebSocketServerProtocol):
        """Start transcription mode"""
        try:
            self.is_running = True
            await websocket.send(json.dumps({
                'type': 'transcription_started',
                'status': 'ready'
            }))
            logging.info("[WhisperX] Transcription started")
        except Exception as e:
            logging.error(f"[WhisperX] Error starting transcription: {e}")
    
    async def _stop_transcription(self, websocket: WebSocketServerProtocol):
        """Stop transcription mode"""
        try:
            self.is_running = False
            await websocket.send(json.dumps({
                'type': 'transcription_stopped',
                'status': 'stopped'
            }))
            logging.info("[WhisperX] Transcription stopped")
        except Exception as e:
            logging.error(f"[WhisperX] Error stopping transcription: {e}")
    
    def add_client(self, websocket: WebSocketServerProtocol):
        """Add a new WebSocket client"""
        self.clients.add(websocket)
        logging.info(f"[WhisperX] Client connected. Total clients: {len(self.clients)}")
    
    def remove_client(self, websocket: WebSocketServerProtocol):
        """Remove a WebSocket client"""
        self.clients.discard(websocket)
        logging.info(f"[WhisperX] Client disconnected. Total clients: {len(self.clients)}")
    
    async def broadcast_transcription(self, text: str, confidence: float = 0.0):
        """Broadcast transcription result to all connected clients"""
        message = json.dumps({
            'type': 'transcription_result',
            'text': text,
            'confidence': confidence
        })
        
        # Send to all connected clients
        disconnected_clients = set()
        for client in self.clients:
            try:
                await client.send(message)
            except Exception as e:
                logging.error(f"[WhisperX] Error sending to client: {e}")
                disconnected_clients.add(client)
        
        # Remove disconnected clients
        for client in disconnected_clients:
            self.remove_client(client)
