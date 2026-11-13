# 整体工程框架

本文件规定当前工程边界；产品需求和验收以[设计书](学习与日程桌面终端_设计书_v0.1.md)为依据，线上的消息格式以[协议约定](protocol.md)为依据。冲突时先更新关联文档再实现，不默默维护两套规则。

## 1. 三层结构

```mermaid
flowchart LR
    subgraph Device[黄山派]
        UI[LVGL 页面]
        App[应用模型与本地计时]
        Link[协议与 BLE/UART]
        UI -->|意图| App
        App -->|快照| UI
        App <--> Link
    end
    subgraph PC[电脑配套程序]
        Transport[transports]
        Runtime[Anki 命令协调器]
        Services[services]
        Storage[storage]
        Transport <--> Runtime
        Runtime <--> Services
        Runtime <--> Storage
    end
    Link <-->|共享 v1 协议| Transport
    Services <--> External[Anki Desktop / 单词库 Worker / Todoist / Open-Meteo]
```

1. **设备层：** 用户交互、状态显示、本地计时、消息收发。没有第三方登录令牌，不直接调用云 API。
2. **电脑层：** 调用协调、数据标准化、外部服务和操作记录。Python 为实现语言；已有 Anki 本地命令行、浏览器预览、UART/BLE 桥接和 Mac 只读进度；BLE 实物待联调。
3. **协议层：** 位于 `shared/protocol/v1/`，为 BLE 和 UART 共享的应用合同，与具体传输包边界无关。

## 2. 依赖方向

```text
firmware UI → 应用事件/状态 → 板端 link 接口 → SDK 适配
host runtime → ports / config / protocol
host services → ports + 对应外部 API 客户端
host transports → ports + BLE 或串口库
host storage → ports + SQLite
```

禁止服务代码直接调用蓝牙、禁止通信代码直接操作 LVGL、禁止天气请求持有阻塞其他服务的全局锁。不要为了三项业务建立动态插件系统或消息总线平台。

## 3. 目录与交付责任

| 路径 | 内容与下一步 | 当前状态 |
| --- | --- | --- |
| `firmware/project/` | 接入课程脚手架的 SCons、Kconfig 与板型设置 | 课程工程已接入，已真实构建并烧录 |
| `firmware/src/app/` | 应用状态机、业务事件、本地计时 | Anki、结构化天气和本地待办已接入；计时待实现 |
| `firmware/src/ui/` | 首页和 Anki/待办/天气/状态页 | 五页导航、简约天气、My Day 待办已实现；实物新交互待验收 |
| `firmware/src/link/` | C 帧解析、会话检查、BLE/UART 接入 | C 解码、UART 与 BLE Peripheral 已实现；BLE 实物待验证 |
| `host/src/studyhub/config.py` | TOML 配置与基本校验 | 已实现基础框架 |
| `host/src/studyhub/protocol.py` | 有界帧编码/拼接及信封校验 | 已实现基础框架 |
| `host/src/studyhub/ports.py` | 传输、三项服务和操作存储接口 | 仅接口定义，不是业务实现 |
| `host/src/studyhub/transports/` | BLE Central、UART 两个实现 | UART 前版已实测；BLE Central 已实现，实物待验证 |
| `host/src/studyhub/services/` | Anki、本地待办、天气客户端 | Anki API v1 已真实联调；Open-Meteo 和本地任务已实现，真实新交互待验收；Todoist 未接入 |
| `host/src/studyhub/anki_runtime.py` | Anki 信封分发、会话与写入去重 | 已实现本地初版 |
| `host/src/studyhub/preview.py` | 仅绑定回环地址的小屏预览 | 已完成真实翻卡与评价 |
| `host/src/studyhub/storage/` | SQLite 缓存及操作记录 | 操作记录已实现；缓存待实现 |
| `shared/protocol/v1/` | 信封 Schema 与合法样例 | 初版已建立 |
| `host/tests/` | 协议与配置测试 | 可在无硬件条件下运行 |

## 4. 运行与调度规则

- 电脑链路和心跳独立于云端请求等待；每个服务有独立超时。
- 三个服务只保留必要的小状态；相同刷新请求可合并，评价和完成操作不能被覆盖。
- 写入调用先持久化操作编号及参数，再发往服务。恢复时不盲目重放结果不明的写入。
- Anki 当前卡片在评价前重新核对，专用复习会话不允许电脑同时操作。
- 天气可缓存；当前值时间与获取时间分开；缺失字段显示暂无。
- 所有容量和时间阈值集中定义。修改协议上限须同步 Schema、主机实现、C 实现及文档。

## 5. 实现顺序与完成判据

| 顺序 | 增量 | 完成判据 |
| --- | --- | --- |
| 1 | 板端脚手架与链路预研 | 真实屏幕显示修改；BLE 双向 1 KB 与断连重连实测，失败则切 UART |
| 2 | 单服务读取贯通 | 外部服务真实数据经过电脑程序显示到黄山派 |
| 3 | Anki 复习闭环 | 问题、答案、有效评价、真实记录及下一张一致；重复点击不重复评价 |
| 4 | 待办和天气闭环 | 真任务读取/完成；真天气及时间/缓存状态正确 |
| 5 | 本地计时与异常恢复 | 暂停继续、断连、超时、迟到响应、重启行为符合设计 |
| 6 | 封版 | 真实测试报告、资源记录、固件清单、依赖版本、可复现说明齐全 |

BLE 专项预研预算约半天。第 4 天结束后冻结新增大功能，最后两天优先实测与归档。根据后续用户要求，目前先完成不接板的 Anki 初版，再接入设备链路。应用不提供模拟服务伪装闭环；故障注入替身放在测试目录并明确标注。

## 6. Anki 本地实现

`AnkiClient` 访问本机 `/api/v1` JSON-RPC；`ReviewSession` 管理单轮状态和文本卡片；`AnkiRuntime` 使用共享信封并配合 `OperationJournal`，供命令行、预览和 UART/BLE 链路复用。浏览器不直接拿 Anki 密钥和原生状态令牌。

相同底层状态的多次读取可以返回不同不透明令牌，不能比较令牌字符串判断卡片变化。服务保留原令牌，在揭示/评价时由 Anki 原子校验，另外检查卡片 ID、显示面和本项目会话版本。评价等待远端最终成功才确认；下一张读取失败保留上一张的确认，不再次评价。

真实联调组合：Anki 26.09.4、AnkiConnect 上游 `c577b44aaadbd72dbc22c823f874a126213fe5c5`。其他版本未作兼容承诺。

Mac 只读页使用 `services/anki_progress.py` 从 AnkiConnect 读取牌组计数、词卡调度和最近记录，`monitor.py` 只在回环地址提供页面。桥接与进度共用事件循环，已确认评价通知进度刷新；只读查询不占用复习写入锁，也不生成新的评价。

Mac 桥接可启用[云端单词库](vocabulary-cloud.md)。Anki 确认评价后，在同一个 SQLite 事务中记录操作结果并为符合格式的词卡更新待同步队列。独立后台任务发送 HTTPS 写入，不占用 Anki 复习锁或 BLE 链路。板端沿用共享 v1 协议。

首页增量：UI 线程管理星空/列表/Anki/天气/待办占位五个本地页面。天气意图经应用队列、共享 weather.get 到电脑，services/weather.py 在线程中访问 Open-Meteo，独立锁和带时间缓存不占用 Anki 写锁。待办无真实服务接入。anki.extra 使用现有写操作日志，在电脑独立本机小扩展调用原生 Custom Study；scripts/reset_anki_demo.py 为显式验收工具，通过原生 scheduling.reset 复位指定 100 卡，确认后将 unseen 状态和审计原子写入原 SQLite。详见[首页与工具](home-and-tools.md)；这些新增服务尚待实物/真实 API 验收。

后续面板增量将待办占位替换为 My Day 本地列表，services/todo.py 通过独立 SQLite tasks.sqlite3 保存普通任务与幂等回执，新增/完成在事务中确认。任务读写在电脑线程执行，不持有 Anki 锁。新增 study_panels.c 管理天气卡片、任务行与输入键盘，业务状态仍归应用模型。天气/待办响应不附带 Anki view，单帧最多五项且保证容量边界。微软仅为视觉参考，没有账号接入。

## 7. 版本管理

默认分支 `main` 保存可检查状态，日常实现分支使用 `codex/` 前缀。设计书先独立提交，随后提交工程框架。每次真实验证记录对应提交；未验证条目标为未执行。当前框架的主机检查不能证明固件可编译、BLE 可连接或第三方服务可用。

## 8. 额外抬腕亮灭屏模块

按用户新增要求接入 `firmware/src/motion/`，使用 SDK CWM 通用抬腕/放腕分类；不增加第四项电脑业务。IMU 线程读取数据并经过 3 秒事件冷却，向应用队列投递屏幕切换意图；应用模型维护 screen_on，UI 线程根据快照设置屏幕亮度并管理输入。屏幕熄灭时保持通信和业务运行，不接入整机深睡。通用算法沿用官方加速度输入，不承诺固定角度或陀螺仪融合。见 [模块说明](wrist-screen.md)。
