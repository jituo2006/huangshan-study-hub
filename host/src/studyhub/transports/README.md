# transports

计划实现 `ByteTransport`：

- `ble.py`：电脑 Central、扫描选择、连接和重连、Write/Notify 分片、周期调用解码器超时检查。
- `uart.py`：串口读写、释放端口、帧传递；不包含业务服务逻辑。

`uart.py` 已使用 pyserial 3.5 接入实际板卡，只负责阻塞字节读取/写入与关闭；通过工作线程等待读取，业务分发位于 `device_bridge.py`。DTR/RTS 保持撤销，避免保持板卡复位。烧录前停止 bridge，释放串口。BLE、1 KB 双向专项和重连专项仍待验证。
