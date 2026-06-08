from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "WebGIS 手机轨迹个人画像系统"
    app_version: str = "0.1.0"
    api_prefix: str = "/api"
    #可访问后端端口号
    cors_origins: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:5174",
        "http://127.0.0.1:5174",
        "http://8.141.96.238:5174",
        "http://localhost:5500",
        "http://127.0.0.1:5500",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:8080",
        "http://127.0.0.1:8080",
    ]
    data_dir: Path = Path("data")
    database_url: str = "sqlite:///data/webgis_profile.db"
    mongodb_url: str = ""
    mongodb_db: str = "webgis_profile"
    admin_challenge_question: str = "请输入管理员邀请码"
    admin_challenge_answer: str = "webgis-admin"
    ollama_url: str = "http://localhost:11434/api/generate"
    ollama_model: str = "qwen2:1.5b"
    llm_provider: str = "ollama"
    ark_api_key: str = ""
    ark_base_url: str = "https://ark.cn-beijing.volces.com/api/v3/chat/completions"
    ark_model: str = "doubao-seed-1-6-251015"
    ark_monthly_budget_cny: float = 10.0
    ark_input_price_per_million_cny: float = 0.8
    ark_output_price_per_million_cny: float = 2.0

    model_config = SettingsConfigDict(
        env_file=(".env", "backend/.env"),
        env_file_encoding="utf-8",
    )

    @property
    def raw_geojson_dir(self) -> Path:
        return self.data_dir / "raw_geojson"

    @property
    def processed_dir(self) -> Path:
        return self.data_dir / "processed"

    @property
    def cache_osm_dir(self) -> Path:
        return self.data_dir / "cache_osm"


@lru_cache
def get_settings() -> Settings:
    return Settings()
