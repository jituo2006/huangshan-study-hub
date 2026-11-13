# 共享协议 v1

## 1. 信封与帧

- 编码：UTF-8 单行 JSON，行末一个 LF；内容内的换行使用 JSON 转义。
- 单帧上限：**4096 字节，含 LF**。JSON 字段类型以 `shared/protocol/v1/envelope.schema.json` 为准。
- 基础字段：`v=1`、`type`、`session`、`op`、`payload`。请求/响应还必须带 `request_id`。
- 响应带 `status=ok|error|unknown`；`error` 状态包含 `error.code` 和 `error.message`。
- `session`、`request_id`、`operation_id` 使用 1～96 字符的 ASCII 标识符（字母、数字、点、下划线、冒号、连字符）。
- 外部任务/卡片 ID 在业务 `payload` 中使用字符串；`payload` 的每个操作语义在服务实现时逐项校验，信封校验不能代替业务校验。
- 初版拒绝未知顶层字段及未知操作。新增操作须同时更新 Schema、编解码器、C 实现与文档。

合法示例位于 `shared/protocol/v1/examples.json`。接收方忽略空行；非法 UTF-8、JSON、版本、标识或信封拒绝并记错误，不交给服务。重复 JSON 键、非有限数值及超过 16 层的载荷嵌套也拒绝。半帧累计超时清空，丢弃残片直到 LF；重新握手前发送一个 LF 以恢复边界，断连时重置拼接器。

## 2. BLE 与 UART

BLE：电脑为 Central，黄山派为 Peripheral。以下为本项目分配的自定义 UUID，不是第三方标准服务：

| 用途 | UUID | 方向 |
| --- | --- | --- |
| 服务 | `7882c000-6f5f-4dcb-a47c-f198f5a854ac` | 广播及发现 |
| RX | `7882c001-6f5f-4dcb-a47c-f198f5a854ac` | 电脑 Write → 板卡 |
| TX | `7882c002-6f5f-4dcb-a47c-f198f5a854ac` | 板卡 Notify → 电脑 |

当前 BLE 每片最多 20 字节，电脑用 Write with Response，板端用 Notify；GATT 回调不是完整 JSON 帧的边界。板端和 Mac 均使用有界接收队列，溢出后断链或重连以恢复边界。板端只重试 SDK 明确未排队的单个片段，不重发完整业务帧。物理吞吐/MTU 仍待实测。

UART 当前实测为 **1000000 8N1**，使用 BSP 的 `uart1`（PA18/PA19），承载相同字节流。SDK 启动与驱动日志仍可能混入串口，解码器将这些行作为非法帧丢弃，不交给业务；当前尚未把所有 SDK 日志重定向为 `system.log`。应用自身不记录卡片全文。烧录与串口监视前释放端口。

## 3. 会话与错误

先通过 `system.hello` 确认双方版本和能力，再接受业务。任一端重启或连接重建都生成新会话；旧会话响应丢弃。心跳初定每 2 秒一次，6 秒无回应判失联，半帧超时初定 3 秒。主机解码器必须由链路任务定期调用 `expire()`，不能只在收到新字节时检查超时。

`request_id` 关联一次通信；`operation_id` 关联一次可能产生外部写入的操作。评价/完成的重复帧只能返回已有记录，不能再次执行。`operation.get` 查询同一编号的记录；电脑重启后结果不明的写入仍须核实。

建议业务错误码：`NOT_CONNECTED`、`BUSY`、`CONFIG_REQUIRED`、`SERVICE_UNAVAILABLE`、`AUTH_REQUIRED`、`RATE_LIMITED`、`TIMEOUT`、`STALE_OBJECT`、`UNSUPPORTED_CONTENT`、`UNSUPPORTED_TASK`、`RESULT_UNKNOWN`。界面显示简短可操作说明，日志不带令牌。

## 4. 操作与载荷边界

| 操作 | 类型 | 载荷重点 |
| --- | --- | --- |
| `system.hello` | 请求/响应 | 设备与电脑实例、协议版本、能力、时钟 |
| `system.ping` | 请求/响应 | 链路存活；不依赖外网服务 |
| `system.status` | 请求/响应 | 各服务状态及配置摘要 |
| `anki.start` | 请求/响应 | 建立独占本轮会话，返回问题与卡片版本 |
| `anki.reveal` | 请求/响应 | 会话、卡片 ID 和版本；返回答案与有效评价 |
| `anki.grade` | 请求/响应 | 必须带操作编号、会话、卡片 ID、版本、合法评价 |
| `anki.end` | 请求/响应 | 结束会话，不撤销已发出的评价 |
| `anki.extra` | 请求/响应 | 空载荷，必须带操作编号；只增加当天 10 张新卡额度 |
| `todo.list` | 请求/响应 | 页码或游标；每页最多 5 项，最多展示 20 项 |
| `todo.create` | 请求/响应 | 必须带操作编号；创建 Mac 本地普通任务 |
| `todo.complete` | 请求/响应 | 必须带操作编号、任务 ID 和版本；限普通支持类型 |
| `weather.get` | 请求/响应 | 配置城市；可申请刷新；返回来源及两个时间 |
| `operation.get` | 请求/响应 | 必须带被查询的操作编号 |
| `snapshot.updated` | 事件 | 模块与快照版本；旧版本不能覆盖新版本 |
| `system.log` | 事件 | 限长的模块/事件/结果，不传递秘密 |

Anki 问题和答案分别最多 1024 UTF-8 字节。任务列表标题最多 256 字节，详情最多 512 字节，截断不破坏 UTF-8 且必须说明。所有业务响应最终还须检查整帧不超 4096 字节；超限应返回错误，不发送半截 JSON。

## 5. Anki 本地初版载荷

Anki 协调器已接入 `system.status`、`anki.start/reveal/grade/end` 和 `operation.get`，与板端使用相同信封。`system.ping` 不等待 Anki 业务锁。UART 和 BLE 使用同一握手与信封，实物验证见测试报告。

- `anki.start` 的载荷为空对象，牌组由电脑配置。
- `anki.reveal` 必须包含 `review_session`、字符串 `card_id` 和正整数 `card_revision`。
- `anki.grade` 在以上载荷中增加整数 `rating`（1=again、2=hard、3=good、4=easy），且仅接受当前实际提供的选项；顶层必须带 `operation_id`。
- `anki.end` 接受 `review_session`；存在未知评价时，必须由用户在 Anki 核对后显式发送 `acknowledge_unknown=true`。这只记录人工核对并结束本轮，原记录保持 UNKNOWN，不伪造成功。
- `anki.extra` 载荷必须为空，只在 idle/empty 且无未知写入时接受，顶层必须带 `operation_id`。调用电脑原生增额扩展，确认后记录 CONFIRMED 并重新读取复习状态；重复编号返回原确认。丢失响应记录 UNKNOWN，不自动再加 10。每日默认限额不变，实际卡数受剩余新卡和 Anki 原生约束影响。
- `weather.get` 载荷允许可选布尔 `refresh`。响应的 `payload.result` 含 `text`、`source`、`observed_at`（配置时区）、`fetched_at`（UTC）、`timezone` 和 `cached`。板端把天气保存到独立快照字段，不改变 Anki 卡片状态。天气不要求操作编号，超时或断链不视为未知 Anki 写入。

2026-11-14 面板增量：天气和待办响应不再附带 Anki view，避免长词卡与五条任务叠加超过帧长。weather.get 结果新增 city（最多 20 字）、temperature、condition、high_low、updated、icon（0 晴、1 云、2 雨、3 雪、4 雷暴、5 其他）、offline；原 observed_at/fetched_at/source/cached 保留供缓存追踪，主界面只显示简短更新信息，来源说明可点击查看。只请求当前温度/天气代码与今日高低温。

本地任务协议（此轮不是 Todoist 或 Microsoft 账户接入）：

- todo.list 接受可选 page（0～3），每页 5 项。返回 tasks（id/title/completed/version）、page/pages/total/completed/date/source，最多 20 项；按未完成优先排序。
- todo.create 载荷为 title，非空且最多 256 UTF-8 字节，必须带 operation_id。
- todo.complete 载荷为 task_id、正整数 version、布尔 completed；允许勾选或取消完成，必须带 operation_id。旧版本返回 STALE_OBJECT，重新读取后才能编辑。
- 两种本地写入和操作回执在同一 SQLite 事务提交。重复操作编号不重复写入，参数不同返回 OPERATION_CONFLICT；成功响应包含更新后的列表，不乐观显示完成。超时或断链先刷新列表核对，不冻结无关 Anki 状态、不自动重发写入。
- `system.status` 可用 `payload.refresh=true` 触发只读连接检查。
- 响应载荷为 `{"result":业务结果,"view":当前复习快照}`；错误响应也尽量附带当前快照。`operation.get` 返回状态和确认元数据，不重放原评价。

快照包括 `state`、`deck`、`review_session`、`card_id`、`card_revision` 和 `confirmed_count`。默认在问题阶段只发问题，在答案阶段附带答案与 `ratings`。AnkiConnect 的状态令牌和资料库令牌只在电脑服务内部使用。

Anki 服务使用新上游 API v1 的 JSON-RPC 端点 `/api/v1`，与本项目共享协议 v1 是两套不同协议。`reviewer.answer` 返回的远端操作编号先记录，轮询得到 succeeded 后才将本地操作标记 CONFIRMED。超时/失联后不自动重新评价。Schema 仍只验证共享信封；操作载荷由协调器和服务校验，后续 C 接入应遵守这些同一约定。

## 6. 设备握手与快照

电脑发送 `system.hello` 请求，payload 含 `protocol=1`、`capabilities`、`firmware`；板卡回复相同 session/request_id，并额外返回 `device_instance`。双方能力列表至少包含 `anki`。电脑核对请求编号、会话与能力后才建立连接。每次电脑连接重建生成新 session；板端通过 TRNG 生成启动实例编号。

双方支持 `anki.local-reveal` 时，电脑可以在问题快照中携带 `cached_answer=true`、`answer` 和 `ratings`。板卡按当前会话、卡片及版本使用缓存，点击翻卡时在本地显示答案。评价照常携带操作编号，并在载荷增加 `reveal_before_grade=true`，由电脑先将 Anki 切到答案侧，再提交并确认评价。未协商该能力，或正反面合并超过单帧上限时，继续使用独立的 `anki.reveal`。Anki 确认后才读取下一张卡，D1 上传由电脑后台处理。

板卡的 hello 响应可带 `ble_rx_bytes`，声明单次 GATT RX 写入的容量。从 `studyhub-0.4` 起为 244 字节。Mac 初次握手和重连均从 20 字节开始，验证 hello 后使用板端容量、244 和实际 ATT MTU 减 3 中的最小值；缺失或无效值按 20 字节处理。继续使用带响应的 GATT 写入，整帧串行发送。板卡 TX 通知仍每片最多 20 字节，v1 的帧长和去重规则保持一致。

电脑每 2 秒发送 `system.ping`，板端工作线程独立应答，6 秒无有效响应重建会话。板端 6 秒无有效电脑消息禁用业务按钮。电脑在连接或快照变化时发送 `snapshot.updated`，payload 为 `{"module":"anki","revision":正整数,"view":复习快照}`；板卡只接受当前 session 的递增 revision，且有待确认业务时不覆盖其状态。业务响应需匹配 session/request_id/op。每次只允许一个待确认业务；并发请求返回 BUSY，不排队自动执行。

BLE 与 UART 各自拼帧；先完成 `system.hello` 的链路独占本轮，空闲时优先读取 BLE。BLE 物理断开、取消订阅或缓冲溢出使旧字节失效，连接恢复后重新握手，不重放写操作。板端 UI 意图绑定当时的显示快照版本；连接变化后延迟送达的旧意图被丢弃。Mac 进度页是独立只读查询，不属于板端协议。

板端 `study_protocol.c` 使用同一 4096 字节上限、UTF-8 检查、重复键拒绝、载荷 16 层深度上限、3 秒半帧超时与丢弃至 LF。cJSON 使用 C 字符串，**板端额外拒绝含转义 U+0000 的帧**，防止静默截断；因此它支持共享协议中的无 NUL 文本子集。Python/Schema 仍可表达 NUL，但设备首版不接受该类卡片；不要将此实现称为所有 JSON 文本全兼容。

板端 UI 即刻关闭重复点击入口；15 秒未确认显示结果不明，不重发原操作。未知评价没有板端“强行继续”入口，需在电脑核对并通过本地工具显式结束/确认，或按使用说明恢复。BLE 的分片、吞吐与断连行为仍待实测。
