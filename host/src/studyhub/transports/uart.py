"""Blocking byte transport. It deliberately knows nothing about Anki."""


class UartTransport:
    def __init__(self, port: str, baudrate: int):
        try:
            import serial
        except ImportError:
            raise RuntimeError("请先安装 host/requirements-uart.txt") from None
        self.serial = serial.Serial(port=None, baudrate=baudrate, timeout=0.05, write_timeout=2, exclusive=True)
        # Both signals must be deasserted: the board uses them for auto-download/reset.
        self.serial.dtr = False
        self.serial.rts = False
        self.serial.port = port
        self.serial.open()

    def read(self) -> bytes:
        return self.serial.read(min(max(self.serial.in_waiting, 1), 4096))

    def write(self, data: bytes) -> None:
        if self.serial.write(data) != len(data):
            raise OSError("串口写入不完整；不会自动重试业务操作")

    def close(self) -> None:
        self.serial.close()
