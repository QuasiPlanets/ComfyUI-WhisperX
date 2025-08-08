# WhisperX Custom Node - Complete Guide

**Project**: ComfyUI-WhisperX Custom Node  
**Version**: 1.3.0 - Production Ready  
**Date**: August 7, 2025  
**Status**: ✅ FULLY OPERATIONAL  

---

## 🎯 **Project Overview**

ComfyUI-WhisperX is a custom node for ComfyUI that provides high-quality audio transcription using the WhisperX model. This node offers complete audio-to-text conversion with language detection, alignment, and speaker diarization capabilities.

### **Key Features**
- ✅ **🎤 Audio Transcription**: Convert audio files to text with high accuracy
- ✅ **🌍 Language Detection**: Automatic language detection with confidence scoring
- ✅ **⏱️ Timestamp Alignment**: Precise word-level timestamp alignment
- ✅ **👥 Speaker Diarization**: Identify and label different speakers
- ✅ **🔄 Multi-language Support**: Support for multiple languages and translation
- ✅ **⚡ GPU Acceleration**: CUDA support with CPU fallback
- ✅ **🎯 High Quality**: Based on WhisperX with enhanced alignment

---

## 📋 **Requirements**

### **System Requirements**
- **OS**: Linux (Ubuntu 20.04+ recommended)
- **GPU**: NVIDIA GPU with CUDA support (RTX 4070+ recommended)
- **RAM**: 8GB+ system RAM
- **VRAM**: 4GB+ GPU memory

### **Software Requirements**
- **Python**: 3.10+
- **PyTorch**: 2.7.1+ with CUDA support
- **CUDA**: 11.8+
- **cuDNN**: 8.9+
- **ComfyUI**: Latest version

### **Dependencies**
```bash
# Core dependencies
faster-whisper>=0.10.0
whisperx>=3.0.0
torch>=2.7.1
numpy>=1.21.0

# Audio processing
librosa>=0.10.0
soundfile>=0.12.0

# Speaker diarization
pyannote.audio>=3.0.0
```

---

## 🚀 **Installation**

### **1. Clone the Repository**
```bash
cd custom_nodes
git clone https://github.com/your-repo/ComfyUI-WhisperX.git
```

### **2. Install Dependencies**
```bash
cd ComfyUI-WhisperX
pip install -r requirements.txt
```

### **3. Download Models**
The node will automatically download required models on first use:
- **Whisper Model**: `faster-whisper-large-v3` (Systran)
- **Alignment Models**: Language-specific alignment models
- **VAD Model**: Voice Activity Detection model

### **4. Environment Setup**
Set required environment variables for cuDNN compatibility:

```bash
# Add to your shell profile (.bashrc, .zshrc, etc.)
export LD_LIBRARY_PATH="/usr/local/lib/python3.10/dist-packages/nvidia/cudnn/lib:/usr/local/nvidia/lib:/usr/local/nvidia/lib64:$LD_LIBRARY_PATH"
export CUDNN_LIBRARY_PATH="/usr/local/lib/python3.10/dist-packages/nvidia/cudnn/lib"
export CUDNN_INCLUDE_PATH="/usr/local/lib/python3.10/dist-packages/nvidia/cudnn/include"

# CTranslate2 optimization
export CT2_VERBOSE=1
export CT2_CUDA_ALLOCATOR=cuda_malloc_async
export CT2_FORCE_CPU_ISA=AVX2
export CT2_USE_MKL=1
```

### **5. Create Symbolic Links**
```bash
# Create symbolic links for cuDNN compatibility
cd /home/vscode/.local/lib/python3.10/site-packages/ctranslate2.libs/
ln -sf /usr/local/lib/python3.10/dist-packages/nvidia/cudnn/lib/libcudnn.so.9 libcudnn-74a4c495.so.9.1.0
ln -sf /usr/local/lib/python3.10/dist-packages/nvidia/cudnn/lib/libcudnn_cnn.so.9 libcudnn_cnn.so.9.1.0
ln -sf /usr/local/lib/python3.10/dist-packages/nvidia/cudnn/lib/libcudnn_ops.so.9 libcudnn_ops.so.9.1.0
ln -sf /usr/local/lib/python3.10/dist-packages/nvidia/cudnn/lib/libcudnn_adv.so.9 libcudnn_adv.so.9.1.0
ln -sf /usr/local/lib/python3.10/dist-packages/nvidia/cudnn/lib/libcudnn_graph.so.9 libcudnn_graph.so.9.1.0
ln -sf /usr/local/lib/python3.10/dist-packages/nvidia/cudnn/lib/libcudnn_heuristic.so.9 libcudnn_heuristic.so.9.1.0
ln -sf /usr/local/lib/python3.10/dist-packages/nvidia/cudnn/lib/libcudnn_engines_precompiled.so.9 libcudnn_engines_precompiled.so.9.1.0
ln -sf /usr/local/lib/python3.10/dist-packages/nvidia/cudnn/lib/libcudnn_engines_runtime_compiled.so.9 libcudnn_engines_runtime_compiled.so.9.1.0
```

---

## 🎮 **Usage**

### **Node Types**

#### **1. WhisperX Node**
Main transcription node that processes audio files.

**Inputs:**
- `audio`: Audio file path (AUDIOPATH)
- `model_type`: Whisper model type (large-v3, distil-large-v3, large-v2, large-v3-turbo)
- `batch_size`: Processing batch size (default: 4)
- `if_mutiple_speaker`: Enable speaker diarization (default: False)
- `use_auth_token`: HuggingFace auth token for speaker labels
- `if_translate`: Enable translation (default: False)
- `translator`: Translation service (alibaba, google, deepl, etc.)
- `to_language`: Target language for translation

**Outputs:**
- `ori_SRT`: Original transcription SRT file
- `trans_SRT`: Translated transcription SRT file

#### **2. LoadAudioVideoPath Node**
Loads audio files from the input directory.

**Inputs:**
- `audio`: Audio file selection from available files

**Outputs:**
- `AUDIOPATH`: Audio file path for processing

#### **3. PreViewSRT Node**
Displays SRT content in the ComfyUI interface.

**Inputs:**
- `srt`: SRT file to display

**Outputs:**
- None (display only)

### **Example Workflow**

1. **Load Audio**: Use `LoadAudioVideoPath` to select an audio file
2. **Transcribe**: Connect to `WhisperX` node for transcription
3. **View Results**: Use `PreViewSRT` to view the transcription
4. **Save Output**: SRT files are automatically saved to the output directory

### **Supported Audio Formats**
- **WAV**: Uncompressed audio
- **MP3**: Compressed audio
- **FLAC**: Lossless compression
- **M4A**: AAC compression
- **MP4**: Video files with audio

---

## ⚙️ **Configuration**

### **Model Types**
- **large-v3**: Highest quality, slower processing
- **distil-large-v3**: Good quality, faster processing
- **large-v2**: Legacy model, good compatibility
- **large-v3-turbo**: Fastest processing, good quality

### **Translation Services**
- **alibaba**: Alibaba Cloud Translation
- **google**: Google Translate
- **deepl**: DeepL Translation
- **bing**: Microsoft Translator
- **baidu**: Baidu Translation
- And many more...

### **Performance Tuning**
```python
# GPU Memory Management
if torch.cuda.is_available():
    torch.cuda.empty_cache()

# Batch Size Optimization
batch_size = 4  # Adjust based on GPU memory

# Compute Type Selection
compute_type = "float16"  # CUDA
compute_type = "int8"     # CPU fallback
```

---

## 🔧 **Troubleshooting**

### **Common Issues**

#### **1. cuDNN Library Errors**
**Symptoms**: `Aborted (core dumped)` or `ImportError: libcudnn`
**Solution**: Verify symbolic links and environment variables
```bash
# Check symbolic links
ls -la /home/vscode/.local/lib/python3.10/site-packages/ctranslate2.libs/

# Verify environment variables
echo $LD_LIBRARY_PATH
echo $CUDNN_LIBRARY_PATH
```

#### **2. Model Loading Failures**
**Symptoms**: `CUDA failed with error out of memory`
**Solution**: Use CPU fallback or reduce batch size
```python
# Force CPU fallback
device = "cpu"
compute_type = "int8"
```

#### **3. Alignment Errors**
**Symptoms**: `No default align-model for language`
**Solution**: Ensure English alignment model is specified
```python
if language_code == "en":
    model_a, metadata = whisperx.load_align_model(language_code="en", device=device)
```

#### **4. Empty Transcription Output**
**Symptoms**: Timestamps with "0" instead of actual text
**Solution**: Use standard faster-whisper approach (already implemented)

### **Debug Information**
The node provides comprehensive debug output:
```
[WhisperX DEBUG] Model loaded successfully on cuda
[WhisperX DEBUG] Detected language: ('<|en|>', 0.9990234375)
[WhisperX DEBUG] Transcription successful with full functionality
[WhisperX DEBUG] Alignment successful
```

### **Performance Monitoring**
```python
# GPU Memory Usage
if torch.cuda.is_available():
    print(f"GPU Memory: {torch.cuda.memory_allocated()/1024**3:.1f}GB")

# Processing Time
import time
start_time = time.time()
# ... processing ...
print(f"Processing time: {time.time() - start_time:.2f}s")
```

---

## 📊 **Performance Benchmarks**

### **Test Results**
- **Audio Duration**: 3.11 seconds
- **Processing Time**: 4.18 seconds
- **Language Detection**: 100% confidence
- **Text Quality**: Complete sentence with proper timestamps
- **Memory Usage**: ~2.9GB GPU memory

### **Example Output**
```
Segment 0: start=0.121, end=2.82, text=' Once when I was six years old, I saw a magnificent picture.'
```

---

## 🔄 **Updates and Maintenance**

### **Version History**
- **v1.0.0**: Initial release with basic transcription
- **v1.1.0**: Added alignment and diarization
- **v1.2.0**: Fixed cuDNN compatibility issues
- **v1.3.0**: Removed custom pipeline, used standard faster-whisper

### **Regular Maintenance**
1. **Update Dependencies**: Keep faster-whisper and related packages updated
2. **Model Updates**: Check for new Whisper model versions
3. **Compatibility**: Test with new ComfyUI versions
4. **Performance**: Monitor and optimize based on usage patterns

---

## 🤝 **Contributing**

### **Development Guidelines**
1. **Follow ComfyUI Best Practices**: Use standard patterns and conventions
2. **Test Thoroughly**: Ensure all features work before committing
3. **Document Changes**: Update documentation for any modifications
4. **Error Handling**: Implement proper error handling and fallbacks

### **Reporting Issues**
When reporting issues, please include:
- **ComfyUI Version**: Current ComfyUI version
- **Python Version**: Python version being used
- **GPU Information**: GPU model and CUDA version
- **Error Logs**: Complete error messages and stack traces
- **Reproduction Steps**: Steps to reproduce the issue

---

## 📄 **License**

This project is licensed under the MIT License - see the LICENSE file for details.

## 🙏 **Acknowledgments**

- **OpenAI**: Original Whisper model
- **Systran**: faster-whisper implementation
- **WhisperX**: Enhanced alignment and diarization
- **ComfyUI Community**: Framework and support

---

**Last Updated**: August 7, 2025  
**Version**: 1.3.0  
**Status**: ✅ PRODUCTION READY 