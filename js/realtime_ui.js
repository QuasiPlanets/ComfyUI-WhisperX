// ComfyUI Real-time WhisperX Extension
// This extension adds microphone functionality to ComfyUI

import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";

app.registerExtension({
    name: "realtime.whisperx.ui",
    async setup() {
        console.log("[RealtimeWhisperX] UI Extension loaded");
        console.log("[RealtimeWhisperX] Setting up microphone button...");
        
        // Wait for the interface to be ready
        setTimeout(() => {
            console.log("[RealtimeWhisperX] Adding microphone button...");
            this.addMicrophoneButton();
            this.addTranscriptionDisplay();
            this.initializeWebSocket();
        }, 2000);
    },
    
    addMicrophoneButton() {
        console.log("[RealtimeWhisperX] Adding microphone button...");
        console.log("[RealtimeWhisperX] Document body:", document.body);
        
        // Remove existing button if it exists
        const existingButton = document.getElementById('realtime-mic-button');
        if (existingButton) {
            console.log("[RealtimeWhisperX] Removing existing button");
            existingButton.remove();
        }
        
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
        
        // Add hover effect
        micButton.onmouseover = () => {
            micButton.style.transform = 'scale(1.1)';
            micButton.style.boxShadow = '0 6px 12px rgba(0,0,0,0.4)';
        };
        
        micButton.onmouseout = () => {
            micButton.style.transform = 'scale(1)';
            micButton.style.boxShadow = '0 4px 8px rgba(0,0,0,0.3)';
        };
        
        // Add click handler
        micButton.onclick = () => {
            console.log("[RealtimeWhisperX] Microphone button clicked");
            this.toggleMicrophone();
        };
        
        // Add to body
        console.log("[RealtimeWhisperX] Appending button to body...");
        document.body.appendChild(micButton);
        
        console.log("[RealtimeWhisperX] Microphone button added successfully");
        console.log("[RealtimeWhisperX] Button element:", micButton);
        
        // Force button to be visible
        setTimeout(() => {
            micButton.style.display = 'block';
            micButton.style.visibility = 'visible';
            micButton.style.opacity = '1';
            console.log("[RealtimeWhisperX] Button visibility enforced");
            console.log("[RealtimeWhisperX] Button style:", micButton.style.cssText);
        }, 100);
    },
    
    // NOTE: Transcription display is now handled by the RealtimeTranscriptionDisplay node
    // This method is kept for compatibility but no longer creates the overlay
    addTranscriptionDisplay() {
        console.log("[RealtimeWhisperX] Transcription display now handled by RealtimeTranscriptionDisplay node");
    },
    
    initializeWebSocket() {
        this.websocket = null;
        this.isListening = false;
        this.reconnectAttempts = 0;
        this.maxReconnectAttempts = 5;
        this.reconnectDelay = 1000;
        
        // Try to connect immediately
        this.connectWebSocket();
    },
    
    connectWebSocket() {
        console.log("[RealtimeWhisperX] Attempting to connect to WebSocket...");
        
        // Get current hostname and port
        const currentHostname = window.location.hostname;
        const currentPort = window.location.port;
        
        console.log("[RealtimeWhisperX] Current hostname:", currentHostname);
        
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
        
        console.log("[RealtimeWhisperX] Available URLs:", possibleUrls);
        
        this.tryNextUrl(possibleUrls, 0);
    },
    
    tryNextUrl(urls, index) {
        if (index >= urls.length) {
            console.error("[RealtimeWhisperX] All WebSocket URLs failed");
            this.scheduleReconnect();
            return;
        }
        
        const url = urls[index];
        console.log(`[RealtimeWhisperX] Trying URL ${index + 1}/${urls.length}: ${url}`);
        
        try {
            this.websocket = new WebSocket(url);
            
            this.websocket.onopen = () => {
                console.log(`[RealtimeWhisperX] WebSocket connected successfully to: ${url}`);
                this.reconnectAttempts = 0;
                this.isListening = false;
            };
            
            this.websocket.onmessage = (event) => {
                try {
                    const data = JSON.parse(event.data);
                    console.log("[RealtimeWhisperX] Received message:", data);
                    
                    if (data.type === 'transcription') {
                        console.log("[RealtimeWhisperX] Transcription received:", data.text);
                        // Update the transcription display in the node
                        this.updateTranscriptionDisplay(data.text);
                    }
                } catch (error) {
                    console.error("[RealtimeWhisperX] Error parsing WebSocket message:", error);
                }
            };
            
            this.websocket.onclose = () => {
                console.log("[RealtimeWhisperX] WebSocket connection closed");
                this.isListening = false;
                this.scheduleReconnect();
            };
            
            this.websocket.onerror = (error) => {
                console.error(`[RealtimeWhisperX] WebSocket error for ${url}:`, error);
                // Try next URL
                setTimeout(() => {
                    this.tryNextUrl(urls, index + 1);
                }, 500);
            };
            
        } catch (error) {
            console.error(`[RealtimeWhisperX] Error creating WebSocket for ${url}:`, error);
            // Try next URL
            setTimeout(() => {
                this.tryNextUrl(urls, index + 1);
            }, 500);
        }
    },
    
    scheduleReconnect() {
        if (this.reconnectAttempts < this.maxReconnectAttempts) {
            this.reconnectAttempts++;
            console.log(`[RealtimeWhisperX] Scheduling reconnect attempt ${this.reconnectAttempts}/${this.maxReconnectAttempts} in ${this.reconnectDelay}ms`);
            
            setTimeout(() => {
                this.connectWebSocket();
            }, this.reconnectDelay);
            
            // Increase delay for next attempt
            this.reconnectDelay = Math.min(this.reconnectDelay * 2, 10000);
        } else {
            console.error("[RealtimeWhisperX] Max reconnection attempts reached");
        }
    },
    
    updateTranscriptionDisplay(text) {
        // Find the SimpleLiveTranscription node and update its display
        const nodes = app.graph._nodes_by_id;
        for (const nodeId in nodes) {
            const node = nodes[nodeId];
            if (node.type === 'SimpleLiveTranscription') {
                // Update the node's transcription display
                if (node.widgets && node.widgets.length > 0) {
                    // Find the transcription display widget
                    const transcriptionWidget = node.widgets.find(widget => 
                        widget.name === 'transcription_display' || 
                        widget.name === 'live_display_html'
                    );
                    
                    if (transcriptionWidget) {
                        // Append new text with timestamp instead of replacing
                        const timestamp = new Date().toLocaleTimeString();
                        const newLine = `[${timestamp}] ${text}`;
                        
                        // Add new line to existing text
                        if (!transcriptionWidget.value || transcriptionWidget.value === 'Click microphone button to start recording...') {
                            transcriptionWidget.value = newLine;
                        } else {
                            transcriptionWidget.value += '\n' + newLine;
                        }
                        
                        // Trigger a redraw
                        app.graph.setDirtyCanvas(true);
                        console.log("[RealtimeWhisperX] Updated transcription display:", text);
                    }
                }
                break;
            }
        }
    },
    
    toggleMicrophone() {
        if (this.isListening) {
            this.stopMicrophone();
        } else {
            this.startMicrophone();
        }
    },
    
    async startMicrophone() {
        if (this.isListening) {
            console.log("[RealtimeWhisperX] Already listening");
            return;
        }
        
        try {
            console.log("[RealtimeWhisperX] Requesting microphone access...");
            console.log("[RealtimeWhisperX] Browser info:", {
                userAgent: navigator.userAgent,
                platform: navigator.platform,
                cookieEnabled: navigator.cookieEnabled,
                onLine: navigator.onLine
            });
            
            // Check if getUserMedia is supported
            if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
                throw new Error("getUserMedia is not supported in this browser");
            }
            
            // Try different audio constraints for better compatibility
            const audioConstraints = {
                audio: {
                    echoCancellation: true,
                    noiseSuppression: true,
                    autoGainControl: true,
                    // Don't specify sampleRate to let browser choose
                    channelCount: 1
                }
            };
            
            console.log("[RealtimeWhisperX] Audio constraints:", audioConstraints);
            
            const stream = await navigator.mediaDevices.getUserMedia(audioConstraints);
            
            console.log("[RealtimeWhisperX] Microphone access granted");
            console.log("[RealtimeWhisperX] Stream tracks:", stream.getTracks());
            
            // Log audio track details
            const audioTrack = stream.getAudioTracks()[0];
            if (audioTrack) {
                const settings = audioTrack.getSettings();
                console.log("[RealtimeWhisperX] Audio track settings:", settings);
            }
            
            // Create microphone capture instance
            this.microphoneCapture = new RealtimeMicrophoneCapture(stream, this.websocket);
            this.microphoneCapture.start();
            
            this.isListening = true;
            
            // Update button appearance
            const micButton = document.getElementById('realtime-mic-button');
            if (micButton) {
                micButton.style.backgroundColor = '#f44336';
                micButton.innerHTML = '⏹️';
                micButton.title = 'Stop Real-time Transcription';
            }
            
            console.log("[RealtimeWhisperX] Microphone started successfully");
            
        } catch (error) {
            console.error("[RealtimeWhisperX] Error starting microphone:", error);
            console.error("[RealtimeWhisperX] Error name:", error.name);
            console.error("[RealtimeWhisperX] Error message:", error.message);
            
            // Provide detailed error messages
            let errorMessage = "Error accessing microphone. ";
            
            switch (error.name) {
                case 'NotAllowedError':
                    errorMessage += "Permission denied. Please allow microphone access in your browser settings.";
                    break;
                case 'NotFoundError':
                    errorMessage += "No microphone found. Please connect a microphone device.";
                    break;
                case 'NotSupportedError':
                    errorMessage += "Microphone not supported in this browser. Try using Chrome or Firefox.";
                    break;
                case 'NotReadableError':
                    errorMessage += "Microphone is in use by another application. Please close other apps using the microphone.";
                    break;
                case 'OverconstrainedError':
                    errorMessage += "Microphone constraints not supported. Trying with basic settings.";
                    break;
                case 'SecurityError':
                    errorMessage += "Security error. Please ensure you're using HTTPS or localhost.";
                    break;
                default:
                    errorMessage += `Technical error: ${error.message}`;
            }
            
            alert(errorMessage);
            console.error("[RealtimeWhisperX] Detailed error info:", {
                name: error.name,
                message: error.message,
                stack: error.stack
            });
        }
    },
    
    stopMicrophone() {
        if (!this.isListening) {
            console.log("[RealtimeWhisperX] Not currently listening");
            return;
        }
        
        if (this.microphoneCapture) {
            this.microphoneCapture.stop();
            this.microphoneCapture = null;
        }
        
        this.isListening = false;
        
        // Update button appearance
        const micButton = document.getElementById('realtime-mic-button');
        if (micButton) {
            micButton.style.backgroundColor = '#4CAF50';
            micButton.innerHTML = '🎤';
            micButton.title = 'Start Real-time Transcription';
        }
        
        console.log("[RealtimeWhisperX] Microphone stopped");
    }
});

class RealtimeMicrophoneCapture {
    constructor(stream, websocket) {
        this.stream = stream;
        this.websocket = websocket;
        this.audioContext = null;
        this.processor = null;
        this.isRecording = false;
        this.targetSampleRate = 16000;
    }
    
    start() {
        try {
            console.log("[RealtimeWhisperX] Starting microphone capture...");
            
            this.audioContext = new (window.AudioContext || window.webkitAudioContext)();
            const source = this.audioContext.createMediaStreamSource(this.stream);
            
            const streamSampleRate = this.audioContext.sampleRate;
            console.log(`[RealtimeWhisperX] Stream sample rate: ${streamSampleRate}Hz`);
            
            // Calculate buffer size for 100ms chunks - must be power of 2
            const targetBufferSize = Math.round(streamSampleRate * 0.1);
            
            // Find the closest valid power of 2 buffer size
            const validBufferSizes = [256, 512, 1024, 2048, 4096, 8192, 16384];
            let bufferSize = 2048; // Default fallback
            
            for (const size of validBufferSizes) {
                if (size >= targetBufferSize) {
                    bufferSize = size;
                    break;
                }
            }
            
            console.log(`[RealtimeWhisperX] Using buffer size: ${bufferSize} (target was: ${targetBufferSize})`);
            
            // Try to use ScriptProcessor (legacy) or AudioWorklet (modern)
            try {
                this.processor = this.audioContext.createScriptProcessor(
                    bufferSize, 1, 1
                );
                
                source.connect(this.processor);
                this.processor.connect(this.audioContext.destination);
                
                this.processor.onaudioprocess = (event) => {
                    this.processAudioChunk(event, streamSampleRate);
                };
                
                console.log('[RealtimeWhisperX] Using ScriptProcessor for audio processing');
                
            } catch (error) {
                console.warn('[RealtimeWhisperX] ScriptProcessor failed, trying alternative method:', error);
                
                // Fallback: Use MediaRecorder API if available
                if (window.MediaRecorder) {
                    console.log('[RealtimeWhisperX] Using MediaRecorder fallback');
                    this.useMediaRecorderFallback(stream);
                } else {
                    throw new Error('No audio processing method available');
                }
            }
            
            this.isRecording = true;
            console.log('[RealtimeWhisperX] Microphone capture started successfully');
            
        } catch (error) {
            console.error('[RealtimeWhisperX] Error starting microphone capture:', error);
            throw error;
        }
    }
    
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
    
    resampleAudio(audioData, fromSampleRate, toSampleRate) {
        // Simple linear interpolation resampling
        const ratio = fromSampleRate / toSampleRate;
        const newLength = Math.round(audioData.length / ratio);
        const resampled = new Float32Array(newLength);
        
        for (let i = 0; i < newLength; i++) {
            const index = i * ratio;
            const indexFloor = Math.floor(index);
            const indexCeil = Math.min(indexFloor + 1, audioData.length - 1);
            const fraction = index - indexFloor;
            
            resampled[i] = audioData[indexFloor] * (1 - fraction) + audioData[indexCeil] * fraction;
        }
        
        return resampled;
    }
    
    convertToPCM16(float32Array) {
        const pcm16 = new Int16Array(float32Array.length);
        for (let i = 0; i < float32Array.length; i++) {
            const sample = Math.max(-1, Math.min(1, float32Array[i]));
            pcm16[i] = Math.round(sample * 32767);
        }
        return pcm16;
    }
    
    sendAudioChunk(pcmData) {
        if (this.websocket && this.websocket.readyState === WebSocket.OPEN) {
            const message = {
                type: 'audio_chunk',
                data: Array.from(pcmData),
                timestamp: Date.now(),
                sampleRate: this.targetSampleRate,
                hasSpeech: true
            };
            
            // Debug: Log audio chunk being sent
            console.log(`[RealtimeWhisperX] Sending audio chunk: ${pcmData.length} samples`);
            
            this.websocket.send(JSON.stringify(message));
        } else {
            console.warn('[RealtimeWhisperX] WebSocket not open, cannot send audio chunk');
        }
    }
    
    useMediaRecorderFallback(stream) {
        try {
            console.log('[RealtimeWhisperX] Setting up MediaRecorder fallback');
            
            // Create MediaRecorder with audio/webm format
            this.mediaRecorder = new MediaRecorder(stream, {
                mimeType: 'audio/webm;codecs=opus'
            });
            
            this.mediaRecorder.ondataavailable = (event) => {
                if (event.data.size > 0) {
                    // Convert blob to array buffer for processing
                    const reader = new FileReader();
                    reader.onload = () => {
                        const arrayBuffer = reader.result;
                        // Convert to PCM16 for WhisperX
                        this.processMediaRecorderData(arrayBuffer);
                    };
                    reader.readAsArrayBuffer(event.data);
                }
            };
            
            this.mediaRecorder.start(100); // 100ms chunks
            console.log('[RealtimeWhisperX] MediaRecorder started successfully');
            
        } catch (error) {
            console.error('[RealtimeWhisperX] MediaRecorder setup failed:', error);
            throw error;
        }
    }
    
    processMediaRecorderData(arrayBuffer) {
        // Convert MediaRecorder data to PCM16
        // This is a simplified conversion - in production you'd want proper audio decoding
        const uint8Array = new Uint8Array(arrayBuffer);
        const pcmData = new Int16Array(uint8Array.length / 2);
        
        for (let i = 0; i < uint8Array.length; i += 2) {
            pcmData[i / 2] = (uint8Array[i] | (uint8Array[i + 1] << 8));
        }
        
        // Send to WebSocket
        this.sendAudioChunk(pcmData);
    }
    
    stop() {
        this.isRecording = false;
        if (this.processor) {
            this.processor.disconnect();
        }
        if (this.mediaRecorder) {
            this.mediaRecorder.stop();
        }
        if (this.audioContext) {
            this.audioContext.close();
        }
        console.log('[RealtimeWhisperX] Microphone capture stopped');
    }
} 