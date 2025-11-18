from __future__ import annotations
from dataclasses import dataclass
from typing import List, Optional
import time

from ..config import AppConfig
import json, os

@dataclass
class Track:
    name: str

class PlaylistService:
    def __init__(self, config: AppConfig):
        self.config = config
        self.tracks: List[Track] = []
        self.trash: List[Track] = []
        self.current_index: Optional[int] = None
        self.started_at: Optional[float] = None
        self._load_state()

    def add(self, name: str):
        self.tracks.append(Track(name=name))

    def reorder(self, order: List[int]):
        if len(order) != len(self.tracks):
            return
        self.tracks = [self.tracks[i] for i in order]

    def play(self, index: int):
        if 0 <= index < len(self.tracks):
            self.current_index = index
            self.started_at = time.time()

    def stop(self):
        self.current_index = None
        self.started_at = None

    def state(self):
        return {
            "tracks": [t.__dict__ for t in self.tracks],
            "trash": [t.__dict__ for t in self.trash],
            "current": self.current_index,
            "started_at": self.started_at,
        }

    def move_to_trash(self, index: int):
        if 0 <= index < len(self.tracks):
            t = self.tracks.pop(index)
            self.trash.insert(0, t)
            if self.current_index is not None:
                if index == self.current_index:
                    # Stopped the currently playing track
                    self.stop()
                elif index < self.current_index:
                    # Shift current index left
                    self.current_index -= 1

    def restore_from_trash(self, trash_index: int):
        if 0 <= trash_index < len(self.trash):
            t = self.trash.pop(trash_index)
            self.tracks.append(t)

    def empty_trash(self):
        self.trash.clear()

    # Persistence
    def _load_state(self):
        try:
            if os.path.isfile(self.config.state_file):
                with open(self.config.state_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                pl = data.get("playlist", {})
                names = [t.get("name") for t in pl.get("tracks", []) if t.get("name")]
                self.tracks = [Track(name=n) for n in names]
                trash_names = [t.get("name") for t in pl.get("trash", []) if t.get("name")]
                self.trash = [Track(name=n) for n in trash_names]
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
            data["playlist"] = self.state()
            with open(self.config.state_file, "w", encoding="utf-8") as f:
                json.dump(data, f)
        except Exception:
            pass
