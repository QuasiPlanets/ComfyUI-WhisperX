import os,sys
now_dir = os.path.dirname(os.path.abspath(__file__))
sys.path.append(now_dir)
WEB_DIRECTORY = "./js"
from .nodes import LoadAudioPath,WhisperX,PreViewSRT,SRTToString

# Import real-time components
try:
    from .realtime_nodes import RealtimeWhisperX, WhisperXWebSocketServer, RealtimeSRTPreview, PreviewSRTContent, RealtimeTranscriptionDisplay
    REALTIME_AVAILABLE = True
    print("[WhisperX] Real-time components loaded successfully")
except ImportError as e:
    print(f"[WhisperX] Real-time components not available: {e}")
    REALTIME_AVAILABLE = False

# Import simple live transcription
try:
    from .simple_live_transcription import SimpleLiveTranscription
    SIMPLE_LIVE_AVAILABLE = True
    print("[WhisperX] Simple live transcription loaded successfully")
except ImportError as e:
    print(f"[WhisperX] Simple live transcription not available: {e}")
    SIMPLE_LIVE_AVAILABLE = False

# Set the web directory, any .js file in that directory will be loaded by the frontend as a frontend extension
# WEB_DIRECTORY = "./somejs"

# A dictionary that contains all nodes you want to export with their names
# NOTE: names should be globally unique
NODE_CLASS_MAPPINGS = {
    "LoadAudioVideoPath": LoadAudioPath,
    "WhisperX": WhisperX,
    "PreViewSRT":PreViewSRT,
    "SRTToString":SRTToString,
}

# Add real-time nodes if available
if REALTIME_AVAILABLE:
    NODE_CLASS_MAPPINGS.update({
        "RealtimeWhisperX": RealtimeWhisperX,
        "RealtimeSRTPreview": RealtimeSRTPreview,
        "PreviewSRTContent": PreviewSRTContent,
        "RealtimeTranscriptionDisplay": RealtimeTranscriptionDisplay,
    })

# Add simple live transcription if available
if SIMPLE_LIVE_AVAILABLE:
    NODE_CLASS_MAPPINGS.update({
        "SimpleLiveTranscription": SimpleLiveTranscription,
    })

# A dictionary that contains the friendly/humanly readable titles for the nodes
NODE_DISPLAY_NAME_MAPPINGS = {
    "LoadAudioVideoPath": "LoadAudioVideoPath",
    "WhisperX": "WhisperX Node",
    "PreViewSRT":"PreView SRT",
    "SRTToString": "SRT to String",
}

# Add real-time display names if available
if REALTIME_AVAILABLE:
    NODE_DISPLAY_NAME_MAPPINGS.update({
        "RealtimeWhisperX": "Realtime WhisperX",
        "RealtimeSRTPreview": "Realtime SRT Preview",
        "PreviewSRTContent": "Preview SRT Content",
        "RealtimeTranscriptionDisplay": "Realtime Transcription Display",
    })

# Add simple live transcription display names if available
if SIMPLE_LIVE_AVAILABLE:
    NODE_DISPLAY_NAME_MAPPINGS.update({
        "SimpleLiveTranscription": "Simple Live Transcription",
    })

# Export everything needed for ComfyUI
__all__ = ["NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS", "WEB_DIRECTORY"]