"""OneNET 应用侧 API 客户端。

仅使用环境变量中的 AccessKey 生成短期 authorization，不向前端、日志或
响应体泄露密钥。接口文档：
- 最新属性 GET /thingmodel/query-device-property
- 属性历史 GET /thingmodel/query-device-property-history
- 属性设置 POST /thingmodel/set-device-property
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import logging
import time
from typing import Any
from urllib.parse import quote

import httpx

from .config import Settings
from .fields import (
    FIELD_SPECS,
    THRESHOLD_IDENTIFIERS,
    WRITABLE_IDENTIFIERS,
    parse_time_ms,
    typed_value,
)

logger = logging.getLogger(__name__)

AUTH_VERSION = "2022-05-01"
AUTH_METHOD = "sha1"
PAGE_LIMIT = 100


class OneNetError(RuntimeError):
    def __init__(
        self,
        message: str,
        *,
        code: int | str | None = None,
        status: int | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.status = status


class OneNetConfigError(OneNetError):
    pass


class OneNetClient:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._authorization: str | None = None
        self._authorization_expiry = 0.0
        self._http = httpx.AsyncClient(
            base_url=settings.api_base,
            timeout=httpx.Timeout(settings.request_timeout, connect=6.0),
            headers={"Accept": "application/json", "User-Agent": "stm32-env-dashboard/1.0"},
            # Windows 上常配置了 Python 不兼容的系统代理；OneNET API 在此环境可直连。
            # 显式关闭 trust_env，避免 httpx 读取注册表代理后报 ConnectError。
            trust_env=False,
        )

    @property
    def kind(self) -> str:
        return "onenet"

    async def close(self) -> None:
        await self._http.aclose()

    # ------------------------------------------------------------------ auth
    def _get_authorization(self) -> str:
        if self.settings.authorization:
            return self.settings.authorization
        if not self.settings.access_key:
            raise OneNetConfigError(
                "未配置 OneNET 应用鉴权：请在 .env 设置 ONENET_ACCESS_KEY，"
                "或设置 ONENET_AUTHORIZATION。"
            )
        now = time.time()
        if self._authorization and now < self._authorization_expiry:
            return self._authorization

        et = int(now) + 3600
        et_text = str(et)
        string_for_signature = (
            f"{et_text}\n{AUTH_METHOD}\n{self.settings.auth_resource}\n{AUTH_VERSION}"
        )
        try:
            key_bytes = base64.b64decode(self.settings.access_key, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise OneNetConfigError(
                "ONENET_ACCESS_KEY 不是合法的 Base64 字符串，请从 OneNET 控制台重新复制。"
            ) from exc
        signature = base64.b64encode(
            hmac.new(
                key_bytes,
                string_for_signature.encode("utf-8"),
                digestmod=hashlib.sha1,
            ).digest()
        ).decode("ascii")

        resource = quote(self.settings.auth_resource, safe="")
        self._authorization = (
            f"version={AUTH_VERSION}&res={resource}&et={et_text}"
            f"&method={AUTH_METHOD}&sign={quote(signature, safe='')}"
        )
        # 提前 5 分钟换 token
        self._authorization_expiry = et - 300
        return self._authorization

    # --------------------------------------------------------------- request
    async def _request(self, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
        headers = dict(kwargs.pop("headers", {}))
        headers["authorization"] = self._get_authorization()
        try:
            response = await self._http.request(method, path, headers=headers, **kwargs)
        except httpx.TimeoutException as exc:
            raise OneNetError("访问 OneNET 超时，请检查网络或稍后重试。") from exc
        except httpx.HTTPError as exc:
            raise OneNetError(f"访问 OneNET 失败：{type(exc).__name__}") from exc

        try:
            payload = response.json()
        except ValueError as exc:
            raise OneNetError(
                f"OneNET 返回了非 JSON 响应（HTTP {response.status_code}）。",
                status=response.status_code,
            ) from exc
        if not isinstance(payload, dict):
            raise OneNetError("OneNET 返回结构异常。", status=response.status_code)

        code = payload.get("code")
        if response.status_code >= 400 or (code is not None and str(code) != "0"):
            message = str(
                payload.get("msg")
                or payload.get("message")
                or f"OneNET 请求失败（HTTP {response.status_code}）"
            )
            if response.status_code == 401:
                message += "。请检查 AccessKey 与资源路径是否匹配，以及账号是否有该产品权限。"
            if response.status_code == 403:
                message += "。当前应用鉴权可能没有该设备的读写权限。"
            raise OneNetError(message, code=code, status=response.status_code)
        return payload

    # -------------------------------------------------------------- parsing
    @staticmethod
    def _data_items(payload: dict[str, Any]) -> list[dict[str, Any]]:
        data = payload.get("data")
        if isinstance(data, list):
            return [item for item in data if isinstance(item, dict)]
        if isinstance(data, dict):
            for key in ("list", "data", "items"):
                value = data.get(key)
                if isinstance(value, list):
                    return [item for item in value if isinstance(item, dict)]
        return []

    # ------------------------------------------------------------- endpoints
    async def get_properties(self) -> dict[str, dict[str, Any]]:
        payload = await self._request(
            "GET",
            "/thingmodel/query-device-property",
            params={
                "product_id": self.settings.product_id,
                "device_name": self.settings.device_name,
            },
        )
        result: dict[str, dict[str, Any]] = {}
        for item in self._data_items(payload):
            identifier = item.get("identifier")
            if identifier not in FIELD_SPECS:
                continue
            timestamp = parse_time_ms(item.get("time"))
            value = typed_value(identifier, item.get("value"))
            previous = result.get(identifier)
            if previous is not None and previous["time"] is not None and timestamp is not None:
                if timestamp < previous["time"]:
                    continue
            result[identifier] = {
                "value": value,
                "time": timestamp,
                "raw": item.get("value"),
            }
        return result

    async def get_history(
        self,
        identifier: str,
        start_ms: int,
        end_ms: int,
        max_points: int,
    ) -> list[dict[str, Any]]:
        if identifier not in FIELD_SPECS:
            raise OneNetError(f"未知物模型标识符：{identifier}")
        collected: list[dict[str, Any]] = []
        offset = 0
        # 严格遵守单页最多 100 条的限制，自动翻页。
        while len(collected) < max_points:
            limit = min(PAGE_LIMIT, max_points - len(collected))
            payload = await self._request(
                "GET",
                "/thingmodel/query-device-property-history",
                params={
                    "product_id": self.settings.product_id,
                    "device_name": self.settings.device_name,
                    "identifier": identifier,
                    "start_time": str(start_ms),
                    "end_time": str(end_ms),
                    "sort": "1",
                    "offset": str(offset),
                    "limit": str(limit),
                },
            )
            page = self._data_items(payload)
            for item in page:
                timestamp = parse_time_ms(item.get("time"))
                value = typed_value(identifier, item.get("value"))
                if timestamp is None or value is None:
                    continue
                if start_ms <= timestamp <= end_ms:
                    collected.append({"time": timestamp, "value": value})
            if len(page) < limit:
                break
            offset += limit

        deduped: dict[int, dict[str, Any]] = {}
        for point in collected:
            deduped[int(point["time"])] = point
        return [deduped[key] for key in sorted(deduped)][-max_points:]

    async def set_properties(self, params: dict[str, Any]) -> dict[str, Any]:
        invalid = set(params) - WRITABLE_IDENTIFIERS
        if invalid:
            raise OneNetError(f"不允许写入物模型字段：{', '.join(sorted(invalid))}")
        payload = await self._request(
            "POST",
            "/thingmodel/set-device-property",
            json={
                "product_id": self.settings.product_id,
                "device_name": self.settings.device_name,
                "params": params,
            },
        )
        data = payload.get("data")
        receipt: dict[str, Any] | None = None
        if isinstance(data, dict):
            raw_code = data.get("code")
            try:
                receipt_code = int(raw_code) if raw_code is not None else None
            except (TypeError, ValueError):
                receipt_code = None
            receipt = {
                "id": data.get("id"),
                "code": receipt_code,
                "msg": data.get("msg"),
                "received": receipt_code is not None,
            }
        return {
            "code": payload.get("code", 0),
            "msg": payload.get("msg", "succ"),
            "request_id": payload.get("request_id"),
            "receipt": receipt,
        }
