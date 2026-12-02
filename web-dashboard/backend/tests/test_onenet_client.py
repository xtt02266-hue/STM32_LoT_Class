"""OneNET 应用侧客户端的离线测试（httpx.MockTransport，不访问真实 API）。

覆盖：2022-05-01 签名头、字符串属性解析、data.list 兼容、历史分页、
属性设置请求体与同步设备回执、错误响应映射、只允许可写字段。
"""
from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import time
from urllib.parse import parse_qs

import httpx
import pytest

from app.config import Settings
from app.onenet import (
    AUTH_METHOD,
    AUTH_VERSION,
    OneNetClient,
    OneNetConfigError,
    OneNetError,
)

PRODUCT = "86XzdyZ2xJ"
DEVICE = "stm32f407_01"
ACCESS_KEY = base64.b64encode(b"offline-test-secret").decode("ascii")


def real_settings(**overrides) -> Settings:
    values = dict(
        mock_mode=False,
        product_id=PRODUCT,
        device_name=DEVICE,
        access_key=ACCESS_KEY,
        auth_resource=f"products/{PRODUCT}",
        api_base="https://iot-api.example.test",
        request_timeout=5.0,
    )
    values.update(overrides)
    return Settings(**values)


async def client_with(handler, settings: Settings | None = None) -> OneNetClient:
    client = OneNetClient(settings or real_settings())
    await client._http.aclose()
    client._http = httpx.AsyncClient(
        base_url=client.settings.api_base,
        transport=httpx.MockTransport(handler),
    )
    return client


def test_authorization_signature_matches_2022_05_01():
    async def scenario():
        client = OneNetClient(real_settings())
        try:
            authorization = client._get_authorization()
        finally:
            await client.close()

        params = parse_qs(authorization)
        assert params["version"] == [AUTH_VERSION]
        assert params["method"] == [AUTH_METHOD]
        assert params["res"] == [f"products/{PRODUCT}"]
        et = int(params["et"][0])
        assert abs(et - (int(time.time()) + 3600)) <= 5

        string_for_signature = f"{et}\n{AUTH_METHOD}\nproducts/{PRODUCT}\n{AUTH_VERSION}"
        expected = base64.b64encode(
            hmac.new(
                base64.b64decode(ACCESS_KEY),
                string_for_signature.encode(),
                hashlib.sha1,
            ).digest()
        ).decode("ascii")
        assert params["sign"] == [expected]

        # 有效期内复用同一个 token
        client = OneNetClient(real_settings())
        try:
            assert client._get_authorization() == client._get_authorization()
        finally:
            await client.close()

    asyncio.run(scenario())


def test_authorization_passthrough_and_missing_key():
    client = OneNetClient(real_settings(authorization="version=custom&sign=fake"))
    try:
        assert client._get_authorization() == "version=custom&sign=fake"
    finally:
        asyncio.run(client.close())

    client = OneNetClient(real_settings(access_key="", auth_resource=""))
    try:
        with pytest.raises(OneNetConfigError) as excinfo:
            client._get_authorization()
        assert "ONENET_ACCESS_KEY" in str(excinfo.value)
    finally:
        asyncio.run(client.close())


def test_get_properties_parses_string_values_and_data_list():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["path"] = request.url.path
        seen["product"] = request.url.params.get("product_id")
        seen["device"] = request.url.params.get("device_name")
        seen["authorization"] = request.headers.get("authorization", "")
        return httpx.Response(
            200,
            json={
                "code": 0,
                "msg": "succ",
                "request_id": "req-props",
                "data": {
                    "list": [
                        {"identifier": "CurrentTemperature", "time": "1700000000000", "value": "26.5"},
                        {"identifier": "CurrentHumidity", "time": "1700000001000", "value": "61.2"},
                        {"identifier": "led_1", "time": "1700000002000", "value": "true"},
                        {"identifier": "led_2", "time": "1700000002000", "value": "false"},
                        {"identifier": "buzzer_mode", "time": "1700000003000", "value": "2"},
                        {"identifier": "buzzer_active", "time": "1700000003000", "value": "0"},
                        {"identifier": "temp_min", "time": "1700000003000", "value": "10.5"},
                        {"identifier": "not_in_model", "time": "1700000003000", "value": "x"},
                    ]
                },
            },
        )

    async def scenario():
        client = await client_with(handler)
        try:
            props = await client.get_properties()
        finally:
            await client._http.aclose()

        assert seen["path"] == "/thingmodel/query-device-property"
        assert seen["product"] == PRODUCT
        assert seen["device"] == DEVICE
        assert seen["authorization"].startswith("version=2022-05-01&res=products%2F")
        assert props["CurrentTemperature"]["value"] == 26.5
        assert props["CurrentHumidity"]["value"] == 61.2
        assert props["led_1"]["value"] is True
        assert props["led_2"]["value"] is False
        assert props["buzzer_mode"]["value"] == 2
        assert props["buzzer_active"]["value"] is False
        assert props["temp_min"]["value"] == 10.5
        assert props["CurrentTemperature"]["time"] == 1_700_000_000_000
        assert "not_in_model" not in props

    asyncio.run(scenario())


def test_get_properties_accepts_plain_data_array_and_keeps_latest():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "code": 0,
                "data": [
                    {"identifier": "led_1", "time": 1_700_000_000_000, "value": "false"},
                    {"identifier": "led_1", "time": 1_700_000_000_000, "value": "true"},
                    {"identifier": "led_1", "time": 1_699_999_000_000, "value": "false"},
                ],
            },
        )

    async def scenario():
        client = await client_with(handler)
        try:
            props = await client.get_properties()
        finally:
            await client._http.aclose()
        assert props["led_1"]["value"] is True

    asyncio.run(scenario())


def test_history_paginates_with_limit_100_and_sorts():
    start = 1_700_000_000_000
    end = start + 400_000
    calls: list[tuple[int, int]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        params = request.url.params
        assert params["identifier"] == "CurrentTemperature"
        assert params["sort"] == "1"
        offset = int(params["offset"])
        limit = int(params["limit"])
        calls.append((offset, limit))
        rows = [
            {
                "time": start + index * 1000,
                "value": f"{20 + index / 10:.1f}",
            }
            for index in range(offset, min(offset + limit, 250))
        ]
        return httpx.Response(200, json={"code": 0, "data": rows})

    async def scenario():
        client = await client_with(handler)
        try:
            points = await client.get_history("CurrentTemperature", start, end, 130)
        finally:
            await client._http.aclose()
        assert calls == [(0, 100), (100, 30)]
        assert len(points) == 130
        assert points == sorted(points, key=lambda point: point["time"])
        assert points[0]["value"] == 20.0
        assert points[-1]["value"] == 32.9

    asyncio.run(scenario())


def test_set_properties_request_body_and_receipt():
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["path"] = request.url.path
        captured["body"] = request.content
        captured["content_type"] = request.headers.get("content-type")
        captured["authorization"] = request.headers.get("authorization", "")
        return httpx.Response(
            200,
            json={
                "code": 0,
                "msg": "succ",
                "request_id": "req-set-1",
                "data": {"id": "device-reply-1", "code": "200", "msg": "success"},
            },
        )

    async def scenario():
        client = await client_with(handler)
        try:
            result = await client.set_properties({"led_1": True})
        finally:
            await client._http.aclose()

        assert captured["path"] == "/thingmodel/set-device-property"
        assert captured["content_type"].startswith("application/json")
        assert captured["authorization"]
        body = httpx.Response(200, content=captured["body"]).json()
        assert body == {
            "product_id": PRODUCT,
            "device_name": DEVICE,
            "params": {"led_1": True},
        }
        assert result["code"] == 0
        assert result["request_id"] == "req-set-1"
        assert result["receipt"] == {
            "id": "device-reply-1",
            "code": 200,
            "msg": "success",
            "received": True,
        }

    asyncio.run(scenario())


def test_set_properties_rejects_non_writable_identifier():
    async def scenario():
        client = OneNetClient(real_settings())
        try:
            with pytest.raises(OneNetError) as excinfo:
                await client.set_properties({"buzzer_active": True})
            assert "不允许写入" in str(excinfo.value)
        finally:
            await client.close()

    asyncio.run(scenario())


def test_api_error_status_and_code_are_mapped():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            401,
            json={"code": 10401, "msg": "authorization failed", "request_id": "req-err"},
        )

    async def scenario():
        client = await client_with(handler)
        try:
            with pytest.raises(OneNetError) as excinfo:
                await client.get_properties()
            error = excinfo.value
            assert error.code == 10401
            assert error.status == 401
            assert "authorization failed" in str(error)
            assert "AccessKey" in str(error)
        finally:
            await client._http.aclose()

    asyncio.run(scenario())
