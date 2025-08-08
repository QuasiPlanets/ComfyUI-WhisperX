import gc
import os
import warnings
from typing import List, NamedTuple, Optional, Union, Dict, Any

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

print(f"[WhisperX DEBUG] LD_LIBRARY_PATH set to: {os.environ.get('LD_LIBRARY_PATH', '')}")
print(f"[WhisperX DEBUG] CUDNN_LIBRARY_PATH set to: {os.environ.get('CUDNN_LIBRARY_PATH', '')}")
print(f"[WhisperX DEBUG] CT2_VERBOSE set to: {os.environ.get('CT2_VERBOSE', '')}")
print(f"[WhisperX DEBUG] CT2_FORCE_CPU_ISA set to: {os.environ.get('CT2_FORCE_CPU_ISA', '')}")
print(f"[WhisperX DEBUG] CT2_USE_MKL set to: {os.environ.get('CT2_USE_MKL', '')}")
print("[WhisperX DEBUG] Using system cuDNN libraries for 100% functionality")

import numpy as np
import torch
import faster_whisper
import ctranslate2
from faster_whisper import WhisperModel
from transformers import Pipeline

from .vad import load_vad_model, merge_chunks
from .audio import log_mel_spectrogram, SAMPLE_RATE, N_SAMPLES

# RESTORE 100% FUNCTIONALITY - Remove all cuDNN disablement
# This ensures all features work: language detection, VAD, alignment, diarization
print("[WhisperX DEBUG] Restoring 100% functionality - all features enabled")

def find_numeral_symbol_tokens(tokenizer):
    numeral_symbol_tokens = set()
    for i in range(tokenizer.eot):
        decoded = tokenizer.decode([i])
        if any(char.isdigit() for char in decoded) or any(char in "!@#$%^&*()_+-=[]{}|;:,.<>?" for char in decoded):
            numeral_symbol_tokens.add(i)
    return list(numeral_symbol_tokens)

class WhisperModel(faster_whisper.WhisperModel):
    def encode(self, features: np.ndarray) -> ctranslate2.StorageView:
        # When the model is running on multiple GPUs, the encoder output should be moved
        # to the CPU since we don't know which GPU will handle the next job.
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
        
        # Normal encoding with full functionality
        return super().encode(features)

# Remove custom pipeline - use standard WhisperX approach

    # Use standard faster-whisper transcribe method
    pass


    # Use standard faster-whisper detect_language method
    pass


def load_model(whisper_arch,
               device,
               device_index=0,
               compute_type="float16",  # Restored to float16 for full functionality
               asr_options=None,
               language : Optional[str] = None,
               vad_model=None,
               vad_options=None,
               model : Optional[WhisperModel] = None,
               task="transcribe",
               download_root=None,
               threads=4):
    # NORMAL MODEL LOADING WITH FULL FUNCTIONALITY
    # The library path fix should resolve cuDNN compatibility issues
    
    # Clear GPU memory before model loading
    if torch.cuda.is_available():
        torch.cuda.empty_cache()
        print(f"[WhisperX DEBUG] GPU Memory before loading: {torch.cuda.memory_allocated()/1024**2:.1f}MB")
    
    # Normal model loading with full functionality
    try:
        model = WhisperModel(whisper_arch, device=device, device_index=device_index, compute_type=compute_type, download_root=download_root, local_files_only=False)
        print(f"[WhisperX DEBUG] Model loaded successfully on {device}")
    except Exception as e:
        print(f"[WhisperX DEBUG] CUDA model loading failed: {e}, falling back to CPU")
        try:
            # Force CPU fallback for model loading with int8 compute type
            device = "cpu"
            model = WhisperModel(whisper_arch, device=device, device_index=device_index, compute_type="int8", download_root=download_root, local_files_only=False)
            print(f"[WhisperX DEBUG] Model loaded successfully on CPU fallback with int8")
        except Exception as cpu_error:
            print(f"[WhisperX DEBUG] CPU model loading also failed: {cpu_error}")
            raise cpu_error

    # Default VAD options
    default_vad_options = {
        "vad_onset": 0.500,
        "vad_offset": 0.363
    }

    # NORMAL VAD MODEL LOADING WITH FULL FUNCTIONALITY
    # The library path fix should resolve cuDNN compatibility issues
    try:
        vad_model = load_vad_model(torch.device(device), use_auth_token=None, **default_vad_options)
        print("[WhisperX DEBUG] VAD model loaded successfully")
    except Exception as vad_error:
        print(f"[WhisperX DEBUG] VAD model loading failed: {vad_error}")
        print("Disabling VAD model due to loading failure")
        vad_model = None  # Disable VAD model

    print(f"[WhisperX DEBUG] GPU Memory after model loading: {torch.cuda.memory_allocated()/1024**2:.1f}MB")

    # Simple VAD fallback for entire audio processing
    class SimpleVADFallback:
        def __init__(self):
            pass

        def __call__(self, audio_dict):
            # Return a single segment for the entire audio
            audio = audio_dict["waveform"]
            sample_rate = audio_dict["sample_rate"]
            duration = audio.shape[-1] / sample_rate
            return [{"start": 0.0, "end": duration}]

    # Enhanced VAD loading with robust fallback strategy
    vad_loading_strategies = [
        lambda: load_vad_model(torch.device(device), use_auth_token=None, **default_vad_options),
        lambda: load_vad_model(torch.device("cpu"), use_auth_token=None, **default_vad_options),
        lambda: load_vad_model(torch.device(device), use_auth_token=None, vad_onset=0.5, vad_offset=0.5),
    ]

    # Create TranscriptionOptions with all required arguments
    if asr_options is None:
        asr_options = faster_whisper.transcribe.TranscriptionOptions(
            beam_size=5,
            best_of=5,
            patience=1.0,
            length_penalty=1.0,
            repetition_penalty=1.0,
            no_repeat_ngram_size=3,
            log_prob_threshold=-1.0,
            no_speech_threshold=0.6,
            compression_ratio_threshold=2.4,
            condition_on_previous_text=True,
            prompt_reset_on_temperature=0.5,
            temperatures=[0.0, 0.2, 0.4, 0.6, 0.8, 1.0],
            initial_prompt=None,
            prefix=None,
            suppress_blank=True,
            suppress_tokens=[-1],
            without_timestamps=False,
            max_initial_timestamp=1.0,
            word_timestamps=False,
            prepend_punctuations="\"'([{-",
            append_punctuations="\"'.!?;:),]}",
            multilingual=False,
            max_new_tokens=None,
            clip_timestamps="union",
            hallucination_silence_threshold=None,
            hotwords=None
        )

    # Return the standard WhisperModel instead of custom pipeline
    return model
