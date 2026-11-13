# Anki 本地初版使用说明

## 当前功能

读取真实 Anki 问题、揭示答案、按实际提供的选项评价、等待真实提交完成、进入下一张并累计本轮确认数量；支持结束本轮、连接检查和 SQLite 操作去重。命令行与 390×450 浏览器预览共用服务。

服务运行时打开 [本地预览](http://127.0.0.1:8876)。已准备 `StudyHub-Test` 的 10 张原创文本示例卡。隔离资料库位于 `data/anki-sandbox/`，未配置 AnkiWeb 同步。运行的是真实 Anki 和 AnkiConnect，不是模拟卡片或自行重写的调度器。

初版仅支持文本卡片；图片、音频、挖空和公式明确拒绝。问题、答案各不超过 1024 UTF-8 字节。计数只统计本轮，重启电脑程序不恢复本轮计数。

## 当前环境重启

从项目根目录分别打开两个终端。若服务已经运行，不重复启动占用同一端口。

```bash
# 终端一：运行本项目隔离的 Anki。
.venv/bin/python scripts/run_anki_sandbox.py --headless
```

```bash
# 终端二：运行预览。
PYTHONPATH=host/src python3 -m studyhub anki serve --config host/config.example.toml
```

再打开 `http://127.0.0.1:8876`。本机原生 Qt 窗口路径出现过崩溃，当前采用 `--headless` 的离屏与软件渲染，Anki 在后台运行，交互通过预览页完成。没有关闭安全沙箱或修改系统 Qt。

启动脚本在 macOS 上把插件复制到 `data/qt-runtime/`，避免隐藏属性导致 Qt 扫描跳过 `.venv` 中的插件；这些运行副本不进入 Git。停止时在相应终端按 Ctrl+C；评价结果不明时先核对，程序不会自动补交。

## 首次安装

客户端只需要 Python 3.11+ 标准库。已有兼容 Anki Desktop/AnkiConnect 时可直接填写配置，跳过隔离环境安装。本次仅验证 Anki 26.09.4 和以下扩展提交。

当前 macOS arm64 / Python 3.12.5 测试环境的安装步骤：

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r host/requirements-anki-sandbox-macos-arm64.txt
mkdir -p data/vendor
git clone https://git.sr.ht/~foosoft/anki-connect data/vendor/anki-connect
git -C data/vendor/anki-connect checkout c577b44aaadbd72dbc22c823f874a126213fe5c5
```

启动隔离 Anki 后，首次需要显式创建示例牌组：

```bash
PYTHONPATH=host/src python3 scripts/seed_anki_demo.py
```

初始化脚本默认补齐 `StudyHub-Test` 至项目提供的 100 个词（原 10 个技术词 + 90 个学术/通用词），按正面单词检查已有卡片，只补缺词，保留已有释义与复习记录。重复执行不会重复添加这些词。它要求英文 Basic 模板，推荐只用于脚本准备的隔离资料库。可传 `--config host/vocabulary.local.toml` 使用与桥接相同的牌组和本机 API 配置。

新增的独立牌组选项 `StudyHub 10 new words per day` 从当前选项克隆，只修改 `newPerDay=10` 后分配给目标牌组；不修改共享 Default 选项，不重置卡片或切换 SM-2/FSRS。每天 10 个是**新词上限**，到期旧词与学习中的卡片继续按 Anki 原生调度复习，当天总评价次数可能超过 10。当天已经学过的新词计入上限；牌组自身或父牌组的限制仍可能使实际可学数量更少。Hard 不保证固定重复 2～3 次，Good/Easy 都按原生规则推进，Easy 不表示永久不再复习。

运行前暂停板端复习、停止桥接，保持 Anki 运行，导入后重启桥接并在板上重新 Start。脚本输出 `created`（正常旧示例库为 90）、`catalog_words=100`、`new_per_day=10` 及实际牌组数量；已有额外词卡时总数可大于 100。写入出错会停止，不自动重试；应先核对 Anki，再重新运行补缺。当前会话访问本机 8765 被系统权限拒绝，真实导入与每日限额生效待用户执行，不能把脚本检查记为真实导入。

Windows/Linux/不同 Python 或 CPU 不直接套用 macOS 版本快照，可使用官方桌面程序和扩展；其他平台全流程未验证。

## 使用自己的文本牌组

复制 `host/config.example.toml` 为 `host/config.local.toml`，修改 `[anki].deck`。初版要求支持新 `/api/v1` 的 AnkiConnect，不自动降级到旧根路径 v6 动作。

```toml
[anki]
deck = "自己的文本牌组"
endpoint = "http://127.0.0.1:8765"
key_env = ""
```

若扩展启用 API key，`key_env` 填保存密钥的环境变量名，实际密钥不写入文件或仓库。其他配置段保留，待办项目为空不影响 Anki。

```bash
PYTHONPATH=host/src python3 -m studyhub anki check --config host/config.local.toml
PYTHONPATH=host/src python3 -m studyhub anki review --config host/config.local.toml
```

`check` 只读检查版本、资料库和牌组。`review` 是真实复习，回车揭示、输入评价编号提交，`q` 结束。命令行、预览和 Anki 窗口不要同时切卡/评价；每轮复习由一个入口控制。

## 提交与恢复

每次评价有唯一 `operation_id`，先持久化，再向 Anki 提交，远端最终成功后才确认。相同编号重发只返回原记录；相同编号不同参数拒绝。原生状态令牌由 Anki 校验，不发给板端或页面。

超时、丢确认或进程崩溃可能产生 UNKNOWN。本轮暂停评价，用户到 Anki 核对后可选择“已在 Anki 核对，结束本轮”。原记录仍是 UNKNOWN，不伪造成功。SQLite 位于配置 `data_dir/operations.sqlite3`，不进入 Git；不要删除数据库绕过未知结果检查。

## 验证与接板

37 项自动化测试已通过，包括故障注入。真实集成执行 3 次评价，各重发一次同一操作，Anki 历史只新增 3 条，review ID 与确认结果一致。见[集成证据](../evidence/anki-local-2026-11-08.json)和[预览截图](../evidence/anki-local-preview.jpg)。

下面是显式复验命令，会消耗示例牌组 3 张当前可复习卡并产生真实调度记录，日常启动不用运行它：

```bash
PYTHONPATH=host/src python3 scripts/check_anki_integration.py
```

后续复验默认保存至忽略的 `data/anki-integration/latest.json`，不覆盖本次已归档证据；可通过 `--output` 指定其他位置。

UART 传输层已把板端共享 v1 信封交给 `AnkiRuntime.handle()`，把 `payload.view` 映射到 LVGL 页面，见 [板卡使用说明](board-bringup.md)。BLE 已实现并编译，实物联调待执行；板端不保存密钥、原生状态令牌或自行调度复习。

黄山派 UART 初版已由用户实际操作，4 次评价与 Anki 历史一致。BLE 实物、字体完整覆盖、长稳、Todoist 和天气仍未通过验收。Mac 上查看原生调度数据的方式见 [蓝牙与进度说明](anki-ble.md)。
