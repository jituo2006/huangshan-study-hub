# 黄山派学习与日程桌面终端

个人嵌入式课程项目：通过黄山派触摸屏完成 **Anki 词卡复习、待办查看与完成、天气查看**。电脑配套程序负责访问软件接口，BLE 为首选链路，UART 为保底链路。

## 当前进度

| 内容 | 状态 |
| --- | --- |
| 需求、设计与一周实施计划 | 初稿已完成 |
| 工程目录、依赖方向、通信约定 | 已建立 |
| 电脑端配置诊断、协议编解码 | 框架基础能力，可运行本地检查 |
| BLE / UART 真实通信 | UART 1000000 已实测；BLE 已实现并编译，待实物联调 |
| Anki | 真实 AnkiConnect 复习；Mac 只读进度页显示原生调度与最近记录 |
| 云端单词库 | D1 与 Worker 已部署，Mac 到云端写入已验证；实物 BLE 到云端待联调 |
| 天气 / 本地待办 | Open-Meteo 与 Mac 本地任务已接入；简约天气、My Day 风格 UI，真实交互待验收；Todoist 未接入 |
| 黄山派固件、实物验收 | 课程脚手架已接入，完成编译/烧录；板上 4 次真实 Anki 评价已核对 |

## 文档入口

- [产品设计书](docs/学习与日程桌面终端_设计书_v0.1.md)：功能需求、三项业务、交互、状态、验收和时间安排。
- [整体框架](docs/architecture.md)：目录、模块职责、依赖方向、实施顺序。
- [协议约定](docs/protocol.md)：BLE/UART 共用消息格式、UUID、容量、会话和写入处理。
- [Anki 本地初版](docs/anki-local.md)：试用、重启、依赖与接板入口。
- [蓝牙与 Mac 进度](docs/anki-ble.md)：运行方法、布局注释和实测边界。
- [云端单词库](docs/vocabulary-cloud.md)：字段、同步规则和 Cloudflare 部署。
- [首页与验收工具](docs/home-and-tools.md)：星空首页、三入口、天气、今日 +10、100 词测试重置。
- [通用抬腕亮灭屏](docs/wrist-screen.md)：额外板端模块、3 秒冷却与实测边界。
- [开发日志](docs/development-log.md)、[测试报告](docs/test-report.md)、[使用与开发说明](docs/user-guide.md)、[第三方清单](docs/third-party.md)。

## 运行框架检查

需要 Python 3.11 或更高版本；当前基础检查仅使用标准库，不需要 API 令牌、SDK 或第三方 Python 依赖。

```bash
PYTHONPATH=host/src python3 -m studyhub doctor --config host/config.example.toml
PYTHONPATH=host/src python3 -m unittest discover -s host/tests -v
```

`doctor` 仅检查本地配置并列出待完成的接入条件，不连接板卡或服务。配置样例中的牌组、项目和城市应替换为自己的配置。实际配置可保存为 `host/config.local.toml`，此类文件已被 Git 忽略。

## 本地试用 Anki

原先准备了项目隔离 Anki 资料库和 10 张原创文本示例卡。现有 `scripts/seed_anki_demo.py` 可保留进度并补齐为 100 词，设置每天最多 10 张新卡；本轮真实扩充待在 Mac 执行，见 [Anki 使用说明](docs/anki-local.md)。服务运行时打开 [本地预览](http://127.0.0.1:8876)，可按 390×450 小屏尺寸试用。命令行与预览使用同一个业务协调器，不需要连接黄山派。

如果服务已停止，从项目根目录分别打开两个终端：

```bash
# 终端一：项目 .venv 中的 Anki，资料库位于 data/anki-sandbox。
.venv/bin/python scripts/run_anki_sandbox.py --headless
```

```bash
# 终端二：本地预览。客户端本身仅使用 Python 标准库。
PYTHONPATH=host/src python3 -m studyhub anki serve --config host/config.example.toml
```

也可运行 `anki check` 检查连接，或运行 `anki review` 进行终端交互，配置参数相同。完整安装与首次示例卡准备见 [Anki 使用说明](docs/anki-local.md)。

本地 42 项测试及 C 解码器 17 项原生检查通过；真实集成新增 3 条复习记录，同一操作各重发一次无额外记录。见 [集成证据](evidence/anki-local-2026-11-08.json)。板端 UART 初版另完成实物触摸与 4 次评价，见 [板卡接入](docs/board-bringup.md)。最新 BLE/进度增量另通过 46 项主机检查和固件编译，BLE 实物、其他两个服务与完整整机验收尚未完成。

Mac 可单独查看 [Anki 只读进度](http://127.0.0.1:8877)：`PYTHONPATH=host/src .venv/bin/python -m studyhub anki monitor`。板卡连接时改用 `anki bridge`（同时提供同一进度页）。

## 工程结构

```text
firmware/                  课程脚手架 + LVGL v9 Anki 页面/状态队列/UART
host/src/studyhub/          电脑端 Python 包
  config.py                配置读取与校验
  protocol.py              有界 JSON 帧编解码
  ports.py                 传输、服务、操作记录的接口
  anki_runtime.py          Anki 命令协调与写入去重
  anki_cli.py / preview.py 命令行和本地小屏预览
  transports/              UART 与 BLE 字节适配
  services/                已接入 Anki；Todoist / 天气待实现
  storage/                 SQLite 写操作记录；其他缓存待实现
shared/protocol/v1/        共同消息 Schema 和示例
host/tests/                可独立运行的基础逻辑测试
docs/                      设计、工程约定与真实研发记录
scripts/                   隔离 Anki 启动、示例卡初始化与显式集成验证
.github/workflows/         电脑端基础检查
```

## 第一版范围

Anki 使用指定的文本牌组和独占桌面复习会话；待办按后续用户要求改为 Mac 本地普通任务及 Microsoft To Do 风格列表，不连接微软或 Todoist 账号；天气显示一个配置城市的数据。专注计时保留在板端本地。

电脑必须运行。BLE 无线传输不意味着设备已经支持电池独立运行。接口和硬件未经实测的部分不计为完成。

课程指导手册、SDK、个人词库、账号令牌和运行数据库不随源码上传。本项目为独立课程原型，非 Anki、Todoist 或天气服务的官方产品。

## 固件构建环境

在 VS Code 中使用 CodeKit 时，通过「文件 → 打开文件夹」打开仓库里的 `firmware/`。这一层包含 `project/SConscript` 和 `src/`，符合 [CodeKit 的工程识别规则](https://docs.sifli.com/projects/codekit/get-started/startproject.html#sifli-sdk-%E5%B7%A5%E7%A8%8B%E5%AE%9A%E4%B9%89)。界面源码位于 `firmware/src/ui/study_ui.c`。

本机与 VS Code CodeKit 共用 `~/SiFli-SDK/v2.5.1` 和 `~/.sifli`。从根目录执行 `bash scripts/build_firmware.sh`；无需在项目内再装 SDK。RT-Thread 与 LVGL 9.4.0 都是此 SDK 自带、随固件编译的必要组件。环境位置和清理边界见[板卡接入说明](docs/board-bringup.md)。电脑端 Anki 的 `.venv` 用途不同，继续保留。
