# Voice Cloning Project

This project uses `XTTS v2` (via `coqui-tts`) to clone voices from a reference audio file.

## Prerequisites
- Python 3.10+ (Recommended 3.10 or 3.11, but 3.12 works too)
- `ffmpeg` installed and added to system PATH (critical for audio processing)
- CUDA-capable GPU recommended for faster generation (CPU works but is slower)

## Setup
1. Create a virtual environment (optional but recommended):
   ```bash
   python -m venv venv
   .\venv\Scripts\activate
   ```
2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
   Or manually: `pip install coqui-tts torch torchaudio`

## Usage
1. Place your reference audio file in the folder (e.g., `reference_audio.wav`).
   - It should be a clear innovative audio file, 6-20 seconds long.
2. Run the script:
   ```bash
   python clone.py [reference_file] [text_to_speak]
   ```
   Example:
   ```bash
   python clone.py reference_audio.wav "Hello, this is a cloned voice."
   ```
   If no arguments provided, it will prompt you.

## Web App (React + Tailwind + FastAPI)
### Recommended startup (prevents backend connection errors)
From project root, run:

```powershell
.\start-dev.bat
```

This always starts backend first, waits for `http://127.0.0.1:8000/health`, then starts frontend.

If you prefer PowerShell directly:

```powershell
.\scripts\start-dev.ps1
```

### Manual startup
1. Start backend API:
   ```bash
   uvicorn api:app --host 127.0.0.1 --port 8000
   ```
2. Start frontend:
   ```bash
   cd frontend
   npm install
   npm run dev
   ```
3. Open the frontend URL shown by Vite (usually `http://127.0.0.1:5173`).

### API Endpoint
- `POST /clone`
  - Form field `text`: text to synthesize
  - Form field `reference_audio`: reference audio file (`.wav` recommended)
  - Response: generated `audio/wav`

Optional: set `VITE_API_BASE_URL` in frontend (for non-default backend URL).

## Troubleshooting
- **FFmpeg Warning**: If you see `ffmpeg is not installed`, please install it from [ffmpeg.org](https://ffmpeg.org/download.html) and add the `bin` folder to your system PATH.
    - Alternatively, using `winget`: `winget install --id=Gyan.FFmpeg -e`
- **Model Download**: The first run will download ~2GB of model files. Be patient.
- **Memory Errors**: If you run out of GPU memory, the script will try to use CPU.

## Files
- `clone.py`: Main script to clone voice.
- `make_wav.py`: Utility to create a dummy silent wav file (for testing).
- `requirements.txt`: Python dependencies.
