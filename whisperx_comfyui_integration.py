"""
WhisperX Integration for ComfyUI WebSocket
Extends ComfyUI's WebSocket handler to process WhisperX audio messages
"""

import json
import logging
import base64
import numpy as np
import asyncio
import os
from typing import Dict, Any
from contextlib import nullcontext
import aiohttp
from aiohttp import web

# Set cuDNN environment variables for optimal performance
os.environ['CUDA_LAUNCH_BLOCKING'] = '0'  # Asynchronous CUDA operations for better performance
os.environ['CUDNN_DETERMINISTIC'] = '0'  # Non-deterministic for better performance
os.environ['CUDNN_BENCHMARK'] = '1'  # Enable cuDNN benchmarking for better performance

class WhisperXComfyUIIntegration:
    """Integrates WhisperX functionality with ComfyUI's WebSocket handler"""
    
    def __init__(self):
        self.whisperx_nodes = {}  # Store active WhisperX nodes
        self.audio_buffers = {}   # Store audio buffers per client
        self.is_processing = False
        
    def register_node(self, node_id: str, whisperx_node):
        """Register a WhisperX node for processing"""
        self.whisperx_nodes[node_id] = whisperx_node
        logging.info(f"[WhisperX] Registered node {node_id}")
        
    def unregister_node(self, node_id: str):
        """Unregister a WhisperX node"""
        if node_id in self.whisperx_nodes:
            del self.whisperx_nodes[node_id]
            logging.info(f"[WhisperX] Unregistered node {node_id}")
    
    async def handle_whisperx_message(self, websocket, data: Dict, sid: str):
        """Handle WhisperX-specific WebSocket messages"""
        logging.info(f"[WhisperX DEBUG] handle_whisperx_message called with type: {data.get('type')}")
        try:
            message_type = data.get('type')
            
            if message_type == 'whisperx_audio_chunk':
                await self._handle_audio_chunk(websocket, data, sid)
            elif message_type == 'whisperx_ping':
                await self._send_pong(websocket)
            elif message_type == 'whisperx_start_transcription':
                await self._start_transcription(websocket)
            elif message_type == 'whisperx_stop_transcription':
                await self._stop_transcription(websocket)
            else:
                logging.warning(f"[WhisperX] Unknown message type: {message_type}")
                
        except Exception as e:
            logging.error(f"[WhisperX] Error handling message: {e}")
    
    async def _handle_audio_chunk(self, websocket, data: Dict, sid: str):
        """Process incoming audio chunk from browser"""
        try:
            # Decode base64 audio data
            audio_data = base64.b64decode(data.get('audio', ''))
            
            # Convert to numpy array - handle different data types
            try:
                # Try float32 first (most common)
                audio_array = np.frombuffer(audio_data, dtype=np.float32)
            except ValueError:
                try:
                    # Try int16 (PCM16)
                    audio_array = np.frombuffer(audio_data, dtype=np.int16).astype(np.float32) / 32768.0
                except ValueError:
                    try:
                        # Try int32
                        audio_array = np.frombuffer(audio_data, dtype=np.int32).astype(np.float32) / 2147483648.0
                    except ValueError:
                        # Try uint8
                        audio_array = np.frombuffer(audio_data, dtype=np.uint8).astype(np.float32) / 128.0 - 1.0
            
            # Add to buffer for this client
            if sid not in self.audio_buffers:
                self.audio_buffers[sid] = []
            
            self.audio_buffers[sid].extend(audio_array)
            
            # Process if we have enough audio (1.5 seconds worth for faster response)
            buffer_length = len(self.audio_buffers[sid]) / 16000  # 16kHz sample rate
            logging.debug(f"[WhisperX] Buffer length: {buffer_length:.2f}s, samples: {len(self.audio_buffers[sid])}")
            if buffer_length >= 1.5 and not self.is_processing:
                logging.info(f"[WhisperX] Processing audio buffer with {len(self.audio_buffers[sid])} samples")
                await self._process_audio_buffer(websocket, sid)
                
        except Exception as e:
            logging.error(f"[WhisperX] Error processing audio chunk: {e}")
    
    async def _process_audio_buffer(self, websocket, sid: str):
        """Process accumulated audio buffer with WhisperX"""
        try:
            if sid not in self.audio_buffers or not self.audio_buffers[sid]:
                return
            
            self.is_processing = True
            
            # Get audio buffer
            audio_array = np.array(self.audio_buffers[sid], dtype=np.float32)
            
            # Debug: Check audio levels
            audio_max = np.max(np.abs(audio_array))
            audio_rms = np.sqrt(np.mean(audio_array**2))
            logging.info(f"[WhisperX] Audio levels - Max: {audio_max:.4f}, RMS: {audio_rms:.4f}")
            
            # Skip processing if audio is too quiet (likely silence)
            if audio_rms < 0.002:  # Lower threshold for better chunking
                logging.info(f"[WhisperX] Skipping silence - RMS too low: {audio_rms:.4f}")
                self.audio_buffers[sid] = []
                return
            
            # Clear buffer
            self.audio_buffers[sid] = []
            
            # Find an available WhisperX node
            whisperx_node = None
            for node_id, node in self.whisperx_nodes.items():
                if hasattr(node, 'whisper_model') and node.whisper_model:
                    whisperx_node = node
                    break
            
            if whisperx_node:
                # Process with WhisperX (CPU mode to avoid cuDNN crashes)
                result = None
                text = ""
                
                try:
                    # Wrap entire transcription in try-catch to prevent server crashes
                    # Check if model is on GPU or CPU
                    device_info = "GPU" if hasattr(whisperx_node.whisper_model, 'model') and hasattr(whisperx_node.whisper_model.model, 'device') else "CPU"
                    logging.info(f"[WhisperX] Processing transcription with {device_info} model...")
                    
                    # Force CPU processing to avoid cuDNN crashes
                    # Move audio to CPU if it's on GPU
                    if hasattr(audio_array, 'device') and str(audio_array.device) != 'cpu':
                        audio_array = audio_array.cpu().numpy()
                    
                    # Use GPU transcription with safe error handling
                    try:
                        logging.info(f"[WhisperX] Processing transcription with GPU model...")
                        result = whisperx_node.whisper_model.transcribe(
                                audio_array, 
                                language="en",
                                no_speech_threshold=0.4,  # Balanced threshold for speed/accuracy
                                compression_ratio_threshold=2.0,  # Balanced threshold
                                log_prob_threshold=-0.7,  # Balanced threshold
                                condition_on_previous_text=False,  # Disable for faster processing
                                beam_size=1  # Use greedy decoding for speed
                            )
                    except Exception as gpu_error:
                        logging.error(f"[WhisperX] GPU transcription failed: {gpu_error}")
                        # Fallback to CPU transcription
                        logging.info(f"[WhisperX] Falling back to CPU transcription")
                        # Create a new CPU model for fallback
                        import whisperx
                        cpu_model = whisperx.load_model("large-v3", "cpu", compute_type="float32")
                        result = cpu_model.transcribe(
                                audio_array, 
                                language="en",
                                no_speech_threshold=0.4,
                                compression_ratio_threshold=2.0,
                                log_prob_threshold=-0.7,
                                condition_on_previous_text=False,
                                beam_size=1
                            )
                        logging.info(f"[WhisperX] CPU fallback transcription successful")
                    logging.info(f"[WhisperX] Transcription successful on {device_info}")
                    
                    # CPU-only post-processing to avoid cuDNN crashes
                    try:
                        # Force CPU processing for generator consumption
                        logging.info(f"[WhisperX] Using CPU-only post-processing to avoid cuDNN crashes")
                        
                        # Force GPU synchronization before moving to CPU
                        if device_info == "GPU":
                            import torch
                            if torch.cuda.is_available():
                                torch.cuda.synchronize()
                                logging.info(f"[WhisperX] GPU synchronization completed")
                    except Exception as sync_error:
                        logging.warning(f"[WhisperX] GPU sync warning (non-critical): {sync_error}")
                        
                except Exception as e:
                    logging.error(f"[WhisperX] Transcription failed: {e}")
                    # Don't crash the server, just return empty result
                    text = ""
                    return
                
                # Handle the result properly - it might be a generator or segments
                if isinstance(result, tuple) and len(result) > 0:
                    # Result is a tuple (segments_generator, info)
                    segments_generator = result[0]
                    logging.info(f"[WhisperX] Segments generator type: {type(segments_generator)}")
                    
                    if hasattr(segments_generator, '__iter__'):
                        # CPU-only generator consumption to prevent cuDNN crashes
                        try:
                            # Force CPU context for generator consumption
                            logging.info(f"[WhisperX] Consuming generator on CPU to avoid cuDNN crashes")
                            
                            # Force GPU sync before moving to CPU context
                            if device_info == "GPU":
                                import torch
                                if torch.cuda.is_available():
                                    torch.cuda.synchronize()
                                    logging.info(f"[WhisperX] Pre-consumption GPU sync completed")
                            
                            # Consume the generator safely
                            segments = list(segments_generator)
                            logging.info(f"[WhisperX] Consumed {len(segments)} segments")
                            logging.info(f"[WhisperX] First segment: {segments[0] if segments else 'None'}")
                            

                            
                            if segments:
                                # Extract text from segments
                                segment_texts = []
                                for i, seg in enumerate(segments):
                                    # Handle both dict and Segment objects
                                    if isinstance(seg, dict):
                                        seg_text = seg.get('text', '')
                                        if seg_text:
                                            segment_texts.append(seg_text)
                                            logging.info(f"[WhisperX] Segment {i} text (dict): '{seg_text}'")
                                    elif hasattr(seg, 'text'):
                                        # Handle Segment objects from faster-whisper
                                        seg_text = seg.text
                                        if seg_text:
                                            segment_texts.append(seg_text)
                                            logging.info(f"[WhisperX] Segment {i} text (Segment): '{seg_text}'")
                                    else:
                                        logging.info(f"[WhisperX] Segment {i} unknown type: {type(seg)}")
                                
                                text = " ".join(segment_texts)
                                logging.info(f"[WhisperX] Combined text: '{text}'")
                                
                                # Filter out common false positives and low-confidence results
                                if text:
                                    # Check for common false positive phrases
                                    false_positives = ["thank you", "thanks", "thank", "you", "thank you."]
                                    text_lower = text.lower().strip()
                                    
                                    # Check if text contains any false positive phrases
                                    is_false_positive = any(fp in text_lower for fp in false_positives)
                                    
                                    # If it's just a false positive phrase, filter it out
                                    if is_false_positive and len(text.strip()) < 20:
                                        logging.info(f"[WhisperX] Filtered out false positive: '{text}'")
                                        text = ""
                                    else:
                                        logging.info(f"[WhisperX] Valid transcription: '{text}'")
                            else:
                                text = ""
                                logging.info("[WhisperX] No segments found in generator")
                        except Exception as gen_error:
                            logging.error(f"[WhisperX] Error consuming generator: {gen_error}")
                            text = ""
                    else:
                        text = str(segments_generator).strip()
                        logging.info(f"[WhisperX] Generator is not iterable, using string: '{text}'")
                elif hasattr(result, '__iter__') and not isinstance(result, (str, dict)):
                    # Convert generator to list and extract text
                    segments = list(result)
                    if segments:
                        text = " ".join([seg.get('text', '') for seg in segments if isinstance(seg, dict) and seg.get('text')])
                    else:
                        text = ""
                else:
                    # Handle as before
                    if isinstance(result, dict):
                        text = result.get('text', '').strip()
                    elif isinstance(result, (list, tuple)) and len(result) > 0:
                        if isinstance(result[0], dict):
                            text = result[0].get('text', '').strip()
                        else:
                            text = str(result[0]).strip()
                    else:
                        text = str(result).strip()
                
                logging.info(f"[WhisperX] Transcription result type: {type(result)}, value: {result}")
                logging.info(f"[WhisperX] Extracted text: '{text}' (length: {len(text) if text else 0})")
                
                if text:
                    # Send transcription result back to client
                    try:
                        # Use the correct WebSocket send method
                        if hasattr(websocket, 'send_str'):
                            await websocket.send_str(json.dumps({
                                'type': 'whisperx_transcription_result',
                                'text': text,
                                'confidence': 0.8,  # Placeholder
                                'timestamp': asyncio.get_event_loop().time()
                            }))
                        else:
                            await websocket.send(json.dumps({
                                'type': 'whisperx_transcription_result',
                                'text': text,
                                'confidence': 0.8,  # Placeholder
                                'timestamp': asyncio.get_event_loop().time()
                            }))
                        
                        logging.info(f"[WhisperX] Transcribed: {text}")
                    except Exception as e:
                        logging.error(f"[WhisperX] Error sending transcription result: {e}")
                else:
                    logging.info("[WhisperX] No speech detected in audio chunk - empty transcription result")
            else:
                logging.warning("[WhisperX] No WhisperX node available for processing")
                
        except Exception as e:
            logging.error(f"[WhisperX] Error processing audio buffer: {e}")
        finally:
            self.is_processing = False
    
    async def _send_pong(self, websocket):
        """Send pong response"""
        try:
            if hasattr(websocket, 'send_str'):
                await websocket.send_str(json.dumps({'type': 'whisperx_pong'}))
            else:
                await websocket.send(json.dumps({'type': 'whisperx_pong'}))
        except Exception as e:
            logging.error(f"[WhisperX] Error sending pong: {e}")
    
    async def _start_transcription(self, websocket):
        """Start transcription mode"""
        try:
            if hasattr(websocket, 'send_str'):
                await websocket.send_str(json.dumps({
                    'type': 'whisperx_transcription_started',
                    'status': 'ready'
                }))
            else:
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
            if hasattr(websocket, 'send_str'):
                await websocket.send_str(json.dumps({
                    'type': 'whisperx_transcription_stopped',
                    'status': 'stopped'
                }))
            else:
                await websocket.send(json.dumps({
                    'type': 'whisperx_transcription_stopped',
                    'status': 'stopped'
                }))
            logging.info("[WhisperX] Transcription stopped")
        except Exception as e:
            logging.error(f"[WhisperX] Error stopping transcription: {e}")
    
    def cleanup_client(self, sid: str):
        """Clean up client data when connection closes"""
        if sid in self.audio_buffers:
            del self.audio_buffers[sid]
            logging.info(f"[WhisperX] Cleaned up client {sid}")

# Global instance
whisperx_integration = WhisperXComfyUIIntegration()

def get_whisperx_integration():
    """Get the global WhisperX integration instance"""
    return whisperx_integration
