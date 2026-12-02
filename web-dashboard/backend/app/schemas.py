"""请求体模型与阈值校验。"""
from __future__ import annotations

import math
from typing import Any

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictInt,
    field_validator,
    model_validator,
)

THRESHOLD_LABELS = {
    "temp_min": "温度下限",
    "temp_threshold": "温度上限",
    "humidity_min": "湿度下限",
    "humidity_max": "湿度上限",
}
THRESHOLD_RANGES = {
    "temp_min": (0.0, 50.0),
    "temp_threshold": (0.0, 50.0),
    "humidity_min": (0.0, 100.0),
    "humidity_max": (0.0, 100.0),
}


class LedCommand(BaseModel):
    model_config = ConfigDict(extra="forbid")

    value: StrictBool = Field(description="true 开灯，false 关灯")


class BuzzerCommand(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mode: StrictInt = Field(ge=0, le=2, description="0 关闭 / 1 强制开启 / 2 自动报警")

    @field_validator("mode", mode="before")
    @classmethod
    def reject_bool(cls, value: Any) -> Any:
        if isinstance(value, bool):
            raise ValueError("蜂鸣器模式必须是整数 0、1 或 2")
        return value


class ThresholdCommand(BaseModel):
    model_config = ConfigDict(extra="forbid")

    temp_min: float
    temp_threshold: float
    humidity_min: float
    humidity_max: float

    @model_validator(mode="before")
    @classmethod
    def require_numbers(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        for name in THRESHOLD_LABELS:
            value = data.get(name)
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError(f"{THRESHOLD_LABELS[name]}必须是数字")
        return data

    @model_validator(mode="after")
    def validate_values(self) -> "ThresholdCommand":
        for name, (low, high) in THRESHOLD_RANGES.items():
            value = getattr(self, name)
            label = THRESHOLD_LABELS[name]
            if not math.isfinite(value):
                raise ValueError(f"{label}必须是有限数字")
            if not low <= value <= high:
                raise ValueError(f"{label}必须在 {low:g}–{high:g} 之间")
            if abs(value * 10 - round(value * 10)) > 1e-6:
                raise ValueError(f"{label}最多保留 1 位小数")
        if self.temp_min > self.temp_threshold:
            raise ValueError("温度下限不能高于温度上限")
        if self.humidity_min > self.humidity_max:
            raise ValueError("湿度下限不能高于湿度上限")
        # 固件按 0.1 为单位处理，统一到一位小数
        for name in THRESHOLD_LABELS:
            setattr(self, name, round(getattr(self, name), 1))
        return self
