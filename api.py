import os
import shutil
import tempfile
import threading
from pathlib import Path
from importlib import import_module

import librosa
import numpy as np
import soundfile as sf
import torch
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from starlette.background import BackgroundTask

os.environ["COQUI_TOS_AGREED"] = "1"

# Add FFmpeg paths (Windows-specific convenience)
FFMPEG_SHARED = r"C:\Users\srini\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg.Shared_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-8.0.1-full_build-shared\bin"
FFMPEG_STATIC = r"C:\Users\srini\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-8.0.1-full_build\bin"
for ffmpeg_path in (FFMPEG_SHARED, FFMPEG_STATIC):
    if os.path.exists(ffmpeg_path) and ffmpeg_path not in os.environ.get("PATH", ""):
        os.environ["PATH"] = ffmpeg_path + os.pathsep + os.environ.get("PATH", "")
        try:
            os.add_dll_directory(ffmpeg_path)
        except Exception:
            pass

if not shutil.which("ffmpeg"):
    print("[WARNING] ffmpeg not found in PATH. Audio processing may fail.")

app = FastAPI(title="XTTS Voice Clone API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173", "*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

_tts_lock = threading.Lock()
_tts_model = None


def _warmup_model_background() -> None:
    try:
        get_tts_model()
    except Exception as exc:
        print(f"[WARNING] XTTS warmup failed: {exc}")


def patch_transformers_compat() -> None:
    """Backfill symbols removed in newer transformers that Coqui TTS still imports."""
    try:
        import_utils = import_module("transformers.utils.import_utils")
    except Exception:
        return

    if not hasattr(import_utils, "is_torch_greater_or_equal"):
        def is_torch_greater_or_equal(version: str) -> bool:
            if not torch.cuda.is_available() and not hasattr(torch, "__version__"):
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


def get_tts_model():
    global _tts_model
    if _tts_model is None:
        patch_transformers_compat()
        from TTS.api import TTS

        device = "cuda" if torch.cuda.is_available() else "cpu"
        print(f"Loading XTTS model on {device}...")
        _tts_model = TTS("tts_models/multilingual/multi-dataset/xtts_v2").to(device)
        print("XTTS model loaded.")
    return _tts_model


def cleanup_paths(*paths: str) -> None:
    for file_path in paths:
        try:
            if file_path and os.path.exists(file_path):
                os.remove(file_path)
        except Exception:
            pass


def normalize_input_text(raw_text: str) -> str:
    # Remove repeated spaces/newlines that can create unintended pauses.
    return " ".join((raw_text or "").strip().split())


def _voiced_rms(audio: np.ndarray) -> float:
    if audio.size == 0:
        return 1e-6
    abs_audio = np.abs(audio)
    threshold = max(0.005, float(np.percentile(abs_audio, 70)) * 0.2)
    voiced = audio[abs_audio >= threshold]
    if voiced.size == 0:
        return max(1e-6, float(np.sqrt(np.mean(audio**2) + 1e-12)))
    return max(1e-6, float(np.sqrt(np.mean(voiced**2) + 1e-12)))


def tighten_long_silences_and_match_loudness(output_path: str, reference_path: str) -> None:
    """Reduce only excessive pauses and align overall loudness with reference audio."""
    out_audio, out_sr = librosa.load(output_path, sr=None, mono=True)
    if out_audio.size == 0:
        return

    intervals = librosa.effects.split(out_audio, top_db=31, frame_length=1024, hop_length=128)
    if len(intervals) > 1:
        max_kept_gap = int(out_sr * 0.18)
        edit_if_gap_over = int(out_sr * 0.28)
        rebuilt = []
        for idx, (start, end) in enumerate(intervals):
            rebuilt.append(out_audio[start:end])
            if idx < len(intervals) - 1:
                next_start = intervals[idx + 1][0]
                gap_len = max(0, next_start - end)
                if gap_len > edit_if_gap_over:
                    rebuilt.append(np.zeros(max_kept_gap, dtype=np.float32))
                else:
                    rebuilt.append(out_audio[end:next_start])
        out_audio = np.concatenate(rebuilt)

    ref_audio, _ = librosa.load(reference_path, sr=out_sr, mono=True)
    if ref_audio.size > 0:
        ref_rms = _voiced_rms(ref_audio)
        out_rms = _voiced_rms(out_audio)
        gain = float(np.clip(ref_rms / out_rms, 0.75, 1.25))
        out_audio = out_audio * gain

    peak = float(np.max(np.abs(out_audio)) + 1e-12)
    if peak > 0.98:
        out_audio = 0.98 * (out_audio / peak)

    sf.write(output_path, out_audio, out_sr, subtype="PCM_16")


@app.on_event("startup")
def warmup_tts_model() -> None:
    # Warm model once during startup so first user request is faster.
    threading.Thread(target=_warmup_model_background, daemon=True).start()


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/clone")
async def clone_voice(
    text: str = Form(...),
    reference_audio: UploadFile = File(...),
):
    raw_text = normalize_input_text(text)
    if not raw_text:
        raise HTTPException(status_code=400, detail="Text is required.")

    suffix = Path(reference_audio.filename or "reference.wav").suffix or ".wav"
    temp_ref = tempfile.NamedTemporaryFile(delete=False, suffix=suffix)
    temp_out = tempfile.NamedTemporaryFile(delete=False, suffix=".wav")

    temp_ref_path = temp_ref.name
    temp_out_path = temp_out.name

    try:
        temp_ref.close()
        temp_out.close()

        content = await reference_audio.read()
        with open(temp_ref_path, "wb") as ref_file:
            ref_file.write(content)

        with _tts_lock:
            model = get_tts_model()
            # Restore balanced settings for better coverage and emotional prosody
            split_sentences = True  # Always split for more stable coverage
            temperature = 0.75       # Higher temp = more emotion/prosody variety
            top_p = 0.88            # More diverse token selection
            top_k = 60              # Standard search space
            repetition_penalty = 2.0 # Prevent continuous drone/repetition
            speed = 0.92             # Slightly slower for better emotional weight and phrasing

            model.tts_to_file(
                text=raw_text,
                speaker_wav=temp_ref_path,
                language="en",
                file_path=temp_out_path,
                split_sentences=split_sentences,
                temperature=temperature,
                top_p=top_p,
                top_k=top_k,
                repetition_penalty=repetition_penalty,
                speed=speed,
            )

            # Relax silence tightening more to allow natural phrasal pauses
            out_audio, out_sr = librosa.load(temp_out_path, sr=None, mono=True)
            if out_audio.size > 0:
                # Add 0.1s padding at end to prevent clipping the last word
                out_audio = np.concatenate([out_audio, np.zeros(int(out_sr * 0.1), dtype=np.float32)])
                sf.write(temp_out_path, out_audio, out_sr, subtype="PCM_16")

            tighten_long_silences_and_match_loudness(temp_out_path, temp_ref_path)

        return FileResponse(
            temp_out_path,
            media_type="audio/wav",
            filename="cloned-output.wav",
            background=BackgroundTask(cleanup_paths, temp_ref_path, temp_out_path),
        )
    except HTTPException:
        cleanup_paths(temp_ref_path, temp_out_path)
        raise
    except Exception as exc:
        cleanup_paths(temp_ref_path, temp_out_path)
        raise HTTPException(status_code=500, detail=f"Voice cloning failed: {exc}") from exc
