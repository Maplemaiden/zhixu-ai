from pathlib import Path
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com"
    deepseek_model: str = "deepseek-chat"
    # 识图答疑（OpenAI 兼容多模态）；无图时仍用 deepseek_model
    deepseek_vision_model: str = "deepseek-flash"

    # 阿里云百炼 · Qwen3-TTS（非成片口播）
    dashscope_api_key: str = ""
    dashscope_tts_url: str = (
        "https://dashscope.aliyuncs.com/api/v1/services/aigc/multimodal-generation/generation"
    )
    tts_model: str = "qwen3-tts-flash"
    # 系统音色：Cherry 芊悦（默认）/ Serena / Maia …
    tts_voice: str = "Cherry"
    tts_language_type: str = "Chinese"
    # 语速 0.5～2.0；1.0 正常。qwen3-tts-flash 非实时文档未保证支持，会原样下发；无效时可换 realtime / 音频后期
    tts_rate: float = 1.0

    app_host: str = "127.0.0.1"
    app_port: int = 8000
    cors_origins: str = "http://127.0.0.1:5173,http://localhost:5173"

    knowledge_dir: Path = ROOT / "knowledge" / "midterm"
    questions_dir: Path = ROOT / "questions"
    chroma_dir: Path = ROOT / "backend" / "data" / "chroma"
    user_db_path: Path = ROOT / "backend" / "data" / "zhixu_users.db"

    @property
    def cors_origin_list(self) -> list[str]:
        return [x.strip() for x in self.cors_origins.split(",") if x.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
