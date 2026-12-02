"""真实设备红灯端到端测试（默认拒绝运行）。

前提：
1. 后端以 MOCK_MODE=false 运行，且已配置应用侧 AccessKey / Authorization；
2. OneNET 控制台中 stm32f407_01 在线，最后上报时间新鲜；
3. 明确设置 REAL_DEVICE_E2E=1 表示允许操作真实开发板。

运行：
    $env:REAL_DEVICE_E2E='1'
    .\.venv\Scripts\python.exe e2e\verify_real_red_led.py

脚本只操作红灯 led_1：读取测试前状态 → 通过网页开关翻转 → 等待设备回执与属性回报
→ 恢复测试前状态。任何失败都会在 finally 中尝试恢复。不会操作蜂鸣器或阈值。
"""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE_URL = os.environ.get("DASHBOARD_URL", "http://127.0.0.1:8000/").rstrip("/") + "/"
CHROME_PATH = os.environ.get(
    "CHROME_PATH", r"C:\Program Files\Google\Chrome\Application\chrome.exe"
)
ARTIFACT_DIR = Path(os.environ.get("ARTIFACT_DIR", Path(__file__).resolve().parents[1] / "artifacts"))
ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)


def get_json(path: str) -> dict:
    with urllib.request.urlopen(BASE_URL.rstrip("/") + path, timeout=20) as response:
        return json.loads(response.read().decode("utf-8"))


def wait_until(fn, timeout: float = 20.0, interval: float = 0.2):
    deadline = time.monotonic() + timeout
    last = None
    while time.monotonic() < deadline:
        last = fn()
        if last:
            return last
        time.sleep(interval)
    return last


def main() -> int:
    if os.environ.get("REAL_DEVICE_E2E") != "1":
        print("拒绝运行：这会操作真实的 STM32 红灯。确认设备和鉴权就绪后设置 REAL_DEVICE_E2E=1。")
        return 2

    health = get_json("/api/health")
    if health.get("mock"):
        print("拒绝运行：后端仍处于模拟模式（MOCK_MODE=true）。")
        return 2
    if not health.get("auth_configured"):
        print("拒绝运行：后端没有配置 OneNET 应用侧鉴权。")
        return 2

    overview = get_json("/api/overview")
    device_status = overview.get("device", {}).get("status")
    if device_status != "live":
        print(f"拒绝运行：设备数据状态为 {device_status!r}，需先确认设备在线且上报新鲜。")
        return 2
    red_before = overview.get("controls", {}).get("leds", {}).get("led_1")
    if not isinstance(red_before, bool):
        print(f"拒绝运行：设备尚未回报 led_1，当前值={red_before!r}")
        return 2
    print(f"测试前红灯：{'开启' if red_before else '关闭'}；设备状态：{overview['device']['status']}")

    report = {
        "started_at": datetime.now().astimezone().isoformat(),
        "base_url": BASE_URL,
        "red_before": red_before,
        "health": health,
        "device_before": overview.get("device"),
    }
    changed = False
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            executable_path=CHROME_PATH,
            headless=True,
            args=["--no-sandbox", "--disable-gpu"],
        )
        context = browser.new_context(
            viewport={"width": 1600, "height": 1000},
            locale="zh-CN",
            timezone_id="Asia/Shanghai",
        )
        page = context.new_page()
        page.goto(BASE_URL, wait_until="networkidle")
        page.wait_for_timeout(1600)
        if page.get_by_test_id("mock-banner").count():
            raise RuntimeError("页面显示了模拟模式标识，拒绝继续操作真实设备。")

        switch = page.get_by_role("switch", name="红灯开关")
        current = switch.get_attribute("aria-checked") == "true"
        if current != red_before:
            raise RuntimeError("页面红灯状态与后端 overview 不一致，拒绝继续。")

        target = not red_before
        try:
            with page.expect_response(lambda response: "/api/control/led/led_1" in response.url, timeout=20000) as info:
                switch.click()
            changed = True
            response = info.value
            body = response.json()
            report["http_status"] = response.status
            report["control_response"] = body

            if not body.get("ok"):
                raise RuntimeError(f"控制失败：stage={body.get('stage')} message={body.get('message')}")
            receipt = body.get("receipt") or {}
            if receipt.get("code") != 200:
                raise RuntimeError(f"设备回执不是 200：{receipt!r}")

            # 等待页面以设备属性回报为准翻转
            def page_flipped():
                if switch.get_attribute("aria-checked") == str(target).lower():
                    return True
                note = page.locator(".led-item.red .action-note")
                if note.count() and ("超时" in note.inner_text() or "失败" in note.inner_text()):
                    raise RuntimeError(f"页面提示失败：{note.inner_text()}")
                return False

            if not wait_until(page_flipped, timeout=20.0):
                raise RuntimeError("等待红灯属性回报超时")

            refreshed = get_json("/api/overview")
            reported = refreshed.get("controls", {}).get("leds", {}).get("led_1")
            if reported is not target:
                raise RuntimeError(f"overview 中 led_1 未变为 {target}，实际 {reported!r}")

            report["page_switch"] = "on" if target else "off"
            report["confirmed_value"] = reported
            report["confirmed_at"] = datetime.now().astimezone().isoformat()
            page.screenshot(path=str(ARTIFACT_DIR / "real-red-led.png"), full_page=True)
            print(f"下发成功：红灯已{'开启' if target else '关闭'}，设备属性回报已确认。")
        finally:
            # 恢复测试前状态；如果首次点击没有发生，则不需要恢复。
            if changed:
                try:
                    if switch.get_attribute("aria-checked") != str(red_before).lower():
                        with page.expect_response(
                            lambda response: "/api/control/led/led_1" in response.url, timeout=20000
                        ) as restore_info:
                            switch.click()
                        restore_body = restore_info.value.json()
                        wait_until(
                            lambda: switch.get_attribute("aria-checked") == str(red_before).lower(),
                            timeout=20.0,
                        )
                        report["restore_response"] = restore_body
                    report["restored"] = get_json("/api/overview")["controls"]["leds"]["led_1"]
                    print(f"已恢复红灯到测试前状态：{'开启' if red_before else '关闭'}")
                except Exception as restore_error:  # noqa: BLE001
                    report["restore_error"] = str(restore_error)
                    print(f"警告：红灯恢复失败，请立即在 OneNET 控制台手动恢复！{restore_error}", file=sys.stderr)
            report["finished_at"] = datetime.now().astimezone().isoformat()
            context.close()
            browser.close()

    output = ARTIFACT_DIR / f"real-red-led-{datetime.now().strftime('%Y%m%d-%H%M%S')}.json"
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"报告：{output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
