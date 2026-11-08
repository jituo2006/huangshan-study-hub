# 黄山派固件

已接入课程 `course_starter` 必要构建文件，实现 LVGL Anki 页面、应用快照队列和共享 v1 UART。原例程与 Anki 固件均已真实编译和烧录；用户在板上操作的 4 次评价与真实 Anki 记录一致。BLE、待办、天气和完整整机验收未完成。

- SDK v2.5.1，板型 `sf32lb52-lchspi-ulp`，RT-Thread，LVGL 9.4.0。
- 屏幕 390×450；USB 供电；UART1 / 1000000 8N1；BLE 仍为后续首选无线方案。
- `src/main.c` 为唯一 UI 线程；`app/study_app.c` 中工作线程独占业务模型和串口接收；UI 回调只投递意图。
- `link/study_protocol.c` 负责有界帧解析；保留 SDK 原 BSP，不猜测/重配电源键与外设引脚。
- SDK、工具链、构建目录和运行数据不提交，原始许可文件保留。

从根目录运行 `bash scripts/build_firmware.sh`。下载、运行、来源和已知限制见 [板卡接入说明](../docs/board-bringup.md)。
