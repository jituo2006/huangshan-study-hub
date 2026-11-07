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

设计书 T01～T19 均为整机/服务验收计划，目前仍为**未执行**。主机基础逻辑检查不能将这些项目直接改为通过。

- 实际固件构建、烧录与屏幕/触摸。
- BLE/UART 链路、分片吞吐、断连重连和设备识别。
- Anki 本轮复习、合法评价与异常结果核对。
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
