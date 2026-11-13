# services

计划实现 `ports.py` 中三个服务接口：

- `anki.py`：当前卡片、揭示、评价与会话对象检查；AnkiConnect 保持本机访问，不直接修改 Anki 数据库。
- `todoist.py`：分页读取与普通任务完成，核对循环任务和子任务，保留日期语义。
- `weather.py`：单城市预报、单位、空值、缓存和双时间。

服务不依赖蓝牙或串口。数据格式只向上层输出简化结构。写操作的持久化编号及重复请求处理由运行协调器统一承担，服务调用自身不做盲目重试。

`anki.py` 已实现基于 AnkiConnect API v1 的客户端与单会话文本复习；本地协调器位于 `anki_runtime.py`，命令行与小屏预览页复用该协调器。真实环境验证结果见测试报告。

天气使用 weather.py 的 Open-Meteo 客户端；todo.py 为 Mac 本地任务存储，独立 SQLite 事务保存任务和操作回执，不接微软/Todoist 账号。任务及天气线程不持有 Anki 业务锁。AnkiConnect 原生 `stateToken` 用于服务端对象校验，评价操作轮询到最终状态后才确认。未知结果不自动重放。
