import os
import sys
import time
import queue
import threading
import asyncio
import websockets
import numpy as np
import json
from datetime import datetime
from whisperx_websocket_handler import WhisperXWebSocketHandler

# Import torch and whisperx for WhisperX functionality
try:
    import torch
    import whisperx
    print("[SimpleLiveTranscription] torch and whisperx imported successfully")
except ImportError as e:
    print(f"[SimpleLiveTranscription] Error importing torch/whisperx: {e}")
    torch = None
    whisperx = None

# Custom widget for live transcription display
class LiveTranscriptionWidget:
    def __init__(self, name, value="", width=400, height=200):
        self.name = name
        self.value = value
        self.width = width
        self.height = height
        self.type = "live_transcription"
        self.widget_type = "live_transcription"
        
    def get_value(self):
        return self.value
    
    def set_value(self, value):
        self.value = value
        
    def get_html(self):
        """Return HTML for the widget display"""
        return f"""
        <div id="live-transcription-widget-{self.name}" style="
            width: {self.width}px;
            height: {self.height}px;
            background-color: #2a2a2a;
            border: 2px solid #4CAF50;
            border-radius: 8px;
            color: #ffffff;
            font-family: 'Courier New', monospace;
            font-size: 14px;
            padding: 15px;
            overflow-y: auto;
            word-wrap: break-word;
        ">
            <div style="color: #4CAF50; font-weight: bold; margin-bottom: 10px;">Live Transcription</div>
            <div id="transcription-content-{self.name}" style="min-height: 100px;">
                {self.value if self.value else 'Click microphone button to start recording...'}
            </div>
        </div>
        """
        
    def serialize(self):
        """Serialize widget for ComfyUI"""
        return {
            "name": self.name,
            "value": self.value,
            "width": self.width,
            "height": self.height,
            "type": self.type,
            "widget_type": self.widget_type
        }

class SimpleLiveTranscription:
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "model_type": ("STRING", {"default": "large-v3", "choices": ["base", "small", "medium", "large-v3"]}),
                "device": ("STRING", {"default": "cuda", "choices": ["cpu", "cuda"]}),
                "language": ("STRING", {"default": "en"}),
                "min_confidence": ("FLOAT", {"default": 0.0, "min": 0.0, "max": 1.0}),
                "port": ("INT", {"default": 8189, "min": 1000, "max": 9999}),
                "title": ("STRING", {"default": "Live Transcription"}),
                "font_size": ("INT", {"default": 16, "min": 12, "max": 24}),
                "background_color": ("STRING", {"default": "#000000"}),
                "text_color": ("STRING", {"default": "#00FF00"}),
                "transcription_display": ("STRING", {"default": "Click microphone button to start recording...", "multiline": True, "height": 500})
            }
        }

    @classmethod
    def IS_CHANGED(cls, **kwargs):
        return float("nan")

    @classmethod
    def VALIDATE_INPUTS(cls, **kwargs):
        return True

    @classmethod
    def OUTPUT_NODE(cls):
        return True

    CATEGORY = "AIFSH_WhisperX"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("transcription", "live_display_html")
    OUTPUT_NODE = True
    FUNCTION = "start_live_transcription"

    def __init__(self):
        # Initialize WhisperX components
        self.whisper_model = None
        self.vad_model = None
        self.vad = None
        self.sample_rate = 16000
        self.buffer_duration = 3.0  # Original working duration
        self.audio_buffer = []
        self.clients = set()
        self.is_running = False
        self.server_thread = None
        self.latest_transcription = ""
        self.language = "en"
        self.latest_language = "en"
        self.latest_confidence = 0.0
        
        # VAD settings
        self.vad_sensitivity = 1
        self.silence_threshold = 2.0
        self.last_speech_time = 0
        self.is_speaking = False
        self.vad_frame_duration = 0.03  # 30ms frames for VAD
        
        # Auto-register with WhisperX integration
        try:
            from whisperx_comfyui_integration import get_whisperx_integration
            integration = get_whisperx_integration()
            import uuid
            self.node_id = str(uuid.uuid4())
            integration.register_node(self.node_id, self)
            print(f"[SimpleLiveTranscription] Auto-registered with WhisperX integration (ID: {self.node_id})")
        except Exception as e:
            print(f"[SimpleLiveTranscription] Error auto-registering with integration: {e}")
            self.node_id = None

    def start_live_transcription(self, model_type, device, language, min_confidence, port, title, font_size, background_color, text_color, transcription_display):
        """Start live transcription service"""
        try:
            # Initialize WhisperX
            self.initialize_whisperx(model_type, device)
            
            # Node is already auto-registered in __init__
            print(f"[SimpleLiveTranscription] Node already registered with WhisperX integration (ID: {self.node_id})")
            
            # Initialize audio processing components
            self.is_running = True
            self.audio_buffer = []
            self.sample_rate = 16000
            self.buffer_duration = 1.5  # Process audio every 1.5 seconds for faster response
            
            # Create live display HTML
            live_display_html = self.create_live_display_html(title, font_size, background_color, text_color)
            
            # Return status message to keep node active
            status_message = f"🎤 Live transcription server running on port {port}. Click the microphone button to start recording."
            
            print(f"[SimpleLiveTranscription] Live transcription started on port {port}")
            
            # Return values to satisfy OUTPUT_NODE requirements
            return (status_message, live_display_html)
            
        except Exception as e:
            print(f"[SimpleLiveTranscription] Error starting live transcription: {e}")
            error_message = f"❌ Error starting transcription: {str(e)}"
            return (error_message, "")

    def update_transcription_widget(self, transcription):
        """Update the transcription widget in the node"""
        try:
            # This will be called by the WebSocket handler to update the widget
            print(f"[SimpleLiveTranscription] Updating widget with transcription: {transcription}")
        except Exception as e:
            print(f"[SimpleLiveTranscription] Error updating widget: {e}")
    
    async def process_audio(self, audio_array):
        """Process audio with WhisperX and return transcription result"""
        try:
            # Ensure audio is the right format
            if audio_array.dtype != np.float32:
                audio_array = audio_array.astype(np.float32)
            
            # Normalize audio if needed
            if np.max(np.abs(audio_array)) > 1.0:
                audio_array = audio_array / np.max(np.abs(audio_array))
            
            # Transcribe with WhisperX
            result = self.whisper_model.transcribe(audio_array)
            
            # Extract text and confidence
            text = result.get('text', '').strip()
            segments = result.get('segments', [])
            
            # Calculate average confidence
            if segments:
                confidences = [seg.get('avg_logprob', 0.0) for seg in segments]
                avg_confidence = np.mean(confidences) if confidences else 0.0
            else:
                avg_confidence = 0.0
            
            # Update widget if text was transcribed
            if text:
                self.update_transcription_widget(text)
            
            return {
                'text': text,
                'confidence': avg_confidence,
                'segments': segments
            }
            
        except Exception as e:
            print(f"[SimpleLiveTranscription] Error processing audio: {e}")
            return {
                'text': '',
                'confidence': 0.0,
                'segments': []
            }

    def detect_speech(self, audio_chunk):
        """Detect if audio chunk contains speech using energy-based VAD"""
        try:
            # Convert audio to float32 if needed
            if audio_chunk.dtype != np.float32:
                audio_float32 = audio_chunk.astype(np.float32) / 32768.0
            else:
                audio_float32 = audio_chunk
            
            # Ensure audio is 1D
            if len(audio_float32.shape) > 1:
                audio_float32 = audio_float32.flatten()
            
            # Calculate RMS (Root Mean Square) for energy-based VAD
            rms = np.sqrt(np.mean(audio_float32**2))
            
            # Calculate zero-crossing rate for additional speech detection
            zero_crossings = np.sum(np.diff(np.sign(audio_float32)) != 0)
            zero_crossing_rate = zero_crossings / len(audio_float32)
            
            # VAD thresholds (optimal for normal microphone input)
            rms_threshold = 0.05  # Sweet spot for speech detection
            zcr_threshold = 0.12  # Sweet spot for pause detection
            
            # Determine if audio contains speech
            has_speech = (rms > rms_threshold and zero_crossing_rate > zcr_threshold)
            
            print(f"[SimpleLiveTranscription] VAD - RMS: {rms:.4f}, ZCR: {zero_crossing_rate:.4f}, Speech: {has_speech}")
            return has_speech
            
        except Exception as e:
            print(f"[SimpleLiveTranscription] VAD error: {e}")
            return True  # Fallback to always process
    
    def initialize_whisperx(self, model_type, device):
        """Initialize WhisperX model"""
        try:
            print(f"[SimpleLiveTranscription] Loading WhisperX model: {model_type} on {device}")
            
            # Set environment variables for optimal GPU performance
            import os
            os.environ['CUDA_LAUNCH_BLOCKING'] = '0'  # Asynchronous CUDA operations for better performance
            os.environ['CUDNN_DETERMINISTIC'] = '0'  # Non-deterministic for better performance
            os.environ['CUDNN_BENCHMARK'] = '1'  # Enable cuDNN benchmarking for better performance
            
            # Try GPU first, fallback to CPU if needed
            try:
                print(f"[SimpleLiveTranscription] Loading WhisperX model: {model_type} on {device}")
                self.whisper_model = whisperx.load_model(
                    model_type, 
                    device,  # Use requested device (GPU)
                    compute_type="float16"  # Use float16 for better GPU performance
                )
                print(f"[SimpleLiveTranscription] WhisperX model loaded on {device} successfully")
                self.use_gpu = True
            except Exception as gpu_error:
                print(f"[SimpleLiveTranscription] GPU loading failed: {gpu_error}, falling back to CPU")
                self.whisper_model = whisperx.load_model(
                    model_type, 
                    "cpu",  # Fallback to CPU
                    compute_type="float32"
                )
                print(f"[SimpleLiveTranscription] WhisperX model loaded on CPU successfully")
                self.use_gpu = False
            except Exception as cpu_error:
                print(f"[SimpleLiveTranscription] CPU loading failed: {cpu_error}")
                self.whisper_model = None
            
            # Load VAD model with GPU support
            try:
                if hasattr(whisperx, 'load_vad_model'):
                    try:
                        self.vad_model = whisperx.load_vad_model(device)  # Use requested device
                        print(f"[SimpleLiveTranscription] VAD model loaded on {device} successfully")
                    except Exception as e:
                        print(f"[SimpleLiveTranscription] VAD GPU loading failed: {e}, falling back to CPU")
                        self.vad_model = whisperx.load_vad_model("cpu")
                else:
                    print(f"[SimpleLiveTranscription] VAD model loading not available in this WhisperX version")
                    self.vad_model = None
            except Exception as e:
                print(f"[SimpleLiveTranscription] Error loading VAD model: {e}")
                self.vad_model = None
            
            print(f"[SimpleLiveTranscription] WhisperX model loaded successfully")
            
        except Exception as e:
            print(f"[SimpleLiveTranscription] Error loading WhisperX model: {e}")
            self.whisper_model = None

    def start_websocket_server(self, port):
        """Start WebSocket server for real-time audio processing"""
        try:
            # Initialize server_thread to None if it doesn't exist
            if not hasattr(self, 'server_thread'):
                self.server_thread = None
            
            # Check if server is already running
            if self.server_thread is not None and self.server_thread.is_alive():
                print(f"[SimpleLiveTranscription] WebSocket server already running on port {port}, skipping startup")
                return
            
            # Set up server state
            self.is_running = True
            self.clients = set()
            self.audio_buffer = []
            self.sample_rate = 16000
            self.buffer_duration = 3.0  # Process audio every 3 seconds
            
            # Start server in a separate thread to avoid blocking
            self.server_thread = threading.Thread(target=self._run_websocket_server, args=(port,), daemon=True)
            self.server_thread.start()
            
            print(f"[SimpleLiveTranscription] WebSocket server started on port {port}")
            
        except Exception as e:
            print(f"[SimpleLiveTranscription] Error starting WebSocket server: {e}")
            import traceback
            traceback.print_exc()

    def _run_websocket_server(self, port):
        """Run WebSocket server in a separate thread"""
        try:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            loop.run_until_complete(self._start_server(port))
        except Exception as e:
            print(f"[SimpleLiveTranscription] WebSocket server error: {e}")
            self.is_running = False
        finally:
            # Ensure cleanup on server shutdown
            self.is_running = False
            print(f"[SimpleLiveTranscription] WebSocket server thread cleanup completed")

    async def _start_server(self, port):
        """Start the WebSocket server"""
        try:
            async def handler(websocket, path):
                # Only handle connections to /whisperx path to avoid conflicts with ComfyUI
                if path == '/whisperx':
                    print(f"[SimpleLiveTranscription] *** WebSocket connection attempt from {websocket.remote_address} ***")
                    await self._handle_client(websocket, path)
                else:
                    print(f"[SimpleLiveTranscription] Ignoring connection to {path} - only /whisperx supported")
                    await websocket.close(1008, "Only /whisperx path supported")
            
            # Add CORS headers and additional configuration
            import websockets.server
            
            # Create server with simple CORS support (matching working configuration)
            server = await websockets.serve(
                handler, 
                "0.0.0.0", 
                port,
                # Enhanced CORS headers for Firefox compatibility
                extra_headers=[
                    ('Access-Control-Allow-Origin', '*'),
                    ('Access-Control-Allow-Methods', 'GET, POST, OPTIONS, PUT, DELETE'),
                    ('Access-Control-Allow-Headers', 'Content-Type, Authorization, X-Requested-With, Accept, Origin'),
                    ('Access-Control-Allow-Credentials', 'true'),
                    ('Access-Control-Max-Age', '86400'),
                ],
                # Enhanced WebSocket configuration for Firefox compatibility
                ping_interval=20,
                ping_timeout=10,
                close_timeout=10,
                max_size=1024 * 1024,  # 1MB max message size
                # Add protocol handling for Firefox
                process_request=None,
                select_subprotocol=None,
            )
            
            print(f"[SimpleLiveTranscription] WebSocket server listening on port {port}")
            print(f"[SimpleLiveTranscription] CORS headers enabled for cross-origin connections")
            print(f"[SimpleLiveTranscription] Enhanced CORS headers: Access-Control-Allow-Origin=*, Access-Control-Allow-Credentials=true")
            print(f"[SimpleLiveTranscription] WebSocket protocol handling enabled for Firefox compatibility")
            print(f"[SimpleLiveTranscription] Server accessible at: ws://localhost:{port}")
            print(f"[SimpleLiveTranscription] Server accessible at: ws://127.0.0.1:{port}")
            
            # Start audio processing loop in background
            audio_task = asyncio.create_task(self._audio_processing_loop())
            print(f"[SimpleLiveTranscription] Audio processing task created: {audio_task}")
            
            # Start heartbeat task to maintain connections
            heartbeat_task = asyncio.create_task(self._heartbeat_loop())
            print(f"[SimpleLiveTranscription] Heartbeat task created: {heartbeat_task}")
            
            # Keep server running indefinitely
            while self.is_running:
                await asyncio.sleep(1)
                
        except Exception as e:
            print(f"[SimpleLiveTranscription] Error starting server: {e}")
            import traceback
            traceback.print_exc()

    async def _handle_client(self, websocket, path):
        """Handle WebSocket client connections"""
        client_id = f"{websocket.remote_address[0]}:{websocket.remote_address[1]}"
        print(f"[SimpleLiveTranscription] 🔗 New connection attempt from {client_id}")
        print(f"[SimpleLiveTranscription] Connection path: {path}")
        print(f"[SimpleLiveTranscription] WebSocket headers: {websocket.request_headers}")
        
        try:
            # Add client to set
            self.clients.add(websocket)
            print(f"[SimpleLiveTranscription] ✅ Client {client_id} connected successfully. Total clients: {len(self.clients)}")
            
            # Send initial status with detailed logging
            status_msg = {"type": "status", "status": "connected", "timestamp": datetime.now().timestamp()}
            await websocket.send(json.dumps(status_msg))
            print(f"[SimpleLiveTranscription] Sent status message to {client_id}: {status_msg}")
            
            # Set up connection timeout (5 minutes of inactivity)
            last_activity = time.time()
            connection_timeout = 300  # 5 minutes
            
            # Handle incoming messages with detailed logging
            message_count = 0
            print(f"[SimpleLiveTranscription] Waiting for messages from {client_id}...")
            
            try:
                # Keep connection alive even if no immediate messages
                async for message in websocket:
                    message_count += 1
                    last_activity = time.time()  # Update activity timestamp
                    print(f"[SimpleLiveTranscription] Received message #{message_count} from {client_id}: {str(message)[:200]}...")
                    
                    try:
                        await self._process_message(websocket, message)
                        print(f"[SimpleLiveTranscription] Successfully processed message #{message_count} from {client_id}")
                    except Exception as msg_error:
                        print(f"[SimpleLiveTranscription] Error processing message #{message_count} from {client_id}: {msg_error}")
                        import traceback
                        traceback.print_exc()
                        
            except websockets.exceptions.ConnectionClosed as e:
                print(f"[SimpleLiveTranscription] Client {client_id} connection closed during message loop: code={e.code}, reason='{e.reason}'")
                raise  # Re-raise to be caught by outer exception handler
            except Exception as loop_error:
                print(f"[SimpleLiveTranscription] Error in message loop for {client_id}: {loop_error}")
                import traceback
                traceback.print_exc()
                # Don't re-raise - let the connection stay open
            
        except websockets.exceptions.ConnectionClosed as e:
            print(f"[SimpleLiveTranscription] Client {client_id} disconnected: code={e.code}, reason='{e.reason}'")
        except Exception as e:
            print(f"[SimpleLiveTranscription] Error handling client {client_id}: {e}")
            import traceback
            traceback.print_exc()
        finally:
            # Only remove client if it's actually closed
            if websocket.closed:
                self.clients.discard(websocket)
                print(f"[SimpleLiveTranscription] Client {client_id} removed (connection closed). Total clients: {len(self.clients)}")
            else:
                print(f"[SimpleLiveTranscription] Client {client_id} connection handler exited but connection still open. Total clients: {len(self.clients)}")
            
            # Clean up any stale connections (but be less aggressive)
            stale_clients = {client for client in self.clients if client.closed}
            if stale_clients:
                self.clients -= stale_clients
                print(f"[SimpleLiveTranscription] Cleaned up {len(stale_clients)} stale connections. Active clients: {len(self.clients)}")

    async def _process_message(self, websocket, message):
        """Process incoming WebSocket messages"""
        try:
            print(f"[SimpleLiveTranscription] Processing message: {str(message)[:100]}...")
            
            # Try to parse as JSON
            try:
                data = json.loads(message)
                message_type = data.get('type', '')
                print(f"[SimpleLiveTranscription] Parsed JSON message type: '{message_type}'")
                
                if message_type == 'audio_chunk':
                    print(f"[SimpleLiveTranscription] Processing audio_chunk message")
                    await self._handle_audio_chunk(data)
                elif message_type == 'audio':
                    print(f"[SimpleLiveTranscription] Processing audio message")
                    await self._handle_audio_chunk(data)
                elif message_type == 'ping':
                    print(f"[SimpleLiveTranscription] Received ping, sending pong")
                    await websocket.send(json.dumps({"type": "pong", "timestamp": datetime.now().timestamp()}))
                elif message_type == 'keep_alive':
                    print(f"[SimpleLiveTranscription] Received keep_alive, sending keep_alive_ack")
                    await websocket.send(json.dumps({"type": "keep_alive_ack", "timestamp": datetime.now().timestamp()}))
                elif message_type == 'test':
                    print(f"[SimpleLiveTranscription] Received test message, sending response")
                    await websocket.send(json.dumps({"type": "test_response", "message": "Hello from WhisperX server", "timestamp": datetime.now().timestamp()}))
                else:
                    print(f"[SimpleLiveTranscription] Unknown message type: '{message_type}'. Available keys: {list(data.keys())}")
                    # Send acknowledgment for unknown message types to keep connection alive
                    await websocket.send(json.dumps({"type": "ack", "message": f"Received {message_type}", "timestamp": datetime.now().timestamp()}))
                    
            except json.JSONDecodeError as json_error:
                print(f"[SimpleLiveTranscription] Invalid JSON message: {json_error}")
                print(f"[SimpleLiveTranscription] Raw message: {message}")
                # Send error response
                await websocket.send(json.dumps({
                    "type": "error", 
                    "message": "Invalid JSON format", 
                    "details": str(json_error),
                    "timestamp": datetime.now().timestamp()
                }))
                
        except Exception as e:
            print(f"[SimpleLiveTranscription] Error processing message: {e}")
            import traceback
            traceback.print_exc()
            # Send error response
            try:
                await websocket.send(json.dumps({
                    "type": "error", 
                    "message": "Message processing error", 
                    "details": str(e),
                    "timestamp": datetime.now().timestamp()
                }))
            except:
                print(f"[SimpleLiveTranscription] Could not send error response to client")

    async def _handle_audio_chunk(self, data):
        """Handle incoming audio chunk"""
        try:
            print(f"[SimpleLiveTranscription] Processing audio chunk with keys: {list(data.keys())}")
            
            # Extract audio data (JavaScript sends 'data' field)
            audio_data = data.get('data', [])
            sample_rate = data.get('sampleRate', 16000)
            
            print(f"[SimpleLiveTranscription] Audio chunk - data length: {len(audio_data)}, sample rate: {sample_rate}")
            
            if not audio_data:
                print(f"[SimpleLiveTranscription] No audio data in chunk, skipping")
                return
            
            # Convert to numpy array (JavaScript sends Int16Array, convert to float32)
            audio_chunk = np.array(audio_data, dtype=np.int16).astype(np.float32) / 32768.0
            
            # Normalize audio to help with ElizaOS distorted audio
            if np.max(np.abs(audio_chunk)) > 0:
                audio_chunk = audio_chunk / np.max(np.abs(audio_chunk)) * 0.8  # Normalize to 80% of max
            
            print(f"[SimpleLiveTranscription] Converted audio chunk - shape: {audio_chunk.shape}, dtype: {audio_chunk.dtype}, min: {audio_chunk.min():.4f}, max: {audio_chunk.max():.4f}")
            
            # Add to buffer (processing will be done in the background loop)
            self.audio_buffer.append(audio_chunk)
            print(f"[SimpleLiveTranscription] Added audio chunk to buffer. Total chunks: {len(self.audio_buffer)}")
            
        except Exception as e:
            print(f"[SimpleLiveTranscription] Error handling audio chunk: {e}")
            import traceback
            traceback.print_exc()

    async def _audio_processing_loop(self):
        """Main audio processing loop"""
        print(f"[SimpleLiveTranscription] Audio processing loop started. is_running: {self.is_running}")
        
        while self.is_running:
            try:
                # Process any pending audio
                if self.audio_buffer:
                    total_duration = sum(len(chunk) for chunk in self.audio_buffer) / self.sample_rate
                    
                    # Dynamic VAD-based processing: keep sentences together
                    if total_duration >= self.buffer_duration:
                        # Check if we have enough audio to analyze VAD
                        if len(self.audio_buffer) >= 6:
                            combined_audio = np.concatenate(self.audio_buffer)
                            speech_detected = self.detect_speech(combined_audio)
                            
                            # Process when:
                            # 1. No speech detected (natural pause) OR
                            # 2. Safety net: buffer gets too large (prevent infinite loops)
                            should_process = (
                                not speech_detected or  # Natural pause - process complete thought
                                total_duration >= self.buffer_duration * 20 or  # Safety: max 80 seconds
                                len(self.audio_buffer) >= 300  # Safety: max 300 chunks (~3 minutes)
                            )
                            
                            if should_process and not speech_detected:
                                print(f"[SimpleLiveTranscription] Processing at natural pause (VAD: no speech)")
                            elif should_process:
                                print(f"[SimpleLiveTranscription] Processing due to safety net (duration: {total_duration:.1f}s, chunks: {len(self.audio_buffer)})")
                            else:
                                # Keep accumulating audio while speech is detected
                                print(f"[SimpleLiveTranscription] Speech detected, continuing to accumulate audio (duration: {total_duration:.1f}s)")
                                should_process = False
                        else:
                            # Small buffer - process normally
                            should_process = True
                            print(f"[SimpleLiveTranscription] Processing small buffer")
                    else:
                        # Not enough audio yet
                        should_process = False
                    
                    if should_process:
                        print(f"[SimpleLiveTranscription] Processing {len(self.audio_buffer)} audio chunks (duration: {total_duration:.2f}s)")
                        
                        # Concatenate all audio chunks
                        combined_audio = np.concatenate(self.audio_buffer)
                        
                        # Process when we have enough audio (simple approach)
                        print(f"[SimpleLiveTranscription] Processing accumulated audio...")
                        
                        # Transcribe the combined audio
                        transcription = self._transcribe_audio(combined_audio, self.sample_rate)
                        
                        if transcription and len(transcription.strip()) > 0:
                            # Clean up the transcription
                            clean_transcription = transcription.strip()
                            
                            # Enhanced duplicate prevention with timestamp
                            current_time = time.time()
                            if (hasattr(self, 'last_transcription_time') and 
                                current_time - self.last_transcription_time < 1.0 and
                                clean_transcription == self.latest_transcription):
                                print(f"[SimpleLiveTranscription] Duplicate transcription within 1s, skipping")
                            elif clean_transcription != self.latest_transcription:
                                self.latest_transcription = clean_transcription
                                self.last_transcription_time = current_time
                                await self._broadcast_transcription(clean_transcription)
                                print(f"[SimpleLiveTranscription] New transcription: {clean_transcription}")
                            else:
                                print(f"[SimpleLiveTranscription] Transcription unchanged: {clean_transcription}")
                        else:
                            print("[SimpleLiveTranscription] No transcription generated")
                        
                        # Clear the buffer after processing
                        self.audio_buffer = []
                    elif self.whisper_model is None:
                        print("[SimpleLiveTranscription] WhisperX model not loaded, skipping processing")
                
                await asyncio.sleep(0.1)  # Small delay to prevent busy waiting
                
            except Exception as e:
                print(f"[SimpleLiveTranscription] Error in audio processing loop: {e}")
                import traceback
                traceback.print_exc()
                await asyncio.sleep(1)

    async def _heartbeat_loop(self):
        """Heartbeat loop to maintain connections and detect stale clients"""
        print(f"[SimpleLiveTranscription] Heartbeat loop started")
        
        while self.is_running:
            try:
                if self.clients:
                    print(f"[SimpleLiveTranscription] Heartbeat: checking {len(self.clients)} clients")
                    
                    # Send heartbeat to all clients (but don't remove them if they don't respond)
                    for client in self.clients:
                        try:
                            if not client.closed:
                                # Send heartbeat message (but don't expect response from ElizaOS)
                                heartbeat_msg = {
                                    "type": "heartbeat",
                                    "timestamp": datetime.now().timestamp(),
                                    "client_count": len(self.clients)
                                }
                                await client.send(json.dumps(heartbeat_msg))
                                print(f"[SimpleLiveTranscription] Sent heartbeat to client {client.remote_address}")
                            else:
                                print(f"[SimpleLiveTranscription] Client {client.remote_address} is closed, will be cleaned up later")
                        except websockets.exceptions.ConnectionClosed:
                            print(f"[SimpleLiveTranscription] Client {client.remote_address} disconnected during heartbeat")
                            # Don't immediately remove - let the main connection handler deal with it
                        except Exception as e:
                            print(f"[SimpleLiveTranscription] Error sending heartbeat to client {client.remote_address}: {e}")
                            # Don't immediately remove - let the main connection handler deal with it
                
                # Wait before next heartbeat
                await asyncio.sleep(30)  # Send heartbeat every 30 seconds
                
            except Exception as e:
                print(f"[SimpleLiveTranscription] Error in heartbeat loop: {e}")
                import traceback
                traceback.print_exc()
                await asyncio.sleep(30)

    def _transcribe_audio(self, audio, sample_rate):
        """Transcribe audio using WhisperX"""
        try:
            # Check if model is loaded
            if self.whisper_model is None:
                print("[SimpleLiveTranscription] WhisperX model not loaded, cannot transcribe")
                return ""
            
            # Convert audio to float32 if needed
            if audio.dtype != np.float32:
                audio = audio.astype(np.float32) / 32768.0
            
            # Ensure audio is 1D
            if len(audio.shape) > 1:
                audio = audio.flatten()
            
            # Check audio quality and length
            audio_rms = np.sqrt(np.mean(audio**2))
            audio_duration = len(audio) / sample_rate
            
            # Skip very quiet or very short audio (optimal for normal microphone)
            if audio_rms < 0.03:  # Proper threshold for normal audio quality
                print(f"[SimpleLiveTranscription] Audio too quiet (RMS: {audio_rms:.4f}), skipping")
                return ""
            
            # Skip very short audio segments (reduced minimum duration)
            if audio_duration < 0.3:  # Reduced from 0.5 to 0.3 seconds
                print(f"[SimpleLiveTranscription] Audio too short ({audio_duration:.2f}s), skipping")
                return ""
            
            print(f"[SimpleLiveTranscription] Transcribing audio: {len(audio)} samples, RMS: {audio_rms:.4f}, duration: {audio_duration:.2f}s")
            
            # Transcribe with WhisperX using the correct API
            segments, info = self.whisper_model.transcribe(
                audio, 
                language="en" if self.language == "auto" else self.language
            )
            
            # Extract text from segments
            if segments:
                text = ' '.join([segment.text.strip() for segment in segments])
                print(f"[SimpleLiveTranscription] Transcription result: '{text}'")
                return text
            
            print("[SimpleLiveTranscription] No segments returned from WhisperX")
            return ""
            
        except Exception as e:
            print(f"[SimpleLiveTranscription] Error transcribing audio: {e}")
            import traceback
            traceback.print_exc()
            return ""

    async def _broadcast_transcription(self, transcription):
        """Broadcast transcription to all connected clients"""
        # Check for duplicates with timestamp tolerance
        current_time = time.time()
        if hasattr(self, 'last_broadcast_time') and hasattr(self, 'last_broadcast_text'):
            # Skip if same text within 1 second
            if (self.last_broadcast_text == transcription and 
                current_time - self.last_broadcast_time < 1.0):
                print(f"[SimpleLiveTranscription] Duplicate broadcast detected, skipping: {transcription}")
                return
        
        self.last_broadcast_text = transcription
        self.last_broadcast_time = current_time
        
        # Update the node's latest transcription
        self.latest_transcription = transcription
        
        # Update the widget in the node
        self.update_transcription_widget(transcription)
        
        message = {
            "type": "transcription",
            "text": transcription,
            "timestamp": datetime.now().timestamp()
        }
        
        print(f"[SimpleLiveTranscription] Broadcasting transcription to {len(self.clients)} clients: {transcription}")
        
        # Send to all connected clients
        disconnected_clients = set()
        for client in self.clients:
            try:
                client_id = f"{client.remote_address[0]}:{client.remote_address[1]}"
                await client.send(json.dumps(message))
                print(f"[SimpleLiveTranscription] Sent transcription to client {client_id}")
            except websockets.exceptions.ConnectionClosed:
                print(f"[SimpleLiveTranscription] Client {client_id} disconnected during broadcast")
                disconnected_clients.add(client)
            except Exception as e:
                print(f"[SimpleLiveTranscription] Error sending transcription to client {client_id}: {e}")
                disconnected_clients.add(client)
        
        # Remove disconnected clients
        self.clients -= disconnected_clients
        if disconnected_clients:
            print(f"[SimpleLiveTranscription] Removed {len(disconnected_clients)} disconnected clients. Active clients: {len(self.clients)}")

    async def _send_status(self, websocket, status):
        """Send status message to client"""
        message = {
            "type": "status",
            "status": status,
            "timestamp": datetime.now().timestamp()
        }
        
        try:
            await websocket.send(json.dumps(message))
        except Exception as e:
            print(f"[SimpleLiveTranscription] Error sending status: {e}")

    def create_live_display_html(self, title, font_size, background_color, text_color):
        """Create HTML for live transcription display"""
        
        html = f"""
        <div id="live-transcription-container" style="
            background-color: {background_color}; 
            color: {text_color}; 
            padding: 20px; 
            border-radius: 8px; 
            font-family: 'Courier New', monospace; 
            font-size: {font_size}px;
            max-height: 400px;
            overflow-y: auto;
            border: 2px solid {text_color};
        ">
            <h3 style="margin-top: 0; color: {text_color};">{title}</h3>
            <div id="live-transcription-text" style="min-height: 100px;">
                <em>Click the microphone button to start recording...</em>
            </div>
        </div>
        """
        
        return html

# Register the node
NODE_CLASS_MAPPINGS = {
    "SimpleLiveTranscription": SimpleLiveTranscription
}

NODE_DISPLAY_NAME_MAPPINGS = {
    "SimpleLiveTranscription": "Simple Live Transcription"
} 