# OneNET CMake 构建 / OneNET CMake build

目标芯片 / Target MCU — STM32F407ZGTx

## 构建 / Build

需要 Python 3、CMake 3.20 或更新版本、Ninja 和带 newlib-nano 的 GNU Arm 工具链。在工程根目录运行以下命令。

Requires Python 3, CMake 3.20 or newer, Ninja, and the GNU Arm toolchain with newlib-nano. Run these commands from the project root.

```powershell
if (!(Test-Path User/onenet/onenet_config.h)) { Copy-Item User/onenet/onenet_config.example.h User/onenet/onenet_config.h }
python check_build_env.py
cmake -S . -B build-cmake -G Ninja "-DCMAKE_TOOLCHAIN_FILE=cmake/arm-none-eabi-gcc.cmake" -DCMAKE_BUILD_TYPE=Debug
cmake --build build-cmake
```

## VS Code

按 `Ctrl+Shift+B` 构建。连接 DAPLink 后，运行「DAPLink: 构建并烧录 OneNET」任务，使用 OpenOCD 烧录并校验。选择「Orbit: STM32F407ZG (DAPLink)」并按 `F5`，可烧录并在 `main` 停下。

Press `Ctrl+Shift+B` to build. With DAPLink connected, run the “DAPLink: 构建并烧录 OneNET” task to flash and verify using OpenOCD. Select “Orbit: STM32F407ZG (DAPLink)” and press `F5` to flash and stop at `main`.

## 产物 / Outputs

| 路径 / Path | 用途 / Purpose |
| --- | --- |
| `build-cmake/OneNET.elf` | 带调试符号的固件 / Firmware with debug symbols |
| `build-cmake/OneNET.hex` | 带地址的 Intel HEX 固件 / Addressed Intel HEX image |
| `build-cmake/OneNET.bin` | 起始地址为 `0x08000000` 的原始固件 / Raw image starting at `0x08000000` |
| `build-cmake/OneNET.map` | 链接布局和符号 / Link layout and symbols |

