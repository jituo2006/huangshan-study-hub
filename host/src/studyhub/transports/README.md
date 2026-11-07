# transports

计划实现 `ByteTransport`：

- `ble.py`：电脑 Central、扫描选择、连接和重连、Write/Notify 分片、周期调用解码器超时检查。
- `uart.py`：串口读写、释放端口、帧传递；不包含业务服务逻辑。

当前无 BLE/UART 实现。先用真实黄山派完成首日 1 KB 双向通信与重连验证，再选择依赖和锁定版本。
