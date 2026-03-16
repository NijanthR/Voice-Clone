# ==========================================
# LOCAL VOICE CLONING - XTTS v2
# Python 3.10+ (Supported via coqui-tts fork)
# ==========================================

import sys
import os
import shutil
from importlib import import_module
import librosa
import numpy as np
import soundfile as sf
import torch
import torchaudio
from scipy.signal import butter, filtfilt

# Add Shared FFmpeg to PATH and DLL search path (Critical for torchcodec)
ffmpeg_shared_path = r"C:\Users\srini\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg.Shared_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-8.0.1-full_build-shared\bin"
if os.path.exists(ffmpeg_shared_path):
    if ffmpeg_shared_path not in os.environ["PATH"]:
        # Prepend to ensure it's found first
        os.environ["PATH"] = ffmpeg_shared_path + os.pathsep + os.environ["PATH"]
        print(f"Added Shared FFmpeg to PATH: {ffmpeg_shared_path}")
    
    try:
        # Necessary for Python 3.8+ on Windows to find DLLs
        os.add_dll_directory(ffmpeg_shared_path)
        print(f"Added Shared FFmpeg to DLL search path.")
    except Exception as e:
        print(f"Could not add DLL directory: {e}")

# Fallback: Add Static FFmpeg to PATH if Shared is missing
ffmpeg_static_path = r"C:\Users\srini\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-8.0.1-full_build\bin"
if os.path.exists(ffmpeg_static_path) and ffmpeg_static_path not in os.environ["PATH"]:
    os.environ["PATH"] += os.pathsep + ffmpeg_static_path
    print(f"Added Static FFmpeg to PATH: {ffmpeg_static_path}")

print("Starting clone.py...", flush=True)

# Fast mode favors lower latency over absolute style fidelity.
FAST_MODE = True


def _butter_bandpass(audio: np.ndarray, sr: int, low_hz: float = 70.0, high_hz: float = 7600.0) -> np.ndarray:
    nyq = 0.5 * sr
    low = max(10.0, low_hz) / nyq
    high = min(high_hz, nyq - 100.0) / nyq
    if not (0.0 < low < high < 1.0):
        return audio
    b, a = butter(4, [low, high], btype="band")
    return filtfilt(b, a, audio)


def _spectral_gate(audio: np.ndarray, sr: int) -> np.ndarray:
    n_fft = 1024
    hop = 256
    stft = librosa.stft(audio, n_fft=n_fft, hop_length=hop)
    mag, phase = np.abs(stft), np.angle(stft)

    frame_rms = np.sqrt(np.mean(mag**2, axis=0) + 1e-9)
    noise_frames = frame_rms <= np.percentile(frame_rms, 20)
    if not np.any(noise_frames):
        return audio

    noise_profile = np.median(mag[:, noise_frames], axis=1, keepdims=True)
    cleaned_mag = np.maximum(mag - (1.35 * noise_profile), 0.0)
    cleaned = librosa.istft(cleaned_mag * np.exp(1j * phase), hop_length=hop, length=len(audio))
    return cleaned.astype(np.float32)


def clean_reference_audio(input_path: str, aggressive: bool = False) -> str:
    audio, sr = librosa.load(input_path, sr=24000, mono=True)
    if audio.size == 0:
        raise ValueError("Reference audio is empty.")

    audio = _butter_bandpass(audio, sr)
    if aggressive:
        audio = _spectral_gate(audio, sr)

    if not FAST_MODE:
        intervals = librosa.effects.split(audio, top_db=24, frame_length=2048, hop_length=256)
        if len(intervals) > 0:
            chunks = [audio[s:e] for s, e in intervals if (e - s) >= int(0.15 * sr)]
            if chunks:
                audio = np.concatenate(chunks)

    peak = np.max(np.abs(audio)) + 1e-9
    audio = 0.96 * (audio / peak)

    cleaned_path = os.path.join(os.path.dirname(input_path) or ".", "cleaned_reference.wav")
    sf.write(cleaned_path, audio, sr, subtype="PCM_16")
    return cleaned_path


def patch_transformers_compat() -> None:
    """Backfill symbols removed in newer transformers that Coqui TTS still imports."""
    try:
        import_utils = import_module("transformers.utils.import_utils")
    except Exception:
        return

    if not hasattr(import_utils, "is_torch_greater_or_equal"):
        def is_torch_greater_or_equal(version: str) -> bool:
            if not hasattr(torch, "__version__"):
                return False
            from packaging.version import Version

            current = str(torch.__version__).split("+", maxsplit=1)[0]
            return Version(current) >= Version(version)

        import_utils.is_torch_greater_or_equal = is_torch_greater_or_equal

    if not hasattr(import_utils, "is_torchcodec_available"):
        import_utils.is_torchcodec_available = lambda: False

    try:
        pytorch_utils = import_module("transformers.pytorch_utils")
    except Exception:
        return

    if not hasattr(pytorch_utils, "isin_mps_friendly"):
        pytorch_utils.isin_mps_friendly = torch.isin

try:
    print("Importing TTS...", flush=True)
    patch_transformers_compat()
    from TTS.api import TTS
except ImportError as e:
    print(f"[ERROR] Critical Error: 'TTS' library could not be imported.")
    print(f"Detailed error: {e}")
    print("Please install it using: pip install coqui-tts")
    sys.exit(1)

# Auto-accept Coqui TOS
os.environ["COQUI_TOS_AGREED"] = "1"

print("==========================================")
print("   XTTS v2 Local Voice Cloning System   ")
print("==========================================\n")

# Check device
device = "cuda" if torch.cuda.is_available() else "cpu"
print(f"Using device: {device}\n")

# Check external dependencies (ffmpeg)
if not shutil.which("ffmpeg"):
    print("[WARNING] 'ffmpeg' is not installed or not in PATH.")
    print("    Voice processing might fail. Please install ffmpeg.")
    print("    Download from: https://ffmpeg.org/download.html")

# Load model
print("Loading XTTS model (first time takes 1-2 minutes)...")
try:
    tts = TTS("tts_models/multilingual/multi-dataset/xtts_v2").to(device)
    print("Model loaded successfully!\n")
except Exception as e:
    print(f"Error loading model: {e}")
    sys.exit(1)

# Ask for reference voice file
if sys.argv[1:]:
    reference_voice = sys.argv[1]
elif os.path.exists("tony.wav"):
    print("Found 'tony.wav', using it automatically.")
    reference_voice = "tony.wav"
else:
    reference_voice = input("Enter path to reference WAV file (6-20 sec clean audio):\n").strip().strip('"').strip("'")

if not os.path.exists(reference_voice):
    print("[ERROR] File not found. Ensure path is correct and accessible.")
    sys.exit(1)

try:
    cleaned_reference = reference_voice if FAST_MODE else clean_reference_audio(reference_voice)
    print(f"Using cleaned reference audio: {cleaned_reference}")
except Exception as e:
    print(f"[WARNING] Could not clean reference audio, using original. {e}")
    cleaned_reference = reference_voice

# Interactive loop
while True:
    # Check if text was passed as argument (run once mode)
    if len(sys.argv) > 2:
        text_input = " ".join(sys.argv[2:])
        sys.argv = sys.argv[:2] # Clear args so next loop (if any) is interactive, though we likely exit
        manual_mode = True
    else:
        text_input = input("\nENTER TEXT TO CLONE (or 'exit' to quit): ").strip()
        manual_mode = False

    if text_input.lower() == "exit":
        print("Exiting...")
        break
    
    if not text_input:
        continue

    # Output file
    output_file = "output.wav"

    print(f"\nGenerating audio for: '{text_input}'")
    print("Processing... Please wait...")

    try:
        tts.tts_to_file(
            text=text_input,
            speaker_wav=cleaned_reference,
            language="en",
            file_path=output_file,
            split_sentences=FAST_MODE,
            temperature=0.55 if FAST_MODE else 0.45,
            top_p=0.85 if FAST_MODE else 0.8,
            top_k=30 if FAST_MODE else 40,
            repetition_penalty=1.75 if FAST_MODE else 2.0,
            speed=1.08 if FAST_MODE else 1.0,
        )
    except Exception as e:
        import traceback
        traceback.print_exc()
        print(f"Error generating voice: {e}")
        continue

    print("==========================================")
    print(f"[SUCCESS] Voice cloning complete!")
    print(f"Saved as: {output_file}")
    print("==========================================")
    
    # Open the folder or play the sound? Maybe just print.
    # On Windows, we can use os.startfile to play/open it.
    try:
        os.startfile(output_file)
    except:
        pass

    if manual_mode:
        break