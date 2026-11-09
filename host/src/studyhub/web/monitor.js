"use strict";
const el = (id) => document.getElementById(id);
const queues = {new:"新卡", learning:"学习中", review:"复习", relearning:"重学", suspended:"暂停", buriedByScheduler:"自动隐藏", buriedByUser:"手动隐藏", dayLearning:"跨日学习", preview:"预览"};
const ratings = {again:"重来", hard:"困难", good:"良好", easy:"简单"};
const phases = {waiting:"等待设备", scanning:"正在扫描", connecting:"正在连接", connected:"设备已连接", disconnected:"连接已断开", "read-only":"只读查看"};
const date = (value) => value ? new Date(value).toLocaleString("zh-CN") : "—";
let refreshing = false;

function render(state) {
  const d = state.data;
  el("deck").textContent = `${state.deck}${d ? ` · ${String(d.scheduler).toUpperCase()}` : ""}`;
  el("link").textContent = `${({ble:"BLE",uart:"USB",monitor:"Mac"})[state.link.mode] || "Mac"} · ${phases[state.link.phase] || "等待设备"}`;
  el("notice").textContent = state.error ? `${state.cached ? "当前显示上次数据：" : ""}${state.error}` : "";
  if (!d) return;
  for (const key of ["new","learning","review","total"]) el(key).textContent = d.counts[key];
  const review = d.latest_review;
  el("latest").textContent = review ? `${review.word} · ${ratings[review.rating] || "调度记录"} · ${date(review.answeredAt)}` : "此牌组暂无复习记录";
  el("scope").textContent = `${d.rows.length} 张${d.truncated ? "（首批，包含最近评价的卡片）" : ""}。FSRS 无原生数据时显示 —。`;
  const rows = d.rows.map((card) => {
    const tr = document.createElement("tr");
    if (review?.cardId === card.card_id) tr.className = "latest";
    const interval = card.learningIntervalSeconds > 0 ? `${card.learningIntervalSeconds} 秒` : card.intervalDays > 0 ? `${card.intervalDays} 天` : "—";
    const memory = card.fsrsMemory?.stabilityDays;
    for (const value of [card.word, queues[card.queue] || card.queue || "—", interval,
                         card.repetitions ?? "—", card.lapses ?? "—", Number.isFinite(memory) ? `${memory.toFixed(2)} 天` : "—"]) {
      const td = document.createElement("td"); td.textContent = value; tr.append(td);
    }
    return tr;
  });
  el("cards").replaceChildren(...rows);
  el("source").textContent = `${d.source} · ${state.cached ? "缓存 · " : ""}读取时间 ${date(d.fetched_at)}`;
}
async function refresh() {
  if (refreshing) return;
  refreshing = true;
  try {
    const response = await fetch("/api/progress", {cache:"no-store"});
    if (!response.ok) throw new Error();
    render(await response.json());
  } catch {
    el("notice").textContent = "连接不到 Mac 配套程序；如有数据，仍显示上次读取结果。";
  } finally { refreshing = false; }
}
el("refresh").addEventListener("click", refresh);
refresh();
setInterval(refresh, 2500);
