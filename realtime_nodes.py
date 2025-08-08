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
from concurrent.futures import ThreadPoolExecutor

# Import torch and whisperx for WhisperX functionality
try:
    import torch
    import whisperx
    print("[RealtimeWhisperX] torch and whisperx imported successfully")
except ImportError as e:
    print(f"[RealtimeWhisperX] Error importing torch/whisperx: {e}")
    torch = None
    whisperx = None

# Try to import ComfyUI-specific modules
try:
    import folder_paths
except ImportError:
    folder_paths = None
    print("[RealtimeWhisperX] folder_paths not available (running outside ComfyUI)")

try:
    import cuda_malloc
except ImportError:
    cuda_malloc = None
    print("[RealtimeWhisperX] cuda_malloc not available (running outside ComfyUI)")

# Try to import webrtcvad for VAD
try:
    import webrtcvad
    VAD_AVAILABLE = True
    print("[RealtimeWhisperX] VAD (Voice Activity Detection) available")
except ImportError:
    VAD_AVAILABLE = False
    print("[RealtimeWhisperX] VAD not available, using fallback")

class RealtimeSRTPreview:
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "transcription": ("STRING",),
                "language": ("STRING",),
                "confidence": ("FLOAT", {"default": 0.0, "min": 0.0, "max": 1.0}),
                "timestamp": ("FLOAT", {"default": 0.0}),
                "enable_live_display": ("BOOLEAN", {"default": True}),
                "max_lines": ("INT", {"default": 20, "min": 5, "max": 100}),
                "auto_scroll": ("BOOLEAN", {"default": True}),
                "show_confidence": ("BOOLEAN", {"default": True}),
                "show_language": ("BOOLEAN", {"default": True}),
                "font_size": ("INT", {"default": 16, "min": 12, "max": 24}),
                "background_color": ("STRING", {"default": "#000000"}),
                "text_color": ("STRING", {"default": "#00FF00"})
            }
        }

    CATEGORY = "AIFSH_WhisperX"
    RETURN_TYPES = ("SRT", "STRING")
    RETURN_NAMES = ("srt_output", "live_display_html")
    OUTPUT_NODE = True
    FUNCTION = "create_realtime_srt_preview"

    def __init__(self):
        self.srt_lines = []
        self.line_counter = 1
        self.start_time = time.time()
        self.last_update = time.time()

    def create_realtime_srt_preview(self, transcription, language, confidence, timestamp,
                                   enable_live_display, max_lines, auto_scroll, 
                                   show_confidence, show_language, font_size, 
                                   background_color, text_color):
        """Create real-time SRT preview with live display"""
        
        if not transcription.strip():
            return self.create_empty_response()
        
        # Check confidence threshold
        if confidence < 0.7:
            return self.create_empty_response()
        
        # Create SRT entry
        srt_entry = self.create_srt_entry(transcription, timestamp)
        
        # Add to SRT lines
        self.srt_lines.append(srt_entry)
        
        # Limit lines to max_lines
        if len(self.srt_lines) > max_lines:
            self.srt_lines = self.srt_lines[-max_lines:]
        
        # Create full SRT content
        srt_content = "\n".join(self.srt_lines)
        
        # Create live display HTML
        live_display_html = ""
        if enable_live_display:
            live_display_html = self.create_live_display_html(
                transcription, language, confidence, srt_content,
                auto_scroll, show_confidence, show_language,
                font_size, background_color, text_color
            )
        
        return (srt_content, live_display_html)

    def create_srt_entry(self, transcription, timestamp):
        """Create a single SRT entry"""
        current_time = time.time()
        start_time = current_time - 3.0  # Assume 3 second duration
        end_time = current_time
        
        # Format timestamps as SRT format (HH:MM:SS,mmm)
        start_str = self.format_timestamp(start_time)
        end_str = self.format_timestamp(end_time)
        
        srt_entry = f"{self.line_counter}\n{start_str} --> {end_str}\n{transcription}\n"
        self.line_counter += 1
        
        return srt_entry

    def format_timestamp(self, seconds):
        """Format seconds to SRT timestamp format"""
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        secs = int(seconds % 60)
        millisecs = int((seconds % 1) * 1000)
        
        return f"{hours:02d}:{minutes:02d}:{secs:02d},{millisecs:03d}"

    def create_live_display_html(self, transcription, language, confidence, srt_content,
                                auto_scroll, show_confidence, show_language,
                                font_size, background_color, text_color):
        """Create HTML for live display"""
        
        # Create status info
        status_info = []
        if show_language:
            status_info.append(f"🌍 {language}")
        if show_confidence:
            status_info.append(f"📊 {confidence:.1%}")
        
        status_text = " | ".join(status_info) if status_info else ""
        
        # Create HTML with CSS for live display
        html = f"""
        <div id="realtime-srt-preview" style="
            position: fixed;
            top: 20px;
            left: 20px;
            right: 20px;
            background-color: {background_color};
            color: {text_color};
            padding: 20px;
            border-radius: 10px;
            font-family: 'Courier New', monospace;
            font-size: {font_size}px;
            z-index: 10000;
            max-height: 400px;
            overflow-y: auto;
            border: 2px solid #4CAF50;
            box-shadow: 0 4px 12px rgba(0,0,0,0.3);
        ">
            <div style="
                display: flex;
                justify-content: space-between;
                align-items: center;
                margin-bottom: 15px;
                border-bottom: 1px solid #4CAF50;
                padding-bottom: 10px;
            ">
                <h3 style="margin: 0; color: #4CAF50;">🎤 Live Transcription</h3>
                <div style="font-size: 14px; opacity: 0.8;">{status_text}</div>
            </div>
            
            <div id="live-transcription-text" style="
                white-space: pre-wrap;
                line-height: 1.4;
                margin-bottom: 15px;
            ">{srt_content}</div>
            
            <div style="
                font-size: 12px;
                opacity: 0.7;
                text-align: center;
                border-top: 1px solid #4CAF50;
                padding-top: 10px;
            ">
                Real-time SRT Preview | {len(self.srt_lines)} entries
            </div>
        </div>
        
        <script>
        // Auto-scroll to bottom if enabled
        if ({str(auto_scroll).lower()}) {{
            const container = document.getElementById('realtime-srt-preview');
            if (container) {{
                container.scrollTop = container.scrollHeight;
            }}
        }}
        
        // Add animation for new entries
        const liveText = document.getElementById('live-transcription-text');
        if (liveText) {{
            liveText.style.animation = 'fadeIn 0.3s ease-in';
        }}
        
        // Add CSS animation
        if (!document.getElementById('realtime-srt-styles')) {{
            const style = document.createElement('style');
            style.id = 'realtime-srt-styles';
            style.textContent = `
                @keyframes fadeIn {{
                    from {{ opacity: 0; transform: translateY(10px); }}
                    to {{ opacity: 1; transform: translateY(0); }}
                }}
                
                #realtime-srt-preview {{
                    transition: all 0.3s ease;
                }}
                
                #realtime-srt-preview:hover {{
                    transform: scale(1.02);
                    box-shadow: 0 6px 16px rgba(0,0,0,0.4);
                }}
            `;
            document.head.appendChild(style);
        }}
        </script>
        """
        
        return html

    def create_empty_response(self):
        """Create empty response when no transcription"""
        return ("", "")

class PreviewSRTContent:
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "srt_content": ("STRING",),
                "live_transcription": ("STRING", {"default": ""}),
                "title": ("STRING", {"default": "Live Transcription"}),
                "show_timestamps": ("BOOLEAN", {"default": True}),
                "max_height": ("INT", {"default": 400, "min": 200, "max": 800}),
                "font_size": ("INT", {"default": 14, "min": 10, "max": 20}),
                "background_color": ("STRING", {"default": "#000000"}),
                "text_color": ("STRING", {"default": "#00FF00"}),
                "border_color": ("STRING", {"default": "#4CAF50"}),
                "show_live_box": ("BOOLEAN", {"default": True}),
                "live_box_height": ("INT", {"default": 300, "min": 100, "max": 800}),
                "auto_scroll_live": ("BOOLEAN", {"default": True}),
                "max_live_entries": ("INT", {"default": 50, "min": 10, "max": 200})
            }
        }

    CATEGORY = "AIFSH_WhisperX"
    RETURN_TYPES = ()
    OUTPUT_NODE = True
    FUNCTION = "preview_srt_content"

    def __init__(self):
        self.live_transcriptions = []
        self.last_update = time.time()

    def preview_srt_content(self, srt_content, live_transcription, title, show_timestamps, max_height, 
                           font_size, background_color, text_color, border_color, show_live_box,
                           live_box_height, auto_scroll_live, max_live_entries):
        """Preview SRT content with live transcription box"""
        
        print(f"[PreviewSRTContent] Received live_transcription: '{live_transcription}'")
        print(f"[PreviewSRTContent] show_live_box: {show_live_box}")
        print(f"[PreviewSRTContent] live_box_height: {live_box_height}")
        
        # Add new live transcription if provided
        if live_transcription and live_transcription.strip():
            current_time = time.time()
            self.live_transcriptions.append({
                'text': live_transcription.strip(),
                'timestamp': current_time,
                'time_str': time.strftime('%H:%M:%S', time.localtime(current_time))
            })
            
            print(f"[PreviewSRTContent] Added transcription: '{live_transcription.strip()}'")
            print(f"[PreviewSRTContent] Total live transcriptions: {len(self.live_transcriptions)}")
            
            # Keep only the latest entries
            if len(self.live_transcriptions) > max_live_entries:
                self.live_transcriptions = self.live_transcriptions[-max_live_entries:]
        
        # Create HTML preview with dual display
        html_content = self.create_dual_preview_html(
            srt_content, title, show_timestamps, max_height,
            font_size, background_color, text_color, border_color,
            show_live_box, live_box_height, auto_scroll_live
        )
        
        print(f"[PreviewSRTContent] Created HTML preview with {len(self.live_transcriptions)} live entries")
        
        # Add JavaScript to listen for WebSocket messages
        if show_live_box:
            html_content += f"""
            <script>
            // Connect to WebSocket for real-time updates
            console.log('Attempting to connect to WhisperX WebSocket...');
            console.log('Hostname:', window.location.hostname);
            console.log('Port:', window.location.port);
            
            // Always use the same hostname as ComfyUI for WebSocket connection
            let wsUrl = 'ws://' + window.location.hostname + ':8189';
            console.log('WebSocket URL:', wsUrl);
            const ws = new WebSocket(wsUrl);
            
            ws.onopen = function() {{
                console.log('✅ Connected to WhisperX WebSocket');
                // Add connection status to the page
                const statusDiv = document.createElement('div');
                statusDiv.id = 'ws-status';
                statusDiv.style.cssText = 'position: fixed; top: 10px; right: 10px; background: #4CAF50; color: white; padding: 5px 10px; border-radius: 5px; z-index: 10001; font-size: 12px;';
                statusDiv.textContent = '🟢 WebSocket Connected';
                document.body.appendChild(statusDiv);
            }};
            
            ws.onmessage = function(event) {{
                console.log('📨 WebSocket message received:', event.data);
                try {{
                    const data = JSON.parse(event.data);
                    console.log('📋 Parsed data:', data);
                    console.log('📋 Data type:', data.type);
                    console.log('📋 Data text:', data.text);
                    console.log('📋 Data confidence:', data.confidence);
                    console.log('📋 Data language:', data.language);
                    
                    if (data.type === 'transcription' && data.text) {{
                        console.log('🎤 Received transcription:', data.text);
                        
                        // Add new transcription to the live box
                        const liveBox = document.getElementById('live-transcription-box');
                        console.log('🔍 Looking for live-transcription-box element:', liveBox);
                        if (liveBox) {{
                            const entry = document.createElement('div');
                            entry.style.cssText = 'padding: 8px; border-bottom: 1px solid #333; background: rgba(0,255,0,0.1); margin: 2px 0;';
                            entry.innerHTML = `
                                <div style="font-size: 11px; color: #888; margin-bottom: 2px;">${{new Date().toLocaleTimeString()}}</div>
                                <div style="font-size: 14px; color: #00FF00; font-weight: bold;">${{data.text}}</div>
                                <div style="font-size: 10px; color: #666;">Confidence: ${{data.confidence || 0.0}} | Lang: ${{data.language || 'unknown'}}</div>
                            `;
                            liveBox.appendChild(entry);
                            
                            // Auto-scroll to bottom
                            if ({str(auto_scroll_live).lower()}) {{
                                liveBox.scrollTop = liveBox.scrollHeight;
                            }}
                            
                            // Update status
                            const statusDiv = document.getElementById('ws-status');
                            if (statusDiv) {{
                                statusDiv.textContent = `🟢 Live: ${{data.text.substring(0, 30)}}...`;
                            }}
                        }} else {{
                            console.error('❌ Live transcription box not found!');
                            console.log('🔍 Available elements with "live" in ID:');
                            const allElements = document.querySelectorAll('[id*="live"]');
                            allElements.forEach(el => console.log('  -', el.id));
                            
                            // Try to create the element if it doesn't exist
                            const livePanel = document.getElementById('live-panel');
                            if (livePanel) {{
                                console.log('✅ Found live-panel, creating live-transcription-box');
                                const newLiveBox = document.createElement('div');
                                newLiveBox.id = 'live-transcription-box';
                                newLiveBox.style.cssText = 'white-space: pre-wrap; line-height: 1.6; margin-bottom: 15px; max-height: calc(100% - 100px); overflow-y: auto; padding: 10px; background: rgba(255,107,53,0.1); border-radius: 5px; min-height: 300px;';
                                livePanel.appendChild(newLiveBox);
                                
                                // Now try to add the transcription
                                const entry = document.createElement('div');
                                entry.style.cssText = 'padding: 8px; border-bottom: 1px solid #333; background: rgba(0,255,0,0.1); margin: 2px 0;';
                                entry.innerHTML = `
                                    <div style="font-size: 11px; color: #888; margin-bottom: 2px;">${{new Date().toLocaleTimeString()}}</div>
                                    <div style="font-size: 14px; color: #00FF00; font-weight: bold;">${{data.text}}</div>
                                    <div style="font-size: 10px; color: #666;">Confidence: ${{data.confidence || 0.0}} | Lang: ${{data.language || 'unknown'}}</div>
                                `;
                                newLiveBox.appendChild(entry);
                            }}
                        }}
                    }} else if (data.type === 'transcription') {{
                        console.log('⚠️ Transcription message without text:', data);
                    }} else {{
                        console.log('📋 Other message type:', data.type);
                    }}
                }} catch (e) {{
                    console.error('❌ Error parsing WebSocket message:', e, 'Raw data:', event.data);
                }}
            }};
            
            ws.onerror = function(error) {{
                console.error('❌ WebSocket error:', error);
                const statusDiv = document.getElementById('ws-status');
                if (statusDiv) {{
                    statusDiv.style.background = '#f44336';
                    statusDiv.textContent = '🔴 WebSocket Error';
                }}
            }};
            
            ws.onclose = function() {{
                console.log('🔌 WebSocket connection closed');
                const statusDiv = document.getElementById('ws-status');
                if (statusDiv) {{
                    statusDiv.style.background = '#ff9800';
                    statusDiv.textContent = '🟡 WebSocket Disconnected';
                }}
            }};
            </script>
            """
        
        return {"ui": {"srt_preview": [html_content, title, "Live SRT with Real-time Box"]}}

    def create_dual_preview_html(self, srt_content, title, show_timestamps, max_height,
                               font_size, background_color, text_color, border_color,
                               show_live_box, live_box_height, auto_scroll_live):
        """Create HTML for dual SRT and live transcription preview"""
        
        # Parse SRT content
        srt_entries = self.parse_srt_content(srt_content)
        
        # Create HTML display with dual layout
        html = f"""
        <div id="dual-preview-container" style="
            position: fixed;
            top: 20px;
            left: 20px;
            right: 20px;
            bottom: 20px;
            display: flex;
            gap: 20px;
            z-index: 10000;
        ">
            
            <!-- SRT Content Panel -->
            <div id="srt-panel" style="
                flex: 1;
                background-color: {background_color};
                color: {text_color};
                padding: 20px;
                border-radius: 10px;
                font-family: 'Courier New', monospace;
                font-size: {font_size}px;
                max-height: 100%;
                overflow-y: auto;
                border: 2px solid {border_color};
                box-shadow: 0 4px 12px rgba(0,0,0,0.3);
            ">
                <div style="
                    display: flex;
                    justify-content: space-between;
                    align-items: center;
                    margin-bottom: 15px;
                    border-bottom: 1px solid {border_color};
                    padding-bottom: 10px;
                ">
                    <h3 style="margin: 0; color: {border_color};">📄 {title}</h3>
                    <div style="font-size: 12px; opacity: 0.8;">
                        {len(srt_entries)} SRT entries
                    </div>
                </div>
                
                <div id="srt-content-display" style="
                    white-space: pre-wrap;
                    line-height: 1.4;
                    margin-bottom: 15px;
                ">
        """
        
        # Add SRT entries
        for entry in srt_entries:
            if show_timestamps:
                html += f"""
                <div style="margin-bottom: 10px; padding: 5px; border-left: 3px solid {border_color}; padding-left: 10px;">
                    <div style="font-size: 11px; opacity: 0.7; margin-bottom: 2px;">
                        {entry['timestamp']}
                    </div>
                    <div style="font-size: {font_size}px;">
                        {entry['text']}
                    </div>
                </div>
                """
            else:
                html += f"""
                <div style="margin-bottom: 5px; padding: 5px;">
                    {entry['text']}
                </div>
                """
        
        html += """
                </div>
                
                <div style="
                    font-size: 12px;
                    opacity: 0.7;
                    text-align: center;
                    border-top: 1px solid #4CAF50;
                    padding-top: 10px;
                ">
                    SRT Content | Auto-updating
                </div>
            </div>
        """
        
        # Add Live Transcription Box if enabled
        if show_live_box:
            html += f"""
            <!-- Live Transcription Panel -->
            <div id="live-panel" style="
                flex: 1;
                background-color: {background_color};
                color: {text_color};
                padding: 20px;
                border-radius: 10px;
                font-family: 'Courier New', monospace;
                font-size: {font_size}px;
                max-height: {live_box_height}px;
                overflow-y: auto;
                border: 3px solid #FF6B35;
                box-shadow: 0 4px 12px rgba(0,0,0,0.3);
                min-height: 400px;
                position: relative;
            ">
                <div style="
                    display: flex;
                    justify-content: space-between;
                    align-items: center;
                    margin-bottom: 15px;
                    border-bottom: 1px solid #FF6B35;
                    padding-bottom: 10px;
                ">
                    <h3 style="margin: 0; color: #FF6B35;">🎤 Live Transcription</h3>
                    <div style="font-size: 12px; opacity: 0.8;">
                        {len(self.live_transcriptions)} live entries
                    </div>
                </div>
                
                <div id="live-transcription-box" style="
                    white-space: pre-wrap;
                    line-height: 1.6;
                    margin-bottom: 15px;
                    max-height: calc(100% - 100px);
                    overflow-y: auto;
                    padding: 10px;
                    background: rgba(255,107,53,0.1);
                    border-radius: 5px;
                    min-height: 300px;
                ">
        """
            
            # Add live transcription entries
            for entry in self.live_transcriptions:
                html += f"""
                <div style="margin-bottom: 12px; padding: 8px; border-left: 4px solid #FF6B35; padding-left: 12px; animation: fadeIn 0.3s ease-in; background: rgba(255,107,53,0.05); border-radius: 3px;">
                    <div style="font-size: 11px; opacity: 0.7; margin-bottom: 4px; color: #FF6B35;">
                        {entry['time_str']}
                    </div>
                    <div style="font-size: {font_size}px; font-weight: bold; color: #00FF00;">
                        {entry['text']}
                    </div>
                </div>
                """
            
            html += """
                </div>
                
                <div style="
                    font-size: 12px;
                    opacity: 0.7;
                    text-align: center;
                    border-top: 1px solid #FF6B35;
                    padding-top: 10px;
                ">
                    Real-time Live Transcription
                </div>
            </div>
        """
        
        html += """
        </div>
        
        <script>
        // Auto-scroll both panels
        const srtPanel = document.getElementById('srt-panel');
        const livePanel = document.getElementById('live-panel');
        
        if (srtPanel) {
            srtPanel.scrollTop = srtPanel.scrollHeight;
        }
        
        if (livePanel && """ + str(auto_scroll_live).lower() + """) {
            livePanel.scrollTop = livePanel.scrollHeight;
        }
        
        // Add CSS animations
        if (!document.getElementById('dual-preview-styles')) {
            const style = document.createElement('style');
            style.id = 'dual-preview-styles';
            style.textContent = `
                @keyframes fadeIn {
                    from { opacity: 0; transform: translateY(10px); }
                    to { opacity: 1; transform: translateY(0); }
                }
                
                #dual-preview-container {
                    transition: all 0.3s ease;
                }
                
                #srt-panel, #live-panel {
                    transition: all 0.3s ease;
                }
                
                #srt-panel:hover, #live-panel:hover {
                    transform: scale(1.02);
                    box-shadow: 0 6px 16px rgba(0,0,0,0.4);
                }
                
                @media (max-width: 1200px) {
                    #dual-preview-container {
                        flex-direction: column;
                    }
                }
            `;
            document.head.appendChild(style);
        }
        </script>
        """
        
        return html

    def parse_srt_content(self, srt_content):
        """Parse SRT content into entries"""
        entries = []
        lines = srt_content.strip().split('\n')
        
        i = 0
        while i < len(lines):
            line = lines[i].strip()
            
            # Skip empty lines
            if not line:
                i += 1
                continue
            
            # Try to parse entry number
            try:
                entry_num = int(line)
            except ValueError:
                i += 1
                continue
            
            # Get timestamp line
            i += 1
            if i >= len(lines):
                break
            timestamp = lines[i].strip()
            
            # Get text lines
            i += 1
            text_lines = []
            while i < len(lines) and lines[i].strip():
                text_lines.append(lines[i].strip())
                i += 1
            
            if text_lines:
                entries.append({
                    'number': entry_num,
                    'timestamp': timestamp,
                    'text': ' '.join(text_lines)
                })
            
            i += 1
        
        return entries

class RealtimeWhisperX:
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "enable_vad": ("BOOLEAN", {"default": True}),
                "model_type": ("STRING", {"default": "large-v3"}),
                "device": ("STRING", {"default": "cuda"}),
                "compute_type": ("STRING", {"default": "float16"}),
                "language": ("STRING", {"default": "auto"}),
                "beam_size": ("INT", {"default": 5, "min": 1, "max": 10}),
                "best_of": ("INT", {"default": 5, "min": 1, "max": 10}),
                "min_confidence": ("FLOAT", {"default": 0.7, "min": 0.0, "max": 1.0}),
                "enable_translation": ("BOOLEAN", {"default": False}),
                "translate_to": ("STRING", {"default": "en"}),
                "buffer_duration": ("FLOAT", {"default": 3.0, "min": 1.0, "max": 10.0}),
                "silence_threshold": ("FLOAT", {"default": 0.01, "min": 0.001, "max": 0.1})
            }
        }

    CATEGORY = "AIFSH_WhisperX"
    RETURN_TYPES = ("STRING", "STRING", "STRING", "FLOAT")
    RETURN_NAMES = ("transcription", "translation", "language", "confidence")
    FUNCTION = "process_realtime_audio"

    def __init__(self):
        self.whisper_model = None
        self.vad_model = None
        self.translator = None
        self.audio_queue = queue.Queue(maxsize=100)
        self.is_initialized = False
        self.min_confidence = 0.7
        self.websocket_server = None
        self.processing_thread = None
        self.is_processing = False
        self.latest_transcription = ""
        self.latest_language = ""
        self.latest_confidence = 0.0
        
        # Start WebSocket server immediately
        print("[RealtimeWhisperX] Starting WebSocket server on initialization...")
        self.start_websocket_server()

    def initialize_components(self, model_type, device, compute_type):
        """Initialize WhisperX and VAD components"""
        if self.is_initialized:
            return
            
        try:
            # Check if torch and whisperx are available
            if torch is None or whisperx is None:
                raise ImportError("torch or whisperx not available")
            
            # Clear GPU memory before loading
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
                print(f"[RealtimeWhisperX] GPU Memory before loading: {torch.cuda.memory_allocated()/1024**2:.1f}MB")
            
            # Load WhisperX model with optimization
            self.whisper_model = whisperx.load_model(
                model_type, 
                device, 
                compute_type=compute_type
            )
            
            # Initialize VAD with optimal settings
            if VAD_AVAILABLE:
                self.vad_model = webrtcvad.Vad(2)  # Aggressiveness level 2
                print("[RealtimeWhisperX] VAD initialized successfully")
            else:
                self.vad_model = None
                print("[RealtimeWhisperX] Using fallback speech detection")
            
            # Initialize translator
            try:
                import translators as ts
                self.translator = ts
            except ImportError:
                self.translator = None
                print("[RealtimeWhisperX] translators not available")
            
            self.is_initialized = True
            print(f"[RealtimeWhisperX] Components initialized successfully on {device}")
            
        except Exception as e:
            print(f"[RealtimeWhisperX] Error initializing components: {e}")
            # Fallback to CPU
            try:
                if whisperx is not None:
                    self.whisper_model = whisperx.load_model(
                        model_type, 
                        "cpu", 
                        compute_type="int8"
                    )
                    print("[RealtimeWhisperX] Fallback to CPU successful")
                    self.is_initialized = True
                else:
                    raise ImportError("whisperx not available for fallback")
            except Exception as fallback_error:
                print(f"[RealtimeWhisperX] Fallback failed: {fallback_error}")
                raise e

    def process_realtime_audio(self, enable_vad, model_type, device, compute_type,
                             language, beam_size, best_of, min_confidence,
                             enable_translation, translate_to, buffer_duration, silence_threshold):
        """Process real-time audio with WhisperX"""
        
        # Initialize components if not already done
        if not self.is_initialized:
            self.initialize_components(model_type, device, compute_type)
        
        # Start WebSocket server if not already running
        if self.websocket_server is None:
            self.start_websocket_server()
            print("[RealtimeWhisperX] WebSocket server started for real-time audio processing")
        
        # Start continuous processing if not already running
        if not self.is_processing:
            self.is_processing = True
            self.processing_thread = threading.Thread(target=self.continuous_processing_loop)
            self.processing_thread.daemon = True
            self.processing_thread.start()
            print("[RealtimeWhisperX] Continuous processing started")
        
        # Return the latest transcription if available, otherwise empty strings
        if hasattr(self, 'latest_transcription') and self.latest_transcription:
            print(f"[RealtimeWhisperX] Outputting transcription: '{self.latest_transcription}'")
            return (self.latest_transcription, "", self.latest_language, self.latest_confidence)
        else:
            print("[RealtimeWhisperX] No transcription available yet")
            return ("", "", "", 0.0)

    def continuous_processing_loop(self):
        """Continuous loop for processing audio chunks"""
        print("[RealtimeWhisperX] Starting continuous processing loop")
        
        while self.is_processing:
            try:
                # Get audio data from queue
                audio_data = self.get_audio_from_queue()
                
                if audio_data is not None:
                    # Process audio with optimization
                    transcription, detected_language, confidence = self.transcribe_audio_optimized(
                        audio_data, True, "auto", 5, 5  # Use default parameters
                    )
                    
                    # Store the latest transcription for node output
                    if transcription.strip():
                        self.latest_transcription = transcription.strip()
                        self.latest_language = detected_language
                        self.latest_confidence = confidence
                        
                        # Only process if confidence is high enough for WebSocket
                        if confidence >= 0.0:  # Lower threshold for node output
                            # Translate if enabled
                            translation = ""
                            if False:  # Translation disabled for now
                                translation = self.translate_text(transcription, detected_language, "en")
                            
                            # Send result back via WebSocket
                            result = {
                                'type': 'transcription',
                                'text': transcription,
                                'translation': translation,
                                'language': detected_language,
                                'confidence': confidence,
                                'timestamp': time.time()
                            }
                            
                            if self.websocket_server:
                                asyncio.create_task(self.websocket_server.broadcast_message(json.dumps(result)))
                            
                            print(f"[RealtimeWhisperX] Processed: {transcription[:50]}... (confidence: {confidence:.2f})")
                
                # Sleep to prevent busy waiting
                time.sleep(0.1)
                
            except Exception as e:
                print(f"[RealtimeWhisperX] Error in processing loop: {e}")
                time.sleep(1.0)  # Longer sleep on error
        
        print("[RealtimeWhisperX] Continuous processing loop stopped")

    def get_audio_from_queue(self):
        """Get audio data from queue"""
        try:
            if not self.audio_queue.empty():
                return self.audio_queue.get_nowait()
            return None
        except Exception as e:
            print(f"[RealtimeWhisperX] Error getting audio from queue: {e}")
            return None

    def transcribe_audio_optimized(self, audio, enable_vad, language, beam_size, best_of):
        """Transcribe audio with WhisperX optimization"""
        try:
            # Ensure audio is 1D and float32
            if len(audio.shape) > 1:
                audio = audio.flatten()
            
            if audio.dtype != np.float32:
                audio = audio.astype(np.float32)
            
            print(f"[RealtimeWhisperX] Processing audio with duration {len(audio)/16000:.3f}")
            
            # Voice Activity Detection
            if enable_vad and not self.detect_speech(audio):
                return "", "unknown", 0.0
            
            # Transcribe with optimized parameters
            segments, info = self.whisper_model.transcribe(
                audio,
                language=None if language == "auto" else language,
                beam_size=beam_size,
                best_of=best_of,
                temperature=0.0,  # Deterministic for real-time
                compression_ratio_threshold=2.4,
                log_prob_threshold=-1.0,
                no_speech_threshold=0.6,
                condition_on_previous_text=False,
                initial_prompt=None,
                word_timestamps=True
            )
            
            # Extract transcription and confidence
            transcription = " ".join([seg.text for seg in segments])
            detected_language = info.language
            
            # Calculate confidence from segments
            confidence = self.calculate_confidence(segments)
            
            print(f"[RealtimeWhisperX] Transcribed: {transcription[:50]}... (confidence: {confidence:.2f})")
            
            return transcription, detected_language, confidence
            
        except Exception as e:
            print(f"[RealtimeWhisperX] Error transcribing audio: {e}")
            return "", "unknown", 0.0

    def detect_speech(self, audio):
        """Detect speech with VAD or fallback"""
        if not self.vad_model:
            # Fallback speech detection using RMS energy
            return self.detect_speech_fallback(audio)
        
        try:
            # Convert to int16 for VAD
            audio_int16 = (audio * 32767).astype(np.int16)
            
            # Check for speech in 30ms frames
            frame_size = int(16000 * 0.03)  # 30ms at 16kHz
            speech_frames = 0
            total_frames = 0
            
            for i in range(0, len(audio_int16), frame_size):
                frame = audio_int16[i:i + frame_size]
                if len(frame) == frame_size:
                    total_frames += 1
                    if self.vad_model.is_speech(frame.tobytes(), 16000):
                        speech_frames += 1
            
            # Return True if more than 30% of frames contain speech
            return speech_frames / max(total_frames, 1) > 0.3
            
        except Exception as e:
            print(f"[RealtimeWhisperX] Error in VAD: {e}")
            return self.detect_speech_fallback(audio)

    def detect_speech_fallback(self, audio):
        """Fallback speech detection using RMS energy"""
        try:
            # Calculate RMS energy
            rms = np.sqrt(np.mean(audio**2))
            
            # Simple threshold-based detection
            # Adjust threshold based on your audio characteristics
            threshold = 0.01  # Adjust this value as needed
            
            return rms > threshold
            
        except Exception as e:
            print(f"[RealtimeWhisperX] Error in fallback speech detection: {e}")
            return True  # Default to processing if detection fails

    def calculate_confidence(self, segments):
        """Calculate confidence from segments"""
        if not segments:
            return 0.0
        
        total_confidence = 0.0
        total_length = 0
        
        for segment in segments:
            if hasattr(segment, 'avg_logprob'):
                # Use average log probability as confidence
                confidence = np.exp(segment.avg_logprob)
                length = len(segment.text)
                total_confidence += confidence * length
                total_length += length
        
        return total_confidence / max(total_length, 1)

    def translate_text(self, text, source_language, target_language):
        """Translate text"""
        if not text.strip():
            return ""
        
        try:
            # Use detected language if available
            source_lang = source_language if source_language != "auto" else "auto"
            
            # Translate using Google translator
            translation = self.translator.google(
                text,
                from_language=source_lang,
                to_language=target_language
            )
            
            return translation
            
        except Exception as e:
            print(f"[RealtimeWhisperX] Error translating text: {e}")
            return text

    def add_audio_chunk(self, audio_data):
        """Add audio chunk to processing queue"""
        try:
            if not self.audio_queue.full():
                self.audio_queue.put(audio_data)
            else:
                # Remove oldest chunk if queue is full
                try:
                    self.audio_queue.get_nowait()
                    self.audio_queue.put(audio_data)
                except queue.Empty:
                    pass
        except Exception as e:
            print(f"[RealtimeWhisperX] Error adding audio chunk: {e}")

    def start_websocket_server(self, host='0.0.0.0', port=8190):
        """Start WebSocket server for real-time audio processing"""
        try:
            if self.websocket_server is None:
                print(f"[RealtimeWhisperX] Starting WebSocket server on {host}:{port}")
                self.websocket_server = WhisperXWebSocketServer(host, port)
                self.websocket_server.whisperx_node = self
                
                # Start the server in a separate thread to avoid blocking
                server_thread = threading.Thread(target=self._start_server_async)
                server_thread.daemon = True
                server_thread.start()
                
                print(f"[RealtimeWhisperX] WebSocket server started on ws://{host}:{port}")
            else:
                print("[RealtimeWhisperX] WebSocket server already running")
        except Exception as e:
            print(f"[RealtimeWhisperX] Error starting WebSocket server: {e}")

    def _start_server_async(self):
        """Start the WebSocket server asynchronously"""
        try:
            # Create a new event loop for this thread
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            
            # Start the server
            loop.run_until_complete(self.websocket_server.start_server())
            
        except Exception as e:
            print(f"[RealtimeWhisperX] Error in WebSocket server loop: {e}")
            import traceback
            traceback.print_exc()
        finally:
            try:
                loop.close()
            except:
                pass

class WhisperXWebSocketServer:
    def __init__(self, host='0.0.0.0', port=8190):
        self.host = host
        self.port = port
        self.clients = set()
        self.audio_queue = queue.Queue(maxsize=200)
        self.processing_thread = None
        self.is_processing = False
        self.whisperx_node = None
        self.executor = ThreadPoolExecutor(max_workers=4)
        self.buffer_duration = 3.0
        self.silence_threshold = 0.01
        self.last_speech_time = time.time()
        self.running = True  # Add this missing flag
        
    async def start_server(self):
        """Start WebSocket server for real-time audio processing"""
        try:
            # Create server that handles all paths
            async def handler(websocket, path):
                print(f"WebSocket connection attempt from path: {path}")
                await self.handle_client(websocket, path)
            
            server = await websockets.serve(
                handler,
                self.host,
                self.port,
                ping_interval=20,
                ping_timeout=10,
                max_size=1024*1024  # 1MB max message size
            )
            
            print(f"WhisperX WebSocket server started on ws://{self.host}:{self.port}")
            print(f"server listening on {self.host}:{self.port}")
            self.start_audio_processing()
            
            # Start the audio processing loop as a task
            audio_task = asyncio.create_task(self.audio_processing_loop())
            
            # Keep the server running - use a more robust approach
            try:
                await asyncio.gather(
                    server.wait_closed(),
                    audio_task,
                    return_exceptions=True
                )
            except Exception as e:
                print(f"WebSocket server error: {e}")
                # Keep trying to run
                await asyncio.sleep(1)
                await self.start_server()
            
        except Exception as e:
            print(f"Error starting WebSocket server: {e}")
            import traceback
            traceback.print_exc()
            raise e
    
    async def handle_client(self, websocket, path):
        """Handle WebSocket client connections"""
        self.clients.add(websocket)
        client_id = id(websocket)
        print(f"Client {client_id} connected from path: {path}")
        
        try:
            async for message in websocket:
                await self.process_message(websocket, message)
        except websockets.exceptions.ConnectionClosed:
            print(f"Client {client_id} disconnected")
        finally:
            self.clients.discard(websocket)
    
    async def process_message(self, websocket, message):
        """Process incoming WebSocket messages"""
        try:
            data = json.loads(message)
            
            if data['type'] == 'audio_chunk':
                await self.handle_audio_chunk(data)
            elif data['type'] == 'start_capture':
                await self.handle_start_capture(websocket)
            elif data['type'] == 'stop_capture':
                await self.handle_stop_capture(websocket)
            elif data['type'] == 'status_request':
                await self.handle_status_request(websocket)
            else:
                print(f"Unknown message type: {data['type']}")
                
        except json.JSONDecodeError:
            print("Invalid JSON message received")
        except Exception as e:
            print(f"Error processing message: {e}")
    
    async def handle_audio_chunk(self, data):
        """Handle incoming audio chunk"""
        try:
            audio_array = np.array(data['data'], dtype=np.int16)
            sample_rate = data.get('sampleRate', 16000)
            timestamp = data.get('timestamp', datetime.now().timestamp())
            has_speech = data.get('hasSpeech', True)
            
            print(f"[WebSocket Server] Received audio chunk: {len(audio_array)} samples, sample_rate: {sample_rate}, has_speech: {has_speech}")
            
            # Check for speech activity
            if has_speech:
                self.last_speech_time = time.time()
            
            # Add to processing queue
            if self.audio_queue.full():
                try:
                    self.audio_queue.get_nowait()
                except queue.Empty:
                    pass
            
            # Put the data as a tuple (audio_data, sample_rate, has_speech)
            self.audio_queue.put((audio_array, sample_rate, has_speech))
            
            print(f"[WebSocket Server] Audio chunk added to queue. Queue size: {self.audio_queue.qsize()}")
            
        except Exception as e:
            print(f"Error handling audio chunk: {e}")
            import traceback
            traceback.print_exc()
    
    async def handle_start_capture(self, websocket):
        """Handle start capture request"""
        response = {
            'type': 'capture_status',
            'status': 'started',
            'timestamp': datetime.now().timestamp(),
            'message': 'Audio capture started successfully'
        }
        await websocket.send(json.dumps(response))
    
    async def handle_stop_capture(self, websocket):
        """Handle stop capture request"""
        response = {
            'type': 'capture_status',
            'status': 'stopped',
            'timestamp': datetime.now().timestamp(),
            'message': 'Audio capture stopped'
        }
        await websocket.send(json.dumps(response))
    
    async def handle_status_request(self, websocket):
        """Handle status request"""
        response = {
            'type': 'status',
            'status': 'processing',
            'queue_size': self.audio_queue.qsize(),
            'clients_connected': len(self.clients),
            'timestamp': datetime.now().timestamp()
        }
        await websocket.send(json.dumps(response))
    
    def start_audio_processing(self):
        """Start audio processing"""
        self.is_processing = True
        # Don't start a thread - the async loop will handle this
        print("[WebSocket Server] Audio processing started")
    
    async def audio_processing_loop(self):
        """Background loop for processing audio chunks"""
        audio_buffer = []
        last_process_time = time.time()
        
        print("[WebSocket Server] Audio processing loop started")
        
        while self.running:
            try:
                # Get audio chunk from queue with timeout
                try:
                    chunk_data = self.audio_queue.get_nowait()
                    audio_data, sample_rate, has_speech = chunk_data
                    
                    # Add to buffer
                    audio_buffer.append(audio_data)
                    
                    # Check if we should process the buffer
                    buffer_duration = len(audio_buffer) * (len(audio_data) / sample_rate)
                    should_process = (len(audio_buffer) >= 10 or 
                                   buffer_duration >= self.buffer_duration or
                                   (time.time() - last_process_time) >= 5.0)
                    
                    if should_process and audio_buffer:
                        # Process the buffer
                        combined_audio = np.concatenate(audio_buffer)
                        await self.process_audio_buffer(combined_audio, sample_rate)
                        
                        # Clear buffer and update time
                        audio_buffer = []
                        last_process_time = time.time()
                        
                except queue.Empty:
                    # No audio data available, continue
                    pass
                    
                # Small delay to prevent CPU spinning
                await asyncio.sleep(0.1)
                
            except Exception as e:
                print(f"[WebSocket Server] Error in audio processing loop: {e}")
                await asyncio.sleep(1.0)
    
    async def process_audio_buffer(self, audio_data, sample_rate):
        """Process audio buffer with WhisperX and send results back to clients"""
        
        try:
            # Convert audio data to the format expected by WhisperX
            audio_array = np.array(audio_data, dtype=np.float32)
            
            # Ensure audio is in the correct format for WhisperX - must be 1D
            if len(audio_array.shape) > 1:
                audio_array = audio_array.flatten()
            
            # Check if WhisperX node is available
            if self.whisperx_node is None:
                print("[WebSocket Server] WhisperX node not available")
                return
            
            # Process with WhisperX - force English language detection
            result = self.whisperx_node.transcribe_audio_optimized(
                audio_array, True, "en", 5, 5
            )
            
            if result and len(result) >= 3:
                transcription, language, confidence = result
                
                # Only broadcast if we have meaningful transcription (lower threshold for testing)
                if transcription and transcription.strip() and confidence >= 0.0:
                    # Broadcast to all connected clients
                    message = {
                        "type": "transcription",
                        "text": transcription.strip(),
                        "language": language,
                        "confidence": confidence,
                        "timestamp": datetime.now().isoformat()
                    }
                    await self.broadcast_message(json.dumps(message))
                    
                    print(f"[WebSocket Server] Transcribed: {transcription.strip()} (confidence: {confidence:.2f})")
                else:
                    print("[WebSocket Server] No meaningful transcription generated")
            else:
                print("[WebSocket Server] No transcription generated")
                
        except Exception as e:
            print(f"[WebSocket Server] Error processing audio: {e}")
            error_message = {
                "type": "error",
                "message": f"Transcription error: {str(e)}",
                "timestamp": datetime.now().isoformat()
            }
            await self.broadcast_message(json.dumps(error_message))
    
    def broadcast_result(self, result):
        """Broadcast result to all connected clients"""
        transcription, translation, language, confidence = result
        
        if transcription and confidence >= 0.0:  # Lower threshold for testing
            message = {
                'type': 'transcription',
                'text': transcription,
                'translation': translation,
                'language': language,
                'confidence': confidence,
                'timestamp': datetime.now().timestamp()
            }
            asyncio.create_task(self.broadcast_message(json.dumps(message)))
    
    async def broadcast_message(self, message):
        """Broadcast message to all connected clients"""
        if self.clients:
            # Ensure message is a string
            if isinstance(message, dict):
                message = json.dumps(message)
            
            await asyncio.gather(*[
                client.send(message) for client in self.clients
            ], return_exceptions=True)
    
    def broadcast_error(self, error_message):
        """Broadcast error message"""
        error_result = {
            'type': 'error',
            'message': error_message,
            'timestamp': datetime.now().timestamp()
        }
        asyncio.create_task(self.broadcast_message(json.dumps(error_result)))

class RealtimeTranscriptionDisplay:
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "title": ("STRING", {"default": "Real-time Transcription"}),
                "max_height": ("INT", {"default": 300, "min": 100, "max": 800}),
                "font_size": ("INT", {"default": 14, "min": 10, "max": 20}),
                "background_color": ("STRING", {"default": "#1a1a1a"}),
                "text_color": ("STRING", {"default": "#00FF00"}),
                "border_color": ("STRING", {"default": "#4CAF50"}),
                "max_entries": ("INT", {"default": 50, "min": 10, "max": 200})
            }
        }

    CATEGORY = "AIFSH_WhisperX"
    RETURN_TYPES = ()
    OUTPUT_NODE = True
    FUNCTION = "display_realtime_transcription"

    def __init__(self):
        self.transcriptions = []
        self.websocket = None
        self.is_connected = False

    def display_realtime_transcription(self, title, max_height, font_size, background_color, text_color, border_color, max_entries):
        """Display real-time transcription in a ComfyUI node"""
        
        # Start WebSocket server if not already running
        if not hasattr(self, 'websocket_server') or self.websocket_server is None:
            self.start_websocket_server()
        
        # Initialize WebSocket connection if not already done
        if not self.is_connected:
            self.initialize_websocket()
        
        # Create the display HTML
        html_content = self.create_display_html(title, max_height, font_size, background_color, text_color, border_color, max_entries)
        
        # Return the HTML content for ComfyUI to display
        return {"ui": {"transcription_display": html_content}}

    def start_websocket_server(self):
        """Connect to existing WebSocket server instead of creating a new one"""
        try:
            # Don't create a new server - just connect to the existing one
            print("[RealtimeTranscriptionDisplay] Connecting to existing WebSocket server on port 8189")
            self.websocket_server = None  # We don't need our own server
            
        except Exception as e:
            print(f"[RealtimeTranscriptionDisplay] Error connecting to WebSocket server: {e}")
            self.websocket_server = None

    def initialize_websocket(self):
        """Initialize WebSocket connection for real-time updates"""
        try:
            import asyncio
            import websockets
            import json
            
            # This would be handled by the JavaScript in the node
            self.is_connected = True
            print("[RealtimeTranscriptionDisplay] WebSocket connection initialized")
        except Exception as e:
            print(f"[RealtimeTranscriptionDisplay] Error initializing WebSocket: {e}")

    def create_display_html(self, title, max_height, font_size, background_color, text_color, border_color, max_entries):
        """Create the HTML content for the transcription display"""
        
        html = f"""
        <div id="realtime-transcription-node" style="
            width: 100%;
            max-height: {max_height}px;
            background-color: {background_color};
            border: 2px solid {border_color};
            border-radius: 8px;
            padding: 10px;
            font-family: 'Courier New', monospace;
            font-size: {font_size}px;
            color: {text_color};
            overflow-y: auto;
            position: relative;
        ">
            <div style="
                margin-bottom: 10px;
                border-bottom: 1px solid {border_color};
                padding-bottom: 5px;
                font-weight: bold;
                text-align: center;
            ">
                🎤 {title}
            </div>
            <div id="transcription-content" style="
                max-height: {max_height - 60}px;
                overflow-y: auto;
                padding: 5px;
            ">
                <div style="text-align: center; opacity: 0.7; font-style: italic;">
                    Waiting for transcription...
                </div>
            </div>
        </div>
        
        <script>
        // Initialize WebSocket connection for this node
        (function() {{
            const nodeId = '{id(self)}';
            const wsHost = window.location.hostname;
            const wsPort = '8190';
            
            console.log('[RealtimeTranscriptionDisplay] Initializing for node:', nodeId);
            
            // Connect to WebSocket
            const connectWebSocket = () => {{
                const wsUrl = `ws://${{wsHost}}:${{wsPort}}`;
                const ws = new WebSocket(wsUrl);
                
                ws.onopen = () => {{
                    console.log('[RealtimeTranscriptionDisplay] WebSocket connected');
                }};
                
                ws.onmessage = (event) => {{
                    try {{
                        const message = JSON.parse(event.data);
                        if (message.type === 'transcription') {{
                            addTranscription(message.text, message.language, message.confidence);
                        }}
                    }} catch (error) {{
                        console.error('[RealtimeTranscriptionDisplay] Error parsing message:', error);
                    }}
                }};
                
                ws.onclose = () => {{
                    console.log('[RealtimeTranscriptionDisplay] WebSocket disconnected');
                    setTimeout(connectWebSocket, 2000);
                }};
                
                ws.onerror = (error) => {{
                    console.error('[RealtimeTranscriptionDisplay] WebSocket error:', error);
                }};
            }};
            
            // Add transcription to display
            const addTranscription = (text, language, confidence) => {{
                const content = document.getElementById('transcription-content');
                if (!content) return;
                
                const timestamp = new Date().toLocaleTimeString();
                const entry = document.createElement('div');
                entry.style.cssText = `
                    margin-bottom: 8px;
                    padding: 6px;
                    border-left: 3px solid {border_color};
                    background: rgba(76, 175, 80, 0.1);
                    border-radius: 4px;
                `;
                
                entry.innerHTML = `
                    <div style="margin-bottom: 3px;">
                        <strong>${{timestamp}}</strong> - ${{text}}
                    </div>
                    <div style="font-size: 11px; opacity: 0.7;">
                        Language: ${{language}} | Confidence: ${{(confidence * 100).toFixed(1)}}%
                    </div>
                `;
                
                content.appendChild(entry);
                
                // Auto-scroll to bottom
                content.scrollTop = content.scrollHeight;
                
                // Remove old entries if too many
                const entries = content.children;
                if (entries.length > {max_entries}) {{
                    content.removeChild(entries[0]);
                }}
            }};
            
            // Start WebSocket connection
            connectWebSocket();
        }})();
        </script>
        """
        
        return html

# Node class mappings for ComfyUI
NODE_CLASS_MAPPINGS = {
    "RealtimeWhisperX": RealtimeWhisperX,
    "RealtimeSRTPreview": RealtimeSRTPreview,
    "PreviewSRTContent": PreviewSRTContent,
    "RealtimeTranscriptionDisplay": RealtimeTranscriptionDisplay,
}

NODE_DISPLAY_NAME_MAPPINGS = {
    "RealtimeWhisperX": "Realtime WhisperX",
    "RealtimeSRTPreview": "Realtime SRT Preview",
    "PreviewSRTContent": "Preview SRT Content",
    "RealtimeTranscriptionDisplay": "Realtime Transcription Display",
} 