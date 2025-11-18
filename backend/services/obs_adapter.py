from __future__ import annotations
from typing import List, Optional
from ..config import AppConfig
import base64

# Try OBS WebSocket v5 client first (obsws-python)
try:  # v5
    from obsws_python import obsws as obsws5, requests as obs5_req  # type: ignore
except Exception:
    obsws5 = None  # type: ignore
    obs5_req = None  # type: ignore

# Fallback to legacy v4 client (obs-websocket-py)
try:  # v4
    from obswebsocket import obsws as obsws4, requests as obs4_req  # type: ignore
except Exception:
    obsws4 = None  # type: ignore
    obs4_req = None  # type: ignore

class ObsAdapter:
    def __init__(self, config: AppConfig):
        self.config = config
        self._scenes: List[str] = ["Scene 1", "Scene 2", "Scene 3"]

    # Internal helpers -------------------------------------------------
    def _connect_v5(self):
        """Attempt to connect using v5 client, return connected ws or None."""
        if not obsws5:
            return None
        try:
            ws = obsws5(self.config.obs_host, self.config.obs_port, self.config.obs_password)
            ws.connect()
            return ws
        except Exception:
            return None

    def _connect_v4(self):
        """Attempt to connect using v4 client. Try configured port then legacy 4444 if different."""
        if not obsws4:
            return None
        ports = [self.config.obs_port]
        if 4444 not in ports:
            ports.append(4444)  # legacy plugin default
        for p in ports:
            try:
                ws = obsws4(self.config.obs_host, p, self.config.obs_password)
                ws.connect()
                # Store which port worked for diagnostics
                ws._ts_port_used = p  # type: ignore[attr-defined]
                return ws
            except Exception:
                continue
        return None

    async def state(self):
        # In mock mode, return static scenes and no active info
        if self.config.obs_mode == "mock":
            return {"scenes": self._scenes, "current": self._scenes[0]}
        # Real OBS via websocket
        # Prefer v5 client if available
        ws5 = self._connect_v5()
        if ws5:
            try:
                res = ws5.call(obs5_req.GetSceneList())
                data = getattr(res, 'datain', None) or {}
                names = [s.get('sceneName') for s in data.get('scenes', []) if s.get('sceneName')]
                current = data.get('currentProgramSceneName') or (names[0] if names else None)
                ws5.disconnect()
                if names and current:
                    return {"scenes": names, "current": current}
            except Exception:
                try:
                    ws5.disconnect()
                except Exception:
                    pass
        # Fallback to v4 client if available
        ws4 = self._connect_v4()
        if ws4:
            try:
                scenes = ws4.call(obs4_req.GetSceneList())
                # Handle both v4 format (list of dicts with 'name') and v5 format (datain with 'scenes')
                if hasattr(scenes, 'datain') and isinstance(scenes.datain, dict):
                    data = scenes.datain
                    names = [s.get('sceneName') or s.get('name', '') for s in data.get('scenes', [])]
                    names = [n for n in names if n]
                    current = data.get('currentProgramSceneName') or data.get('current-scene') or (names[0] if names else None)
                else:
                    names = [s.get('name', '') if isinstance(s, dict) else str(s) for s in scenes.getScenes()]
                    names = [n for n in names if n]
                    current = scenes.getCurrentScene().get('name') if hasattr(scenes.getCurrentScene(), 'get') else (names[0] if names else None)
                ws4.disconnect()
                return {"scenes": names, "current": current}
            except Exception:
                try:
                    ws4.disconnect()
                except Exception:
                    pass
        return {"scenes": self._scenes, "current": self._scenes[0]}

    async def switch_scene(self, scene: str):
        if self.config.obs_mode == "mock":
            if scene in self._scenes:
                self._scenes = [scene] + [s for s in self._scenes if s != scene]
            return
        # Prefer v5
        ws5 = self._connect_v5()
        if ws5:
            try:
                ws5.call(obs5_req.SetCurrentProgramScene(sceneName=scene))
                ws5.disconnect()
                return
            except Exception:
                try:
                    ws5.disconnect()
                except Exception:
                    pass
        # Fallback v4
        ws4 = self._connect_v4()
        if ws4:
            try:
                try:
                    ws4.call(obs4_req.SetCurrentProgramScene(sceneName=scene))
                except Exception:
                    ws4.call(obs4_req.SetCurrentScene(sceneName=scene))
                ws4.disconnect()
            except Exception:
                try:
                    ws4.disconnect()
                except Exception:
                    pass

    async def preview_data_url(self) -> str | None:
        """Return a data URL (image/png) with a preview of the current scene if available.
        In mock mode, return a tiny placeholder image.
        """
        if self.config.obs_mode == "mock":
            # Visible SVG placeholder with current scene name (high contrast)
            current = self._scenes[0] if self._scenes else "Scene"
            svg = (
                f"<svg xmlns='http://www.w3.org/2000/svg' width='640' height='360'>"
                f"<rect width='100%' height='100%' fill='#ffffff'/>"
                f"<text x='50%' y='50%' dominant-baseline='middle' text-anchor='middle'"
                f" font-family='sans-serif' font-size='24' fill='#000000'>OBS Mock: {current}</text>"
                f"</svg>"
            )
            import base64
            b64 = base64.b64encode(svg.encode("utf-8")).decode("ascii")
            return f"data:image/svg+xml;base64,{b64}"
        # Prefer v5
        ws5 = self._connect_v5()
        if ws5:
            try:
                # Get current program scene name
                try:
                    cur = ws5.call(obs5_req.GetCurrentProgramScene())
                    current = getattr(cur, 'datain', {}).get('currentProgramSceneName')
                except Exception:
                    current = None
                data_url: Optional[str] = None
                if current:
                    # First attempt: screenshot scene directly (may fail if scene isn't a source)
                    try:
                        shot = ws5.call(
                            obs5_req.GetSourceScreenshot(
                                sourceName=current,
                                imageFormat='png',
                                imageWidth=640,
                                imageHeight=360,
                                imageCompressionQuality=80,
                            )
                        )
                        img_b64 = getattr(shot, 'datain', {}).get('imageData')
                        if img_b64:
                            data_url = f"data:image/png;base64,{img_b64}"
                    except Exception:
                        data_url = None
                    # Fallback: find first source inside scene list and screenshot that
                    if not data_url:
                        try:
                            scene_list = ws5.call(obs5_req.GetSceneList())
                            d = getattr(scene_list, 'datain', {})
                            scenes = d.get('scenes', [])
                            scene_obj = next((s for s in scenes if s.get('sceneName') == current), None)
                            if scene_obj:
                                items = scene_obj.get('sceneItems', [])
                                first_source = next((it.get('sourceName') for it in items if it.get('sourceName')), None)
                                if first_source:
                                    shot = ws5.call(
                                        obs5_req.GetSourceScreenshot(
                                            sourceName=first_source,
                                            imageFormat='png',
                                            imageWidth=640,
                                            imageHeight=360,
                                            imageCompressionQuality=80,
                                        )
                                    )
                                    img_b64 = getattr(shot, 'datain', {}).get('imageData')
                                    if img_b64:
                                        data_url = f"data:image/png;base64,{img_b64}"
                        except Exception:
                            pass
                ws5.disconnect()
                if data_url:
                    return data_url
            except Exception:
                try:
                    ws5.disconnect()
                except Exception:
                    pass
        # Fallback v4
        ws4 = self._connect_v4()
        if ws4:
            try:
                # Get current scene - handle v5 server response format
                try:
                    res = ws4.call(obs4_req.GetSceneList())
                    if hasattr(res, 'datain') and isinstance(res.datain, dict):
                        current = res.datain.get('currentProgramSceneName') or res.datain.get('current-scene')
                    else:
                        current = res.getCurrentScene().get('name') if hasattr(res.getCurrentScene(), 'get') else None
                except Exception:
                    current = None
                
                data_url = None
                if current:
                    try:
                        shot = ws4.call(obs4_req.GetSourceScreenshot(
                            sourceName=current,
                            imageFormat='png',
                            imageWidth=640,
                            imageHeight=360,
                            imageCompressionQuality=80
                        ))
                        # Handle different response formats
                        if hasattr(shot, 'datain') and isinstance(shot.datain, dict):
                            img_b64 = shot.datain.get('imageData')
                        elif hasattr(shot, 'getImageData'):
                            img_b64 = shot.getImageData()
                        else:
                            img_b64 = shot.getImage()
                        # Remove data URI prefix if present
                        if isinstance(img_b64, str) and img_b64.startswith('data:'):
                            img_b64 = img_b64.split(',', 1)[1] if ',' in img_b64 else img_b64
                        data_url = f"data:image/png;base64,{img_b64}"
                    except Exception:
                        data_url = None
                ws4.disconnect()
                return data_url
            except Exception:
                try:
                    ws4.disconnect()
                except Exception:
                    pass
            return None
        return None

    async def ping(self) -> dict:
        """Attempt to connect and return diagnostics (mode, client used, error)."""
        if self.config.obs_mode == "mock":
            return {"mode": "mock", "ok": True, "client": None}
        # v5 first
        diagnostics: dict = {"mode": "obsws"}
        last_err = None
        if obsws5:
            ws5 = self._connect_v5()
            if ws5:
                try:
                    ws5.call(obs5_req.GetVersion())
                    ws5.disconnect()
                    return {"mode": "obsws", "ok": True, "client": "v5", "host": self.config.obs_host, "port": self.config.obs_port}
                except Exception as e:
                    last_err = f"v5:{e}"
                    try:
                        ws5.disconnect()
                    except Exception:
                        pass
            else:
                last_err = "v5 connect failed"
        else:
            last_err = "v5 client not installed"
        # v4 fallback with port attempts
        if obsws4:
            ws4 = self._connect_v4()
            if ws4:
                used_port = getattr(ws4, '_ts_port_used', self.config.obs_port)
                try:
                    ws4.call(obs4_req.GetVersion())
                    ws4.disconnect()
                    return {"mode": "obsws", "ok": True, "client": "v4", "host": self.config.obs_host, "port": used_port, "prev_error": last_err}
                except Exception as e:
                    try:
                        ws4.disconnect()
                    except Exception:
                        pass
                    return {"mode": "obsws", "ok": False, "client": "v4", "error": f"v4:{e}", "prev_error": last_err, "ports_tried": [self.config.obs_port, 4444] if self.config.obs_port != 4444 else [4444]}
            else:
                return {"mode": "obsws", "ok": False, "client": "v4", "error": "v4 connect failed", "prev_error": last_err, "ports_tried": [self.config.obs_port, 4444] if self.config.obs_port != 4444 else [4444]}
        return {"mode": "obsws", "ok": False, "client": None, "error": last_err or "no clients available"}
