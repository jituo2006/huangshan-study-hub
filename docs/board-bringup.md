# 板卡首次接入与 Anki 串口增量

## 本次预期

1. 识别实物串口与既有启动日志，使用课程原始工程完成编译、下载、启动日志闭环。
2. 在相同构建骨架中启用 LVGL v9，主线程独占 UI；通信工作线程解析 v1 帧并维护应用模型，通过快照队列更新 UI，UI 回调只投递意图。
3. 电脑端 UART 适配只处理字节，业务桥接复用 AnkiRuntime；真实问题、答案、评价确认与下一张经过物理串口。板端不保存卡片或调度。
4. 断连后禁用业务按钮，不自动重放评价；结果不明时须在电脑核对。实际触摸和可见屏幕效果需要实物证据，不能用编译或日志替代。

## 环境与依据

- 课程提供的 `course_starter.zip`，归档 SHA256：`364efa73289e6217991354b297f00bda42a9d253fa2eb4a941fa3fb6b10b897e`。只导入必要 `project/`、`src/` 构建文件及其许可，不执行归档中的仓库初始化/全局配置脚本，也不以归档文档覆盖本项目规则。
- SDK v2.5.1：`421126d9f476ed8e2a6f0b0ca28a9f241c182e65`，来自 [OpenSiFli 官方仓库](https://github.com/OpenSiFli/SiFli-SDK/tree/v2.5.1)。首次调试使用了 data 内的临时 SDK/工具副本；现统一到用户通过 CodeKit 配置的 `~/SiFli-SDK/v2.5.1` 与 `~/.sifli`，不再维护项目内重复环境。原固件读回备份失败，只有重建固件与调试证据归档。
- 板型 `sf32lb52-lchspi-ulp`；其 BSP `bsp_pinmux.c` 指定 PA18/PA19 为 **USART1**，本次使用 `uart1`，不依照其他板型猜测引脚。
- 已识别 USB VID `1a86` / PID `7523`，本机端口 `/dev/cu.usbserial-1130`。端口是机器本地信息，运行配置放 `host/config.local.toml`。
- 初始实物日志为 SDK 2.5.1、`Hello world!`、RT-Thread MSH；实测 **1000000 8N1** 可读，115200 不可读。本次保留 1000000，修订协议中“初定 115200”的值。

## 配置增量依据

在课程原始例程通过后，`proj.conf` 增加 LVGL 适配与 v9、16/20/24 号字体、SDK 内置 16px CJK 字体和 cJSON；来自 SDK 自带 LVGL v9 例程和组件 Kconfig。主线程栈扩大以容纳 UI 调用；串口接收缓冲扩大到 4096。首次 LVGL 构建失败：缺少 `RT_USING_MEMHEAP`，且 SDK `app_mem.c` 将通用路径使用的 `mem_log` 声明放在 FINSH 条件内。依照官方 LVGL 例程启用 MEMHEAP、保留 FINSH 编译，在应用初始化时挂起其接收线程并清除其 RX 回调，确保应用工作线程独占串口接收；不修改 SDK。保留 BSP LCD/触摸/按键与供电配置，不重新配置电源键引脚。

## 串口握手

电脑在空闲时发送 `system.hello` 请求（新的电脑进程 session）；板卡回复相同 request_id，payload 含 `protocol=1`、`device_instance`、`firmware`、`capabilities`。此后板卡业务请求使用该 session；重连时发送 LF 清理半帧。`system.ping` 由板卡独立工作线程应答，不等待 UI。电脑在无待执行业务时发送 `snapshot.updated`，payload 为 `module=anki`、递增 `revision`、`view`。板卡仅接受当前 session 的递增快照，响应还须匹配待确认 request_id。电脑从不重发业务写请求。

UART 是首次接板调试链路。后续 BLE 代码与 Mac 进度页见 [蓝牙接入](anki-ble.md)；无线连接、吞吐和重连仍未实测。

## 安装、构建与使用

当前本机与 VS Code CodeKit 1.4.4 共用以下环境，不需要再运行 SDK 安装脚本：

| 位置 | 内容 | 是否保留 |
| --- | --- | --- |
| `~/SiFli-SDK/v2.5.1` | SDK、BSP，以及 RT-Thread/LVGL 等固件组件源码 | 保留，唯一 SDK |
| `~/.sifli` | SDK 配套 Python、ARM GCC、sftool 与官方环境状态 | 保留，与 CodeKit 共用 |
| 项目 `.venv` | 电脑端 Anki/Qt、BLE 与串口环境入口；本机链接到 `~/Library/Caches/StudyHub/host-venv` | 保留，用途独立于 SDK |
| 项目 `data/qt-runtime` | 旧环境的本机 Anki Qt 插件适配 | 保留归档，当前缓存目录中的环境直接使用自身插件 |
| 项目 `data/anki-sandbox`、`data/operations.sqlite3` | 测试词库、复习记录与写操作确认日志 | 保留，不能当构建缓存删除 |
| 项目 `data/firmware-archive/d931787` | 清理前已烧录固件及调试 ELF | 保留，供旧实测证据追溯 |

本机旧 Python 环境读取和卸载依赖文件时曾持续阻塞，原目录保存在忽略的 `data/venv-archive/host-before-working-restore`。当前环境按项目已有的 Anki、BLE 和 UART 版本清单重建，启动命令继续使用 `.venv/bin/python`。Anki 启动脚本在 macOS 使用 `~/Library/Caches/StudyHub/python` 保存生成字节码，词库与本地配置沿用既有位置。

从项目根目录构建：

```bash
bash scripts/build_firmware.sh
# 可选：原生 C 解码检查也使用同一个共享 SDK
python3 scripts/check_c_protocol.py
```

脚本默认选择 `~/SiFli-SDK/v2.5.1` 和 `~/.sifli`，检查版本后激活现有环境，再构建 `sf32lb52-lchspi-ulp`。其他机器可通过 `SIFLI_SDK_PATH` / `SIFLI_SDK_TOOLS_PATH` 指向已有安装，不自动另装一套 SDK。uv 需已安装；脚本兼容常用的 `~/.local/bin`。

CodeKit 报 `uv was not found in PATH` 时，先检查 uv 是否位于 `~/.local/bin/uv`。CodeKit 1.4.4 的构建/下载环境使用非交互登录 shell；macOS zsh 只在 `~/.zshrc` 加 PATH 时，该任务可能找不到 uv。可在 `~/.zprofile` 中为已有的 `~/.local/bin` 添加 PATH，再通过 CodeKit Compile 验证环境。下载日志中的 `finished with no exit code` 可能是环境准备失败，需检查前面的错误，不能据此认定烧录成功。

正常固件启动进入 Anki 界面，采用 SDK 默认 LCD 帧缓冲并启用 CO5300 TE 同步。色带测试和临时显示诊断配置已移除。屏幕连接器需要完整连接，启动、传输日志和驱动 ON 状态均需结合实物画面确认。此前黑屏排查过程保留在开发日志和测试报告中。

**RT-Thread 和 LVGL 的必要性：** 两者已经包含在 SDK 中，没有作为独立电脑应用安装。`rtos/rtthread` 提供固件线程、调度、队列、串口设备接口；`external/lvgl_v9` 提供屏幕、字体和触摸控件，另由 `middleware/lvgl` 对接板卡显示驱动。当前页面及线程架构直接依赖它们，移除会导致固件无法编译/运行。LVGL 9.4.0 是 SDK v2.5.1 自带的组件版本，不是额外升级 SDK。

清理范围仅为项目内临时 `data/SiFli-SDK`、`data/sifli-tools`、`data/uv-cache` 及旧 SDK 路径对应的构建缓存；用户 SDK、CodeKit 全局配置、Anki 环境和运行数据不随之删除。

下载前按 Ctrl+C 停止配套程序，确认端口没有串口监视器占用。使用生成脚本：

```bash
. "$HOME/SiFli-SDK/v2.5.1/export.sh"
bash firmware/project/build_sf32lb52-lchspi-ulp_hcpu/uart_download.sh /dev/cu.usbserial-1130
```

端口可能变化，应以当前 USB 设备为准。本次实际已识别和下载，不代表其他端口同样适用。两次原固件读回备份均失败（16MB 最后块超时、2MB CRC 行异常），没有可用原固件备份；保留可重建的课程原始例程，不谎称原始固件已安全备份。

电脑运行 Anki 与桥接两个进程（**同一时间只运行一个 review/serve/bridge**，避免争用调度和操作记录）：

```bash
.venv/bin/python -m pip install -r host/requirements-uart.txt
.venv/bin/python scripts/run_anki_sandbox.py --headless
# 另一个终端：本地配置为 mode="uart"、实际 serial_port、baudrate=1000000
PYTHONPATH=host/src .venv/bin/python -m studyhub anki bridge --config host/config.local.toml
```

板上 Start review → Show answer → Again/Hard/Good/Easy。评价得到真实确认后显示下一张并累计 Done；End 结束当前轮。卡片内容区可滚动。当前无到期卡时显示 All done，不能把无到期卡当接口故障。重启桥接可能让板卡随串口控制线复位；每次重建会话，原评价不重放。

发生未知评价：先退出 bridge，到 Anki 核对复习历史，再运行 `anki review`，按其提示输入 `ack` 明确结束未知轮次。原 UNKNOWN 记录不会改写为成功；不要删数据库绕过检查。停止 review 后重开 bridge。这个手动恢复入口不是板端自动重试。

## 本次真实结果与限制

- 原始课程例程下载成功，启动日志与 RGB 三色循环日志见 evidence；灯光外观未单独录像。
- 初次 Anki 固件曾在 main 的 rt_malloc 路径硬故障，且 LCD 打开期间 MSH 尚在收串口。补齐官方例程 MEMTRACE/RT-Thread 选项，并把应用接管 UART 放到 LCD 初始化之前后，复测完成 LCD/触摸初始化、UI ready 与 5 次合法握手。尚未单独隔离两项修改的因果，不将猜测写成唯一根因。
- 用户确认“能显示词卡并切换下一张”；串口记录中 Start、Reveal、Grade、End 均有成功。4 个板端 Grade 均 CONFIRMED，Anki 历史从 4 条到 8 条，对应 review ID 一致。
- 主机 42 项测试、C 解码器 17 项原生检查通过。C 原生检查用标准分配/复制函数代替 RT-Thread 内存接口，只证明同一解析源代码在这些输入上的行为。
- 初版固件完成上述 4 次评价；最后修正 empty 状态显示后重新构建/下载并恢复桥接，最终固件的再次手动评价与长期稳定性应单独记录。
- BLE 实物、双向 1KB 实物专项、串口丢确认/重连专项、10 次整机评价、字体完整覆盖均未执行；Todoist/天气未实现。内置 CJK 为子集，缺字仍需后续检测/扩充，不承诺任意词库完美显示。
