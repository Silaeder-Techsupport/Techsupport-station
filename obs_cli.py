"""Simple OBS WebSocket CLI utility.

Features:
  - Connect to OBS (prefers v5 obsws-python, falls back to v4 obs-websocket-py)
  - List scenes
  - Switch current program scene
  - Capture screenshot of current program scene (or a specified source)

Examples:
    python obs_cli.py --ping
    python obs_cli.py --list
    python obs_cli.py --switch "Intro"
    python obs_cli.py --screenshot preview.png
    python obs_cli.py --screenshot scene.png --width 1280 --height 720
    python obs_cli.py --source "Camera" --screenshot cam.png
    python obs_cli.py --ping --force-v4 --debug

Raw fallback:
    If the v5 library (obsws-python) fails to import (e.g. on Python 3.13),
    this tool will attempt a direct v5 protocol WebSocket handshake using
    the "websockets" library. Supported raw operations: ping, list scenes,
    switch scene. Screenshot via raw protocol is not implemented yet.
    Install dependencies: pip install websockets nest-asyncio

Environment variables (override defaults):
    TS_OBS_HOST, TS_OBS_PORT, TS_OBS_PASSWORD
    TS_OBS_FORCE_VERSION = v5 | v4 (optional)

Requires packages (already in requirements.txt): obsws-python, obs-websocket-py
"""

from __future__ import annotations
import os
import sys
import argparse
from typing import Optional, List, Tuple
import traceback
import json
import time
import hashlib
import base64
import asyncio
try:
    import websockets  # type: ignore
except Exception:  # pragma: no cover
    websockets = None  # type: ignore

# Try v5 first and retain import error for diagnostics
_IMPORT_ERR_V5: str | None = None
try:  # v5 client
    from obsws_python import obsws as obsws5, requests as obs5_req  # type: ignore
except Exception as _e:  # pragma: no cover
    _IMPORT_ERR_V5 = f"{type(_e).__name__}: {_e}"
    obsws5 = None  # type: ignore
    obs5_req = None  # type: ignore

# Fallback v4 retain import error
_IMPORT_ERR_V4: str | None = None
try:
    from obswebsocket import obsws as obsws4, requests as obs4_req  # type: ignore
except Exception as _e:  # pragma: no cover
    _IMPORT_ERR_V4 = f"{type(_e).__name__}: {_e}"
    obsws4 = None  # type: ignore
    obs4_req = None  # type: ignore


def connect_v5(host: str, port: int, password: Optional[str], debug: bool = False) -> Tuple[Optional[object], Optional[str]]:
    if not obsws5:
        return None, "v5 client not installed"
    try:
        ws = obsws5(host, port, password)
        ws.connect()
        return ws, None
    except Exception as e:
        if debug:
            print(f"[debug] v5 connect error: {e}")
        return None, str(e)


def connect_v4(host: str, port: int, password: Optional[str], debug: bool = False) -> Tuple[Optional[object], Optional[str], List[int]]:
    if not obsws4:
        return None, "v4 client not installed", []
    ports = [port] if port else []
    if 4444 not in ports:
        ports.append(4444)  # legacy default
    errors: List[str] = []
    for p in ports:
        try:
            ws = obsws4(host, p, password)
            ws.connect()
            ws._ts_port_used = p  # type: ignore[attr-defined]
            return ws, None, ports
        except Exception as e:
            errors.append(f"{p}:{e}")
            if debug:
                print(f"[debug] v4 connect error on port {p}: {e}")
            continue
    return None, "; ".join(errors) if errors else "v4 unknown error", ports

# ---------------- Raw v5 fallback helpers (global) -----------------
def _raw_v5_connect(host: str, port: int, password: Optional[str], debug: bool):
    """Perform raw websocket handshake for OBS v5 and return (websocket, hello_data)."""
    if websockets is None:
        raise RuntimeError("websockets library not installed; run: pip install websockets")
    async def runner():
        uri = f"ws://{host}:{port}"
        async with websockets.connect(uri, ping_interval=None) as ws:
            hello_raw = await asyncio.wait_for(ws.recv(), timeout=5)
            if debug:
                print(f"[debug] raw recv hello: {hello_raw}")
            hello = json.loads(hello_raw)
            if hello.get("op") != 0:
                raise RuntimeError("Unexpected first op (not Hello)")
            d = hello.get("d", {})
            auth_required = d.get("authentication") is not None
            identify = {"op": 1, "d": {"rpcVersion": 1}}
            if auth_required and password:
                auth = d["authentication"]
                challenge = auth["challenge"]
                salt = auth["salt"]
                secret = base64.b64encode(hashlib.sha256((password + salt).encode()).digest()).decode()
                authentication = base64.b64encode(hashlib.sha256((secret + challenge).encode()).digest()).decode()
                identify["d"]["authentication"] = authentication
            await ws.send(json.dumps(identify))
            if debug:
                print(f"[debug] raw sent identify")
            # Wait for Identified
            while True:
                msg = await asyncio.wait_for(ws.recv(), timeout=5)
                if debug:
                    print(f"[debug] raw recv: {msg}")
                payload = json.loads(msg)
                if payload.get("op") == 2:  # Identified
                    return ws, d
        return None, None
    try:
        loop = asyncio.get_running_loop()
        # Already in event loop, use run_in_executor or nest_asyncio
        import nest_asyncio  # type: ignore
        nest_asyncio.apply()
        return asyncio.run(runner())
    except RuntimeError:
        # No running loop
        return asyncio.run(runner())
    except ImportError:
        # nest_asyncio not available, synchronous alternative needed
        raise RuntimeError("Cannot run async code from sync context; install nest-asyncio: pip install nest-asyncio")

def _raw_v5_ping(host: str, port: int, password: Optional[str], debug: bool):
    try:
        ws, hello_d = _raw_v5_connect(host, port, password, debug)
        return {"obsVersion": hello_d.get("obsVersion"), "webSocketVersion": hello_d.get("rpcVersion"), "authRequired": bool(hello_d.get("authentication"))} if hello_d else None
    except Exception as e:
        if debug:
            traceback.print_exc()
        raise

def _raw_v5_get_scenes(host: str, port: int, password: Optional[str], debug: bool) -> List[str]:
    if websockets is None:
        raise RuntimeError("websockets library not installed; run: pip install websockets")
    async def runner():
        uri = f"ws://{host}:{port}"
        async with websockets.connect(uri, ping_interval=None) as ws:
            # Handshake
            hello_raw = await asyncio.wait_for(ws.recv(), timeout=5)
            if debug:
                print(f"[debug] raw recv hello: {hello_raw}")
            hello = json.loads(hello_raw)
            if hello.get("op") != 0:
                raise RuntimeError("Unexpected first op (not Hello)")
            d = hello.get("d", {})
            auth_required = d.get("authentication") is not None
            identify = {"op": 1, "d": {"rpcVersion": 1}}
            if auth_required and password:
                auth = d["authentication"]
                challenge = auth["challenge"]
                salt = auth["salt"]
                secret = base64.b64encode(hashlib.sha256((password + salt).encode()).digest()).decode()
                authentication = base64.b64encode(hashlib.sha256((secret + challenge).encode()).digest()).decode()
                identify["d"]["authentication"] = authentication
            await ws.send(json.dumps(identify))
            if debug:
                print(f"[debug] raw sent identify")
            # Wait for Identified
            while True:
                msg = await asyncio.wait_for(ws.recv(), timeout=5)
                if debug:
                    print(f"[debug] raw recv: {msg}")
                payload = json.loads(msg)
                if payload.get("op") == 2:  # Identified
                    break
            # Now send request
            req_id = str(int(time.time() * 1000))
            request = {"op": 6, "d": {"requestType": "GetSceneList", "requestId": req_id}}
            await ws.send(json.dumps(request))
            if debug:
                print(f"[debug] raw sent GetSceneList")
            scenes: List[str] = []
            while True:
                msg = await asyncio.wait_for(ws.recv(), timeout=5)
                if debug:
                    print(f"[debug] raw recv: {msg}")
                payload = json.loads(msg)
                if payload.get("op") == 7:  # RequestResponse
                    d = payload.get("d", {})
                    if d.get("requestId") == req_id:
                        data = d.get("responseData", {})
                        scenes = [s.get("sceneName") for s in data.get("scenes", []) if s.get("sceneName")]
                        break
            return scenes
    try:
        loop = asyncio.get_running_loop()
        import nest_asyncio  # type: ignore
        nest_asyncio.apply()
        return asyncio.run(runner())
    except RuntimeError:
        return asyncio.run(runner())
    except ImportError:
        raise RuntimeError("Cannot run async code from sync context; install nest-asyncio: pip install nest-asyncio")

def _raw_v5_switch_scene(host: str, port: int, password: Optional[str], scene: str, debug: bool) -> bool:
    if websockets is None:
        raise RuntimeError("websockets library not installed; run: pip install websockets")
    async def runner():
        uri = f"ws://{host}:{port}"
        async with websockets.connect(uri, ping_interval=None) as ws:
            # Handshake
            hello_raw = await asyncio.wait_for(ws.recv(), timeout=5)
            if debug:
                print(f"[debug] raw recv hello: {hello_raw}")
            hello = json.loads(hello_raw)
            if hello.get("op") != 0:
                raise RuntimeError("Unexpected first op (not Hello)")
            d = hello.get("d", {})
            auth_required = d.get("authentication") is not None
            identify = {"op": 1, "d": {"rpcVersion": 1}}
            if auth_required and password:
                auth = d["authentication"]
                challenge = auth["challenge"]
                salt = auth["salt"]
                secret = base64.b64encode(hashlib.sha256((password + salt).encode()).digest()).decode()
                authentication = base64.b64encode(hashlib.sha256((secret + challenge).encode()).digest()).decode()
                identify["d"]["authentication"] = authentication
            await ws.send(json.dumps(identify))
            if debug:
                print(f"[debug] raw sent identify")
            # Wait for Identified
            while True:
                msg = await asyncio.wait_for(ws.recv(), timeout=5)
                if debug:
                    print(f"[debug] raw recv: {msg}")
                payload = json.loads(msg)
                if payload.get("op") == 2:  # Identified
                    break
            # Send switch request
            req_id = str(int(time.time() * 1000))
            request = {"op": 6, "d": {"requestType": "SetCurrentProgramScene", "requestId": req_id, "requestData": {"sceneName": scene}}}
            await ws.send(json.dumps(request))
            if debug:
                print(f"[debug] raw sent SetCurrentProgramScene")
            success = False
            while True:
                msg = await asyncio.wait_for(ws.recv(), timeout=5)
                if debug:
                    print(f"[debug] raw recv: {msg}")
                payload = json.loads(msg)
                if payload.get("op") == 7:
                    d = payload.get("d", {})
                    if d.get("requestId") == req_id:
                        success = d.get("requestStatus", {}).get("result") or d.get("requestStatus", {}).get("code") == 100
                        break
            return success
    try:
        loop = asyncio.get_running_loop()
        import nest_asyncio  # type: ignore
        nest_asyncio.apply()
        return asyncio.run(runner())
    except RuntimeError:
        return asyncio.run(runner())
    except ImportError:
        raise RuntimeError("Cannot run async code from sync context; install nest-asyncio: pip install nest-asyncio")


def list_scenes(host: str, port: int, password: Optional[str], force: Optional[str], debug: bool) -> Tuple[List[str], List[str]]:
    errors: List[str] = []
    if force == "v4":
        ws4, err, _ = connect_v4(host, port, password, debug)
        if ws4:
            try:
                res = ws4.call(obs4_req.GetSceneList())
                scenes = [s["name"] for s in res.getScenes()]
                ws4.disconnect()
                return scenes, errors
            except Exception as e:
                errors.append(f"v4 scene list: {e}")
                try:
                    ws4.disconnect()
                except Exception:
                    pass
        else:
            errors.append(f"v4 connect: {err}")
        return [], errors
    if force != "v4":
        ws5, err5 = connect_v5(host, port, password, debug)
        if ws5:
            try:
                res = ws5.call(obs5_req.GetSceneList())
                data = getattr(res, "datain", {}) or {}
                scenes = [s.get("sceneName") for s in data.get("scenes", []) if s.get("sceneName")]
                ws5.disconnect()
                return scenes, errors
            except Exception as e:
                errors.append(f"v5 scene list: {e}")
                try:
                    ws5.disconnect()
                except Exception:
                    pass
        else:
            errors.append(f"v5 connect: {err5}")
            # Raw v5 fallback (only if not forcing v4 and library missing)
            if obsws5 is None and force is None:
                try:
                    scenes_raw = _raw_v5_get_scenes(host, port, password, debug)
                    if scenes_raw:
                        return scenes_raw, errors
                except Exception as e:
                    errors.append(f"raw v5 scenes: {e}")
    # fallback v4
    if force != "v5":
        ws4, err4, _ = connect_v4(host, port, password, debug)
        if ws4:
            try:
                res = ws4.call(obs4_req.GetSceneList())
                raw_scenes = res.getScenes()
                # Handle both v4 format (list of dicts with 'name') and v5 format (list of dicts with 'sceneName')
                scenes = []
                for s in raw_scenes:
                    if isinstance(s, dict):
                        scenes.append(s.get("sceneName") or s.get("name", ""))
                    else:
                        scenes.append(str(s))
                scenes = [s for s in scenes if s]
                ws4.disconnect()
                return scenes, errors
            except Exception as e:
                errors.append(f"v4 scene list: {e}")
                if debug:
                    traceback.print_exc()
                try:
                    ws4.disconnect()
                except Exception:
                    pass
        else:
            errors.append(f"v4 connect: {err4}")
    return [], errors


def switch_scene(host: str, port: int, password: Optional[str], scene: str, force: Optional[str], debug: bool) -> Tuple[bool, List[str]]:
    errors: List[str] = []
    if force == "v4":
        ws4, err4, _ = connect_v4(host, port, password, debug)
        if ws4:
            try:
                try:
                    ws4.call(obs4_req.SetCurrentProgramScene(sceneName=scene))
                except Exception:
                    ws4.call(obs4_req.SetCurrentScene(sceneName=scene))
                ws4.disconnect()
                return True, errors
            except Exception as e:
                errors.append(f"v4 switch: {e}")
                if debug:
                    traceback.print_exc()
                try:
                    ws4.disconnect()
                except Exception:
                    pass
        else:
            errors.append(f"v4 connect: {err4}")
        return False, errors
    if force != "v4":
        ws5, err5 = connect_v5(host, port, password, debug)
        if ws5:
            try:
                ws5.call(obs5_req.SetCurrentProgramScene(sceneName=scene))
                ws5.disconnect()
                return True, errors
            except Exception as e:
                errors.append(f"v5 switch: {e}")
                try:
                    ws5.disconnect()
                except Exception:
                    pass
        else:
            errors.append(f"v5 connect: {err5}")
            if obsws5 is None and force is None:
                try:
                    ok_raw = _raw_v5_switch_scene(host, port, password, scene, debug)
                    if ok_raw:
                        return True, errors
                except Exception as e:
                    errors.append(f"raw v5 switch: {e}")
    if force != "v5":
        ws4, err4, _ = connect_v4(host, port, password, debug)
        if ws4:
            try:
                try:
                    ws4.call(obs4_req.SetCurrentProgramScene(sceneName=scene))
                except Exception:
                    ws4.call(obs4_req.SetCurrentScene(sceneName=scene))
                ws4.disconnect()
                return True, errors
            except Exception as e:
                errors.append(f"v4 switch: {e}")
                if debug:
                    traceback.print_exc()
                try:
                    ws4.disconnect()
                except Exception:
                    pass
        else:
            errors.append(f"v4 connect: {err4}")
    return False, errors


def screenshot(host: str, port: int, password: Optional[str], output: str, source: Optional[str], width: int, height: int, quality: int, force: Optional[str], debug: bool) -> Tuple[bool, List[str]]:
    errors: List[str] = []
    if force == "v4":
        return _screenshot_v4(host, port, password, output, source, width, height, quality, debug)
    if force != "v4":
        ok, e = _screenshot_v5(host, port, password, output, source, width, height, quality, debug)
        errors.extend(e)
        if ok or force == "v5":
            return ok, errors
    ok, e = _screenshot_v4(host, port, password, output, source, width, height, quality, debug)
    errors.extend(e)
    return ok, errors


def _screenshot_v5(host: str, port: int, password: Optional[str], output: str, source: Optional[str], width: int, height: int, quality: int, debug: bool) -> Tuple[bool, List[str]]:
    errors: List[str] = []
    ws5, err5 = connect_v5(host, port, password, debug)
    if not ws5:
        errors.append(f"v5 connect: {err5}")
        return False, errors
    try:
        if not source:
            cur = ws5.call(obs5_req.GetCurrentProgramScene())
            source = getattr(cur, "datain", {}).get("currentProgramSceneName")
        if not source:
            raise RuntimeError("No current scene name")
        shot = ws5.call(
            obs5_req.GetSourceScreenshot(
                sourceName=source,
                imageFormat="png",
                imageWidth=width,
                imageHeight=height,
                imageCompressionQuality=quality,
            )
        )
        img_b64 = getattr(shot, "datain", {}).get("imageData")
        if not img_b64:
            raise RuntimeError("Empty image data")
        import base64
        raw = base64.b64decode(img_b64)
        with open(output, "wb") as f:
            f.write(raw)
        ws5.disconnect()
        return True, errors
    except Exception as e:
        errors.append(f"v5 screenshot: {e}")
        if debug:
            traceback.print_exc()
        try:
            ws5.disconnect()
        except Exception:
            pass
        return False, errors


def _screenshot_v4(host: str, port: int, password: Optional[str], output: str, source: Optional[str], width: int, height: int, quality: int, debug: bool) -> Tuple[bool, List[str]]:
    errors: List[str] = []
    ws4, err4, ports = connect_v4(host, port, password, debug)
    if not ws4:
        errors.append(f"v4 connect: {err4} (ports tried: {ports})")
        return False, errors
    try:
        if not source:
            # Try to get current scene - OBS v5 server responds differently than v4
            try:
                # First try raw scene list and get current
                res = ws4.call(obs4_req.GetSceneList())
                # v5 server returns data in 'datain' attribute
                if hasattr(res, 'datain') and isinstance(res.datain, dict):
                    data = res.datain
                    # Try v5 response format first
                    source = data.get('currentProgramSceneName') or data.get('current-scene')
                    if debug:
                        print(f"[debug] Got scene from datain: {source}")
                        print(f"[debug] Full datain keys: {list(data.keys())}")
                elif hasattr(res, 'getCurrentScene'):
                    source = res.getCurrentScene()
                    if debug:
                        print(f"[debug] Got current scene from getCurrentScene: {source}")
                
                if not source:
                    # Fallback: use first scene from the list
                    if hasattr(res, 'datain') and isinstance(res.datain, dict):
                        scenes = res.datain.get('scenes', [])
                    elif hasattr(res, 'getScenes'):
                        scenes = res.getScenes()
                    else:
                        scenes = []
                    
                    if scenes and len(scenes) > 0:
                        first = scenes[0]
                        source = first.get('sceneName') or first.get('name') if isinstance(first, dict) else str(first)
                        if debug:
                            print(f"[debug] Using first scene as fallback: {source}")
            except Exception as e1:
                if debug:
                    print(f"[debug] GetSceneList failed: {e1}")
                    traceback.print_exc()
                raise RuntimeError(f"Cannot determine current scene: {e1}")
        if not source:
            raise RuntimeError("Empty source name")
        shot = ws4.call(obs4_req.GetSourceScreenshot(
            sourceName=source,
            imageFormat="png",
            imageWidth=width,
            imageHeight=height,
            imageCompressionQuality=quality
        ))
        img_b64 = shot.getImageData() if hasattr(shot, 'getImageData') else (shot.datain.get('imageData') if hasattr(shot, 'datain') else shot.getImage())
        import base64
        # Remove data URI prefix if present (e.g., "data:image/png;base64,...")
        if isinstance(img_b64, str) and img_b64.startswith('data:'):
            img_b64 = img_b64.split(',', 1)[1] if ',' in img_b64 else img_b64
        raw = base64.b64decode(img_b64)
        with open(output, "wb") as f:
            f.write(raw)
        ws4.disconnect()
        return True, errors
    except Exception as e:
        errors.append(f"v4 screenshot: {e}")
        if debug:
            traceback.print_exc()
        try:
            ws4.disconnect()
        except Exception:
            pass
        return False, errors


def parse_args(argv: List[str]):
    p = argparse.ArgumentParser(description="OBS WebSocket CLI")
    p.add_argument("--host", default=os.getenv("TS_OBS_HOST", "127.0.0.1"), help="OBS host")
    p.add_argument("--port", type=int, default=int(os.getenv("TS_OBS_PORT", "4455")), help="OBS port (v5 default 4455, v4 legacy 4444)")
    p.add_argument("--password", default=os.getenv("TS_OBS_PASSWORD"), help="OBS WebSocket password (if set)")
    p.add_argument("--list", action="store_true", help="List scenes")
    p.add_argument("--switch", metavar="SCENE", help="Switch to scene name")
    p.add_argument("--screenshot", metavar="FILE", help="Capture screenshot and save to FILE")
    p.add_argument("--source", help="Source name to screenshot instead of current program scene")
    p.add_argument("--width", type=int, default=640, help="Screenshot width")
    p.add_argument("--height", type=int, default=360, help="Screenshot height")
    p.add_argument("--quality", type=int, default=80, help="Screenshot compression quality (0-100)")
    p.add_argument("--ping", action="store_true", help="Test connection and report version/port")
    p.add_argument("--force-v5", action="store_true", help="Only attempt v5 client")
    p.add_argument("--force-v4", action="store_true", help="Only attempt v4 client")
    p.add_argument("--debug", action="store_true", help="Verbose debug output (exceptions)")
    return p.parse_args(argv)


def main(argv: List[str]):
    args = parse_args(argv)
    py_ver = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    force: Optional[str] = None
    if args.force_v5 and args.force_v4:
        print("Cannot force both v4 and v5; choose one.")
        return
    if args.force_v5:
        force = "v5"
    elif args.force_v4:
        force = "v4"
    any_action = False

    if args.ping:
        any_action = True
        print(f"Ping host={args.host} port={args.port} force={force or 'auto'}")
        # Attempt per force order
        if not obsws5 and not obsws4:
            print("Both v5 (obsws-python) and v4 (obs-websocket-py) clients missing.")
            print("Install dependencies: pip install -r requirements.txt")
            if args.debug:
                if _IMPORT_ERR_V5:
                    print(f"[debug] v5 import error: {_IMPORT_ERR_V5}")
                if _IMPORT_ERR_V4:
                    print(f"[debug] v4 import error: {_IMPORT_ERR_V4}")
            if sys.version_info.major == 3 and sys.version_info.minor >= 13:
                print(f"Warning: Python {py_ver} detected. If obsws-python import continues failing, create a Python 3.11 venv and reinstall packages.")
        elif not obsws5:
            print("v5 client library missing (obsws-python). Install: pip install obsws-python")
            if args.debug and _IMPORT_ERR_V5:
                print(f"[debug] v5 import error: {_IMPORT_ERR_V5}")
                if sys.version_info.major == 3 and sys.version_info.minor >= 13:
                    print(f"Hint: Running on Python {py_ver}. obsws-python may not yet support 3.13; try Python 3.11.")
        elif not obsws4:
            print("v4 client library missing (obs-websocket-py). Install: pip install obs-websocket-py")
            if args.debug and _IMPORT_ERR_V4:
                print(f"[debug] v4 import error: {_IMPORT_ERR_V4}")
        if force in (None, "v5"):
            ws5, err5 = connect_v5(args.host, args.port, args.password, args.debug)
            if ws5:
                try:
                    ver = ws5.call(obs5_req.GetVersion())
                    data = getattr(ver, 'datain', {})
                    print(f"v5 OK version={data.get('obsVersion')} websocket={data.get('obsWebSocketVersion')}")
                    ws5.disconnect()
                    if force == "v5":
                        return
                except Exception as e:
                    print(f"v5 error after connect: {e}")
                    try:
                        ws5.disconnect()
                    except Exception:
                        pass
            else:
                print(f"v5 fail: {err5}")
                if obsws5 is None and force is None:
                    try:
                        info = _raw_v5_ping(args.host, args.port, args.password, args.debug)
                        if info:
                            print(f"raw v5 OK version={info.get('obsVersion')} websocket={info.get('webSocketVersion')} authRequired={info.get('authRequired')}")
                        else:
                            print("raw v5 ping failed")
                    except Exception as e:
                        print(f"raw v5 error: {e}")
        if force in (None, "v4"):
            ws4, err4, ports = connect_v4(args.host, args.port, args.password, args.debug)
            if ws4:
                try:
                    ver = ws4.call(obs4_req.GetVersion())
                    info = ver.getObsWebsocketVersion() if hasattr(ver, 'getObsWebsocketVersion') else 'unknown'
                    used = getattr(ws4, '_ts_port_used', args.port)
                    print(f"v4 OK port={used} plugin_version={info}")
                    ws4.disconnect()
                except Exception as e:
                    print(f"v4 error after connect: {e}")
                    try:
                        ws4.disconnect()
                    except Exception:
                        pass
            else:
                print(f"v4 fail: {err4} (ports tried: {ports})")

    if args.list:
        any_action = True
        scenes, errors = list_scenes(args.host, args.port, args.password, force, args.debug)
        if scenes:
            print("Scenes:")
            for s in scenes:
                print(f"  - {s}")
        else:
            print("No scenes.")
            if not obsws5 and not obsws4:
                print("Hint: OBS websocket libraries not installed. Run: pip install -r requirements.txt")
        if errors:
            print("Errors:")
            for e in errors:
                print(f"  {e}")

    if args.switch:
        any_action = True
        ok, errors = switch_scene(args.host, args.port, args.password, args.switch, force, args.debug)
        print("Switch:", "OK" if ok else "FAILED")
        if errors:
            for e in errors:
                print(f"  {e}")

    if args.screenshot:
        any_action = True
        ok, errors = screenshot(
            args.host,
            args.port,
            args.password,
            args.screenshot,
            args.source,
            args.width,
            args.height,
            args.quality,
            force,
            args.debug,
        )
        print("Screenshot:", "OK" if ok else "FAILED")
        if errors:
            for e in errors:
                print(f"  {e}")

    if not any_action:
        print("No action specified. Use --ping, --list, --switch or --screenshot. -h for help.")
        if not obsws5 and not obsws4:
            print("(Missing websocket clients: pip install -r requirements.txt)")



if __name__ == "__main__":  # pragma: no cover
    main(sys.argv[1:])
