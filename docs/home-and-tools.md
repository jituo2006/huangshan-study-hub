# 首页、天气与 Anki 验收工具

## 板端交互

开机显示 390×450 星空壁纸，点击进入列表。列表提供 Anki / vocabulary、Weather、To-do list；Wallpaper 返回首页。进入业务页不会自动开始或评价 Anki 卡片，Back 只导航，不结束正在进行的 Anki 会话。

- Anki 保留原生四档评价。空闲或无到期卡时可点 **Today +10**，由电脑调用 Anki 原生 Custom Study `new_limit_delta=10`，仅增加今天的新词额度，默认每天 10 个不变。增额确认后重新开始复习；词库剩余不足时不能保证实际再出现 10 个词。进行复习、断连、等待确认或结果不明时禁用增额。需要先 End 当前复习。
- 天气进入时请求一次，也可 Refresh。页面为浅蓝背景、白色圆角卡片、大号温度和简洁图标，保留城市、天气与今日高低温。Mac 只向 Open-Meteo 请求当前温度/天气代码和今日最高最低温，不再请求湿度与风速。原始 Fetched/时区不堆在主画面，更新时间与缓存提示放在次级文字；点击底部来源查看许可说明。城市、经纬度和时区来自已有 `[weather]`。断网只显示已有的带时间缓存，读取不占用 Anki 锁。
- 待办改为参考 Microsoft To Do 的浅色 My Day 列表：蓝色标题、圆形勾选、完成划线、剩余/完成计数、分页和新增任务。任务保存在 Mac 忽略目录的 tasks.sqlite3，首次为空，不填充假任务。支持勾选后取消完成，只有后端确认才更新列表；无微软账号或 Todoist 接入。每页 5 条、最多 20 条。板端 Add a task 打开触屏键盘（英文布局），80 字符以内；后端同时限制 256 UTF-8 字节。断连时可看已显示的列表，但禁用编辑；恢复连接先 Reload。

星空为本项目生成的原创画面。固件嵌入 RGB565 图像，不依赖网络加载壁纸；转换图位于 `firmware/assets/starry-sky.png`，C 资源位于 `firmware/src/ui/study_wallpaper.c`。屏幕边缘、点击和长文本滚动须在实物核对。

## 启用今日 +10

AnkiConnect 当前已安装的 v1 API 没有每日临时额度接口，因此本项目增加独立小扩展 `anki_addons/studyhub_native/`，只调用已安装 Anki 26.09.4 的原生 `CustomStudyRequest`。没有修改 AnkiConnect 或直接操作 Anki 数据库。

停止桥接，正常退出旧隔离 Anki，然后从项目根目录运行：

```bash
.venv/bin/python scripts/run_anki_sandbox.py --headless
```

启动器将小扩展安装到项目隔离资料库，生成仅本机使用的随机令牌，再启动 Anki。小扩展监听 `127.0.0.1:8766`，只接受带令牌、无浏览器 Origin 的固定增额请求；不提供通用代码执行。密钥保存在忽略的 `data/studyhub-native.key`，不要提交。默认桥接配置的数据目录为该 `data` 目录；若自行更改数据目录，需要将同一密钥复制到对应目录并限制权限。

再按原使用方式启动 Mac 桥接：

```bash
set -a
source cloud/vocabulary/.env.vocabulary
set +a
SSL_CERT_FILE=/etc/ssl/cert.pem PYTHONPATH=host/src .venv/bin/python -m studyhub anki bridge --config host/vocabulary.local.toml
```

不启用云同步时可改用 `host/config.example.toml`，不必加载词库令牌。新版板端已通过 CodeKit 在实际识别的 USB 串口下载并校验，旧固件不会出现首页和按钮。小扩展与当前用户已有的任意系统 Anki 资料库不会自动关联。

增额请求也有操作编号及本地持久化确认。响应丢失或断链时禁止自动重试；先在 Mac 核对今日额度，再人工结束未知轮次。不要为了清除错误删除操作数据库。

## 测试清零：仅在电脑终端显式执行

该功能恢复**配置牌组内带 studyhub_demo 标签的 100 个项目单词**为新卡，重置原生卡片复习/遗忘计数；不删除词卡、不清空其他牌组，也不删除 Anki 历史复习日志、桥接操作审计或已经完成的每日统计。每日新词额度仍由 Anki 管理，测试当天额度已用完时可用 Today +10。

脚本要求恰好识别 100 个唯一示例词及 100 张卡。数量不足、重复卡、格式异常或存在未核实写入时，在写入前停止。Anki 重置接口按卡片执行，返回异常可能已有部分卡片被重置；该情况记录 UNKNOWN，先核对，不能盲目重跑。

启用云同步前，先为 D1 增加明确的 `unseen`（未学）状态，并部署接受该状态的 Worker：

```bash
cd cloud/vocabulary
npx wrangler@4.158.0 d1 migrations apply DB --remote --config wrangler.local.toml
npx wrangler@4.158.0 deploy --config wrangler.local.toml
```

迁移保留所有已有词条。部署前请沿用现有 Worker 密钥；不要覆盖或打印密钥。若尚未部署，重置仍能在本地完成，但 unseen 同步会被旧 Worker 拒绝并留在队列。

退出桥接和任何可评价预览，保留 Anki 运行，在项目根目录显式执行：

```bash
.venv/bin/python scripts/reset_anki_demo.py --config host/vocabulary.local.toml --confirm-reset RESET-100
```

成功后输出 `reset_cards=100` 和 `cloud_queued=100`（配置同步时）。本地确认和 100 条 unseen 入队共用事务；重启桥接后后台上传，D1 仍为每个词一行，以时间和操作编号拒绝迟到旧状态。此时 `reviewed_at_ms` 对 unseen 表示本次重置时间，不是完成了一次复习。新评价会正常覆盖 unseen。

该命令不会在启动时执行，板端没有清零按钮。本次实现过程中**没有执行真实清零、远程迁移或部署**。

## 验证边界

主机既有 56 项回归通过，新增 4 项关键检查覆盖增额去重/未知结果不重试、天气缓存及独立锁、100 条 unseen 入队及迁移保留旧行；C 解码器 17 项检查通过。固件首次编译因图像声明缺分号失败，修正后构建通过，主镜像 2,159,792 字节。

已执行：CodeKit 使用实际枚举的 CH340 串口下载并校验（退出码 0）；串口读到 BLE ready、广播结果 0，随后释放串口。主镜像 SHA-256 为 f69511d991d8565211a741ba8b62e76a6e9be2a44048531e8c05b649600a0013。

尚未执行：实物页面触摸/排版、真实天气请求、真实 +10 生效及跨日恢复、真实 100 卡清零、云端迁移和同步。替身检查、编译、下载及广播日志不代表以上交互或服务验收。

2026-11-14 面板更新后，需停止旧桥接并重新运行相同 anki bridge 命令以加载结构化天气和本地待办；Anki 无需为这次面板更新重启。天气与待办使用独立结果快照，不改变卡片状态。新增检查覆盖任务创建/去重/版本校验/重启持久化/分页与帧长，以及精简天气字段和缺失温度处理。
