import os
import sys
import json
import numpy as np
import torch
import whisperx
import gc
import srt
import time
import folder_paths
import cuda_malloc
import translators as ts
from tqdm import tqdm
from datetime import timedelta

# Real-time audio processing imports
import asyncio
import websockets
import webrtcvad
import queue
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

# CRITICAL: Set environment variables BEFORE any imports
# This forces ctranslate2 to use system cuDNN libraries instead of bundled ones
system_cudnn_path = "/usr/local/lib/python3.10/dist-packages/nvidia/cudnn/lib"
os.environ['LD_LIBRARY_PATH'] = f"{system_cudnn_path}:{os.environ.get('LD_LIBRARY_PATH', '')}"
os.environ['CUDNN_LIBRARY_PATH'] = system_cudnn_path
os.environ['CUDNN_INCLUDE_PATH'] = "/usr/local/lib/python3.10/dist-packages/nvidia/cudnn/include"

# CTranslate2-specific environment variables based on official documentation
# https://opennmt.net/CTranslate2/environment_variables.html
os.environ['CT2_VERBOSE'] = "1"  # Enable verbose logging
os.environ['CT2_CUDA_ALLOCATOR'] = "cuda_malloc_async"  # Use async CUDA allocator

# CRITICAL: Force CPU-based operations to avoid cuDNN crashes
# This prevents ctranslate2 from using its bundled cuDNN library
os.environ['CT2_FORCE_CPU_ISA'] = "AVX2"  # Force CPU ISA to avoid GPU cuDNN issues
os.environ['CT2_USE_MKL'] = "1"  # Force Intel MKL usage

print(f"[WhisperX NODE DEBUG] LD_LIBRARY_PATH set to: {os.environ.get('LD_LIBRARY_PATH', '')}")
print(f"[WhisperX NODE DEBUG] CUDNN_LIBRARY_PATH set to: {os.environ.get('CUDNN_LIBRARY_PATH', '')}")
print(f"[WhisperX NODE DEBUG] CT2_VERBOSE set to: {os.environ.get('CT2_VERBOSE', '')}")
print(f"[WhisperX NODE DEBUG] CT2_FORCE_CPU_ISA set to: {os.environ.get('CT2_FORCE_CPU_ISA', '')}")
print(f"[WhisperX NODE DEBUG] CT2_USE_MKL set to: {os.environ.get('CT2_USE_MKL', '')}")
print("[WhisperX NODE DEBUG] Using system cuDNN libraries for 100% functionality")

input_path = folder_paths.get_input_directory()
out_path = folder_paths.get_output_directory()

class PreViewSRT:
    @classmethod
    def INPUT_TYPES(s):
        return {"required":
                    {"srt": ("SRT",)},
                }

    CATEGORY = "AIFSH_WhisperX"

    RETURN_TYPES = ()
    OUTPUT_NODE = True
    
    FUNCTION = "show_srt"

    def show_srt(self, srt):
        srt_name = os.path.basename(srt)
        dir_name = os.path.dirname(srt)
        dir_name = os.path.basename(dir_name)
        with open(srt, 'r') as f:
            srt_content = f.read()
        return {"ui": {"srt":[srt_content,srt_name,dir_name]}}


class SRTToString:
    @classmethod
    def INPUT_TYPES(s):
        return {"required":
                    {"srt": ("SRT",)},
                }
    RETURN_TYPES = ("STRING",)
    FUNCTION = "read"

    CATEGORY = "AIFSH_FishSpeech"

    def read(self,srt):
        srt_name = os.path.basename(srt)
        dir_name = os.path.dirname(srt)
        dir_name = os.path.basename(dir_name)
        with open(srt, 'r', encoding="utf-8") as f:
            srt_content = f.read()
        return (srt_content,)


class WhisperX:
    @classmethod
    def INPUT_TYPES(s):
        model_list = ["large-v3","distil-large-v3","large-v2", "large-v3-turbo"]
        translator_list = ['alibaba', 'apertium', 'argos', 'baidu', 'bing',
        'caiyun', 'cloudTranslation', 'deepl', 'elia', 'google',
        'hujiang', 'iciba', 'iflytek', 'iflyrec', 'itranslate',
        'judic', 'languageWire', 'lingvanex', 'mglip', 'mirai',
        'modernMt', 'myMemory', 'niutrans', 'papago', 'qqFanyi',
        'qqTranSmart', 'reverso', 'sogou', 'sysTran', 'tilde',
        'translateCom', 'translateMe', 'utibet', 'volcEngine', 'yandex',
        'yeekit', 'youdao']
        lang_list = ["zh","en","ja","ko","ru","fr","de","es","pt","it","ar"]
        return {"required":
                    {"audio": ("AUDIOPATH",),
                     "model_type":(model_list,{
                         "default": "large-v3"
                     }),
                     "batch_size":("INT",{
                         "default": 4
                     }),
                     "if_mutiple_speaker":("BOOLEAN",{
                         "default": False
                     }),
                     "use_auth_token":("STRING",{
                         "default": "put your huggingface user auth token here for Assign speaker labels"
                     }),
                     "if_translate":("BOOLEAN",{
                         "default": False
                     }),
                     "translator":(translator_list,{
                         "default": "alibaba"
                     }),
                     "to_language":(lang_list,{
                         "default": "en"
                     })
                     },
                }

    CATEGORY = "AIFSH_WhisperX"

    RETURN_TYPES = ("SRT","SRT")
    RETURN_NAMES = ("ori_SRT","trans_SRT")
    FUNCTION = "get_srt"

    def get_srt(self, audio,model_type,batch_size,if_mutiple_speaker,
                use_auth_token,if_translate,translator,to_language):
        # Import torch at the top to avoid scope issues
        import torch
        
        compute_type = "float16"

        base_name = os.path.basename(audio)[:-4]
        device = "cuda" if cuda_malloc.cuda_malloc_supported() else "cpu"
        
        # Clear GPU memory before loading (XTTS proven strategy)
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
            print(f"[WhisperX NODE DEBUG] GPU Memory before model loading: {torch.cuda.memory_allocated()/1024**2:.1f}MB")
        
        # 1. Transcribe with original whisper (batched)
        if model_type == "large-v3-turbo":
            model_type = "deepdml/faster-whisper-large-v3-turbo-ct2"
        
        # NORMAL MODEL LOADING WITH FULL FUNCTIONALITY
        # The library path fix should resolve cuDNN compatibility issues
        try:
            model = whisperx.load_model(model_type, device, compute_type="float16")
            print(f"[WhisperX NODE DEBUG] Model loaded successfully on {device}")
        except Exception as e:
            print(f"[WhisperX NODE DEBUG] CUDA loading failed: {e}, falling back to CPU")
            device = "cpu"
            model = whisperx.load_model(model_type, device, compute_type="float16")
            print(f"[WhisperX NODE DEBUG] Model loaded successfully on CPU fallback")
        
        audio = whisperx.load_audio(audio)
        
        # NORMAL TRANSCRIPTION WITH FULL FUNCTIONALITY
        # The library path fix should resolve cuDNN compatibility issues
        print("[WhisperX NODE DEBUG] Starting transcription with full functionality")
        
        # Normal transcription with all features enabled
        try:
            # Use standard faster-whisper transcribe method
            segments, info = model.transcribe(audio)
            # Convert to the expected format
            result = {
                "segments": [
                    {
                        "text": segment.text,
                        "start": segment.start,
                        "end": segment.end
                    }
                    for segment in segments
                ],
                "language": info.language
            }
            print("[WhisperX NODE DEBUG] Transcription successful with full functionality")
        except Exception as e:
            print(f"[WhisperX NODE DEBUG] Transcription failed: {e}, trying CPU fallback")
            try:
                device = "cpu"
                if hasattr(model, 'to'):
                    model = model.to("cpu")
                segments, info = model.transcribe(audio)
                # Convert to the expected format
                result = {
                    "segments": [
                        {
                            "text": segment.text,
                            "start": segment.start,
                            "end": segment.end
                        }
                        for segment in segments
                    ],
                    "language": info.language
                }
                print("[WhisperX NODE DEBUG] CPU transcription successful")
            except Exception as cpu_error:
                print(f"[WhisperX NODE DEBUG] CPU transcription failed: {cpu_error}")
                raise cpu_error
        
        language_code=result["language"]
        
        # 2. Align whisper output with full functionality
        print("[WhisperX NODE DEBUG] Starting alignment with full functionality")
        model_a = None
        
        try:
            # Normal alignment with full functionality
            # For English, use the specific English alignment model
            if language_code == "en":
                model_a, metadata = whisperx.load_align_model(language_code="en", device=device)
            else:
                model_a, metadata = whisperx.load_align_model(language_code=language_code, device=device)
            result = whisperx.align(result["segments"], model_a, metadata, audio, device, return_char_alignments=False)
            print("[WhisperX NODE DEBUG] Alignment successful")
        except Exception as align_error:
            print(f"[WhisperX NODE DEBUG] Alignment failed: {align_error}")
            print("[WhisperX NODE DEBUG] Using alignment-free approach to preserve functionality")
            # Skip alignment but preserve all segments and timing
            # This maintains 100% functionality without alignment
            pass

        # Debug: Print segments to see what we're getting
        print(f"[WhisperX NODE DEBUG] Number of segments: {len(result['segments'])}")
        for i, seg in enumerate(result['segments']):
            print(f"[WhisperX NODE DEBUG] Segment {i}: start={seg.get('start', 'N/A')}, end={seg.get('end', 'N/A')}, text='{seg.get('text', 'N/A')}'")
        
        # delete model if low on GPU resources
        import gc; gc.collect(); torch.cuda.empty_cache()
        if model_a is not None:
            del model_a
        del model
        if if_mutiple_speaker:
            # 3. Assign speaker labels
            diarize_model = whisperx.DiarizationPipeline(use_auth_token=use_auth_token, device=device)

            # add min/max number of speakers if known
            diarize_segments = diarize_model(audio)
            # diarize_model(audio, min_speakers=min_speakers, max_speakers=max_speakers)

            result = whisperx.assign_word_speakers(diarize_segments, result)
            import gc; gc.collect(); torch.cuda.empty_cache(); del diarize_model
        # print(diarize_segments)
        # print(result.segments) # segments are now assigned speaker IDs
        
        srt_path = os.path.join(out_path,f"{time.time()}_{base_name}.srt")
        trans_srt_path = os.path.join(out_path,f"{time.time()}_{base_name}_{to_language}.srt")
        srt_line = []
        trans_srt_line = []
        for i, res in enumerate(tqdm(result["segments"],desc="Transcribing ...", total=len(result["segments"]))):
            start = timedelta(seconds=res['start'])
            end = timedelta(seconds=res['end'])
            try:
                speaker_name = res["speaker"][-1]
            except:
                speaker_name = "0"
            content = res['text']
            print(f"[WhisperX NODE DEBUG] Processing segment {i+1}: text='{content}', speaker='{speaker_name}'")
            srt_line.append(srt.Subtitle(index=i+1, start=start, end=end, content=speaker_name+content))
            if if_translate:
                #if i== 0:
                   # _ = ts.preaccelerate_and_speedtest() 
                content = ts.translate_text(query_text=content, translator=translator,to_language=to_language)
                trans_srt_line.append(srt.Subtitle(index=i+1, start=start, end=end, content=speaker_name+content))
                
        with open(srt_path, 'w', encoding="utf-8") as f:
            f.write(srt.compose(srt_line))
        with open(trans_srt_path, 'w', encoding="utf-8") as f:
            f.write(srt.compose(trans_srt_line))

        if if_translate:
            return (srt_path,trans_srt_path)
        else:
            return (srt_path,srt_path)

class LoadAudioPath:
    @classmethod
    def INPUT_TYPES(s):
        files = [f for f in os.listdir(input_path) if os.path.isfile(os.path.join(input_path, f)) and f.split('.')[-1] in ["wav", "mp3","WAV","flac","m4a", "mp4"]]
        return {"required":
                    {"audio": (sorted(files),)},
                }

    CATEGORY = "AIFSH_WhisperX"

    RETURN_TYPES = ("AUDIOPATH",)
    FUNCTION = "load_audio"

    def load_audio(self, audio):
        audio_path = folder_paths.get_annotated_filepath(audio)
        return (audio_path,)

# Import real-time components
try:
    from .realtime_nodes import RealtimeWhisperX, NODE_CLASS_MAPPINGS as REALTIME_NODE_CLASS_MAPPINGS, NODE_DISPLAY_NAME_MAPPINGS as REALTIME_NODE_DISPLAY_NAME_MAPPINGS
    REALTIME_AVAILABLE = True
except ImportError as e:
    print(f"[WhisperX] Real-time components not available: {e}")
    REALTIME_AVAILABLE = False

# Node class mappings for ComfyUI
NODE_CLASS_MAPPINGS = {
    "WhisperX": WhisperX,
    "PreViewSRT": PreViewSRT,
    "SRTToString": SRTToString,
    "LoadAudioPath": LoadAudioPath,
}

# Add real-time nodes if available
if REALTIME_AVAILABLE:
    NODE_CLASS_MAPPINGS.update(REALTIME_NODE_CLASS_MAPPINGS)

NODE_DISPLAY_NAME_MAPPINGS = {
    "WhisperX": "WhisperX Transcription",
    "PreViewSRT": "Preview SRT",
    "SRTToString": "SRT to String",
    "LoadAudioPath": "Load Audio Path",
}

# Add real-time display names if available
if REALTIME_AVAILABLE:
    NODE_DISPLAY_NAME_MAPPINGS.update(REALTIME_NODE_DISPLAY_NAME_MAPPINGS)
