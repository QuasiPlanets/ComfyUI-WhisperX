"""
ComfyUI-WhisperX Custom Node
Real-time audio transcription using WhisperX
"""

import os
import sys
import logging

# Add current directory to Python path
current_dir = os.path.dirname(os.path.abspath(__file__))
if current_dir not in sys.path:
    sys.path.insert(0, current_dir)

# Import WhisperX components
try:
    from whisperx_comfyui_integration import get_whisperx_integration
    print("[WhisperX] ComfyUI integration module loaded successfully")
except ImportError as e:
    print(f"[WhisperX] Warning: Could not import ComfyUI integration: {e}")

# WebSocket handler modified directly in server.py for WhisperX integration
print("[WhisperX] WebSocket handler modified directly in server.py")

# Import custom nodes
try:
    from simple_live_transcription import SimpleLiveTranscription
    print("[WhisperX] SimpleLiveTranscription node loaded successfully")
    
    # Create a global instance and register it immediately
    try:
        print("[WhisperX] Creating global WhisperX node instance...")
        integration = get_whisperx_integration()
        
        # Create a global instance
        global_whisperx_node = SimpleLiveTranscription()
        
        # Register it with the integration
        import uuid
        global_node_id = str(uuid.uuid4())
        integration.register_node(global_node_id, global_whisperx_node)
        print(f"[WhisperX] Global WhisperX node registered with ID: {global_node_id}")
        
    except Exception as e:
        print(f"[WhisperX] Error creating global node instance: {e}")
        import traceback
        traceback.print_exc()
        
except ImportError as e:
    print(f"[WhisperX] Error loading SimpleLiveTranscription node: {e}")

# Node class mapping
NODE_CLASS_MAPPINGS = {
    "SimpleLiveTranscription": SimpleLiveTranscription
}

# Node display names
NODE_DISPLAY_NAME_MAPPINGS = {
    "SimpleLiveTranscription": "Simple Live Transcription"
}

# Web extensions
WEB_DIRECTORY = "./js"

# Function to initialize WhisperX integration with ComfyUI server
def initialize_whisperx_with_server(server_instance):
    """Initialize WhisperX integration when ComfyUI server starts"""
    try:
        if 'initialize_whisperx_integration' in globals():
            initialize_whisperx_integration(server_instance)
            print("[WhisperX] Integration initialized with ComfyUI server")
        else:
            print("[WhisperX] Warning: Server integration not available")
    except Exception as e:
        print(f"[WhisperX] Error initializing with server: {e}")

print("[WhisperX] Custom node package loaded successfully")