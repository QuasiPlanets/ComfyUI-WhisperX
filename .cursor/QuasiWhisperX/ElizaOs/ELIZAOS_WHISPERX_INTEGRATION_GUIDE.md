# ElizaOS WhisperX Live Transcription Integration Guide

**Project**: ElizaOS Real-Time Speech-to-Text Integration  
**Status**: 🚀 **Production Ready** - Fully functional WhisperX node  
**Integration Target**: ElizaOS Container with LLM Agent  

---

## 🎯 **Integration Overview**

This guide provides a complete blueprint for integrating our **WhisperX Live Transcription Node** with **ElizaOS**, enabling real-time speech-to-text capabilities for LLM agents. The system allows ElizaOS to:

1. **Start microphone** via web UI
2. **Stream audio** to WhisperX transcription node
3. **Receive transcriptions** in real-time
4. **Send transcriptions** as messages to the LLM agent
5. **Enable voice conversations** with the AI agent

---

## 🏗️ **System Architecture**

### **Component Overview**
```
┌─────────────────┐    ┌──────────────────┐    ┌─────────────────┐
│   ElizaOS Web   │    │  WhisperX Node   │    │  ElizaOS LLM    │
│      UI         │◄──►│   (ComfyUI)      │◄──►│     Agent       │
│                 │    │                  │    │                 │
│ • Microphone    │    │ • WebSocket      │    │ • Message       │
│ • Audio Capture │    │ • VAD Processing │    │ • Processing    │
│ • UI Controls   │    │ • Transcription  │    │ • Response      │
└─────────────────┘    └──────────────────┘    └─────────────────┘
```

### **Data Flow**
1. **User speaks** → Microphone captures audio
2. **Audio chunks** → WebSocket → WhisperX node
3. **VAD processing** → Natural sentence detection
4. **Transcription** → WebSocket → ElizaOS UI
5. **Text message** → LLM agent processing
6. **Agent response** → TTS → Audio output

---

## 🔧 **Technical Implementation**

### **1. WhisperX Node Specifications**

#### **Core Components**
- **File**: `custom_nodes/ComfyUI-WhisperX/simple_live_transcription.py`
- **Class**: `SimpleLiveTranscription`
- **Category**: `AIFSH_WhisperX`
- **Type**: `OUTPUT_NODE` (stays active)

#### **Node Inputs**
```python
INPUT_TYPES = {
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
```

#### **Node Outputs**
```python
RETURN_TYPES = ("STRING", "STRING")
RETURN_NAMES = ("transcription", "live_display_html")
OUTPUT_NODE = True
```

### **2. WebSocket Communication Protocol**

#### **Server Endpoint**
- **Port**: 8189 (configurable)
- **Protocol**: WebSocket (ws://)
- **Message Format**: JSON

#### **Message Types**

**Audio Chunk (Client → Server)**
```json
{
    "type": "audio_chunk",
    "data": [Int16Array],  // PCM audio data
    "sampleRate": 16000
}
```

**Transcription (Server → Client)**
```json
{
    "type": "transcription",
    "text": "Hello, this is a transcription",
    "confidence": 0.95,
    "language": "en",
    "timestamp": "2025-08-07T10:30:00Z"
}
```

**Status (Server → Client)**
```json
{
    "type": "status",
    "message": "Processing audio...",
    "timestamp": "2025-08-07T10:30:00Z"
}
```

### **3. Voice Activity Detection (VAD)**

#### **VAD Algorithm**
```python
def detect_speech(self, audio_chunk):
    # Convert to float32
    audio_float32 = audio_chunk.astype(np.float32) / 32768.0
    
    # Calculate RMS (energy-based)
    rms = np.sqrt(np.mean(audio_float32**2))
    
    # Calculate zero-crossing rate
    zero_crossings = np.sum(np.diff(np.sign(audio_float32)) != 0)
    zero_crossing_rate = zero_crossings / len(audio_float32)
    
    # VAD thresholds (optimized)
    rms_threshold = 0.05  # Sweet spot for speech detection
    zcr_threshold = 0.12  # Sweet spot for pause detection
    
    has_speech = (rms > rms_threshold and zero_crossing_rate > zcr_threshold)
    return has_speech
```

#### **Dynamic Processing Logic**
```python
# Process when:
should_process = (
    not speech_detected or  # Natural pause - process complete thought
    total_duration >= self.buffer_duration * 20 or  # Safety: max 60 seconds
    len(self.audio_buffer) >= 300  # Safety: max 300 chunks
)
```

### **4. Audio Processing Pipeline**

#### **Audio Format**
- **Sample Rate**: 16000 Hz
- **Format**: PCM 16-bit signed
- **Channels**: Mono
- **Buffer Size**: 3.0 seconds (configurable)

#### **Processing Steps**
1. **Audio Capture** → Browser microphone
2. **Format Conversion** → Float32 to Int16
3. **WebSocket Transmission** → Real-time streaming
4. **Buffer Accumulation** → Dynamic VAD-based chunking
5. **WhisperX Processing** → GPU-accelerated transcription
6. **Quality Filtering** → RMS > 0.03 threshold
7. **Broadcast** → WebSocket to all clients

---

## 🚀 **ElizaOS Integration Blueprint**

### **Phase 1: Node Deployment**

#### **1.1 Install WhisperX Node**
```bash
# In ElizaOS container
cd /workspace/custom_nodes
git clone https://github.com/your-repo/ComfyUI-WhisperX.git
cd ComfyUI-WhisperX
pip install -r requirements.txt
```

#### **1.2 Start ComfyUI with Node**
```bash
# Start ComfyUI server
python main.py --listen 0.0.0.0 --port 8188 --enable-cors-header

# Load workflow
curl -X POST http://localhost:8188/prompt \
  -H "Content-Type: application/json" \
  -d @test_simple_workflow.json
```

### **Phase 2: ElizaOS Web UI Integration**

#### **2.1 Microphone Button Component**
```javascript
// Add to ElizaOS web UI
class WhisperXMicrophone {
    constructor() {
        this.websocket = null;
        this.isListening = false;
        this.audioContext = null;
        this.mediaStream = null;
    }
    
    async initialize() {
        // Request microphone permissions
        this.mediaStream = await navigator.mediaDevices.getUserMedia({
            audio: {
                sampleRate: 16000,
                channelCount: 1,
                echoCancellation: true,
                noiseSuppression: true
            }
        });
        
        this.audioContext = new AudioContext({ sampleRate: 16000 });
        this.connectWebSocket();
    }
    
    connectWebSocket() {
        const urls = [
            `ws://${window.location.hostname}:8189`,
            `ws://localhost:8189`,
            `ws://127.0.0.1:8189`
        ];
        
        this.tryConnect(urls, 0);
    }
    
    async tryConnect(urls, index) {
        if (index >= urls.length) {
            console.error("Failed to connect to WhisperX WebSocket");
            return;
        }
        
        try {
            this.websocket = new WebSocket(urls[index]);
            this.websocket.onopen = () => {
                console.log("Connected to WhisperX WebSocket");
                this.startAudioCapture();
            };
            this.websocket.onmessage = (event) => {
                this.handleTranscription(JSON.parse(event.data));
            };
        } catch (error) {
            this.tryConnect(urls, index + 1);
        }
    }
    
    startAudioCapture() {
        const source = this.audioContext.createMediaStreamSource(this.mediaStream);
        const processor = this.audioContext.createScriptProcessor(4096, 1, 1);
        
        processor.onaudioprocess = (event) => {
            if (this.isListening && this.websocket.readyState === WebSocket.OPEN) {
                const audioData = event.inputBuffer.getChannelData(0);
                const pcmData = this.convertToPCM16(audioData);
                
                this.websocket.send(JSON.stringify({
                    type: "audio_chunk",
                    data: Array.from(pcmData),
                    sampleRate: 16000
                }));
            }
        };
        
        source.connect(processor);
        processor.connect(this.audioContext.destination);
    }
    
    convertToPCM16(float32Array) {
        const int16Array = new Int16Array(float32Array.length);
        for (let i = 0; i < float32Array.length; i++) {
            int16Array[i] = Math.max(-32768, Math.min(32767, float32Array[i] * 32768));
        }
        return int16Array;
    }
    
    handleTranscription(message) {
        if (message.type === "transcription" && message.text.trim()) {
            // Send to ElizaOS LLM agent
            this.sendToAgent(message.text);
        }
    }
    
    sendToAgent(text) {
        // Integration with ElizaOS agent
        if (window.elizaosAgent) {
            window.elizaosAgent.sendMessage(text);
        }
    }
}
```

#### **2.2 ElizaOS Agent Integration**
```javascript
// ElizaOS Agent Message Handler
class ElizaOSAgent {
    constructor() {
        this.whisperX = new WhisperXMicrophone();
        this.messageQueue = [];
        this.isProcessing = false;
    }
    
    async initialize() {
        await this.whisperX.initialize();
        this.setupMessageHandling();
    }
    
    setupMessageHandling() {
        // Handle incoming transcriptions
        this.whisperX.onTranscription = (text) => {
            this.processTranscription(text);
        };
        
        // Handle agent responses
        this.onResponse = (response) => {
            this.speakResponse(response);
        };
    }
    
    async processTranscription(text) {
        console.log("Received transcription:", text);
        
        // Add to message queue
        this.messageQueue.push({
            type: "user_input",
            content: text,
            timestamp: new Date().toISOString()
        });
        
        // Process with LLM
        await this.processWithLLM(text);
    }
    
    async processWithLLM(text) {
        try {
            // Send to LLM agent
            const response = await this.sendToLLM({
                message: text,
                context: this.getConversationContext(),
                timestamp: new Date().toISOString()
            });
            
            // Handle response
            this.handleLLMResponse(response);
            
        } catch (error) {
            console.error("LLM processing error:", error);
        }
    }
    
    async sendToLLM(message) {
        // Integration with your LLM backend
        const response = await fetch('/api/llm/chat', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify(message)
        });
        
        return await response.json();
    }
    
    handleLLMResponse(response) {
        // Display response in UI
        this.displayResponse(response.text);
        
        // Convert to speech (if TTS is available)
        if (response.shouldSpeak) {
            this.speakResponse(response.text);
        }
    }
    
    speakResponse(text) {
        // Integration with TTS system
        if (window.ttsSystem) {
            window.ttsSystem.speak(text);
        }
    }
    
    getConversationContext() {
        // Return recent conversation history
        return this.messageQueue.slice(-10);
    }
}
```

### **Phase 3: Configuration Management**

#### **3.1 ElizaOS Configuration**
```yaml
# elizaos_config.yaml
whisperx:
  enabled: true
  model_type: "large-v3"
  device: "cuda"
  port: 8189
  language: "en"
  min_confidence: 0.7
  
  # VAD Settings
  vad:
    rms_threshold: 0.05
    zcr_threshold: 0.12
    buffer_duration: 3.0
    
  # Audio Settings
  audio:
    sample_rate: 16000
    channels: 1
    quality_threshold: 0.03
    
  # UI Settings
  ui:
    microphone_button: true
    transcription_display: true
    auto_scroll: true
```

#### **3.2 Environment Variables**
```bash
# ElizaOS environment
export WHISPERX_ENABLED=true
export WHISPERX_PORT=8189
export WHISPERX_MODEL=large-v3
export WHISPERX_DEVICE=cuda
export WHISPERX_LANGUAGE=en
```

### **Phase 4: Error Handling & Monitoring**

#### **4.1 Health Checks**
```python
# Health check endpoint
@app.route('/api/whisperx/health')
def whisperx_health():
    return {
        "status": "healthy",
        "websocket_connected": websocket_server.is_running(),
        "model_loaded": whisperx_model is not None,
        "clients_connected": len(websocket_server.clients),
        "uptime": time.time() - start_time
    }
```

#### **4.2 Logging & Monitoring**
```python
# Comprehensive logging
import logging

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('elizaos_whisperx.log'),
        logging.StreamHandler()
    ]
)

logger = logging.getLogger('ElizaOS.WhisperX')
```

---

## 🔄 **Integration Workflow**

### **1. Startup Sequence**
```mermaid
sequenceDiagram
    participant E as ElizaOS
    participant C as ComfyUI
    participant W as WhisperX Node
    participant UI as Web UI
    
    E->>C: Start ComfyUI server
    C->>W: Load WhisperX node
    W->>W: Initialize WebSocket (port 8189)
    E->>UI: Load ElizaOS web interface
    UI->>W: Connect WebSocket
    W->>UI: Connection confirmed
    UI->>UI: Initialize microphone
    UI->>E: Ready for voice interaction
```

### **2. Voice Interaction Flow**
```mermaid
sequenceDiagram
    participant U as User
    participant UI as Web UI
    participant W as WhisperX
    participant A as LLM Agent
    participant T as TTS
    
    U->>UI: Speak into microphone
    UI->>W: Stream audio chunks
    W->>W: VAD processing
    W->>W: WhisperX transcription
    W->>UI: Send transcription
    UI->>A: Send text to agent
    A->>A: Process with LLM
    A->>T: Generate response
    T->>UI: Audio response
    UI->>U: Play response
```

---

## 🧪 **Testing & Validation**

### **1. Unit Tests**
```python
# test_whisperx_integration.py
import unittest
import asyncio
import websockets
import json

class TestWhisperXIntegration(unittest.TestCase):
    
    async def test_websocket_connection(self):
        """Test WebSocket connection to WhisperX node"""
        uri = "ws://localhost:8189"
        async with websockets.connect(uri) as websocket:
            # Send test audio chunk
            test_audio = [0] * 1600  # 0.1 seconds of silence
            message = {
                "type": "audio_chunk",
                "data": test_audio,
                "sampleRate": 16000
            }
            await websocket.send(json.dumps(message))
            
            # Wait for response
            response = await websocket.recv()
            data = json.loads(response)
            
            self.assertEqual(data["type"], "transcription")
    
    def test_vad_detection(self):
        """Test Voice Activity Detection"""
        # Test with speech audio
        speech_audio = generate_test_speech()
        has_speech = whisperx_node.detect_speech(speech_audio)
        self.assertTrue(has_speech)
        
        # Test with silence
        silence_audio = generate_test_silence()
        has_speech = whisperx_node.detect_speech(silence_audio)
        self.assertFalse(has_speech)
```

### **2. Integration Tests**
```python
# test_elizaos_integration.py
class TestElizaOSIntegration(unittest.TestCase):
    
    def test_agent_message_flow(self):
        """Test complete message flow from speech to response"""
        # Simulate user speech
        transcription = "Hello, how are you today?"
        
        # Send to agent
        response = elizaos_agent.process_message(transcription)
        
        # Verify response
        self.assertIsNotNone(response)
        self.assertIn("text", response)
        self.assertIn("shouldSpeak", response)
    
    def test_error_handling(self):
        """Test error handling in integration"""
        # Test WebSocket disconnection
        websocket.disconnect()
        self.assertFalse(websocket.is_connected())
        
        # Test automatic reconnection
        websocket.reconnect()
        self.assertTrue(websocket.is_connected())
```

---

## 📊 **Performance Metrics**

### **Key Performance Indicators**
- **Latency**: <3 seconds end-to-end
- **Accuracy**: >90% transcription accuracy
- **Memory Usage**: <2GB GPU memory
- **Concurrent Users**: Support for multiple clients
- **Uptime**: 99.9% availability

### **Monitoring Dashboard**
```javascript
// Real-time monitoring
class WhisperXMonitor {
    constructor() {
        this.metrics = {
            latency: [],
            accuracy: [],
            memory_usage: [],
            active_connections: 0
        };
    }
    
    updateMetrics(data) {
        this.metrics.latency.push(data.latency);
        this.metrics.accuracy.push(data.accuracy);
        this.metrics.memory_usage.push(data.memory_usage);
        this.metrics.active_connections = data.active_connections;
        
        this.updateDashboard();
    }
    
    updateDashboard() {
        // Update real-time dashboard
        document.getElementById('latency').textContent = 
            this.getAverageLatency() + 'ms';
        document.getElementById('accuracy').textContent = 
            this.getAverageAccuracy() + '%';
    }
}
```

---

## 🚨 **Troubleshooting Guide**

### **Common Issues & Solutions**

#### **1. WebSocket Connection Failures**
```bash
# Check if WebSocket server is running
netstat -tlnp | grep 8189

# Check ComfyUI logs
tail -f /workspace/server.log

# Restart WebSocket server
./elizaos_management.sh restart
```

#### **2. Microphone Permission Issues**
```javascript
// Check microphone permissions
navigator.permissions.query({name: 'microphone'})
    .then(result => {
        if (result.state === 'granted') {
            console.log('Microphone access granted');
        } else {
            console.log('Microphone access denied');
        }
    });
```

#### **3. VAD Sensitivity Issues**
```python
# Adjust VAD thresholds
rms_threshold = 0.05  # Increase for less sensitivity
zcr_threshold = 0.12  # Increase for less sensitivity

# Test with different values
for rms in [0.03, 0.05, 0.07]:
    for zcr in [0.10, 0.12, 0.15]:
        test_vad_sensitivity(rms, zcr)
```

#### **4. Memory Issues**
```python
# Monitor GPU memory
import torch
print(f"GPU Memory: {torch.cuda.memory_allocated() / 1024**3:.2f} GB")

# Clear cache if needed
torch.cuda.empty_cache()
```

---

## 📚 **Best Practices**

### **1. Security Considerations**
- **WebSocket Security**: Use WSS in production
- **Audio Privacy**: Implement local processing where possible
- **Data Encryption**: Encrypt sensitive audio data
- **Access Control**: Implement authentication for WebSocket connections

### **2. Performance Optimization**
- **GPU Memory Management**: Monitor and clear cache regularly
- **Audio Buffering**: Optimize buffer sizes for latency vs. accuracy
- **Connection Pooling**: Reuse WebSocket connections
- **Caching**: Cache frequently used models

### **3. Error Handling**
- **Graceful Degradation**: Fallback to CPU if GPU unavailable
- **Automatic Recovery**: Implement reconnection logic
- **User Feedback**: Provide clear error messages
- **Logging**: Comprehensive logging for debugging

### **4. User Experience**
- **Visual Feedback**: Show recording status
- **Audio Feedback**: Provide audio cues for state changes
- **Accessibility**: Support for screen readers
- **Responsive Design**: Work on all device sizes

---

## 🎯 **Deployment Checklist**

### **Pre-Deployment**
- [ ] WhisperX node installed and tested
- [ ] ComfyUI server running on port 8188
- [ ] WebSocket server accessible on port 8189
- [ ] Microphone permissions granted
- [ ] GPU drivers and CUDA installed
- [ ] ElizaOS container configured

### **Integration Testing**
- [ ] WebSocket connection established
- [ ] Audio streaming functional
- [ ] VAD processing working
- [ ] Transcription accuracy >90%
- [ ] LLM agent receiving messages
- [ ] Response generation working
- [ ] TTS integration (if applicable)

### **Production Readiness**
- [ ] Error handling implemented
- [ ] Monitoring dashboard active
- [ ] Logging configured
- [ ] Security measures in place
- [ ] Performance metrics tracked
- [ ] Backup systems ready
- [ ] Documentation complete

---

## 🔮 **Future Enhancements**

### **Planned Features**
1. **Multi-language Support**: Automatic language detection
2. **Speaker Identification**: Multiple speaker support
3. **Noise Cancellation**: Advanced audio preprocessing
4. **Custom Models**: Fine-tuned WhisperX models
5. **Offline Mode**: Local processing without internet
6. **Mobile Support**: Responsive mobile interface

### **Advanced Integrations**
1. **Voice Commands**: Custom voice command system
2. **Emotion Detection**: Sentiment analysis from speech
3. **Real-time Translation**: Multi-language conversations
4. **Voice Cloning**: Personalized voice responses
5. **Context Awareness**: Conversation memory and context

---

## 📞 **Support & Resources**

### **Documentation Links**
- [WhisperX Node Documentation](custom_nodes/ComfyUI-WhisperX/.cursor/QuasiRealtimNode/)
- [ElizaOS Management Script](elizaos_management.sh)
- [Development History](custom_nodes/ComfyUI-WhisperX/.cursor/QuasiRealtimNode/DEVELOPMENT_HISTORY_AND_LEARNINGS.md)

### **Contact Information**
- **Technical Issues**: Check logs and troubleshooting guide
- **Feature Requests**: Submit through development channels
- **Performance Issues**: Monitor dashboard and metrics

---

**Status**: ✅ **Ready for ElizaOS Integration**  
**Last Updated**: August 7, 2025  
**Version**: 1.0.0
