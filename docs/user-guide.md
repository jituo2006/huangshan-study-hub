# 框架使用与接入说明

## 当前能做什么

运行本地配置诊断和协议测试，阅读工程边界与共享协议。当前没有可运行的完整桥接服务和可烧录固件；以下命令不会访问板卡、Anki、Todoist 或天气。

从仓库根目录执行：

```bash
PYTHONPATH=host/src python3 -m studyhub doctor --config host/config.example.toml
PYTHONPATH=host/src python3 -m unittest discover -s host/tests -v
```

项目要求 Python 3.11+。Windows 使用对应终端设置 `PYTHONPATH=host/src` 后执行同样的 Python 模块命令；Windows 全流程尚未验证。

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

BLE 可先用 USB 供电，不要求额外购买电池。运行桥接前先完成小规模真实调用，更新测试报告后再标记业务完成。
