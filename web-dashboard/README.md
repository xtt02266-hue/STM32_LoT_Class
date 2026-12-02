# 云岚环境监控中枢

基于现有 STM32F407 + DHT11 + ESP8266 + OneNET 课设的自建 Web 温湿度监控与设备控制台。设备继续通过 MQTT/OneJSON 向 OneNET 上报；浏览器只访问本地 FastAPI 后端，由后端调用 OneNET 应用侧 API 读取属性和下发控制。

> 交接状态、当前运行配置、验证结果和下一步见 [HANDOFF.md](HANDOFF.md)。

- 前端：Vue 3 + Vite + ECharts
- 后端：Python FastAPI + httpx
- 数据/控制：OneNET 物模型（产品 `86XzdyZ2xJ`，设备 `stm32f407_01`）
- 默认监听：`127.0.0.1:8000`，仅本机访问
- 模拟模式：`MOCK_MODE=true`，无需密钥和开发板即可验收全部交互

![桌面端（模拟模式）](../docs/dashboard.png)

## 1. 功能

- 顶部状态栏：项目名、设备名、后端连接状态、数据新鲜度、最后上报时间。
- 温度/湿度卡片：保留 1 位小数和单位；无数据时显示 `—`；断线时保留最后一次读数并标记更新时间。
- 历史曲线：温度、湿度各一张；默认最近 30 分钟；按 OneNET 上报时间排序；悬浮显示时间和值；支持 15/30/60 分钟切换；遵守单页 100 条限制并由后端分页。
- 页面打开后读取历史，随后约每 5 秒读取最新属性并按时间去重追加；相同数值的不同上报时间会保留为新点。
- 三路 LED：`led_1` 红、`led_2` 绿、`led_3` 蓝，三个独立开关，每次只下发被点击的字段；显示设备回报状态、下发中、成功/失败，不做乐观翻转。
- 蜂鸣器：`buzzer_mode` 三种模式（0 关闭、1 强制开启、2 自动报警），旁边单独显示 `buzzer_active` 实际鸣响状态。
- 报警阈值：温度上下限、湿度上下限四项一次提交；前后端都校验范围、最多 1 位小数、下限 ≤ 上限；5 秒轮询期间不会覆盖正在编辑的输入。
- 回执处理：严格区分 OneNET 接口结果、设备执行回执、设备属性回报；只有收到设备成功回执才提示成功，属性未更新时显示“等待设备回报”，超时明确提示，并保留最后确认状态。
- 模拟模式：页面顶部有醒目的“模拟数据 / MOCK”横幅，不会访问 OneNET，也不会控制真实开发板。

## 2. 数据链路

```text
上行：DHT11 → STM32F407 → ESP8266(MQTT/OneJSON) → OneNET → FastAPI → 浏览器
下行：浏览器 → FastAPI → OneNET set-device-property → STM32F407 → set_reply + 属性回报
```

- STM32 固件仍按原逻辑约每 5 秒上报 `CurrentTemperature`、`CurrentHumidity`、`temp_threshold`。
- 设备收到属性设置后向 `.../thing/property/set_reply` 回复 `code=200`，并立即回报全部设置；后端把 OneNET `set-device-property` 同步响应里的 `data` 当作设备回执。
- 后端在拿到成功回执后再查询一次最新属性：匹配则 `confirmed`，不匹配则 `awaiting_report`，由前端继续轮询直到超时。

## 3. 目录

```text
web-dashboard/
├─ .env.example                 # 配置模板（复制为 .env）
├─ .gitignore
├─ README.md
├─ setup.ps1                    # 首次安装：venv、后端依赖、前端依赖和构建
├─ start.ps1                    # 启动 FastAPI，默认 127.0.0.1:8000
├─ backend/
│  ├─ requirements.txt          # 运行依赖
│  ├─ requirements-dev.txt      # pytest / Playwright
│  ├─ app/
│  │  ├─ config.py              # 环境变量、产品/设备约束
│  │  ├─ fields.py              # 物模型字段与字符串值解析
│  │  ├─ schemas.py             # 下发请求校验
│  │  ├─ onenet.py              # OneNET 应用侧 API 客户端
│  │  ├─ mock.py                # 模拟设备/模拟历史
│  │  └─ main.py                # FastAPI 路由、回执状态机、静态页面托管
│  └─ tests/
│     ├─ conftest.py             # 允许从项目根目录运行 pytest
│     ├─ test_api.py             # 后端接口与校验测试
│     └─ test_onenet_client.py   # OneNET 客户端离线测试（MockTransport）
├─ frontend/
│  ├─ src/App.vue               # 页面布局与业务状态
│  ├─ src/components/MetricCard.vue
│  ├─ src/components/HistoryChart.vue
│  ├─ src/api.js
│  ├─ src/styles.css
│  └─ dist/                     # npm run build 产物（被忽略，本地生成）
├─ e2e/
│  ├─ verify_dashboard.py       # 模拟模式 32 项端到端验收
│  └─ verify_real_red_led.py    # 真实设备红灯 E2E（默认拒绝运行）
└─ artifacts/                   # 验证截图与报告（被忽略，本地生成）
```

## 4. 环境要求

- Windows 10/11，PowerShell 5.1+ 或 PowerShell 7。
- Node.js 20+（实测 Node 24.15.0、npm 11.12.1）。
- Python 3.9–3.12；推荐 3.10+。当前验证环境为 Windows 原生 Python 3.9.12。
- **不要使用 MSYS/MinGW 的 `C:\msys64\mingw64\bin\python.exe` 创建本项目的 venv。** 该解释器平台标签是 mingw，PyPI 的 `pydantic-core` 没有对应 wheel，会尝试源码编译并因 Cargo 版本过旧失败。`setup.ps1` 会优先选择 Windows 原生 Python。
- 真实设备测试需要本机 Chrome（默认路径 `C:\Program Files\Google\Chrome\Application\chrome.exe`）。

## 5. 快速开始（模拟模式）

在 PowerShell 中：

```powershell
cd D:\Users\lenovo\Desktop\STM32-OneNET\web-dashboard

# 首次安装；如自动探测 Python 不对，用 -PythonExe 指定原生 Windows Python
powershell -ExecutionPolicy Bypass -File .\setup.ps1

# 启动
powershell -ExecutionPolicy Bypass -File .\start.ps1
```

打开 **http://127.0.0.1:8000/**

`.env.example` 默认 `MOCK_MODE=true`。`setup.ps1` 会在 `.env` 不存在时自动复制模板，页面顶部应出现“模拟数据 / MOCK”横幅。

停止服务：在启动窗口按 `Ctrl+C`。模拟设备状态保存在内存中，重启后端即恢复为出厂模拟值（三灯关闭、蜂鸣器自动、阈值 0/30/0/100）。

### 手动安装（不用脚本）

```powershell
cd D:\Users\lenovo\Desktop\STM32-OneNET\web-dashboard

# 用 Windows 原生 Python，例如：
& "$env:LOCALAPPDATA\Programs\Python\Python39\python.exe" -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt

cd frontend
npm install
npm run build
cd ..

Copy-Item .env.example .env
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

### 前端开发模式

后端：

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000
```

另一个终端：

```powershell
cd frontend
npm run dev
```

访问 **http://127.0.0.1:5173/**。Vite 已把 `/api` 代理到 `127.0.0.1:8000`；后端默认 CORS 也允许该来源。生产式本地运行时直接由 FastAPI 托管 `frontend/dist`。

## 6. 配置

配置文件：**`web-dashboard/.env`**（由 `.env.example` 复制，已被 `.gitignore` 忽略）。修改后需重启后端。

| 变量 | 默认 | 说明 |
|---|---|---|
| `MOCK_MODE` | `true` | `true` 使用本地模拟器，不访问 OneNET；真实设备必须设为 `false` |
| `ONENET_PRODUCT_ID` | `86XzdyZ2xJ` | 产品 ID，后端只允许该产品 |
| `ONENET_DEVICE_NAME` | `stm32f407_01` | 设备名，后端只允许该设备 |
| `ONENET_ACCESS_KEY` | 空 | OneNET 应用侧 AccessKey（不是设备 MQTT Token） |
| `ONENET_AUTH_RESOURCE` | `products/86XzdyZ2xJ` | 应用侧签名的资源路径 |
| `ONENET_AUTHORIZATION` | 空 | 可选，直接提供已生成的 authorization；设置后优先于 AccessKey |
| `ONENET_API_BASE` | `https://iot-api.heclouds.com` | OneNET API 地址 |
| `ONENET_REQUEST_TIMEOUT` | `15` | 单次 API 请求超时（秒） |
| `DATA_STALE_SECONDS` | `30` | 超过该秒数未上报即判定“数据陈旧” |
| `CONTROL_REPORT_TIMEOUT` | `10` | 等待设备属性回报的超时（秒） |
| `HISTORY_MAX_POINTS` | `1200` | 一张历史曲线最多保留的点数 |
| `CORS_ORIGINS` | `http://127.0.0.1:5173,...` | 仅开发模式需要的跨域来源，逗号分隔 |
| `APP_HOST` / `APP_PORT` | `127.0.0.1` / `8000` | `start.ps1` 读取的监听地址/端口 |

### 应用侧鉴权与设备 Token 的区别

- **设备 MQTT Token** 在固件 `User\onenet\onenet_config.h` 中配置，只用于 STM32/ESP8266 连接 OneNET MQTT，不能用于这里。
- **应用侧 AccessKey** 属于 OneNET 账号/产品，用于后端调用 HTTPS API。本项目的推荐方式是产品级资源：

```dotenv
MOCK_MODE=false
ONENET_ACCESS_KEY=你的应用侧AccessKey
ONENET_AUTH_RESOURCE=products/86XzdyZ2xJ
```

- 如果使用主用户 AccessKey，则资源改为 `userid/{你的用户ID}`。
- 后端按 OneNET 2022-05-01 版本生成 `authorization`，对 AccessKey 先做 Base64 解码，再计算 HMAC-SHA1；AccessKey 只保存在本地 `.env`，不会返回前端，也不会写入日志。
- 也可直接粘贴预生成 token：

```dotenv
ONENET_AUTHORIZATION="version=2022-05-01&res=products%2F86XzdyZ2xJ&et=...&method=sha1&sign=..."
```

注意 `.env` 中的值包含 `&`，需用英文引号包住整行值。

### 获取密钥

在 OneNET 控制台对应产品/账号中获取应用侧 AccessKey，并确认该账号对产品 `86XzdyZ2xJ` 有设备读取和属性设置权限。接口与鉴权细节以官方文档为准：

- [OneNET API 安全鉴权](https://iot.10086.cn/doc/iot_platform/book/api/auth.html)
- [最新属性查询](https://iot.10086.cn/doc/aiot/fuse/detail/1463)
- [属性历史查询](https://iot.10086.cn/doc/aiot/fuse/detail/1422)
- [属性设置](https://iot.10086.cn/doc/aiot/fuse/detail/1418)

## 7. 真实设备模式

1. 确认 OneNET 控制台中 `stm32f407_01` 在线，且最近几分钟有温湿度上报；设备固件已能正常执行三路 LED、蜂鸣器和阈值设置。
2. 编辑 `web-dashboard/.env`：`MOCK_MODE=false`，填写 `ONENET_ACCESS_KEY` 和 `ONENET_AUTH_RESOURCE`。
3. 重启后端，确认页面不再显示“模拟数据”，顶部状态为“数据实时”或“数据陈旧”。如果显示 503，后端会明确提示未配置鉴权。
4. 打开页面，先核对温度/湿度卡片和三路 LED 的回报状态与 OneNET 控制台一致；**只有用户主动点击开关才会下发**。

### 真实红灯端到端测试

脚本会读取红灯测试前状态，通过网页开关翻转一次，检查 OneNET 接口、设备回执（`code=200`）和属性回报，并在 `finally` 中恢复原状态。默认拒绝运行，必须显式确认：

```powershell
cd D:\Users\lenovo\Desktop\STM32-OneNET\web-dashboard
$env:REAL_DEVICE_E2E = "1"

# 后端需已以真实模式运行在 127.0.0.1:8000
.\.venv\Scripts\python.exe e2e\verify_real_red_led.py
```

- 只操作 `led_1`，不操作蜂鸣器/阈值。
- 脚本要求后端为非模拟模式、已配置鉴权，且 overview 判定设备数据为 `live`；否则拒绝运行，避免在设备离线/数据陈旧时误操作。
- 报告写入 `artifacts/real-red-led-*.json`，截图 `artifacts/real-red-led.png`。
- 若恢复失败，脚本会打印醒目警告；此时请立即在 OneNET 控制台手动恢复红灯。
- 不要在其他程序正在控制设备时运行。

> **当前交付状态：真实设备红灯测试已于 2026-12-01 21:54 通过一次。** 使用用户级 AccessKey（资源 `userid/458253`）连接 `stm32f407_01`，设备状态为 `live`；红灯由关到开，收到设备回执 `code=200`，属性回报确认后自动恢复为关。报告见 `artifacts/real-red-led-20261201-215437.json`。密钥只保存在本地 `.env`，未写入本文档。

## 8. 后端 API

启动后可在 **http://127.0.0.1:8000/api/docs** 查看 OpenAPI 文档。

| 方法 | 路径 | 说明 |
|---|---|---|
| `GET` | `/api/health` | 模式、产品/设备、鉴权是否配置、服务时间 |
| `GET` | `/api/overview` | 最新属性、设备新鲜度、传感器、LED/蜂鸣器/阈值回报 |
| `GET` | `/api/history?minutes=30` | 最近 5–120 分钟温湿度历史；单页 100 条，后端自动分页 |
| `POST` | `/api/control/led/{identifier}` | `identifier` 只能是 `led_1`/`led_2`/`led_3`；body `{"value": true}` |
| `POST` | `/api/control/buzzer` | body `{"mode": 0\|1\|2}` |
| `POST` | `/api/control/thresholds` | body 同时包含 `temp_min`、`temp_threshold`、`humidity_min`、`humidity_max` |

控制接口成功和失败都可能返回 HTTP 200，用 `ok` 与 `stage` 区分：

| `stage` | 含义 | 页面表现 |
|---|---|---|
| `confirmed` | 设备回执 200，且最新属性已匹配目标 | 下发成功 |
| `awaiting_report` | 设备回执 200，但属性尚未更新 | 等待设备回报，继续轮询；超时后明确提示 |
| `receipt_failed` | 收到设备回执但 `code != 200` | 显示设备拒绝原因 |
| `receipt_missing` | OneNET 受理但未收到设备回执 | 提示设备可能离线 |
| `api_failed` | OneNET 接口请求/业务错误 | 提示接口失败，不提示下发成功 |

其他错误：

- `422`：请求字段/范围/精度/上下限校验失败，`error.fields` 给出字段级信息。
- `503`：真实模式未配置鉴权，或 OneNET 配置错误。
- `502`：读取 OneNET 属性/历史失败。

## 9. 测试与验证记录

验证环境：Windows，Chrome 158.0.8127.38，Node 24.15.0，Python 3.9.12（Windows 原生），2026-12-01。

首次运行测试前安装测试依赖（`setup.ps1` 默认只装运行依赖）：

```powershell
.\.venv\Scripts\python.exe -m pip install -r backend\requirements-dev.txt
```

### 后端测试

```powershell
cd D:\Users\lenovo\Desktop\STM32-OneNET\web-dashboard
.\.venv\Scripts\python.exe -m pytest backend\tests -q
```

结果：**17 passed**。覆盖 health/overview、历史分页与参数、三路 LED、蜂鸣器三模式、阈值批量保存、范围/精度/上下限/类型/额外字段校验、OneNET 失败回执、真实模式无鉴权 503、陈旧判定和字符串值解析；`test_onenet_client.py` 还离线验证了 2022-05-01 签名、`data.list` 兼容、历史 100 条/页翻页、属性设置请求体与设备回执、401/业务错误映射和只允许可写字段。

### 模拟模式 E2E

先以模拟模式启动后端，再运行：

```powershell
.\.venv\Scripts\python.exe e2e\verify_dashboard.py
```

结果：**32 项全部通过**，包括：

- 页面标题、模拟数据标识、后端连接、设备名；
- 两张读数卡片、一位小数与单位；
- 两张 ECharts 曲线、默认 30 分钟、单页 ≤100 提示；
- 三路 LED 分别提交、等待属性回报并恢复；
- 蜂鸣器三种模式与实际鸣响/静音；
- 阈值编辑跨 5 秒轮询保留，四项批量保存并确认；
- 非法下限 > 上限被前端拦截并显示字段错误；
- 模拟 OneNET 上游失败时显示失败提示、开关不乐观翻转；
- 390px 手机端纵向布局、无横向溢出、控制区和曲线可见、无 JS 错误。

截图：

- 桌面端（模拟）：`artifacts/desktop.png`
- 手机端（模拟）：`artifacts/mobile.png`
- 真实红灯测试：`artifacts/real-red-led.png`

### 真实设备验证

**已于 2026-12-01 21:54 执行并通过一次真实红灯测试。**

- 后端运行模式：`onenet`，`mock=false`，`auth_configured=true`。
- 鉴权资源：`userid/458253`（用户级 AccessKey）。
- 测试前设备状态：`live`，最后上报距今约 5.4 秒；红灯 `led_1=false`。
- 下发请求：OneNET 返回 `code=0, msg=succ`。
- 设备回执：`id=19, code=200, msg=success`。
- 属性回报：`led_1=true`，页面确认成功。
- 恢复请求：设备回执 `id=20, code=200, msg=success`；最终确认 `led_1=false`，三灯均关闭。
- 报告：`artifacts/real-red-led-20261201-215437.json`
- 截图：`artifacts/real-red-led.png`

复现命令见第 7 节。脚本只操作 `led_1`，并要求后端非 mock、已配置鉴权、设备状态为 `live`，最后在 `finally` 中恢复原状态。

## 10. 安全与公网演示建议

当前版本定位为**本地运行**：

- 后端默认只绑定 `127.0.0.1`，没有内置登录/用户系统。
- OneNET AccessKey 只存在后端 `.env`，前端只看到处理后的温湿度和控制结果。
- 不要把 `.env`、`wheelhouse/`、日志或包含密钥的截图提交到仓库。
- 如需公网演示，必须增加 HTTPS 和访问控制，不能直接暴露当前端口：
  1. 用 Caddy/Nginx 提供 HTTPS，只监听 443，后端继续只监听内网地址。
  2. 区分角色：观众只允许 `GET /api/overview`、`GET /api/history` 和静态页面；操作者才允许 `POST /api/control/*`。可在反向代理层做 SSO/Basic Auth，或在后端增加会话/角色中间件与 CSRF 防护。
  3. 更简单的做法是部署两个实例：只读实例通过中间件禁用所有 `/api/control/*`，公开给观众；可操作实例放在 SSO 后面，仅操作者访问。
  4. 对控制接口做限流、审计和操作确认；观众页面隐藏或禁用控制区。
  5. 定期轮换 AccessKey，并限制 OneNET 密钥权限范围。

## 11. 常见问题

**页面提示“未配置 OneNET 应用鉴权”/503**
：真实模式下 `.env` 的 `ONENET_ACCESS_KEY` 为空或后端未重启。检查 `MOCK_MODE=false`，或先改回 `MOCK_MODE=true` 验证页面。

**OneNET 返回 502**
：查看后端日志中的 `code/msg`。常见原因：AccessKey 与资源不匹配、产品/设备名错误、账号无权限、设备未上报。日志不会打印密钥。

**真实模式日志为 `ConnectError`**
：Windows 可能配置了 Python 读取不到或无法使用的系统代理。项目已显式使用 `trust_env=False` 直连 OneNET；如果本机必须经过代理才能访问外网，请改为在系统层面配置可用的代理，或根据实际网络调整 `backend/app/onenet.py` 中的 HTTP 客户端。

**OneNET 返回 `10403 invalid authorization`**
：说明网络已通，但 AccessKey 被 OneNET 拒绝。优先确认：① 使用的是应用侧 AccessKey，不是设备 MQTT Token；② 产品级 AccessKey 对应 `products/86XzdyZ2xJ`，用户级 AccessKey 必须改用 `userid/{userId}`；③ 密钥未过期/删除，且账号有该产品权限。修改 `.env` 后需重启后端。

**设备数据陈旧**
：页面按最后上报时间推断新鲜度（OneNET 没有简单的“当前在线”接口）。检查 ESP8266 是否连上 Wi-Fi/MQTT、设备 MQTT Token 是否过期、固件是否仍在每 5 秒上报。

**点击开关提示“等待设备回报”后超时**
：OneNET 接口已受理且设备回执 200，但属性回报未在超时内到达。检查固件 `report_settings()` 是否在设置后上报，以及 `buzzer_active`/阈值字段是否完整。页面会保留最后确认值。

**PowerShell 禁止运行脚本**
：使用 `powershell -ExecutionPolicy Bypass -File .\setup.ps1`，或按第 5 节手动执行命令。

**pip 安装 pydantic-core 时尝试编译并失败**
：使用了 MSYS/MinGW Python。改用 Windows 原生 Python 创建 venv，或运行 `.\setup.ps1 -PythonExe "C:\...\python.exe"`。

**页面空白/提示前端未构建**
：在 `frontend` 目录执行 `npm install && npm run build`，再重启后端。开发模式请访问 Vite 的 5173 端口。

**`.env` 中的 authorization 不生效**
：值中有 `&`，需用英文引号包住；修改后重启后端。也可以只配置 AccessKey，让后端自动生成。

## 12. 已知限制

- 在线状态由最后上报时间推断，不是 OneNET 官方在线/离线状态。
- 历史曲线最多保留 `HISTORY_MAX_POINTS` 个点（默认 1200），每页最多 100 条；更长时间范围会降采样/分页。
- 设备控制设置保存在 STM32 运行内存，设备重启恢复固件默认值（三灯关闭、蜂鸣器自动、温度 0–30 °C、湿度 0–100 %RH）。网页打开时会读取实际回报，不会在加载时下发。
- 模拟模式的数据和设置只存在内存中，重启即重置。
- 当前没有内置用户认证；公网部署前必须按第 10 节加固。
- 真实设备 E2E 尚待用户提供应用侧鉴权后执行。

## 13. OneNET 接口说明

后端使用：

- `GET https://iot-api.heclouds.com/thingmodel/query-device-property`
- `GET https://iot-api.heclouds.com/thingmodel/query-device-property-history`
- `POST https://iot-api.heclouds.com/thingmodel/set-device-property`

- 最新属性/历史接口返回的布尔、数值、枚举通常是字符串，后端按 `fields.py` 中的字段类型解析，不能直接 `JSON.parse` 布尔。
- 历史接口 `limit` 最大 100，后端按 `offset` 翻页并按时间排序。
- 属性设置请求体固定为 `{"product_id": "...", "device_name": "...", "params": {...}}`，只允许本产品/本设备和物模型可写字段。
- 属性设置的 `data` 是设备 `set_reply`；`data.code=200` 才视为设备成功回执，随后再查询属性确认最终状态。

物模型标识符（大小写必须一致）：

`CurrentTemperature`、`CurrentHumidity`、`led_1`、`led_2`、`led_3`、`buzzer_mode`、`buzzer_active`、`temp_min`、`temp_threshold`、`humidity_min`、`humidity_max`。
