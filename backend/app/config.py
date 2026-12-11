"""Konfigurasi terpusat. Semua nilai dibaca dari .env (root monorepo) atau environment variable."""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parents[2]  # .../clipper


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT_DIR / ".env", extra="ignore")

    # LLM
    llm_provider: str = "claude"
    anthropic_api_key: str = ""
    claude_model: str = "claude-opus-5-5"
    claude_effort: str = "medium"
    claude_code_bin: str = "claude"
    claude_code_model: str = ""
    claude_code_timeout: int = 600
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-pro"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"

    # Whisper
    whisper_model: str = "small"
    whisper_device: str = "auto"
    whisper_compute_type: str = "auto"
    default_language: str = "auto"

    # Clipping
    clip_min_seconds: int = 30
    clip_max_seconds: int = 60
    clip_count_min: int = 3
    clip_count_max: int = 5
    max_source_minutes: int = 90

    # Reframe / output
    mediapipe_face_model: str = ""
    output_width: int = 1080
    output_height: int = 1920

    # Binaries & storage
    ffmpeg_bin: str = "ffmpeg"
    ffprobe_bin: str = "ffprobe"
    ytdlp_bin: str = "yt-dlp"
    storage_dir: str = "./storage"
    hwaccel: str = "auto"

    @property
    def storage(self) -> Path:
        p = Path(self.storage_dir)
        return p if p.is_absolute() else (ROOT_DIR / p).resolve()

    def dir(self, name: str) -> Path:
        d = self.storage / name
        d.mkdir(parents=True, exist_ok=True)
        return d


@lru_cache
def get_settings() -> Settings:
    return Settings()
