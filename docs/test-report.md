# 测试报告

## 1. 框架阶段：已执行检查

日期：2026-11-07。范围：包含本报告的工程框架提交。环境：当前开发主机，Python 3.12.5；仅使用标准库，不需要设备或服务账号。

```bash
PYTHONPATH=host/src python3 -m unittest discover -s host/tests -v
PYTHONPATH=host/src python3 -m studyhub doctor --config host/config.example.toml
python3 -m json.tool shared/protocol/v1/envelope.schema.json /dev/null
python3 -m json.tool shared/protocol/v1/examples.json /dev/null
```

| 项目 | 实际结果 | 结论边界 |
| --- | --- | --- |
| 主机逻辑测试 | 21 项通过 | 配置和信封/帧处理；不包含第三方业务 |
| 字节流与故障 | UTF-8 单字节分片、合帧、边界容量、超长恢复、半帧超时、无效输入恢复通过 | 不证明 BLE/UART 真实驱动可用 |
| 配置与输出 | 示例有效；坏配置被拒绝；测试令牌值不进入诊断输出 | 不证明真实账号或网络可用 |
| 协议资产 | 两份 JSON 文件语法有效；样例可由 Python 编解码；操作集合一致 | 未使用完整 JSON Schema 引擎验证所有约束，也未实现 C 对照 |
| GitHub Actions | 以远程工作流实际状态为准 | 工作流配置本身不等于 CI 已成功 |

单元测试位于 `host/tests/test_protocol.py`（16 项）和 `host/tests/test_config.py`（5 项）。实际运行摘要：`Ran 21 tests ... OK`。

## 2. 尚未执行

设计书 T01～T19 的黄山派整机验收仍为**未执行**。下文新增 Anki 主机与真实服务证据，不能直接把板端相关用例改成通过。

- 实际固件构建、烧录与屏幕/触摸。
- BLE/UART 链路、分片吞吐、断连重连和设备识别。
- 接板后的 Anki 本轮交互；更多模板/用户场景；真实服务故障下的未知评价恢复。
- Todoist 真实读取、完成与权限/限流处理。
- 天气实际响应、单位、时区和缓存过期行为。
- 两小时混合运行、堆与栈资源、独立时钟对照。

## 3. 后续记录模板

每次实际验收复制下面一项，不覆盖失败历史：

```text
用例编号：
日期 / 执行人：
Git 提交 / 固件版本：
SDK、Anki、扩展、电脑端依赖版本：
板卡 / 连接方式 / 网络条件：
前置条件与操作：
预期结果：
实际结果：
状态：通过 / 失败 / 未执行
证据文件：
问题与关联修复提交：
```

## 4. Anki 本地初版：2026-11-07～2026-11-08

环境：macOS arm64、Python 3.12.5、Anki/aqt 26.09.4、Qt 6.8.1 / PyQt6 6.8.0，真实扩展上游提交 c577b44aaadbd72dbc22c823f874a126213fe5c5。使用隔离资料库 User 1 的 StudyHub-Test 原创文本牌组；Anki 后台采用离屏/软件渲染。客户端和预览使用 Python 标准库。

| 检查 | 实际结果 | 边界 |
| --- | --- | --- |
| 本地自动化 | 37 项通过：原框架 21 项，新增 Anki/存储/客户端/文本处理 16 项 | 新增故障注入用例使用测试替身，不冒充真实故障实测 |
| 真实读取与揭示 | 浏览器读到真实问题、答案及有效评价按钮 | 只验证专用文本牌组 |
| 真实评价与下一张 | 初次浏览器评价成功；随后 3 次脚本评价均确认并显示下一张 | 不代表已达到设计中 10 次整机评价要求 |
| 重复请求 | 上述 3 次评价各重发同一操作编号一次，真实历史仍仅新增 3 条 | 不承诺外部服务“恰好一次” |
| 复习历史核对 | reviews.list 从 1 条到 4 条；新增 3 个 review ID 与确认结果一致 | 通过 API 核对，没有直接操作 Anki 数据库 |
| 令牌修复回归 | 真实首次揭示曾误报陈旧卡片；改为原生原子校验后复验通过，新增测试覆盖同状态不同令牌 | 原始错误与修复均保留在开发日志 |
| 页面状态与截图 | 自动检查连接后显示 Anki 已连接、本轮 3 张、下一张问题；可继续操作 | 浏览器预览，不是 LVGL/板端验收 |
| 本机原生启动失败 | Cocoa/QtWebEngine 曾原生崩溃，记录为失败；当前离屏软件渲染方案通过上述真实接口流程 | 原生可见 Anki 窗口未记为通过 |

自动化命令：

```bash
PYTHONPATH=host/src python3 -m unittest discover -s host/tests -v
```

真实集成命令（会评价专用牌组的 3 张可复习卡）：

```bash
PYTHONPATH=host/src python3 scripts/check_anki_integration.py
```

证据：[真实接口与历史统计](../evidence/anki-local-2026-11-08.json)、[本地预览](../evidence/anki-local-preview.jpg)。本次未推送，未运行新分支 GitHub CI，不能沿用 main 上框架 CI 的结果作为本功能 CI 通过。
