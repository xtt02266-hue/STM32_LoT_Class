# 交接文档：云岚环境监控中枢

更新日期：2026-12-01  
项目目录：`D:\Users\lenovo\Desktop\STM32-OneNET\web-dashboard`

## 0. 一句话状态

前后端源码、配置模板、Windows 启动脚本和 README 已完成；模拟模式已验收，真实设备红灯测试也已执行一次并通过，红灯已恢复为关闭。当前本地服务以真实 OneNET 模式运行，待接手人决定是否继续使用或轮换密钥。

## 1. 项目定位

在现有 STM32F407 + DHT11 + ESP8266 + OneNET 课设上增加一个自建 Web 控制台，不替换原有设备接入方式。

```text
上行：DHT11 → STM32F407 → ESP8266(MQTT/OneJSON) → OneNET → FastAPI → 浏览器
下行：浏览器 → FastAPI → OneNET set-device-property → STM32F407 → set_reply + 属性回报
```

- 前端：Vue 3 + Vite + ECharts
- 后端：Python FastAPI + httpx
- OneNET 产品：`86XzdyZ2xJ`
- OneNET 设备：`stm32f407_01`
- 默认地址：`http://127.0.0.1:8000`
- 固件未修改；设备仍按原逻辑约每 5 秒上报温湿度。

## 2. 当前运行状态

- 服务地址：`http://127.0.0.1:8000`
- API 文档：`http://127.0.0.1:8000/api/docs`
- 当前模式：真实 OneNET 模式（`MOCK_MODE=false`）
- 当前鉴权：用户级 AccessKey，资源 `userid/458253`
- 最近检查：设备 `live`，最后上报约在数秒内；红灯关闭、绿灯关闭、蓝灯关闭
- 蜂鸣器：自动模式（`buzzer_mode=2`），当前静音
- 阈值：温度 `0 / 30`，湿度 `0 / 100`
- 真实请求客户端已设置 `trust_env=False`，绕过本机不兼容的 Windows 系统代理。

当前 `.env` 中保存了本地测试用 AccessKey。该文件已被 `.gitignore` 忽略，**不要提交、截图或转发**。

## 3. 已实现功能

- 顶部：项目名、设备名、后端连接状态、数据状态、最后上报时间。
- 温湿度卡片：一位小数和单位；无数据为 `—`；陈旧时保留最后读数并标明更新时间。
- 历史曲线：温度/湿度双图；默认 30 分钟，支持 15/30/60 分钟；按上报时间排序；悬浮显示时间和值；遵守单页 100 条限制并自动分页；轮询追加时按时间去重，保留相同数值的新时间点。
- 三路 LED：`led_1`、`led_2`、`led_3` 独立开关，一次只下发被点击字段；显示已回报、下发中、成功、失败、等待回报。
- 蜂鸣器：关闭 / 强制开启 / 自动报警三模式；单独显示 `buzzer_active`。
- 阈值：四项一次提交；前后端校验范围、1 位小数、下限 ≤ 上限；轮询期间不覆盖正在编辑的值。
- 回执：区分 OneNET 接口结果、设备 `set_reply` 回执、随后属性回报；只有设备回执成功才提示成功；属性未更新时显示等待，超时明确提示，并保留最后确认状态。
- 模拟模式：带醒目「模拟数据 / MOCK」标识，不访问 OneNET、不控制设备；无密钥也能完整验收。

## 4. 关键目录

```text
web-dashboard/
├─ .env.example                 # 配置模板
├─ .env                         # 本地真实配置（被忽略，勿提交）
├─ README.md                    # 使用说明与完整验证记录
├─ HANDOFF.md                   # 本交接文档
├─ setup.ps1                    # 安装依赖、构建前端
├─ start.ps1                    # 启动 FastAPI
├─ backend/
│  ├─ app/
│  │  ├─ config.py              # 环境变量与配置
│  │  ├─ fields.py              # 物模型字段和字符串值解析
│  │  ├─ schemas.py             # 下发参数校验
│  │  ├─ onenet.py              # OneNET 应用侧客户端
│  │  ├─ mock.py                # 模拟设备与历史数据
│  │  └─ main.py                # 路由、回执状态、静态托管
│  └─ tests/                    # pytest 17 个测试
├─ frontend/
│  ├─ src/App.vue               # 页面布局和业务状态
│  ├─ src/components/           # 读数卡、历史曲线
│  ├─ src/api.js
│  └─ dist/                     # 已构建产物
├─ e2e/
│  ├─ verify_dashboard.py       # 模拟模式 32 项 E2E
│  └─ verify_real_red_led.py    # 真实红灯 E2E
└─ artifacts/                   # 截图和真实测试报告（被忽略）
```

## 5. 启动方式

首次安装或重建依赖：

```powershell
cd D:\Users\lenovo\Desktop\STM32-OneNET\web-dashboard
powershell -ExecutionPolicy Bypass -File .\setup.ps1
```

如果还要运行测试：

```powershell
powershell -ExecutionPolicy Bypass -File .\setup.ps1 -WithDev
```

日常启动：

```powershell
cd D:\Users\lenovo\Desktop\STM32-OneNET\web-dashboard
powershell -ExecutionPolicy Bypass -File .\start.ps1
```

浏览器打开 `http://127.0.0.1:8000`。  
修改 `.env` 后必须重启后端才会生效。

如果自动选择的 Python 不对，可显式指定 Windows 原生 Python：

```powershell
.\setup.ps1 -PythonExe "C:\Users\lenovo\AppData\Local\Programs\Python\Python39\python.exe"
```

**不要使用 MSYS/MinGW 的 `C:\msys64\mingw64\bin\python.exe` 创建本项目 venv**：其平台标签与 PyPI 的 `pydantic-core` wheel 不匹配，会触发源码编译并失败。

## 6. 配置与鉴权

配置文件：`web-dashboard\.env`。

当前用户级配置：

```dotenv
MOCK_MODE=false
ONENET_PRODUCT_ID=86XzdyZ2xJ
ONENET_DEVICE_NAME=stm32f407_01
ONENET_ACCESS_KEY=本地密钥
ONENET_AUTH_RESOURCE=userid/458253
```

如果改用产品级 AccessKey：

```dotenv
ONENET_ACCESS_KEY=产品级密钥
ONENET_AUTH_RESOURCE=products/86XzdyZ2xJ
```

如果改用预生成授权串：

```dotenv
ONENET_AUTHORIZATION="version=2022-05-01&res=...&et=...&method=sha1&sign=..."
```

注意：

- 这里的 AccessKey 是 **OneNET 应用侧凭据**，不是固件里的设备 MQTT Token。
- 账号需要同时有读取属性和设置属性权限。
- 当前密钥曾出现在对话中。若它是长期有效密钥，建议在 OneNET 控制台轮换，轮换后只更新本地 `.env`。
- 后端默认只监听 `127.0.0.1`，没有内置用户系统，不能直接暴露公网。

## 7. API 与回执

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/health` | 模式、鉴权是否配置、服务时间 |
| GET | `/api/overview` | 最新属性、设备新鲜度、传感器、控制回报 |
| GET | `/api/history?minutes=30` | 5–120 分钟历史，后端分页 |
| POST | `/api/control/led/{identifier}` | `led_1`/`led_2`/`led_3`，body `{"value": true}` |
| POST | `/api/control/buzzer` | body `{"mode": 0\|1\|2}` |
| POST | `/api/control/thresholds` | 四项阈值一次提交 |

控制结果用 `ok` 和 `stage` 区分：

- `confirmed`：设备回执 200，属性回报已匹配。
- `awaiting_report`：回执 200，但属性尚未更新，继续轮询。
- `receipt_failed`：收到设备回执但 `code != 200`。
- `receipt_missing`：OneNET 受理但未收到设备回执。
- `api_failed`：OneNET 请求或业务错误。

OneNET 接口：

- `GET /thingmodel/query-device-property`
- `GET /thingmodel/query-device-property-history`
- `POST /thingmodel/set-device-property`

鉴权版本 `2022-05-01`；最新属性和历史接口的值常为字符串，后端按字段类型解析；历史接口 `limit` 最大 100，后端按 `offset` 翻页。

## 8. 验证记录

### 后端测试

```powershell
.\.venv\Scripts\python.exe -m pytest backend\tests -q
```

结果：**17 passed**。覆盖接口字段、历史分页、LED/蜂鸣器/阈值、非法输入、无鉴权 503、回执状态、OneNET 签名与请求结构等。

### 模拟模式 E2E

```powershell
.\.venv\Scripts\python.exe .\e2e\verify_dashboard.py
```

结果：**32 项全部通过**。覆盖页面、卡片、两条曲线、三路 LED、蜂鸣器三模式、阈值编辑保留与批量保存、非法输入、失败提示、手机端无横向溢出、无 JS 错误。

### 真实设备红灯 E2E

报告：`artifacts/real-red-led-20261201-215437.json`  
截图：`artifacts/real-red-led.png`

实际结果：

- 模式 `onenet`，`mock=false`，鉴权已配置。
- 设备 `live`，测试前红灯 `led_1=false`。
- OneNET 设置接口 `code=0, msg=succ`。
- 设备回执 `id=19, code=200, msg=success`。
- 属性回报确认 `led_1=true`。
- 恢复请求设备回执 `id=20, code=200`。
- 最终状态 `led_1=false`，三灯均关闭。

## 9. 真实测试复现

设备在线、后端真实模式运行后：

```powershell
cd D:\Users\lenovo\Desktop\STM32-OneNET\web-dashboard
$env:REAL_DEVICE_E2E = "1"
.\.venv\Scripts\python.exe .\e2e\verify_real_red_led.py
```

脚本会：

1. 检查非 mock、鉴权已配置、设备状态为 `live`；
2. 记录测试前红灯状态；
3. 通过页面开关翻转红灯；
4. 检查 HTTP 响应、设备回执 `code=200`、页面最终回报；
5. 在 `finally` 中恢复原状态；
6. 写入 `artifacts/real-red-led-*.json` 和截图。

如果恢复失败，脚本会打印警告；此时应立即在 OneNET 控制台手动关闭红灯。

## 10. 已知限制

- OneNET 当前接口没有简化的“设备在线”字段；页面用最后上报时间推断，超过 `DATA_STALE_SECONDS=30` 判为陈旧。
- 历史最多保留 `HISTORY_MAX_POINTS=1200` 个点；更长时间范围会分页/降采样。
- 设备控制设置只在 STM32 运行内存中，设备重启会恢复固件默认值：三灯关闭、蜂鸣器自动、温度 0–30 °C、湿度 0–100 %RH。
- 模拟状态也只存在内存中，重启后端即重置。
- 没有内置登录、HTTPS、限流或角色权限。公网演示前必须增加反向代理 HTTPS、只读/操作者分离、CSRF 防护和访问审计。
- 测试用 AccessKey 曾出现在对话中，建议轮换。

## 11. 交接清单

- [x] 前后端源码与构建产物
- [x] `.env.example` 与 Windows 安装/启动脚本
- [x] README、本交接文档
- [x] pytest 17 通过
- [x] 模拟 E2E 32 项通过
- [x] 真实红灯测试一次通过并恢复
- [ ] 轮换对话中暴露的 AccessKey（建议）
- [ ] 决定长期部署方式；若公网，补 HTTPS 和权限隔离
- [ ] 后续如改动固件默认值，同步 README 和模拟器默认状态

## 12. 参考

- [README.md](README.md)
- [OneNET API 安全鉴权](https://iot.10086.cn/doc/iot_platform/book/api/auth.html)
- [最新属性](https://iot.10086.cn/doc/aiot/fuse/detail/1463)
- [属性历史](https://iot.10086.cn/doc/aiot/fuse/detail/1422)
- [属性设置](https://iot.10086.cn/doc/aiot/fuse/detail/1418)
