# storage

计划用标准库 SQLite 保存有效配置/缓存和操作记录。

操作记录键为 `operation_id`，绑定业务名、目标及规范化参数；相同编号不同参数拒绝。先保存 PREPARED，再保存 DISPATCHED 后调用外部写接口，随后记 CONFIRMED、FAILED 或 UNKNOWN。重启时 DISPATCHED 不能自动重发。

记录只在电脑端保存，不上传 Git。个人卡片/任务内容不默认进入诊断日志。

`operations.py` 已实现 SQLite 操作记录与参数摘要去重。进程重启将 DISPATCHED 标为 UNKNOWN；用户显式确认核对后可以结束本轮，但记录不改成成功。其他数据缓存尚未实现。该机制不提供外部系统“恰好一次”承诺。
