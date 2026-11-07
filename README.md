# 黄山派学习与日程桌面终端

个人嵌入式课程项目：通过黄山派触摸屏完成 **Anki 词卡复习、待办查看与完成、天气查看**。电脑配套程序负责访问软件接口，BLE 为首选链路，UART 为保底链路。

## 当前进度

| 内容 | 状态 |
| --- | --- |
| 需求、设计与一周实施计划 | 初稿已完成 |
| 工程目录、依赖方向、通信约定 | 已建立 |
| 电脑端配置诊断、协议编解码 | 框架基础能力，可运行本地检查 |
| BLE / UART 真实通信 | 待预研与实现 |
| Anki / Todoist / 天气真实服务 | 待预研与实现 |
| 黄山派固件、实物验收 | 待接入课程脚手架；当前不能构建完整固件 |

## 文档入口

- [产品设计书](docs/学习与日程桌面终端_设计书_v0.1.md)：功能需求、三项业务、交互、状态、验收和时间安排。
- [整体框架](docs/architecture.md)：目录、模块职责、依赖方向、实施顺序。
- [协议约定](docs/protocol.md)：BLE/UART 共用消息格式、UUID、容量、会话和写入处理。
- [开发日志](docs/development-log.md)、[测试报告](docs/test-report.md)、[使用与开发说明](docs/user-guide.md)、[第三方清单](docs/third-party.md)。

## 运行框架检查

需要 Python 3.11 或更高版本；当前基础检查仅使用标准库，不需要 API 令牌、SDK 或第三方 Python 依赖。

```bash
PYTHONPATH=host/src python3 -m studyhub doctor --config host/config.example.toml
PYTHONPATH=host/src python3 -m unittest discover -s host/tests -v
```

`doctor` 仅检查本地配置并列出待完成的接入条件，不连接板卡或服务。配置样例中的牌组、项目和城市应替换为自己的配置。实际配置可保存为 `host/config.local.toml`，此类文件已被 Git 忽略。

## 工程结构

```text
firmware/                  黄山派 C 工程边界，等待接入课程脚手架
host/src/studyhub/          电脑端 Python 包
  config.py                配置读取与校验
  protocol.py              有界 JSON 帧编解码
  ports.py                 传输、服务、操作记录的接口
  transports/              BLE / UART 的实现位置
  services/                Anki / Todoist / 天气的实现位置
  storage/                 SQLite 操作记录与缓存的实现位置
shared/protocol/v1/        共同消息 Schema 和示例
host/tests/                可独立运行的基础逻辑测试
docs/                      设计、工程约定与真实研发记录
.github/workflows/         电脑端基础检查
```

## 第一版范围

Anki 使用指定的文本牌组和独占桌面复习会话；待办以 Todoist 为数据源，第一版仅完成非循环、无子任务的普通任务；天气显示一个配置城市的数据。专注计时保留在板端本地。

电脑必须运行。BLE 无线传输不意味着设备已经支持电池独立运行。接口和硬件未经实测的部分不计为完成。

课程指导手册、SDK、个人词库、账号令牌和运行数据库不随源码上传。本项目为独立课程原型，非 Anki、Todoist 或天气服务的官方产品。
