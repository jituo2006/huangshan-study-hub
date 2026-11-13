# 云端单词库

黄山派通过 BLE（或备用 UART）发送现有 v1 Anki 评价。Mac 桥接等待 Anki 确认，再把符合格式的词条写入本机待同步队列。后台任务通过 HTTPS 将词条写入独立的 Cloudflare D1。Anki 继续提供词卡和安排复习。板端沿用现有页面和协议，令牌仅存于 Mac 与 Worker。

## 表结构与语义

| 字段 | 说明 |
| --- | --- |
| `word` | 英语单词主键。转为小写、去首尾空白、统一全半角和撇号，允许单词内的连字符和撇号 |
| `translation_zh` | 卡片背面的中文释义 |
| `status` | `unseen` 未学（测试重置），`forgotten` 不记得（Anki 重来），`unsure` 不确定（困难），`familiar` 熟悉（良好、简单） |
| `reviewed_at_ms` | Anki 最近一次评价的 Unix 毫秒时间，用于比较记录的新旧 |
| `operation_id` | 已确认的 v1 评价操作编号，用于关联回执及处理同一毫秒的并列记录 |

首版面向单用户、一词一行，词卡使用英文单词正面、包含中文的纯文本背面。整句、反向卡、没有中文的背面和缺少有效评价时间的卡片仍按 Anki 的原有规则复习，桥接日志会记录跳过同步的操作编号。一个拼写对应多个词义时，云端保留最新评价对应的整段释义。首次启用后从后续评价开始收集；已有牌组与历史记录的批量迁移另行处理。

100 词完整学习库保存在现有 Anki 资料库中，通过 `scripts/seed_anki_demo.py` 补齐；不新建数据库或自定义调度器。每天最多 10 个新词由 Anki 牌组选项控制。D1 的 `vocabulary` 仍是已评价单词的最新状态表，未学单词不会预填为 familiar；因此 D1 行数可以小于 100，也不等于当天学习数。`familiar` 是最近一次 Good/Easy 的状态映射，并不代表已经永久掌握。

现增加显式测试重置工具，可在原生重置 100 卡后，将这 100 词的 `unseen` 状态写入原待同步队列；重启桥接后同步。需要先应用 `0002_unseen.sql` 并部署新版 Worker，已有行会保留。此功能不会自动执行，详细步骤、作用范围及部分成功边界见[首页与验收工具](home-and-tools.md)。unseen 的 reviewed_at_ms 为重置时间。

已确认操作与词条入队共用 SQLite 事务。Mac 断网或退出后，未收到云端回执的词条继续保存在本机。队列按目标地址隔离，同一词保留最新待同步记录。D1 使用条件 UPSERT，重复上传同一个操作或晚到的旧操作都不会覆盖最新状态。Anki 的未知评价仍需人工核对。Mac 的确认日志区分 Anki 评价和词库上传。

## 部署到独立 Cloudflare 资源

首次在本机终端运行以下命令并完成浏览器授权。若账号已有同名单词库或 Worker，请先核对资源归属。

```bash
npx wrangler@4.158.0 login
cd cloud/vocabulary
npx wrangler@4.158.0 d1 create studyhub-vocabulary
cp -n wrangler.toml wrangler.local.toml
```

把 D1 创建结果中的数据库 ID 填入 `wrangler.local.toml`，替换全零 ID。首次部署在 `cloud/vocabulary` 中生成本项目专用令牌。

```bash
npx wrangler@4.158.0 d1 migrations apply DB --remote --config wrangler.local.toml
(umask 077; printf 'STUDYHUB_VOCAB_TOKEN=%s\n' "$(openssl rand -hex 32)" > .env.vocabulary)
npx wrangler@4.158.0 deploy --config wrangler.local.toml --secrets-file .env.vocabulary
```

记下 Worker 的 HTTPS URL。轮换令牌时用新的本地令牌重新部署，并用它重启 Mac 桥接。绑定、迁移和密钥设置依据 [Cloudflare D1 指南](https://developers.cloudflare.com/d1/get-started/) 与 [Workers Secrets](https://developers.cloudflare.com/workers/configuration/secrets/)。

## 启用桥接同步

在项目根目录，把 `host/config.example.toml` 复制为 `host/vocabulary.local.toml`，在 `[vocabulary]` 下将 `endpoint` 设为部署 URL 加 `/v1/vocabulary`。已完成部署的 Mac 上已生成这份 BLE 配置，原有 UART 配置可单独使用。首次联调使用项目隔离的 `StudyHub-Test` 牌组。配置留空时，原有桥接继续运行。

```bash
set -a
source cloud/vocabulary/.env.vocabulary
set +a
SSL_CERT_FILE=/etc/ssl/cert.pem PYTHONPATH=host/src .venv/bin/python -m studyhub anki bridge --config host/vocabulary.local.toml
```

上面的 macOS 命令为当前 Python 虚拟环境显式使用系统 CA 文件。已有可用默认 CA 的 Python 可以省略 `SSL_CERT_FILE`。

保持 Anki/AnkiConnect 运行，使用支持 BLE 的板端固件连接 Mac。用板上的 Start、Show answer 和评价完成一张示例词卡。看到 Mac 日志 `词库同步已确认` 后，到 Cloudflare D1 控制台核对该单词、释义、状态、时间和操作编号。断网后可用一张示例卡再次评价，检查 Mac 显示待重试且 Anki 照常完成，恢复网络后检查 D1 的最新值。板上能切到下一张表示 Anki 评价成功，云端同步状态以 Mac 日志为准。
