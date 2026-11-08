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

从不超过 20 字节的保守分片起步，实测后再调节；GATT 回调不是完整 JSON 帧的边界。写入是否使用带响应模式、通知排队方式及实际 MTU 以 SDK 和首日实测为准，不能假定栈会接收无限连续分片。

UART 初定 115200 8N1，承载相同的字节流。应用日志通过 `system.log` 事件发送，避免任意打印混入协议；握手前可以过滤启动日志。烧录与串口监视前释放端口。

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
| `todo.list` | 请求/响应 | 页码或游标；每页最多 5 项，最多展示 20 项 |
| `todo.complete` | 请求/响应 | 必须带操作编号、任务 ID 和版本；限普通支持类型 |
| `weather.get` | 请求/响应 | 配置城市；可申请刷新；返回来源及两个时间 |
| `operation.get` | 请求/响应 | 必须带被查询的操作编号 |
| `snapshot.updated` | 事件 | 模块与快照版本；旧版本不能覆盖新版本 |
| `system.log` | 事件 | 限长的模块/事件/结果，不传递秘密 |

Anki 问题和答案分别最多 1024 UTF-8 字节。任务列表标题最多 256 字节，详情最多 512 字节，截断不破坏 UTF-8 且必须说明。所有业务响应最终还须检查整帧不超 4096 字节；超限应返回错误，不发送半截 JSON。

## 5. Anki 本地初版载荷

Anki 本地协调器已接入 `system.status`、`anki.start/reveal/grade/end` 和 `operation.get`，与未来板端使用相同信封。`system.ping` 不等待 Anki 业务锁。尚未接入 BLE/UART 握手与字节收发。

- `anki.start` 的载荷为空对象，牌组由电脑配置。
- `anki.reveal` 必须包含 `review_session`、字符串 `card_id` 和正整数 `card_revision`。
- `anki.grade` 在以上载荷中增加整数 `rating`（1=again、2=hard、3=good、4=easy），且仅接受当前实际提供的选项；顶层必须带 `operation_id`。
- `anki.end` 接受 `review_session`；存在未知评价时，必须由用户在 Anki 核对后显式发送 `acknowledge_unknown=true`。这只记录人工核对并结束本轮，原记录保持 UNKNOWN，不伪造成功。
- `system.status` 可用 `payload.refresh=true` 触发只读连接检查。
- 响应载荷为 `{"result":业务结果,"view":当前复习快照}`；错误响应也尽量附带当前快照。`operation.get` 返回状态和确认元数据，不重放原评价。

快照包括 `state`、`deck`、`review_session`、`card_id`、`card_revision` 和 `confirmed_count`；问题阶段只带问题，答案阶段才带答案与 `ratings`。AnkiConnect 的状态令牌和资料库令牌只在电脑服务内部使用，不发给预览页或板端。

Anki 服务使用新上游 API v1 的 JSON-RPC 端点 `/api/v1`，与本项目共享协议 v1 是两套不同协议。`reviewer.answer` 返回的远端操作编号先记录，轮询得到 succeeded 后才将本地操作标记 CONFIRMED。超时/失联后不自动重新评价。Schema 仍只验证共享信封；操作载荷由协调器和服务校验，后续 C 接入应遵守这些同一约定。
