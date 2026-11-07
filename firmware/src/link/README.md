# link

负责共享 v1 JSON 帧、字节流拼接、长度/UTF-8/类型校验、握手、会话与请求关联，以及 BLE Peripheral/UART 的 SDK 接入。

保持与 `shared/protocol/v1/` 和 `docs/protocol.md` 一致。回调只做有界复制/投递；解析在普通任务中完成。BLE GATT 包边界不等于业务帧边界；断连清空半帧，未知会话消息不得触发业务写入。
