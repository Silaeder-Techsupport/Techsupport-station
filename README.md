# TechSupport Station

A minimal web station to control a small tech-support setup:

- Mixer-style faders (dummy or OSC backend)
- Audio files: list and upload to server folder
- Playlist with drag-and-drop and play/stop actions (mock playback)
- OBS scenes (mock or OBS WebSocket)

This is a split project:
- `backend/` – FastAPI server on port 8000
- `web/` – Vue 3 + Vite frontend on port 5173

## Quick start

### Docker (recommended)

```pwsh
docker-compose up --build
```

Open http://localhost in your browser. Backend runs on port 8000, frontend on port 80.

To stop:
```pwsh
docker-compose down
```

### Manual (Windows PowerShell)

```pwsh
# 1) Python env
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 2) Run backend (opens on http://localhost:8000)
$env:PYTHONPATH = "backend"
uvicorn backend.app:app --reload --port 8000
```

In a new PowerShell window:

```pwsh
# 3) Frontend
cd web
npm install
npm run dev
```

Open http://localhost:5173 in your browser.

## Configuration
Edit `backend/config.py`:
- `audio_folder`: where uploaded audio files are stored (default `data/audio`).
- `mixer_backend`: `"dummy"` or `"osc"`. For OSC, set host/port.
- `obs_mode`: `"mock"` or `"obsws"`. For OBS, set host/port/password.

## Notes
- Playback is mocked (no audio output from the server yet). Hooks are in place inside `PlaylistService` if you want to integrate VLC or another player.
- OSC mapping is minimal (example for Behringer X32). Extend in `services/mixer.py` for your target mixers.
- WebSocket at `/ws` pushes state changes to all connected clients for live updates.
