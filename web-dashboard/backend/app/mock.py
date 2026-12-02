"""本地模拟设备。

模拟模式不访问 OneNET：提供与真实设备相同的物模型字段、约 5 秒一次的
上报、历史数据和“先回执、后回报状态”的控制时序，便于无密钥验收。
"""
from __future__ import annotations

import asyncio
import math
import random
import time
from typing import Any

from .config import Settings
from .fields import LED_IDENTIFIERS, THRESHOLD_IDENTIFIERS, WRITABLE_IDENTIFIERS

REPORT_INTERVAL_MS = 5000
MOCK_REPORT_DELAY_MS = 900
HISTORY_SEED_MS = 2 * 60 * 60 * 1000


def now_ms() -> int:
    return int(time.time() * 1000)


class MockEngine:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._lock = asyncio.Lock()
        self._rng = random.Random(407)
        self._sequence = 0
        self._set_sequence = 0

        self.leds = {identifier: False for identifier in LED_IDENTIFIERS}
        self.buzzer_mode = 2
        self.temp_min = 0.0
        self.temp_threshold = 30.0
        self.humidity_min = 0.0
        self.humidity_max = 100.0

        self._control_time = now_ms() - 2300
        self._sensor_time = now_ms() - 2100
        self._pending: list[tuple[int, dict[str, Any]]] = []
        self._history: dict[str, list[dict[str, Any]]] = {
            "CurrentTemperature": [],
            "CurrentHumidity": [],
        }
        self._seed_history()

    @property
    def kind(self) -> str:
        return "mock"

    async def close(self) -> None:
        return None

    # ------------------------------------------------------------- simulation
    def _reading(self, step: int) -> tuple[float, float]:
        temperature = (
            26.9
            + 1.9 * math.sin(step / 42.0)
            + 0.5 * math.sin(step / 11.0)
            + self._rng.uniform(-0.12, 0.12)
        )
        humidity = (
            59.5
            + 6.2 * math.sin(step / 57.0 + 0.8)
            + self._rng.uniform(-0.3, 0.3)
        )
        return round(temperature, 1), round(min(99.9, max(1.0, humidity)), 1)

    def _seed_history(self) -> None:
        end = now_ms()
        start = end - HISTORY_SEED_MS
        steps = HISTORY_SEED_MS // REPORT_INTERVAL_MS
        for index in range(steps + 1):
            timestamp = start + index * REPORT_INTERVAL_MS
            temperature, humidity = self._reading(index)
            self._history["CurrentTemperature"].append(
                {"time": timestamp, "value": temperature}
            )
            self._history["CurrentHumidity"].append(
                {"time": timestamp, "value": humidity}
            )
        self._sequence = steps
        self._sensor_time = start + steps * REPORT_INTERVAL_MS
        self._temperature = self._history["CurrentTemperature"][-1]["value"]
        self._humidity = self._history["CurrentHumidity"][-1]["value"]

    def _append_reading(self, timestamp: int) -> None:
        self._sequence += 1
        temperature, humidity = self._reading(self._sequence)
        self._history["CurrentTemperature"].append(
            {"time": timestamp, "value": temperature}
        )
        self._history["CurrentHumidity"].append(
            {"time": timestamp, "value": humidity}
        )
        self._temperature = temperature
        self._humidity = humidity
        self._sensor_time = timestamp
        for points in self._history.values():
            if len(points) > 3000:
                del points[: len(points) - 3000]

    def _advance(self) -> None:
        current = now_ms()
        changed = False
        for due, updates in sorted(self._pending, key=lambda item: item[0]):
            if due <= current:
                for key, value in updates.items():
                    if key in self.leds:
                        self.leds[key] = bool(value)
                    elif key == "buzzer_mode":
                        self.buzzer_mode = int(value)
                    elif key == "temp_min":
                        self.temp_min = float(value)
                    elif key == "temp_threshold":
                        self.temp_threshold = float(value)
                    elif key == "humidity_min":
                        self.humidity_min = float(value)
                    elif key == "humidity_max":
                        self.humidity_max = float(value)
                self._control_time = due
                changed = True
        self._pending = [item for item in self._pending if item[0] > current]

        next_tick = self._sensor_time + REPORT_INTERVAL_MS
        generated = 0
        # 页面长时间未轮询时，最多补 10 分钟的曲线点，避免无界循环。
        while current >= next_tick and generated < 120:
            self._append_reading(next_tick)
            next_tick += REPORT_INTERVAL_MS
            generated += 1
        if current >= next_tick:
            self._sensor_time = current - (current % REPORT_INTERVAL_MS)

    def _buzzer_active(self) -> bool:
        if self.buzzer_mode == 0:
            return False
        if self.buzzer_mode == 1:
            return True
        return (
            self._temperature < self.temp_min
            or self._temperature > self.temp_threshold
            or self._humidity < self.humidity_min
            or self._humidity > self.humidity_max
        )

    def _raw(self, value: Any) -> str:
        if isinstance(value, bool):
            return "true" if value else "false"
        if isinstance(value, float):
            return f"{value:.1f}"
        return str(value)

    def _properties_locked(self) -> dict[str, dict[str, Any]]:
        self._advance()
        active = self._buzzer_active()
        values: dict[str, tuple[Any, int]] = {
            "CurrentTemperature": (self._temperature, self._sensor_time),
            "CurrentHumidity": (self._humidity, self._sensor_time),
            "led_1": (self.leds["led_1"], self._control_time),
            "led_2": (self.leds["led_2"], self._control_time),
            "led_3": (self.leds["led_3"], self._control_time),
            "buzzer_mode": (self.buzzer_mode, self._control_time),
            "buzzer_active": (
                active,
                self._control_time if self.buzzer_mode in (0, 1) else self._sensor_time,
            ),
            "temp_min": (self.temp_min, self._control_time),
            "temp_threshold": (self.temp_threshold, self._control_time),
            "humidity_min": (self.humidity_min, self._control_time),
            "humidity_max": (self.humidity_max, self._control_time),
        }
        return {
            key: {"value": value, "time": timestamp, "raw": self._raw(value)}
            for key, (value, timestamp) in values.items()
        }

    # --------------------------------------------------------------- interface
    async def get_properties(self) -> dict[str, dict[str, Any]]:
        async with self._lock:
            return self._properties_locked()

    async def get_history(
        self, identifier: str, start_ms: int, end_ms: int, max_points: int
    ) -> list[dict[str, Any]]:
        if identifier not in ("CurrentTemperature", "CurrentHumidity"):
            return []
        async with self._lock:
            self._advance()
            points = [
                point
                for point in self._history[identifier]
                if start_ms <= point["time"] <= end_ms
            ]
        if len(points) > max_points:
            # 均匀抽样，保留首尾
            stride = len(points) / max_points
            picked = [points[min(len(points) - 1, int(i * stride))] for i in range(max_points)]
            picked[-1] = points[-1]
            points = picked
        return points

    async def set_properties(self, params: dict[str, Any]) -> dict[str, Any]:
        invalid = set(params) - WRITABLE_IDENTIFIERS
        if invalid:
            raise ValueError(f"不允许写入：{', '.join(sorted(invalid))}")
        await asyncio.sleep(0.12)
        async with self._lock:
            self._advance()
            self._set_sequence += 1
            due = now_ms() + MOCK_REPORT_DELAY_MS
            self._pending.append((due, dict(params)))
            return {
                "code": 0,
                "msg": "succ",
                "request_id": f"mock-request-{self._set_sequence}",
                "receipt": {
                    "id": f"mock-reply-{self._set_sequence}",
                    "code": 200,
                    "msg": "success",
                    "received": True,
                },
            }
