from __future__ import annotations
from dataclasses import dataclass
from typing import List, Optional

from ..config import AppConfig
import json, os

try:
    from pythonosc.udp_client import SimpleUDPClient  # type: ignore
except Exception:  # library not installed
    SimpleUDPClient = None  # type: ignore

@dataclass
class Channel:
    level: float = 0.7  # 0..1
    mute: bool = False

class MixerBackend:
    def set_channel(self, ch: int, level: float, mute: Optional[bool]):
        raise NotImplementedError

    def snapshot(self) -> List[Channel]:
        raise NotImplementedError

class DummyBackend(MixerBackend):
    def __init__(self, channels: int = 6):
        self.channels = [Channel() for _ in range(channels)]

    def set_channel(self, ch: int, level: float, mute: Optional[bool]):
        c = self.channels[ch]
        c.level = max(0.0, min(1.0, level))
        if mute is not None:
            c.mute = mute

    def snapshot(self) -> List[Channel]:
        return self.channels

class OscBackend(MixerBackend):
    def __init__(self, host: str, port: int, channels: int = 6):
        self.client = SimpleUDPClient(host, port) if SimpleUDPClient else None
        self.channels = [Channel() for _ in range(channels)]

    def set_channel(self, ch: int, level: float, mute: Optional[bool]):
        c = self.channels[ch]
        c.level = max(0.0, min(1.0, level))
        if mute is not None:
            c.mute = mute
        # Example OSC addresses for Behringer X32 (simplified):
        if self.client:
            try:
                self.client.send_message(f"/ch/{ch+1}/mix/fader", c.level)
                if mute is not None:
                    self.client.send_message(f"/ch/{ch+1}/mix/on", 0 if c.mute else 1)
            except Exception:
                pass

    def snapshot(self) -> List[Channel]:
        return self.channels

class MixerService:
    def __init__(self, config: AppConfig):
        if config.mixer_backend == "osc":
            self.backend: MixerBackend = OscBackend(config.osc_host, config.osc_port, config.mixer_channels)
        else:
            self.backend = DummyBackend(config.mixer_channels)
        self.config = config
        self._load_state()

    def set_channel(self, ch: int, level: float, mute: Optional[bool]):
        self.backend.set_channel(ch, level, mute)

    def state(self):
        ch = [c.__dict__ for c in self.backend.snapshot()]
        return {"channels": ch}

    # Persistence helpers
    def _load_state(self):
        try:
            if os.path.isfile(self.config.state_file):
                with open(self.config.state_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                ch = data.get("mixer", {}).get("channels")
                if isinstance(ch, list):
                    snap = self.backend.snapshot()
                    for i, c in enumerate(snap):
                        if i < len(ch):
                            c.level = float(ch[i].get("level", c.level))
                            c.mute = bool(ch[i].get("mute", c.mute))
        except Exception:
            pass

    def save_state(self):
        try:
            os.makedirs(os.path.dirname(self.config.state_file), exist_ok=True)
            data = {}
            if os.path.isfile(self.config.state_file):
                try:
                    with open(self.config.state_file, "r", encoding="utf-8") as f:
                        data = json.load(f)
                except Exception:
                    data = {}
            data["mixer"] = self.state()
            with open(self.config.state_file, "w", encoding="utf-8") as f:
                json.dump(data, f)
        except Exception:
            pass
