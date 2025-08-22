"""
WhisperX Server Integration for ComfyUI
Patches ComfyUI's server to add WhisperX WebSocket functionality
"""

import logging
import sys
import os

# Add the current directory to Python path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from whisperx_websocket_handler import WhisperXWebSocketHandler
from comfyui_websocket_patch import ComfyUIWebSocketPatch

class WhisperXServerIntegration:
    """Integrates WhisperX WebSocket functionality with ComfyUI server"""
    
    def __init__(self):
        self.whisperx_handler = None
        self.websocket_patch = None
        self.server_instance = None
        
    def initialize(self, server_instance):
        """Initialize WhisperX integration with ComfyUI server"""
        try:
            self.server_instance = server_instance
            
            # Create WhisperX WebSocket handler
            self.whisperx_handler = WhisperXWebSocketHandler(self)
            
            # Create WebSocket patch
            self.websocket_patch = ComfyUIWebSocketPatch(self.whisperx_handler)
            
            # Patch the WebSocket handler
            self.websocket_patch.patch_websocket_handler(server_instance)
            
            logging.info("[WhisperX] Server integration initialized successfully")
            
        except Exception as e:
            logging.error(f"[WhisperX] Error initializing server integration: {e}")
    
    def get_whisperx_handler(self):
        """Get the WhisperX WebSocket handler"""
        return self.whisperx_handler

# Global instance
whisperx_integration = WhisperXServerIntegration()

def initialize_whisperx_integration(server_instance):
    """Initialize WhisperX integration - called by ComfyUI startup"""
    whisperx_integration.initialize(server_instance)

def get_whisperx_handler():
    """Get the WhisperX handler for nodes to use"""
    return whisperx_integration.get_whisperx_handler()
