# Anki 蓝牙接入与 Mac 进度页

本次预期：黄山派作为 BLE Peripheral 广播 StudyHub，Mac 订阅 TX、写 RX；同一份 AnkiRuntime 继续调用实际 AnkiConnect。板端按钮产生的评价只有得到真实确认才计数。Mac 只读页展示 Anki 的牌组计数、词卡调度状态、复习次数、遗忘次数与间隔；有 FSRS 原生记忆状态时才显示，缺失不估算。板端布局保持可独立修改。

## 实现边界

- 使用项目已有三个 UUID 和 v1 UTF-8/LF 帧。BLE 写入使用带响应模式，握手从每片 20 字节开始。板端 `studyhub-0.4` 声明最多接收 244 字节后，Mac 再结合实际 MTU 选择写入大小。TX 通知仍最多 20 字节。BLE 回调只复制有界分片到队列，工作线程拼帧和分发。
- USB/UART 保留备用，BLE 与 UART 分开拼帧。一轮会话由先完成握手的链路占用，失联后清理拼帧并允许重新握手。不会把未知评价当作待重发消息。
- Mac 的 BLE 扫描按服务 UUID 和配置名称匹配，多个候选时要求明确选定设备。Mac 蓝牙暂时关闭或控制器状态未知时，桥接继续等待并重新扫描。此为近距离课程原型，首版无额外 GATT 认证；先使用隔离示例牌组。板端无 AnkiConnect 密钥，网页只绑定本机回环地址。
- Mac 进度是 Anki 原生只读数据；浏览器不直接调用 Anki、不写复习记录。板端复习与电脑进度显示可以并行，电脑的交互式本地预览不要同时评价。

预期验收区分：固件构建、Mac 真实 Anki 只读页、实物 BLE 广播/连接、1 KB 双向校验、触摸到真实评价、断连重连；未执行的项单独列出。

## 修改屏幕

在 VS Code 打开仓库里的 `firmware/` 文件夹，让 CodeKit 识别固件工程。打开 `src/ui/study_ui.c`，从 `study_ui_init()` 开始。用 `lv_obj_set_pos` 改位置，用 `lv_obj_set_size` 改尺寸。各处 `button()` 调用设置按钮坐标和文案，函数内部设置统一的圆角和颜色。`study_ui_update()` 生成评价名称和复习间隔。修改时保持 1～4 档动作的对应关系。UI 将点击绑定到当时的显示快照，避免旧点击应用到新卡。[界面源码](../firmware/src/ui/study_ui.c)

`studyhub-0.4` 的词卡正文使用 28px 思源黑体粗体，水平与短文本垂直居中，左右留出 40px 屏幕边距。长卡片在正文区域滚动。上下状态和按钮向内收，实际圆角可见范围仍需接板核对。

Mac 日志中的 `host_ms` 为本机业务处理时间，`tx_ms` 为响应发帧时间；`anki rpc=… elapsed_ms=…` 可继续定位 Anki 的读取、显示答案、评价提交和结果轮询。`BLE write_bytes=… mtu=…` 显示实际选择的分片大小。日志不包含词卡内容。

## 先在 Mac 看真实数据

先保持 Anki 和 AnkiConnect 运行。项目现有隔离资料库可用 `.venv/bin/python scripts/run_anki_sandbox.py --headless` 启动。另开终端，在项目根目录运行：

```bash
PYTHONPATH=host/src .venv/bin/python -m studyhub anki monitor --config host/config.example.toml
```

打开 `http://127.0.0.1:8877`。可看到牌组计数、当前牌组最近一条 Anki 记录、词卡状态、间隔/学习步长、复习次数和遗忘次数。最多显示 24 张（包括最近记录的卡片）；总数/词卡查询含子牌组，最近记录限当前牌组。使用 SM-2 时没有 FSRS 稳定性，显示 `—`。Anki 暂不可用时保留最近成功快照，标记缓存并保留原读取时间。

## 接板后启用 BLE

### 电脑桥接与连接方式

电脑桥接是 `anki bridge` Python 进程，负责在板卡共享 v1 协议和本机 AnkiConnect 之间转发请求与确认。板子不会代替电脑启动该程序。板端不再提供 Connection help 按钮或弹窗；断连时只提示在 Mac 启动桥接，Start review 在握手成功前保持禁用。

默认 `transport.mode="ble"`，由电脑扫描并连接 StudyHub。USB Type-C 数据线也可通过板载 USB 转串口传输，但需要将本地配置改为 `mode="uart"`、填写实际 `serial_port` 和 `baudrate=1000000`，再重启桥接。串口监视器与烧录工具必须释放端口。插 USB 供电不代表数据走 USB，也不会自动从 BLE 切换成 UART。

握手后底部显示 `BLE / protocol v1` 或 `USB UART / v1`；没有有效会话时显示 `No active link / v1`。电脑已连接只表示板卡协议握手成功；Anki 本身是否可用仍以真实业务响应为准。

1. 用 `bash scripts/build_firmware.sh` 构建。课程构建骨架只增加 SDK 的 `AddLCPU` 调用；SF32LB52 BLE 需要 SDK 的低功耗核镜像，由 SCons 编译并嵌入。`proj.conf` 启用 BLUETOOTH 与单连接，沿用官方外围设备例程的 FlashDB、文件系统与日志配置。
2. 接 USB 数据线，按[板卡接入](board-bringup.md)用 SDK 生成的完整下载脚本烧录。关闭占用串口的程序；不要拿以前的纯 UART 固件试找 BLE。
3. 安装 Mac 蓝牙依赖：`.venv/bin/python -m pip install -r host/requirements-ble-macos.txt`。示例配置已为 `mode="ble"`，板卡名 `StudyHub`。附近有多个相同设备时，把提示中的本机 BLE UUID 填进本地配置 `transport.device_id`。macOS 使用 CoreBluetooth UUID，不填猜测的 MAC 地址。系统提示时允许本机终端或运行程序的应用访问蓝牙。
4. 停止占用 8877 的只读进度进程（或给桥接 `--port 8878`），运行：

```bash
PYTHONPATH=host/src .venv/bin/python -m studyhub anki bridge --config host/config.example.toml
```

桥接同时提供只读进度。板上状态显示 Computer connected，底部显示 BLE 后，点 Start review → Show answer → 评价，检查电脑最近记录与复习次数同步变化。电脑端无需另运行可评价的 `anki serve`；同一时间只保留一个写入入口。BLE 不可用时将本地配置设为 `mode="uart"`、实际串口、1000000 波特率，运行同一 `anki bridge`。

从板端 `studyhub-0.3` 起，搭配新版 Mac 桥接时，当前卡片的正反面会一并送到板端。Show answer 直接切换显示，评价由 Mac 提交给 Anki，确认后返回下一张卡。词库上传在 Mac 后台进行。旧版固件仍按原流程单独请求答案。

## 本轮实际状态

按用户要求先做代码和本地检查，板子未接回：固件已编译；本机真实 Anki 进度接口核对到 10 张卡、8 条既有评价，最近记录一致，未新增评价。主机模拟 GATT 验证 20 字节分片、超过 1 KiB 的双向拼接、并发不交错、断链不重发；未验证实物广播、连接、吞吐、触摸无线评价或重连。

2026-11-10 在板端烧录后，Mac 通过 BLE 完成了 v1 握手，收到板上 Start 请求。后续固件明确使用 UTF-8，并在原 SDK 字体后加入 16px 补充字库。补充字库覆盖 GB2312 一级汉字以及 `“”`、`《》`、`…`、`—` 等标点，具体烧录和实测范围见[测试报告](test-report.md)。
