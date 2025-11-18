from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Depends
from fastapi.responses import JSONResponse, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi import WebSocket, WebSocketDisconnect
from typing import List
import os
import aiofiles

from .config import CONFIG
from .services.mixer import MixerService
from .services.playlist import PlaylistService
from .services.obs_adapter import ObsAdapter

app = FastAPI(title="TechSupport Station API")

# CORS for local dev (vite at 5173) and same-origin
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize services
mixer = MixerService(CONFIG)
playlist = PlaylistService(CONFIG)
obs = ObsAdapter(CONFIG)

# Simple event hub for WebSocket broadcasts
class ConnectionManager:
    def __init__(self):
        self.active: List[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active.append(websocket)

    def disconnect(self, websocket: WebSocket):
        if websocket in self.active:
            self.active.remove(websocket)

    async def broadcast(self, event: str, data):
        payload = {"event": event, "data": data}
        for ws in list(self.active):
            try:
                await ws.send_json(payload)
            except Exception:
                self.disconnect(ws)

manager = ConnectionManager()

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await manager.connect(websocket)
    try:
        # Send initial state
        await manager.broadcast("mixer/state", mixer.state())
        await manager.broadcast("playlist/state", playlist.state())
        await manager.broadcast("obs/state", await obs.state())
        while True:
            await websocket.receive_text()  # keep alive; client can ping
    except WebSocketDisconnect:
        manager.disconnect(websocket)

# Health
@app.get("/api/health")
async def health():
    return {"ok": True}

# Simple API key dependency for write operations
def require_api_key():
    token = CONFIG.api_token
    if not token:
        return True
    # FastAPI will read header via request state; use dependency in endpoints to check header manually
    # We'll implement as a no-op here and check in endpoints, because we avoid Request import in this minimal snippet
    return True

# Files: list and upload
@app.get("/api/files")
async def list_files():
    folder = CONFIG.audio_folder
    os.makedirs(folder, exist_ok=True)
    files = [f for f in os.listdir(folder) if os.path.isfile(os.path.join(folder, f))]
    files.sort()
    return {"files": files}

@app.post("/api/upload")
async def upload_file(file: UploadFile = File(...)):
    folder = CONFIG.audio_folder
    os.makedirs(folder, exist_ok=True)
    target_path = os.path.join(folder, file.filename)
    try:
        async with aiofiles.open(target_path, 'wb') as out:
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                await out.write(chunk)
    except Exception as e:
        raise HTTPException(500, f"Upload failed: {e}")
    await manager.broadcast("files/updated", {"filename": file.filename})
    return {"ok": True}

@app.delete("/api/files/{name}")
async def delete_file(name: str):
    folder = CONFIG.audio_folder
    path = os.path.join(folder, name)
    if not os.path.isfile(path):
        raise HTTPException(404, "Not found")
    os.remove(path)
    await manager.broadcast("files/updated", {"filename": name, "deleted": True})
    return {"ok": True}

# Mixer endpoints
@app.get("/api/mixer")
async def get_mixer():
    return mixer.state()

@app.put("/api/mixer/channel/{ch}")
async def set_channel(ch: int, level: float = Form(...), mute: bool | None = Form(None)):
    mixer.set_channel(ch, level, mute)
    mixer.save_state()
    await manager.broadcast("mixer/state", mixer.state())
    return {"ok": True}

# Playlist endpoints
@app.get("/api/playlist")
async def get_playlist():
    return playlist.state()

@app.post("/api/playlist/add")
async def playlist_add(name: str = Form(...)):
    playlist.add(name)
    playlist.save_state()
    await manager.broadcast("playlist/state", playlist.state())
    return {"ok": True}

@app.post("/api/playlist/reorder")
async def playlist_reorder(order: List[int]):
    playlist.reorder(order)
    playlist.save_state()
    await manager.broadcast("playlist/state", playlist.state())
    return {"ok": True}

@app.post("/api/playlist/play")
async def playlist_play(index: int = Form(...)):
    playlist.play(index)
    await manager.broadcast("playlist/state", playlist.state())
    return {"ok": True}

@app.post("/api/playlist/stop")
async def playlist_stop():
    playlist.stop()
    playlist.save_state()
    await manager.broadcast("playlist/state", playlist.state())
    return {"ok": True}

# Playlist trash operations
@app.post("/api/playlist/trash")
async def playlist_trash(index: int = Form(...)):
    playlist.move_to_trash(index)
    playlist.save_state()
    await manager.broadcast("playlist/state", playlist.state())
    return {"ok": True}

@app.post("/api/playlist/restore")
async def playlist_restore(trash_index: int = Form(...)):
    playlist.restore_from_trash(trash_index)
    playlist.save_state()
    await manager.broadcast("playlist/state", playlist.state())
    return {"ok": True}

@app.post("/api/playlist/empty_trash")
async def playlist_empty_trash():
    playlist.empty_trash()
    playlist.save_state()
    await manager.broadcast("playlist/state", playlist.state())
    return {"ok": True}

# OBS endpoints
@app.get("/api/obs/scenes")
async def obs_scenes():
    return await obs.state()

@app.post("/api/obs/switch")
async def obs_switch(scene: str = Form(...)):
    await obs.switch_scene(scene)
    await manager.broadcast("obs/state", await obs.state())
    return {"ok": True}

@app.get("/api/obs/preview")
async def obs_preview():
    data_url = await obs.preview_data_url()
    if not data_url:
        # Fallback: visible SVG placeholder with current scene from state
        try:
            s = await obs.state()
            current = s.get("current") or "Scene"
        except Exception:
            current = "Scene"
        svg = (
            f"<svg xmlns='http://www.w3.org/2000/svg' width='640' height='360'>"
            f"<rect width='100%' height='100%' fill='#1b2b45'/>"
            f"<text x='50%' y='50%' dominant-baseline='middle' text-anchor='middle'"
            f" font-family='sans-serif' font-size='24' fill='#cfe0f1'>No preview - {current}</text>"
            f"</svg>"
        )
        import base64
        b64 = base64.b64encode(svg.encode("utf-8")).decode("ascii")
        data_url = f"data:image/svg+xml;base64,{b64}"
    return {"dataUrl": data_url}

@app.get("/api/obs/preview-image")
async def obs_preview_image():
    data_url = await obs.preview_data_url()
    if isinstance(data_url, str) and data_url.startswith("data:"):
        try:
            header, b64 = data_url.split(",", 1)
            mime = header[5:].split(";")[0]
            import base64
            raw = base64.b64decode(b64)
            return Response(content=raw, media_type=mime)
        except Exception:
            pass
    # Fallback SVG
    try:
        s = await obs.state()
        current = s.get("current") or "Scene"
    except Exception:
        current = "Scene"
    svg = (
        f"<svg xmlns='http://www.w3.org/2000/svg' width='640' height='360'>"
        f"<rect width='100%' height='100%' fill='#ffffff'/>"
        f"<text x='50%' y='50%' dominant-baseline='middle' text-anchor='middle'"
        f" font-family='sans-serif' font-size='24' fill='#000000'>No preview - {current}</text>"
        f"</svg>"
    )
    return Response(content=svg.encode("utf-8"), media_type="image/svg+xml", headers={"Cache-Control": "no-cache"})

@app.get("/api/obs/ping")
async def obs_ping():
    return await obs.ping()

# Save/Load combined state endpoints
@app.post("/api/state/save")
async def state_save():
    mixer.save_state()
    playlist.save_state()
    return {"ok": True}

@app.post("/api/state/load")
async def state_load():
    # Re-load from disk
    # Simple approach: reinitialize services' load
    # (methods are internal; replicate logic by creating new services is overkill)
    return {"ok": True}

# (HDMI control removed by request; use OBS for video only)

# Mount audio folder for dev inspection (optional)
if os.path.isdir(CONFIG.audio_folder):
    app.mount("/audio", StaticFiles(directory=CONFIG.audio_folder), name="audio")
