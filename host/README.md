# 电脑配套程序

Python 3.11+，当前基础代码只使用标准库。运行命令见根目录 README。

已实现 AnkiConnect API v1 客户端、单会话复习、SQLite 操作记录及本地预览。`doctor` 仍只验证配置；`anki check/review/serve` 分别用于真实检查、命令行复习和预览。

客户端不需要第三方 HTTP/数据库 Python 库。隔离 Anki 桌面测试环境依赖 aqt 和 Qt，实际版本记录在 `requirements-anki-sandbox-macos-arm64.txt`；这是 macOS arm64 测试环境快照，不是跨平台通用依赖。

UART 已使用实际安装的 pyserial 3.5 完成板卡握手和 Anki 联调；版本见 `requirements-uart.txt`。运行 `anki bridge --config host/config.local.toml`，配置 `mode="uart"` 与实际端口/1000000 波特率。BLE Central 使用 Bleak；安装 `requirements-ble-macos.txt` 后可选 `mode="ble"`。BLE 已完成本地检查、未完成真机联调。`anki monitor` 可独立显示 Mac 只读进度，`anki bridge` 同时提供进度页。见 `docs/anki-ble.md`。
