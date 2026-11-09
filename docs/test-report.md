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

## 2. 完整整机验收的未完成部分

设计书 T01～T19 均尚未完成完整判据。2026-11-08～09 已新增固件/屏幕/UART/Anki 的部分实物证据，见第 5 节；不把部分通过写成全部验收通过。

- 全部模块的固件、页面与触摸；现已完成 Anki 页面的基础实测。
- BLE、1KB 双向专项、5 次断连重连；UART 设备识别和握手已有证据。
- 10 次板上 Anki 评价、更多模板/用户场景、真实服务故障下的未知评价恢复；现已核对 4 次板上评价。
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

## 5. 黄山派 UART 初版：2026-11-08～09

预期及配置依据见 [板卡接入说明](board-bringup.md)。环境为真实黄山派、USB 串口1000000 8N1、官方 SDK v2.5.1、RT-Thread 3.1.3、LVGL 9.4.0、pyserial 3.5。当前分支为 codex/anki-local-prototype，固件与依赖哈希另见 evidence/board-firmware-2026-11-09.json。

| 项目 | 实际结果 | 状态与边界 |
| --- | --- | --- |
| 原有固件读取 | 1000000 可读；115200 乱码 | 前者通过，后者失败，非两个速率都可用 |
| 原固件读回备份 | 16MB 最后块超时；2MB CRC 行异常 | 两次失败，无原固件备份 |
| 课程原始例程 | 构建、生成完整下载配置、烧录、启动和 RGB 循环日志成功 | 基础通过；无灯光视频 |
| 首次 LVGL 构建 | 缺 MEMHEAP/mem_log 条件依赖，后有串口头文件错误 | 失败保留，修正后重测通过 |
| 首次 LVGL 启动 | main/rt_malloc 硬故障 | 失败；官方配置和接管顺序修复后不再复现 |
| 修复后的屏幕/触摸/UART | LCD CO5300/FT6146 初始化、UI ready、5 次共享协议握手 | 基础通过；用户确认可显示与触摸翻卡 |
| 实物 Anki 闭环 | Start、Reveal、Grade、End 成功；4 次评价真实历史一致 | 部分通过，未达到 T07 的 10 次要求；未做重复 Grade 实物注入 |
| 最终小修固件 | empty 显示与计时算术修正，重新构建、下载、恢复桥接 | 构建与连接复测；不把前版 4 次评价算作最终小修版额外实测 |
| 主机自动化 | 42 项通过；桥接握手关联、业务等待心跳、忙碌拒绝、断连不重放、快照版本 | 业务等待与故障使用测试替身 |
| C 解码原生检查 | 17 项通过，包含 UTF-8、重复键、深度、4096 边界、超长与超时恢复 | 真正的 C 源码，原生标准内存适配；不是实物压力测试 |
| 完整 T01～T19 | 未满足全部判据 | BLE、1KB/5重连、10评价、长稳、待办/天气等继续保留未执行 |

证据：[课程启动日志](../evidence/board-starter-2026-11-08.log)、[修复后 UI 启动](../evidence/board-anki-boot-2026-11-08.log)、[真实握手](../evidence/board-uart-handshake-2026-11-08.json)、[4 次真实评价核对](../evidence/board-anki-integration-2026-11-09.json)。硬故障原日志与构建失败日志保留在忽略的 data/board-debug，最终清单只保存诊断结果和哈希，不含个人卡片全文。

## 6. 共享 SDK 环境清理：2026-11-09

- 核对 CodeKit 1.4.4 配置与 SDK 提交/子模块：共享 ~/SiFli-SDK/v2.5.1、工具 ~/.sifli，与临时副本版本一致。
- 移走旧构建目录后全新构建通过；906 条编译命令均不引用旧 data/SiFli-SDK 或 data/sifli-tools。
- C 原生解码 17 项检查在共享 SDK 下通过；脚本语法和改动差异检查通过。本次不涉及业务变化，未重跑完整 42 项主机测试或实物验收。
- 清理约 3.417 GiB 的项目内重复 SDK、工具、缓存；旧已烧录固件保存在 data/firmware-archive/d931787。
- 未烧录本次新构建，不能把以前的触摸/评价结果移记到此二进制；旧 board-firmware 清单保持不变，新构建哈希见 [清理记录](../evidence/sdk-environment-cleanup-2026-11-09.json)。

## 7. BLE 与 Mac 进度的本地检查：2026-11-09

| 检查 | 实际结果 | 证据边界 |
| --- | --- | --- |
| BLE + UART 固件 | SiFli SDK v2.5.1 / sf32lb52-lchspi-ulp 构建通过，SDK LCPU 子工程已构建 | 未下载、未运行于实物 |
| 主机与 C 解码器 | 46 项主机、17 项原生 C 检查通过 | 4 个新 GATT 替身用例验证 >1 KiB UTF-8、并发不交错、断链不重放、溢出失败 |
| 桥接与真实 Anki | 本地 GATT 替身完成握手、Start/Reveal/End；真实问题/答案/评价选项有效 | 无无线和触摸输入；未发送 Grade，历史保持 8 条 |
| Mac 只读页 | HTTP 数据显示 10 张、2 张新卡、最近历史 ID 与真实 Anki 一致；拒绝写入/外部 Host | 真实 API，未新增评价；浏览器预览工具超时，未截图验证 |
| 首轮失败 | BLE 编译 UUID 辅助宏、回调签名不符；最近 ID 查询参数与实际契约不符 | 修复后分别重测通过，保留失败历史 |
| 实物 BLE 与新版 UART | 未执行 | 用户本轮暂不接板，实物广播、吞吐、重连、评价留到接板后 |

证据：[本地 BLE 与真实进度检查](../evidence/anki-ble-local-2026-11-09.json)。之前的 UART 4 次实物评价仍对应原版固件。

## 8. CI 空白检查修复：2026-11-09

[原运行](https://github.com/jituo2006/huangshan-study-hub/actions/runs/42569750201)中，Python 3.12 的配置检查和 46 项主机测试通过，`git show --check HEAD` 在单层浅检出上误查了旧文件，空白检查失败。Python 3.11 任务被矩阵取消，不能计作测试失败。修复将检出深度设为 2，使空白检查获得父提交。
