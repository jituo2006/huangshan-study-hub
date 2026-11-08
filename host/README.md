# 电脑配套程序

Python 3.11+，当前基础代码只使用标准库。运行命令见根目录 README。

已实现 AnkiConnect API v1 客户端、单会话复习、SQLite 操作记录及本地预览。`doctor` 仍只验证配置；`anki check/review/serve` 分别用于真实检查、命令行复习和预览。

客户端不需要第三方 HTTP/数据库 Python 库。隔离 Anki 桌面测试环境依赖 aqt 和 Qt，实际版本记录在 `requirements-anki-sandbox-macos-arm64.txt`；这是 macOS arm64 测试环境快照，不是跨平台通用依赖。

BLE 候选为 Bleak，UART 候选为 pyserial；仍未安装或验证。详细使用方式见 `docs/anki-local.md`。
