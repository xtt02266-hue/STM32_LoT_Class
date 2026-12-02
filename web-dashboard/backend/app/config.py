"""应用配置。

所有密钥只从环境变量 / 本地 .env 读取，绝不写入代码、前端或日志。
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

# web-dashboard/
ROOT_DIR = Path(__file__).resolve().parents[2]
load_dotenv(ROOT_DIR / ".env", override=False)


def _as_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on", "y"}


def _as_float(name: str, default: float, minimum: float, maximum: float) -> float:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        value = float(raw)
    except ValueError as exc:
        raise RuntimeError(f"环境变量 {name} 必须是数字") from exc
    if not minimum <= value <= maximum:
        raise RuntimeError(f"环境变量 {name} 必须在 {minimum}–{maximum} 之间")
    return value


@dataclass(frozen=True)
class Settings:
    mock_mode: bool = False
    product_id: str = "86XzdyZ2xJ"
    device_name: str = "stm32f407_01"
    access_key: str = ""
    auth_resource: str = ""
    authorization: str = ""
    api_base: str = "https://iot-api.heclouds.com"
    stale_seconds: float = 30.0
    control_timeout: float = 10.0
    history_max_points: int = 1200
    request_timeout: float = 15.0
    host: str = "127.0.0.1"
    port: int = 8000
    cors_origins: tuple[str, ...] = field(
        default_factory=lambda: ("http://127.0.0.1:5173", "http://localhost:5173")
    )

    @property
    def auth_configured(self) -> bool:
        return bool(
            self.authorization.strip()
            or (self.access_key.strip() and self.auth_resource.strip())
        )

    @property
    def source(self) -> str:
        return "mock" if self.mock_mode else "onenet"

    @classmethod
    def from_env(cls) -> "Settings":
        product_id = os.getenv("ONENET_PRODUCT_ID", "86XzdyZ2xJ").strip()
        device_name = os.getenv("ONENET_DEVICE_NAME", "stm32f407_01").strip()
        access_key = os.getenv("ONENET_ACCESS_KEY", "").strip()
        auth_resource = os.getenv("ONENET_AUTH_RESOURCE", "").strip()
        if not auth_resource and access_key:
            auth_resource = f"products/{product_id}"
        authorization = os.getenv("ONENET_AUTHORIZATION", "").strip()
        if authorization.lower().startswith("authorization:"):
            authorization = authorization.split(":", 1)[1].strip()

        origins_raw = os.getenv(
            "CORS_ORIGINS", "http://127.0.0.1:5173,http://localhost:5173"
        )
        origins = tuple(o.strip() for o in origins_raw.split(",") if o.strip())

        return cls(
            mock_mode=_as_bool(os.getenv("MOCK_MODE"), False),
            product_id=product_id,
            device_name=device_name,
            access_key=access_key,
            auth_resource=auth_resource,
            authorization=authorization,
            api_base=os.getenv("ONENET_API_BASE", "https://iot-api.heclouds.com").rstrip("/"),
            stale_seconds=_as_float("DATA_STALE_SECONDS", 30.0, 5.0, 3600.0),
            control_timeout=_as_float("CONTROL_REPORT_TIMEOUT", 10.0, 3.0, 30.0),
            history_max_points=int(_as_float("HISTORY_MAX_POINTS", 1200, 100, 5000)),
            request_timeout=_as_float("ONENET_REQUEST_TIMEOUT", 15.0, 3.0, 60.0),
            host=os.getenv("APP_HOST", "127.0.0.1").strip(),
            port=int(_as_float("APP_PORT", 8000, 1024, 65535)),
            cors_origins=origins,
        )


def get_settings() -> Settings:
    return Settings.from_env()
