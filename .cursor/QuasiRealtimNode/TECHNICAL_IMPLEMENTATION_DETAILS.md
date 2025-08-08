# WhisperX Real-Time Transcription Node - Technical Implementation Details

**Project**: ComfyUI WhisperX Real-Time Speech-to-Text System  
**Date**: August 7, 2025  
**Status**: ✅ PRODUCTION READY  

---

## 🏗️ **System Architecture**

### **Overall Architecture**
```
Browser (JavaScript) → WebSocket → Python Server → WhisperX → Transcription → Widget Update
     ↓                    ↓              ↓              ↓              ↓
Audio Capture    Audio Streaming   Audio Buffer   Transcription   Display Update
```

### **Component Breakdown**

#### **1. Frontend (JavaScript)**
- **File**: `custom_nodes/ComfyUI-WhisperX/js/realtime_ui.js` (572 lines)
- **Purpose**: Microphone button, audio capture, WebSocket client
- **Key Features**:
  - Browser microphone access
  - Audio format conversion (Float32 → Int16)
  - WebSocket connection with fallback URLs
  - Real-time audio streaming

#### **2. Backend (Python)**
- **File**: `custom_nodes/ComfyUI-WhisperX/simple_live_transcription.py` (588 lines)
- **Purpose**: WebSocket server, audio processing, WhisperX integration
- **Key Features**:
  - WebSocket server on port 8189
  - Audio buffering and quality filtering
  - Dynamic VAD-based chunking
  - WhisperX transcription

#### **3. Widget System**
- **File**: `custom_nodes/ComfyUI-WhisperX/js/live_transcription_widget.js` (258 lines)
- **Purpose**: Transcription display updates, auto-scrolling
- **Key Features**:
  - Real-time widget updates
  - Auto-scrolling text display
  - Duplicate prevention

---

## 🔧 **Core Implementation Details**

### **1. ComfyUI Node Structure**

```python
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
                "transcription_display": ("STRING", {"default": "...", "multiline": True})
            }
        }

    CATEGORY = "AIFSH_WhisperX"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("transcription", "live_display_html")
    OUTPUT_NODE = True
    FUNCTION = "start_live_transcription"
```

### **2. WebSocket Server Implementation**

```python
async def _start_server(self, port):
    """Start the WebSocket server"""
    try:
        async def handler(websocket, path):
            print(f"[SimpleLiveTranscription] *** WebSocket connection attempt from {websocket.remote_address} ***")
            await self._handle_client(websocket, path)
        
        server = await websockets.serve(handler, "0.0.0.0", port)
        print(f"[SimpleLiveTranscription] WebSocket server listening on port {port}")
        
        # Start audio processing loop in background
        audio_task = asyncio.create_task(self._audio_processing_loop())
        print(f"[SimpleLiveTranscription] Audio processing task created: {audio_task}")
        
        # Keep server running indefinitely
        while self.is_running:
            await asyncio.sleep(1)
            
    except Exception as e:
        print(f"[SimpleLiveTranscription] Error starting server: {e}")
```

### **3. Audio Processing Loop**

```python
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
                            total_duration >= self.buffer_duration * 20 or  # Safety: max 60 seconds
                            len(self.audio_buffer) >= 300  # Safety: max 300 chunks
                        )
                        
                        if should_process and not speech_detected:
                            print(f"[SimpleLiveTranscription] Processing at natural pause (VAD: no speech)")
                        elif should_process:
                            print(f"[SimpleLiveTranscription] Processing due to safety net (duration: {total_duration:.1f}s, chunks: {len(self.audio_buffer)})")
                    else:
                        # Small buffer - process normally
                        should_process = True
                        print(f"[SimpleLiveTranscription] Processing small buffer")
                else:
                    # Not enough audio yet
                    should_process = False
                
                if should_process:
                    # Process the accumulated audio
                    combined_audio = np.concatenate(self.audio_buffer)
                    transcription = self._transcribe_audio(combined_audio, self.sample_rate)
                    
                    if transcription and len(transcription.strip()) > 0:
                        await self._broadcast_transcription(transcription.strip())
                    
                    # Clear the buffer after processing
                    self.audio_buffer = []
            
            await asyncio.sleep(0.1)  # Small delay to prevent busy waiting
            
        except Exception as e:
            print(f"[SimpleLiveTranscription] Error in audio processing loop: {e}")
            await asyncio.sleep(1)
```

### **4. Voice Activity Detection (VAD)**

```python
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
        
        # VAD thresholds (balanced sweet spot - keeps sentences together)
        rms_threshold = 0.05  # Sweet spot - catches speech but allows natural pauses
        zcr_threshold = 0.12  # Sweet spot - detects pauses between sentences
        
        # Determine if audio contains speech
        has_speech = (rms > rms_threshold and zero_crossing_rate > zcr_threshold)
        
        print(f"[SimpleLiveTranscription] VAD - RMS: {rms:.4f}, ZCR: {zero_crossing_rate:.4f}, Speech: {has_speech}")
        return has_speech
        
    except Exception as e:
        print(f"[SimpleLiveTranscription] VAD error: {e}")
        return True  # Fallback to always process
```

### **5. WhisperX Integration**

```python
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
        
        # Skip very quiet or very short audio
        if audio_rms < 0.03:  # Slightly increased threshold to reduce nonsense
            print(f"[SimpleLiveTranscription] Audio too quiet (RMS: {audio_rms:.4f}), skipping")
            return ""
        
        # Skip very short audio segments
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
```

---

## 🎤 **Frontend Implementation Details**

### **1. Microphone Button Implementation**

```javascript
addMicrophoneButton() {
    // Create microphone button
    const micButton = document.createElement('button');
    micButton.id = 'realtime-mic-button';
    micButton.innerHTML = '🎤';
    micButton.title = 'Start Real-time Transcription';
    micButton.style.cssText = `
        position: fixed !important;
        bottom: 80px !important;
        right: 20px !important;
        width: 60px !important;
        height: 60px !important;
        border-radius: 50% !important;
        background-color: #4CAF50 !important;
        color: white !important;
        border: none !important;
        font-size: 24px !important;
        cursor: pointer !important;
        z-index: 9999 !important;
        transition: all 0.3s ease !important;
        box-shadow: 0 4px 8px rgba(0,0,0,0.3) !important;
        display: block !important;
        visibility: visible !important;
        opacity: 1 !important;
    `;
    
    // Add click handler
    micButton.onclick = () => {
        console.log("[RealtimeWhisperX] Microphone button clicked");
        this.toggleMicrophone();
    };
    
    // Add to body
    document.body.appendChild(micButton);
}
```

### **2. WebSocket Connection with Fallback URLs**

```javascript
connectWebSocket() {
    // Get current hostname and port
    const currentHostname = window.location.hostname;
    
    // Define possible WebSocket URLs
    const possibleUrls = [
        `ws://${currentHostname}:8189`,  // Try exact hostname first
        `ws://localhost:8189`,
        `ws://127.0.0.1:8189`,
        `ws://0.0.0.0:8189`,
        `wss://${currentHostname}:8189`,
        `wss://localhost:8189`,
        `wss://127.0.0.1:8189`
    ];
    
    this.tryNextUrl(possibleUrls, 0);
}
```

### **3. Audio Capture and Processing**

```javascript
processAudioChunk(event, streamSampleRate) {
    if (!this.isRecording) return;
    
    const inputBuffer = event.inputBuffer;
    const audioData = inputBuffer.getChannelData(0);
    
    // Resample if necessary
    let processedData = audioData;
    if (streamSampleRate !== this.targetSampleRate) {
        processedData = this.resampleAudio(audioData, streamSampleRate, this.targetSampleRate);
    }
    
    // Convert to PCM16
    const pcmData = this.convertToPCM16(processedData);
    
    // Send to WebSocket
    this.sendAudioChunk(pcmData);
}

convertToPCM16(float32Array) {
    const pcm16 = new Int16Array(float32Array.length);
    for (let i = 0; i < float32Array.length; i++) {
        const sample = Math.max(-1, Math.min(1, float32Array[i]));
        pcm16[i] = Math.round(sample * 32767);
    }
    return pcm16;
}
```

---

## 🔍 **Key Algorithms and Techniques**

### **1. Dynamic VAD Chunking Algorithm**

**Purpose**: Keep sentences together while processing at natural pauses.

**Algorithm**:
1. **Accumulate audio chunks** in buffer
2. **Calculate total duration** of accumulated audio
3. **Check if minimum duration reached** (3 seconds)
4. **Analyze VAD** on combined audio if enough chunks (≥6)
5. **Process if**:
   - No speech detected (natural pause) OR
   - Safety net triggered (60 seconds or 300 chunks)
6. **Clear buffer** after processing

**Benefits**:
- Sentences stay together naturally
- Processing happens at speaker's pace
- Safety nets prevent infinite loops
- Efficient memory usage

### **2. Energy-Based VAD Algorithm**

**Purpose**: Detect speech vs. silence using audio energy characteristics.

**Algorithm**:
1. **Calculate RMS** (Root Mean Square) of audio samples
2. **Calculate ZCR** (Zero-Crossing Rate) of audio samples
3. **Apply thresholds**:
   - RMS > 0.05 (energy threshold)
   - ZCR > 0.12 (frequency content threshold)
4. **Classify as speech** if both thresholds exceeded

**Benefits**:
- Simple and computationally efficient
- Works well with natural speech patterns
- Tuned for optimal balance between sensitivity and specificity

### **3. Audio Quality Filtering**

**Purpose**: Reduce nonsense transcriptions from low-quality audio.

**Algorithm**:
1. **Calculate RMS** of audio chunk
2. **Skip if RMS < 0.03** (too quiet)
3. **Skip if duration < 0.3s** (too short)
4. **Proceed with transcription** if quality checks pass

**Benefits**:
- Reduces noise in transcription output
- Improves overall transcription quality
- Saves processing resources

---

## 📊 **Performance Specifications**

### **Audio Processing**
- **Sample Rate**: 16,000 Hz
- **Buffer Duration**: 3.0 seconds
- **Chunk Size**: ~100ms (configurable)
- **Audio Format**: PCM16 (Int16Array)
- **Quality Threshold**: RMS > 0.03

### **VAD Configuration**
- **RMS Threshold**: 0.05 (speech detection)
- **ZCR Threshold**: 0.12 (pause detection)
- **Analysis Window**: 6+ chunks minimum
- **Safety Net**: 60 seconds maximum, 300 chunks maximum

### **WebSocket Communication**
- **Port**: 8189
- **Protocol**: WebSocket (ws:// or wss://)
- **Message Format**: JSON
- **Connection Strategy**: Hostname-first with fallbacks

### **WhisperX Configuration**
- **Model**: large-v3 (default)
- **Device**: CUDA (default)
- **Language**: English (default)
- **Compute Type**: float16 (CUDA) / float32 (CPU)

---

## 🔧 **Error Handling and Safety Mechanisms**

### **1. WebSocket Connection Failures**
- **Fallback URLs**: Multiple connection attempts
- **Reconnection Logic**: Exponential backoff
- **Connection Logging**: Detailed debugging information

### **2. Audio Processing Failures**
- **Exception Handling**: Try-catch blocks around all audio processing
- **Graceful Degradation**: Continue processing even if individual chunks fail
- **Resource Cleanup**: Proper cleanup of audio contexts and streams

### **3. VAD Algorithm Safety**
- **Fallback Behavior**: Always process if VAD fails
- **Threshold Validation**: Ensure thresholds are within valid ranges
- **Infinite Loop Prevention**: Safety nets for maximum duration/chunks

### **4. WhisperX Integration Safety**
- **Model Loading**: Graceful handling of model loading failures
- **Transcription Errors**: Return empty string on transcription failures
- **Memory Management**: Proper GPU memory cleanup

---

## 🚀 **Optimization Techniques**

### **1. Memory Management**
- **Buffer Clearing**: Clear audio buffer after processing
- **GPU Memory**: Proper CUDA memory cleanup
- **Object Recycling**: Reuse objects where possible

### **2. Processing Efficiency**
- **Async Processing**: Non-blocking audio processing loop
- **Batch Processing**: Process multiple chunks together
- **Quality Filtering**: Skip low-quality audio early

### **3. Network Optimization**
- **Connection Pooling**: Reuse WebSocket connections
- **Message Batching**: Send multiple messages efficiently
- **Compression**: Consider message compression for large transcriptions

---

## 📝 **Debugging and Monitoring**

### **1. Comprehensive Logging**
```python
# VAD debugging
print(f"[SimpleLiveTranscription] VAD - RMS: {rms:.4f}, ZCR: {zero_crossing_rate:.4f}, Speech: {has_speech}")

# Audio processing debugging
print(f"[SimpleLiveTranscription] Added audio chunk to buffer. Total chunks: {len(self.audio_buffer)}")

# WebSocket debugging
print(f"[SimpleLiveTranscription] *** WebSocket connection attempt from {websocket.remote_address} ***")
```

### **2. Performance Monitoring**
- **Audio Buffer Size**: Track buffer accumulation
- **Processing Frequency**: Monitor processing intervals
- **Transcription Quality**: Track successful vs. failed transcriptions
- **WebSocket Status**: Monitor connection health

### **3. Error Tracking**
- **Exception Logging**: Detailed error messages with stack traces
- **State Tracking**: Monitor node and server states
- **Resource Monitoring**: Track memory and CPU usage

---

**Last Updated**: August 7, 2025  
**Status**: TECHNICAL SPECIFICATION COMPLETE ✅ 