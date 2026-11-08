# 使用与接入说明

## 当前能做什么

已有 Anki 本地初版，操作方法见 [Anki 本地试用](anki-local.md)。运行服务时打开 [本地预览](http://127.0.0.1:8876)，可以进行真实词卡复习。BLE/UART 和可烧录固件仍未接入。

从仓库根目录执行：

```bash
PYTHONPATH=host/src python3 -m studyhub doctor --config host/config.example.toml
PYTHONPATH=host/src python3 -m unittest discover -s host/tests -v
PYTHONPATH=host/src python3 -m studyhub anki check --config host/config.example.toml
PYTHONPATH=host/src python3 -m studyhub anki serve --config host/config.example.toml
```

项目要求 Python 3.11+。`doctor` 和逻辑测试不访问设备/服务，`anki check` 要求本机 Anki 与新扩展运行，`anki serve` 提供真实 Anki 操作的本地预览。Windows 使用对应终端设置 PYTHONPATH；Windows 全流程尚未验证。

## 配置准备

将 `host/config.example.toml` 复制为 `host/config.local.toml`，按实际环境填写：

- 连接方式 `ble` 或 `uart`；使用 UART 时必须指定实际串口。
- 专用 Anki 测试牌组与本机 AnkiConnect 地址。
- Todoist 测试项目 ID；实际令牌写入配置指定的环境变量，不放入文件或 Git。
- 城市、经纬度和时区；样例北京坐标不代表已设置用户所在位置。

诊断命令对示例中未配置项目或令牌给出状态，返回成功只说明配置格式有效，不能据此认定服务已连通。

## 下一步需要的材料

1. 课程 `course_starter` 和相关外设/BLE 示例的实际文件或仓库来源。
2. 实际黄山派及可用 USB 数据线，确认屏幕、触摸和串口。
3. Anki Desktop 与可兼容的 AnkiConnect；专用文本测试牌组。
4. Todoist 测试项目和个人令牌；天气城市配置。

BLE 可先用 USB 供电，不要求额外购买电池。Anki 的已执行主机与真实服务检查见测试报告；Todoist、天气及所有板端检查仍待完成。预览不能替代整机验收。
