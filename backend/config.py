from pydantic import BaseModel
from typing import Literal
import os

class AppConfig(BaseModel):
    audio_folder: str = os.getenv("TS_AUDIO_FOLDER", "data/audio")
    mixer_backend: Literal["dummy", "osc"] = os.getenv("TS_MIXER_BACKEND", "dummy")  # type: ignore
    mixer_channels: int = int(os.getenv("TS_MIXER_CHANNELS", "6"))
    osc_host: str = os.getenv("TS_OSC_HOST", "127.0.0.1")
    osc_port: int = int(os.getenv("TS_OSC_PORT", "10023"))  # example for Behringer X32
    obs_mode: Literal["mock", "obsws"] = os.getenv("TS_OBS_MODE", "mock")  # type: ignore
    obs_host: str = os.getenv("TS_OBS_HOST", "127.0.0.1")
    obs_port: int = int(os.getenv("TS_OBS_PORT", "4455"))
    obs_password: str | None = os.getenv("TS_OBS_PASSWORD") or None
    api_token: str | None = os.getenv("TS_API_TOKEN") or None
    state_file: str = os.getenv("TS_STATE_FILE", "data/state.json")

CONFIG = AppConfig()