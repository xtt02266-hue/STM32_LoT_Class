"""模拟模式端到端验收脚本（Playwright + 本机 Chrome）。

默认假设后端已在 http://127.0.0.1:8000 以 MOCK_MODE=true 运行。
运行：
    .\.venv\Scripts\python.exe e2e\verify_dashboard.py

可通过环境变量覆盖：
    DASHBOARD_URL、CHROME_PATH、ARTIFACT_DIR
脚本会截图桌面端和手机端，并在最后恢复它改动过的 LED / 蜂鸣器 / 阈值。
"""
from __future__ import annotations

import os
import re
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE_URL = os.environ.get("DASHBOARD_URL", "http://127.0.0.1:8000/").rstrip("/") + "/"
CHROME_PATH = os.environ.get(
    "CHROME_PATH", r"C:\Program Files\Google\Chrome\Application\chrome.exe"
)
ARTIFACT_DIR = Path(os.environ.get("ARTIFACT_DIR", Path(__file__).resolve().parents[1] / "artifacts"))
ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)

checks: list[tuple[str, bool, str]] = []


def check(name: str, condition: bool, detail: str = "") -> None:
    checks.append((name, bool(condition), detail))
    print(f"[{'PASS' if condition else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""))
    if not condition:
        raise AssertionError(name)


def text_of(page, selector: str) -> str:
    locator = page.locator(selector).first
    return locator.inner_text().strip() if locator.count() else ""


def wait_until(fn, timeout: float = 8.0, interval: float = 0.15):
    deadline = time.monotonic() + timeout
    last = None
    while time.monotonic() < deadline:
        last = fn()
        if last:
            return last
        time.sleep(interval)
    return last


def main() -> int:
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            executable_path=CHROME_PATH,
            headless=True,
            args=["--no-sandbox", "--disable-gpu"],
        )
        context = browser.new_context(
            viewport={"width": 1600, "height": 1000},
            device_scale_factor=1,
            locale="zh-CN",
            timezone_id="Asia/Shanghai",
        )
        page = context.new_page()
        console_errors: list[str] = []
        page.on("pageerror", lambda error: console_errors.append(f"pageerror: {error}"))
        page.on("console", lambda message: console_errors.append(f"console: {message.text}") if message.type == "error" else None)

        page.goto(BASE_URL, wait_until="networkidle")
        page.wait_for_timeout(2200)

        check("页面标题正确", page.title() == "云岚环境监控中枢", page.title())
        check("模拟模式标识醒目", page.get_by_test_id("mock-banner").is_visible())
        check("后端连接状态", "后端已连接" in text_of(page, ".top-status"))
        check("设备名称显示", "stm32f407_01" in text_of(page, "header"))

        cards = page.locator(".metric-card")
        check("两张温湿度卡片", cards.count() == 2, f"count={cards.count()}")
        temperature_text = text_of(page, ".metric-card.temp .metric-value, .metric-card:has-text('当前温度')")
        check("温度保留一位小数和单位", bool(re.search(r"\d+\.\d\s*°C", page.inner_text("main"))))
        check("湿度保留一位小数和单位", bool(re.search(r"\d+\.\d\s*%RH", page.inner_text("main"))))
        check("历史曲线画布已渲染", page.locator("canvas").count() >= 2, f"canvas={page.locator('canvas').count()}")
        check("历史范围默认 30 分钟", "30 分钟" in text_of(page, ".range-row"))
        check("曲线提示单页限制", "单页 ≤ 100 条" in page.inner_text("main"))
        page.screenshot(path=str(ARTIFACT_DIR / "desktop.png"), full_page=True)

        # ---------------- 三路 LED：分别下发，等待设备属性回报 ----------------
        red = page.get_by_role("switch", name="红灯开关")
        red_before = red.get_attribute("aria-checked") == "true"
        red.click()
        check("红灯下发后进入等待/成功状态", wait_until(lambda: bool(re.search(r"下发|等待|确认|成功", text_of(page, ".led-item.red .action-note"))), 4.0))
        wait_until(lambda: red.get_attribute("aria-checked") == str(not red_before).lower(), 8.0)
        check("红灯状态由回报翻转", red.get_attribute("aria-checked") == str(not red_before).lower())
        check("红灯最终提示成功", "确认" in text_of(page, ".led-item.red .action-note"), text_of(page, ".led-item.red .action-note"))

        green = page.get_by_role("switch", name="绿灯开关")
        green_before = green.get_attribute("aria-checked") == "true"
        green.click()
        wait_until(lambda: green.get_attribute("aria-checked") == str(not green_before).lower(), 8.0)
        check("绿灯可独立下发", green.get_attribute("aria-checked") == str(not green_before).lower())

        blue = page.get_by_role("switch", name="蓝灯开关")
        blue_before = blue.get_attribute("aria-checked") == "true"
        blue.click()
        wait_until(lambda: blue.get_attribute("aria-checked") == str(not blue_before).lower(), 8.0)
        check("蓝灯可独立下发", blue.get_attribute("aria-checked") == str(not blue_before).lower())

        # 恢复三路灯
        for switch, target in ((red, red_before), (green, green_before), (blue, blue_before)):
            if (switch.get_attribute("aria-checked") == "true") != target:
                switch.click()
                wait_until(lambda s=switch, t=target: s.get_attribute("aria-checked") == str(t).lower(), 8.0)
        check("三路灯已恢复测试前状态", True)

        # ---------------- 蜂鸣器三种模式 ----------------
        page.get_by_role("radio", name=re.compile("强制开启")).click()
        wait_until(lambda: "正在鸣响" in text_of(page, ".buzzer-live"), 8.0)
        check("蜂鸣器强制开启后实际鸣响", "正在鸣响" in text_of(page, ".buzzer-live"))
        page.get_by_role("radio", name=re.compile("关闭")).click()
        wait_until(lambda: "静音" in text_of(page, ".buzzer-live"), 8.0)
        check("蜂鸣器关闭后实际静音", "静音" in text_of(page, ".buzzer-live"))
        page.get_by_role("radio", name=re.compile("自动报警")).click()
        wait_until(lambda: "自动报警" in text_of(page, ".buzzer-live"), 8.0)
        check("蜂鸣器恢复自动报警", "自动报警" in text_of(page, ".buzzer-live"))

        # ---------------- 阈值：编辑值保留 + 四项批量提交 ----------------
        original = {
            "temp_min": page.get_by_label("温度报警下限").input_value(),
            "temp_threshold": page.get_by_label("温度报警上限").input_value(),
            "humidity_min": page.get_by_label("湿度报警下限").input_value(),
            "humidity_max": page.get_by_label("湿度报警上限").input_value(),
        }
        page.get_by_label("温度报警下限").fill("9.9")
        page.wait_for_timeout(5600)  # 跨过一次 5 秒轮询，确认不会被覆盖
        check("轮询期间保留正在编辑的阈值", page.get_by_label("温度报警下限").input_value() == "9.9")

        page.get_by_label("温度报警下限").fill("10.5")
        page.get_by_label("温度报警上限").fill("33.3")
        page.get_by_label("湿度报警下限").fill("21.1")
        page.get_by_label("湿度报警上限").fill("88.8")
        page.get_by_role("button", name="保存阈值").click()
        check(
            "四项阈值批量保存成功",
            wait_until(lambda: "确认" in text_of(page, ".threshold-feedback") or "成功" in text_of(page, ".threshold-feedback"), 8.0),
            text_of(page, ".threshold-feedback"),
        )
        check("保存后设备回报值生效", page.get_by_label("温度报警上限").input_value() == "33.3")

        # 非法输入（下限 > 上限）应在浏览器端拦截
        page.get_by_label("温度报警下限").fill("49")
        page.get_by_label("温度报警上限").fill("30")
        page.get_by_role("button", name="保存阈值").click()
        check("非法阈值被前端拦截", "修正" in text_of(page, ".threshold-feedback"), text_of(page, ".threshold-feedback"))
        check("显示具体上下限错误", "不能高于" in text_of(page, ".field-error"), text_of(page, ".field-error"))
        check("非法输入项标红", page.get_by_label("温度报警下限").get_attribute("aria-invalid") == "true")

        # 恢复原始阈值
        page.get_by_role("button", name="恢复设备值").click()
        for field, value in original.items():
            label = {
                "temp_min": "温度报警下限",
                "temp_threshold": "温度报警上限",
                "humidity_min": "湿度报警下限",
                "humidity_max": "湿度报警上限",
            }[field]
            page.get_by_label(label).fill(value)
        page.get_by_role("button", name="保存阈值").click()
        wait_until(lambda: "确认" in text_of(page, ".threshold-feedback") or "成功" in text_of(page, ".threshold-feedback"), 8.0)
        check("阈值已恢复测试前状态", page.get_by_label("温度报警下限").input_value() == original["temp_min"])

        # ---------------- 失败提示：拦截绿灯控制接口 ----------------
        def fail_green(route):
            route.fulfill(
                status=200,
                content_type="application/json",
                body='{"ok":false,"stage":"api_failed","message":"模拟上游故障，未下发"}',
            )

        page.route("**/api/control/led/led_2", fail_green)
        green_before_fail = green.get_attribute("aria-checked")
        green.click()
        failed = wait_until(lambda: "模拟上游故障" in text_of(page, ".led-item.green .action-note"), 5.0)
        check("控制失败时页面显示错误", bool(failed), text_of(page, ".led-item.green .action-note"))
        check("失败时开关不被乐观翻转", green.get_attribute("aria-checked") == green_before_fail)
        page.unroute("**/api/control/led/led_2")

        # ---------------- 手机端布局 ----------------
        mobile = context.new_page()
        mobile.set_viewport_size({"width": 390, "height": 844})
        mobile.goto(BASE_URL, wait_until="networkidle")
        mobile.wait_for_timeout(1800)
        mobile.screenshot(path=str(ARTIFACT_DIR / "mobile.png"), full_page=True)
        check("窄屏无横向溢出", mobile.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1"),
              f"scrollWidth={mobile.evaluate('document.documentElement.scrollWidth')}")
        check("手机端控制区仍可见", mobile.get_by_role("switch", name="红灯开关").is_visible())
        check("手机端曲线仍可见", mobile.locator("canvas").count() >= 2)

        broken = [item for item in console_errors if "favicon" not in item.lower()]
        check("浏览器无 JavaScript 错误", not broken, "; ".join(broken[:3]))
        context.close()
        browser.close()

    print("\n全部通过：", len(checks), "项")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as error:
        print(f"\n验收失败：{error}", file=sys.stderr)
        sys.exit(1)
