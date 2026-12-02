"""物模型字段定义与类型解析。

OneNET 最新属性 / 历史属性接口中，value 常常是字符串（即使物模型声明为
bool / int / double）。这里按字段声明类型显式转换，避免 "false" 被当成真值。
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Literal

FieldType = Literal["number", "bool", "enum"]


@dataclass(frozen=True)
class FieldSpec:
    identifier: str
    label: str
    kind: FieldType
    unit: str = ""
    minimum: float | None = None
    maximum: float | None = None
    step: float | None = None
    writable: bool = False
    group: str = ""
    enum_labels: tuple[str, ...] = ()


FIELD_SPECS: dict[str, FieldSpec] = {
    "CurrentTemperature": FieldSpec(
        "CurrentTemperature", "当前温度", "number", "°C", -40, 120, None, False, "sensor"
    ),
    "CurrentHumidity": FieldSpec(
        "CurrentHumidity", "当前湿度", "number", "%RH", 0, 100, None, False, "sensor"
    ),
    "led_1": FieldSpec("led_1", "红灯", "bool", group="led", writable=True),
    "led_2": FieldSpec("led_2", "绿灯", "bool", group="led", writable=True),
    "led_3": FieldSpec("led_3", "蓝灯", "bool", group="led", writable=True),
    "buzzer_mode": FieldSpec(
        "buzzer_mode",
        "蜂鸣器模式",
        "enum",
        group="buzzer",
        writable=True,
        enum_labels=("关闭", "强制开启", "自动报警"),
    ),
    "buzzer_active": FieldSpec(
        "buzzer_active", "蜂鸣器实际状态", "bool", group="buzzer"
    ),
    "temp_min": FieldSpec(
        "temp_min", "温度下限", "number", "°C", 0, 50, 0.1, True, "threshold"
    ),
    "temp_threshold": FieldSpec(
        "temp_threshold", "温度上限", "number", "°C", 0, 50, 0.1, True, "threshold"
    ),
    "humidity_min": FieldSpec(
        "humidity_min", "湿度下限", "number", "%RH", 0, 100, 0.1, True, "threshold"
    ),
    "humidity_max": FieldSpec(
        "humidity_max", "湿度上限", "number", "%RH", 0, 100, 0.1, True, "threshold"
    ),
}

WRITABLE_IDENTIFIERS = frozenset(
    name for name, spec in FIELD_SPECS.items() if spec.writable
)
LED_IDENTIFIERS = ("led_1", "led_2", "led_3")
THRESHOLD_IDENTIFIERS = ("temp_min", "temp_threshold", "humidity_min", "humidity_max")

BUZZER_MODE_LABELS = {0: "关闭", 1: "强制开启", 2: "自动报警"}


def parse_bool(raw: object) -> bool | None:
    """严格解析 OneNET 的布尔字符串，无法识别时返回 None。"""
    if isinstance(raw, bool):
        return raw
    if isinstance(raw, (int, float)):
        if raw == 1:
            return True
        if raw == 0:
            return False
        return None
    if isinstance(raw, str):
        text = raw.strip().lower()
        if text in {"true", "1", "on", "yes"}:
            return True
        if text in {"false", "0", "off", "no"}:
            return False
    return None


def parse_number(raw: object) -> float | None:
    if isinstance(raw, bool) or raw is None:
        return None
    try:
        value = float(raw)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    if value != value or value in (float("inf"), float("-inf")):
        return None
    return value


def parse_enum(raw: object) -> int | None:
    if isinstance(raw, bool) or raw is None:
        return None
    try:
        value = int(float(raw))  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    if value not in BUZZER_MODE_LABELS:
        return None
    # 拒绝 "2.5" 这类非整数枚举
    try:
        if float(raw) != value:  # type: ignore[arg-type]
            return None
    except (TypeError, ValueError):
        return None
    return value


def typed_value(identifier: str, raw: object) -> bool | int | float | None:
    spec = FIELD_SPECS[identifier]
    if spec.kind == "bool":
        return parse_bool(raw)
    if spec.kind == "enum":
        return parse_enum(raw)
    return parse_number(raw)


def parse_time_ms(raw: object) -> int | None:
    """把 OneNET 时间字段（毫秒/秒时间戳或 ISO 字符串）转成毫秒时间戳。"""
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, (int, float)):
        value = int(raw)
        if value <= 0:
            return None
        return value if value > 10_000_000_000 else value * 1000
    text = str(raw).strip()
    if not text:
        return None
    if text.lstrip("-").isdigit():
        value = int(text)
        if value <= 0:
            return None
        return value if value > 10_000_000_000 else value * 1000
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return int(parsed.timestamp() * 1000)


def number_matches(expected: float, actual: float | int | bool | None) -> bool:
    if actual is None or isinstance(actual, bool):
        return False
    return abs(float(actual) - float(expected)) <= 0.0500001
