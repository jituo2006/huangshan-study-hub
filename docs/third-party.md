# 第三方资源清单

本表区分计划依赖、已引用资料和已接入代码。未下载/安装的依赖不写成已锁定版本，许可证以实际使用版本为准。

| 资源 | 用途 | 版本 / 状态 | 许可与来源处理 |
| --- | --- | --- | --- |
| 课程指导手册 | 需求、验收、平台依据 | 2026-11-07 阅读；不分发原 PDF | 按课程提供渠道取得 |
| course_starter | 计划固件基础 | 尚未取得/导入 | 接入前记录来源、版本、许可和修改 |
| SiFli SDK / RT-Thread / LVGL | 板端运行基础 | 计划 SDK v2.5.1、LVGL v9；未构建 | 各组件按实际版本逐项核实，SDK 不整包上传 |
| Python | 电脑端框架 | 本机 3.12.5，项目要求 3.11+ | 标准库运行，不复制解释器 |
| Anki / aqt | 真实词卡与调度服务 | 已安装并验证 26.09.4；项目隔离资料库 | 包元数据 AGPL-3.0-or-later；[官方 Python 运行资料](https://github.com/ankitects/anki/blob/main/pylib/README.md)；程序包保存在忽略的 .venv 中 |
| AnkiConnect | 本机 API v1 | 已验证上游提交 `c577b44aaadbd72dbc22c823f874a126213fe5c5` | GPL-3.0-or-later，作者 Alex Yatskov；[上游](https://git.sr.ht/~foosoft/anki-connect)。源码/插件仅保存在 data，复制时保留原 LICENSE；项目不分发该源代码 |
| PyQt6 / Qt / PyQt6-WebEngine | 隔离 Anki 的图形运行依赖 | 已安装 PyQt6 6.8.0、Qt 6.8.1、WebEngine 6.8.0；离屏软件渲染完成联调 | 已装包元数据：PyQt6/WebEngine GPL v3，Qt LGPL v3；保留安装包各自许可；本地运行副本不提交 Git |
| 其他 Anki 测试环境依赖 | Anki 外部应用的传递依赖 | 实际 38 项版本记录于 `host/requirements-anki-sandbox-macos-arm64.txt` | 不代表主机客户端依赖或跨平台锁文件，按实际各包许可使用 |
| Todoist | 计划待办服务 | 官方 API v1 文档已查，未调用 | 使用自己的测试账号；[接口文档](https://developer.todoist.com/api/v1/)；独立原型非官方产品 |
| Open-Meteo | 计划天气数据 | 文档已查，未调用 | 核对非商业使用额度与 CC BY 4.0 署名；[条款](https://open-meteo.com/en/terms) |
| Bleak / pyserial | 候选传输库 | 尚未安装、锁定或接入 | 接入时核实版本与许可，当前未复制其代码 |
| setuptools | 可选包安装的构建工具 | pyproject 声明下限；当前通过 PYTHONPATH 运行，未安装验证打包流程 | 最终环境锁定后记录版本 |
| GitHub Actions checkout / setup-python | CI 工具 | 工作流引用 v4 / v5 | 官方仓库动作引用；远程执行结果另行核对 |
| 本地预览样式和示例卡 | 初版交互及验证 | 自行编写；10 张原创短文本卡 | 不复制第三方词库/图标；浏览器使用系统字体；板端字体尚未选定 |

当前未为整个课程项目指定开源许可证；创建 GitHub 仓库并不代表已决定对全部代码或第三方内容重新授权。
