let wireSession, view = {}, busy = false, blocked = false, connectionLabel = '待检查';
const $ = id => document.getElementById(id);
function note(text) { $('notice').textContent = text || ''; $('notice').style.display = text ? 'block' : 'none'; }
function args() { return {review_session:view.review_session,card_id:view.card_id,card_revision:view.card_revision}; }
function button(label, action, primary=false, wide=false) {
  const b=document.createElement('button'); b.textContent=label; b.className=(primary?'primary ':'')+(wide?'wide':'');
  b.onclick=action; b.disabled=busy || blocked; $('actions').append(b);
}
function render() {
  $('connection').textContent=busy ? '处理中…' : blocked ? '请核对结果' : connectionLabel;
  $('deck').textContent=view.deck || '未配置牌组'; $('count').textContent=`本轮 ${view.confirmed_count || 0} 张`;
  $('actions').replaceChildren(); $('content').className='content'; $('content').replaceChildren();
  if(view.state==='question') {
    $('content').textContent=view.question; button('显示答案',()=>command('anki.reveal',args()),true,true);
  } else if(view.state==='answer') {
    $('content').classList.add('answer'); const q=document.createElement('div'); q.className='question-caption'; q.textContent=view.question;
    $('content').append(q,document.createTextNode(view.answer));
    for(const r of view.ratings || []) button(`${r.label} · ${r.interval || ''}`,()=>command('anki.grade',{...args(),rating:r.rating}),r.rating===3);
  } else if(view.state==='unknown') {
    $('content').textContent=view.message || '结果待核实';
    button('已在 Anki 核对，结束本轮',()=>command('anki.end',{review_session:view.review_session || '',acknowledge_unknown:true}),false,true);
  } else if(view.state==='error') {
    $('content').textContent=view.message || '请检查 Anki 状态';
    button('结束本轮后重试',()=>command('anki.end',{review_session:view.review_session || ''}),false,true);
  } else {
    $('content').textContent=view.state==='empty' ? view.message : '连接电脑上的 Anki，开始一轮专注复习。';
    button('开始本轮复习',()=>command('anki.start'),true,true);
  }
  $('end').disabled=busy || blocked || !view.review_session || view.state==='unknown'; $('check').disabled=busy || blocked;
}
async function command(op,payload={}) {
  if(busy || blocked) return; busy=true; note(''); render();
  const request={v:1,type:'request',session:wireSession,request_id:crypto.randomUUID(),op,payload};
  if(op==='anki.grade') request.operation_id=crypto.randomUUID();
  try {
    const response=await fetch('/api/command',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(request)});
    if(!response.ok) throw Error('电脑程序响应异常；写入请求不会自动重发，请先核对 Anki 后刷新页面。');
    const result=await response.json();
    if(result.payload?.view) view=result.payload.view;
    if(result.error) {
      note(result.error.message);
      if(['SERVICE_UNAVAILABLE','AUTH_REQUIRED','INCOMPATIBLE_API'].includes(result.error.code)) connectionLabel='连接异常';
    }
    const info=result.payload?.result?.info;
    if(info?.anki_version) { connectionLabel='Anki 已连接'; $('details').textContent=`Anki ${info.anki_version} · API v${info.api_major} · 资料库 ${info.profile}。配置牌组${info.deck_exists?'已找到':'未找到'}。`; }
    if(result.status==='ok' && ['anki.start','anki.reveal','anki.grade'].includes(op)) connectionLabel='Anki 已连接';
  } catch(error) {
    if(op==='anki.grade') blocked=true;
    else connectionLabel='连接异常';
    note(error.message);
  } finally { busy=false; render(); }
}
async function init() {
  try { const response=await fetch('/api/state'); const data=await response.json(); wireSession=data.session; view=data.view; render(); await command('system.status',{refresh:true}); }
  catch { note('本地程序未连接，请启动服务后刷新页面'); }
}
$('check').onclick=()=>command('system.status',{refresh:true});
$('end').onclick=()=>command('anki.end',{review_session:view.review_session || ''});
init();
