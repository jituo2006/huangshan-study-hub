# 第三方资源清单

本表区分计划依赖、已引用资料和已接入代码。未下载/安装的依赖不写成已锁定版本，许可证以实际使用版本为准。

| 资源 | 用途 | 版本 / 状态 | 许可与来源处理 |
| --- | --- | --- | --- |
| 课程指导手册 | 需求、验收、平台依据 | 2026-11-07 阅读；不分发原 PDF | 按课程提供渠道取得 |
| course_starter | 固件基础 | 已导入课程 zip 必要构建文件；SHA256 见 board-bringup | 保留所附 LICENSE-SiFli-SDK-Apache-2.0.txt 与源文件来源注释；不为课程资源添加新许可。应用 main/SConscript/proj.conf 已修改，构建骨架保留 |
| SiFli SDK | 固件 BSP/构建/驱动 | 已安装 v2.5.1，421126d9f476ed8e2a6f0b0ca28a9f241c182e65；真实构建/下载 | [官方源码](https://github.com/OpenSiFli/SiFli-SDK/tree/v2.5.1)，Apache-2.0 及各组件自身许可；当前统一使用 ~/SiFli-SDK/v2.5.1，与 CodeKit 共用；删除项目 data 中的重复副本，不修改共享 SDK |
| RT-Thread / LVGL | 板端线程、显示与触摸 | SDK 自带 RT-Thread 头文件 3.1.3、LVGL 9.4.0 | 各自 Apache-2.0 / MIT，保留 SDK 内原始许可；不把 RT-Thread 版本误写为 SDK 版本 |
| cJSON | 板端 JSON 解析 | SDK 自带 cJSON-1.7.17，实际参与构建 | MIT，SDK 内 LICENSE 与源码头均保留；不复制组件源码到本项目 |
| Source Han Sans CJK 字体 | 板端中文显示 | SDK/LVGL 自带 16px CJK 子集，另用 Adobe Source Han Sans SC Regular / Bold 2.005R 生成字库 | [Adobe 发布版](https://github.com/adobe-fonts/source-han-sans/releases/tag/2.005R)，SIL OFL-1.1。16px Regular 和 28px Bold 均为 2 bpp，覆盖同一组 3,982 个字符，含 GB2312 一级汉字、常用中文标点及 Latin-1。粗体 OTF 来源为发布标签下 OTF/SimplifiedChinese/SourceHanSansSC-Bold.otf。保留 [OFL 许可](../firmware/fonts/OFL-Source-Han-Sans.txt)，原始 OTF 不随项目分发 |
| lv_font_conv | 生成板端补充字库 | 使用 1.5.3 生成已提交的 C 数据，固件构建无需 Node.js | [上游](https://github.com/lvgl/lv_font_conv)，工具本身不随项目分发 |
| ARM GCC / sftool / SCons | 编译/烧录 | 官方安装器实际安装 GCC 工具记录 14.2.1（归档名14.2.0）、sftool 0.2.5、SCons 4.10.1 | 当前统一到 ~/.sifli，保留各自许可；项目 data 中临时副本已清理；sftool 两次读回备份失败，不把备份记为成功 |
| Python | 电脑端框架 | 本机 3.12.5，项目要求 3.11+ | 标准库运行，不复制解释器 |
| Anki / aqt | 真实词卡与调度服务 | 已安装并验证 26.09.4；项目隔离资料库 | 包元数据 AGPL-3.0-or-later；[官方 Python 运行资料](https://github.com/ankitects/anki/blob/main/pylib/README.md)；程序包保存在忽略的 .venv 中 |
| AnkiConnect | 本机 API v1 | 已验证上游提交 `c577b44aaadbd72dbc22c823f874a126213fe5c5` | GPL-3.0-or-later，作者 Alex Yatskov；[上游](https://git.sr.ht/~foosoft/anki-connect)。源码/插件仅保存在 data，复制时保留原 LICENSE；项目不分发该源代码 |
| PyQt6 / Qt / PyQt6-WebEngine | 隔离 Anki 的图形运行依赖 | 已安装 PyQt6 6.8.0、Qt 6.8.1、WebEngine 6.8.0；离屏软件渲染完成联调 | 已装包元数据：PyQt6/WebEngine GPL v3，Qt LGPL v3；保留安装包各自许可；本地运行副本不提交 Git |
| 其他 Anki 测试环境依赖 | Anki 外部应用的传递依赖 | 实际 38 项版本记录于 `host/requirements-anki-sandbox-macos-arm64.txt` | 不代表主机客户端依赖或跨平台锁文件，按实际各包许可使用 |
| Todoist | 计划待办服务 | 官方 API v1 文档已查，未调用 | 使用自己的测试账号；[接口文档](https://developer.todoist.com/api/v1/)；独立原型非官方产品 |
| Open-Meteo | 计划天气数据 | 文档已查，未调用 | 核对非商业使用额度与 CC BY 4.0 署名；[条款](https://open-meteo.com/en/terms) |
| pyserial | 实际 UART 传输 | 已安装并实物验证 3.5；requirements-uart.txt | 包元数据 BSD；[官方](https://github.com/pyserial/pyserial)；使用其 API，不复制代码 |
| Bleak | Mac BLE Central | 实际安装 3.1.0；本机 CoreBluetooth 后端导入通过，未连接实物 | MIT；[官方文档](https://bleak.readthedocs.io/en/latest/api/client.html)；版本见 host/requirements-ble-macos.txt |
| PyObjC / Cocoa / CoreBluetooth / libdispatch | Bleak 的 macOS 依赖 | 实际安装 13.0 | 包元数据 MIT；保留安装包原许可，不复制到项目 |
| Cloudflare Workers / D1 | 单词库 HTTPS 接口与托管 SQL | 独立 D1 与 Worker 已部署，使用合成词验证实际写入 | [D1 官方文档](https://developers.cloudflare.com/d1/get-started/)；服务端 JS 由项目编写，不分发第三方源码 |
| Wrangler / Node.js | Worker 部署与本地验证工具 | 实际用 Wrangler 4.158.0 应用本地及远程迁移并部署，Node.js 22.22.0；Mac 桥接不依赖 npm | [Wrangler 官方文档](https://developers.cloudflare.com/workers/wrangler/)；未在本项目增加 npm 依赖或锁文件 |
| SiFli BLE Peripheral 示例 | GATT、广播与 LCPU 接入依据 | SDK v2.5.1 的 example/ble/peripheral；编译通过，实物未测 | Apache-2.0；只参考接口和少量声明，保留来源说明；自定义服务和队列为项目代码 |
| setuptools | 可选包安装的构建工具 | pyproject 声明下限；当前通过 PYTHONPATH 运行，未安装验证打包流程 | 最终环境锁定后记录版本 |
| GitHub Actions checkout / setup-python | CI 工具 | 工作流引用 v4 / v5 | 官方仓库动作引用；远程执行结果另行核对 |
| 本地预览样式和示例卡 | 初版交互及验证 | 自行编写；100 个英文词条及原创中文短释义，保留原 10 张示例卡；扩充导入待执行 | 不复制第三方词库/图标；浏览器使用系统字体；板端使用上表 CJK 子集；本次无新增依赖 |
| 星空壁纸 | 板端首页 | 本次 ImageGen 原创画面，缩放为 390×450、转换 RGB565 嵌入 | 无第三方照片；源画面留在 generated_images，固件资源在 firmware/assets 与 ui/study_wallpaper.c |
| Pillow | 壁纸构建时转换 | 本机已有 Python 环境 11.1.0，未加入桥接运行依赖 | HPND；只用于缩放和像素格式转换，不分发库源码 |
| Open-Meteo | 当前天气 API | 按官方 /v1/forecast 文档接入 current 字段，真实请求待测 | 数据 CC BY 4.0；页面含来源；[官方接口](https://open-meteo.com/en/docs)、[许可](https://open-meteo.com/en/licence)；未安装新第三方 Python 库 |
| StudyHub Anki native 小扩展 | 今日 +10 | 自行编写，调用已有 Anki 26.09.4 的 CustomStudyRequest/new_limit_delta 与 CollectionOp；仅本机鉴权端口 8766 | 参考本机已安装 Anki 对应 API；不复制或修改 Anki/AnkiConnect 源码，不另设项目许可证；实机待测 |
| 天气及 My Day 面板 | 板端交互 | LVGL 原生控件自行绘制图标与界面，SQLite/标准库实现本地任务；无新依赖 | 仅参考 Microsoft To Do 的浅色列表、蓝色标题与圆形勾选视觉，不复制微软素材、商标或资源，不接微软账号 |

| SDK 通用抬腕示例 / CWM | 额外手势模块 | SDK v2.5.1 `example/pm/raise_wrist`、`external/cwm_lib`；链接现有 `libCWM_LIB_FULL_gcc.a`，未新增下载 | CWM 适配源码附 SiFli 限制许可（仅用于 SiFli IC，禁止逆向二进制），不能一概称为 Apache-2.0；保留 SDK 原始文件与许可，不复制算法库到仓库。参考接口，自写线程、事件冷却和屏幕适配 |
| ST LSM6DSL 底层驱动 | IMU I2C 与物理单位转换 | SDK v2.5.1 `customer/peripherals/sensor/LSM6DSL/libraries`，使用现有 API 并检查 I/O 错误 | ST 2018 三条款许可，原始源码留在 SDK，二进制分发声明见 [ST notice](../firmware/LICENSE-ST-LSM6DSL.txt)；未修改 SDK |

当前未为整个课程项目指定开源许可证；创建 GitHub 仓库并不代表已决定对全部代码或第三方内容重新授权。
