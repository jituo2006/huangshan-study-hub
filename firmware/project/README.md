# 构建骨架

SConstruct/SConscript/Kconfig/rtconfig.py 来自课程 course_starter.zip。Kconfig 和 rtconfig.py 保持原内容，应用编译路径不变；为 BLE 按 SDK 官方 peripheral 例程在 SConstruct 增加 AddLCPU，生成并嵌入低功耗核镜像。功能配置集中在 proj.conf，含义和依据见 docs/board-bringup.md、docs/anki-ble.md。

从仓库根目录运行 `bash scripts/build_firmware.sh`。输出为本目录 build_sf32lb52-lchspi-ulp_hcpu；使用其中 SDK 生成的 uart_download.sh 下载 bootloader、main、ftab。先退出 bridge/串口监视器，禁止以猜测地址仅下载 main.bin。
