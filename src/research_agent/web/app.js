const $=id=>document.getElementById(id)
const el=(tag,text,parent,cls)=>{const x=document.createElement(tag);x.textContent=text;if(cls)x.className=cls;parent.append(x);return x}
const api='/api/v1',runs=api+'/runs'
let epoch=0,token='',current='',stream,paused=false,session=0,cap,history=[],pending=null
const cursors=new Map()
const states={SUCCEEDED:'执行完成',WAITING_APPROVAL:'等待审批',QUEUED:'已接纳',RUNNING:'执行中',FAILED:'执行失败',EXPIRED:'审批已过期',CANCELLED:'已取消',CANCEL_REQUESTED:'正在取消',REJECTED:'已拒绝',RECOVERY_REQUIRED:'待人工核对'}
const outcomes={CLARIFY:'请限定一个目标并明确版本、对象与指标。不会执行被禁止的操作。',ABSTAINED:'证据不足，未给出结论。',ANSWERED:'已根据本次证据生成结果',COMPLETED:'已批准，权威报告可下载',RECOVERY_REQUIRED:'暂停执行，请由本机操作者核对日志及可能的费用。'}
const warn=e=>{if(e.name!=='AbortError'){$('error').hidden=false;$('error').textContent=e.message}}
const clear=()=>{$('error').hidden=true}
function button(parent,text,fn,cls){
 const b=el('button',text,parent,cls);b.type='button'
 b.onclick=async()=>{b.disabled=true;clear();try{await fn()}catch(e){warn(e)}finally{b.disabled=false}}
 return b
}
async function request(url,body,key,opts={}){
 const pass=token
 const headers={Authorization:'Bearer '+pass}
 if(key)headers['Idempotency-Key']=key
 if(body)headers['Content-Type']='application/json'
 const r=await fetch(url,{headers,method:body?'POST':'GET',body:body?JSON.stringify(body):undefined,...opts})
 if(pass!==token)throw new DOMException('changed','AbortError')
 if(!r.ok){const err=await r.json();throw Error((err.code||r.status)+' · '+(err.message||'请重新登录或刷新任务'))}
 return r
}
const read=async url=>(await request(url)).json()
function reset(){
 epoch++;session++;stream?.abort();token='';current='';history=[];cursors.clear();pending=null
 for(const k of ['events','summary','title','proof','recent','actions','output','budget','meta','connection'])$(k).replaceChildren()
 $('q').value='';$('filter').value='';$('logout').hidden=true;$('login').hidden=false;document.querySelector('main').hidden=true
 $('online').textContent='未连接';$('mode').textContent='本机工作台';$('state').textContent='等待提交';clear()
}
$('logout').onclick=reset
$('auth').onsubmit=async e=>{
 e.preventDefault();clear();token=$('token').value.trim();$('token').value=''
 try{
  cap=await read(api+'/capabilities')
  $('login').hidden=true;$('logout').hidden=false;document.querySelector('main').hidden=false
  $('mode').textContent=cap.mode+' · 可用 '+(cap.retrieval.length>1?'BM25 / BGE / RRF':'BM25')
  $('online').textContent='已连接 · '+cap.owner
  $('limit').textContent='执行槽 '+cap.workers+' · 队列 '+cap.queue+' · '+cap.schema
  $('method').replaceChildren(...cap.retrieval.map(k=>new Option(({bm25:'BM25',dense:'Dense',rrf:'Hybrid'})[k],k)))
  $('title').textContent='有来源，可核对的科研分析'
  await refresh()
 }catch(e){reset();warn(e)}
}
for(const [name,q]of [['文献 · gPC 选基','gPC 正交展开如何根据概率分布选基'],['比较 · 误差与耗时','比较 R001 R002 v1 误差和耗时'],['对照 · 硬件差异','比较 R029 R030 v1 误差和耗时'],['报告 · Poisson 收敛','Poisson P015 P031 P063 P127 v1 收敛阶研究报告']]){
 button($('examples'),name,()=>{$('q').value=q;$('intent').value=q.includes('报告')?'report':'read';$('version').value='';$('q').focus()})
}
$('compose').onsubmit=async e=>{
 e.preventDefault();clear()
 const body={question:[$('q').value.trim(),$('version').value].filter(Boolean).join(' '),intent:$('intent').value,retrieval:$('method').value}
 if(cap.mode==='LIVE'&&!confirm('此请求可能产生真实费用。仅可发送已获授权的公开资料，确认提交？'))return
 const sig=JSON.stringify(body)
 if(pending?.sig!==sig)pending={sig,key:crypto.randomUUID()}
 const id=session,tag=++epoch;stream?.abort();$('send').disabled=true
 $('state').textContent='正在接纳';$('connection').textContent='等待事务提交'
 try{
  const r=await request(runs,body,pending.key)
  const a=await r.json()
  if(id!==session||tag!==epoch)return
  pending=null;await select(a.id)
 }catch(e){if(id===session)warn(e)}finally{$('send').disabled=false}
}
function recent(){
 $('recent').replaceChildren()
 for(const j of history.filter(j=>j.question.includes($('filter').value))){
  button($('recent'),states[j.state]+' · '+j.question,()=>select(j.id),j.id===current?'active':'')
 }
}
async function refresh(){
 const id=session,r=await read(runs)
 if(id!==session)return
 history=r.items;recent()
}
$('filter').oninput=recent;$('refresh').onclick=()=>refresh().catch(warn)
function plot(f){
 const c=el('canvas','', $('output'));c.width=940;c.height=372;c.setAttribute('aria-label','网格步长与相对误差的双对数图')
 const g=c.getContext('2d'),X=f.h.map(Math.log2),Y=f.errors.map(Math.log10)
 const pos=(x,a)=> (x-Math.min(...a))/(Math.max(...a)-Math.min(...a)||1)
 g.fillStyle='#edf6f6';g.fillRect(0,0,940,372);g.font='20px sans-serif'
 let last
 X.forEach((v,i)=>{
  const x=125+pos(v,X)*690,y=266-200*pos(Y[i],Y)
  g.strokeStyle='#c1dada';g.beginPath();g.moveTo(x,y);g.lineTo(x,300);g.stroke()
  g.fillStyle='#163c50';g.fillText(f.errors[i].toExponential(2),x-40,y-16);g.fillText('1/'+Math.round(1/f.h[i]),x-24,324)
  if(last){g.beginPath();g.moveTo(...last);g.lineTo(x,y);g.strokeStyle='#00877a';g.lineWidth=3;g.stroke()}
  g.beginPath();g.arc(x,y,7,0,Math.PI*2);g.fill();last=[x,y]
 })
 g.fillText('相对 L2 误差 · 对数轴',22,33);g.fillText('h · 对数轴',435,359)
}
function table(head,rows){
 const t=el('table','',$('output'))
 for(const [i,values]of [head,...rows].entries()){
  const tr=el('tr','',t);for(const v of values)el(i?'td':'th',v??'缺失',tr)
 }
}
function show(result,path,t){
 const box=$('output'),proof=$('proof'),f=result?.facts
 if(!f){
  if(result?.request)el('p',result.request.message,box)
  if(result?.coverage){
   el('p',result.coverage.status==='OUT_OF_DOMAIN'?'超出知识范围':'缺少证据',box)
   for(const a of result.coverage.requirements)el('p','未覆盖 · '+a.condition,box)
  }
  return
 }
 const x=f.facts||f
 if(f.table){el('p',f.origin+' · '+f.version,proof);el('p',f.limitations,proof)}
 if(x.orders){
  plot(x);table(['网格','相对 L2','局部阶'],x.h.map((h,i)=>[Math.round(1/h)-1,x.errors[i].toExponential(5),i?x.orders[i-1].toFixed(6):'—']))
 }
 for(const z of (x.metrics|| (x.formula&&!x.orders?[x]:[]))){
  const card=el('div',z.metric==='relative_l2'?'相对误差下降率':'基线 / 候选耗时',box,'metric')
  el('b',z.comparable?Number(z.value).toFixed(5)+' '+z.unit:'不可比',card)
  el('p',z.comparable?'同一指标口径 · '+z.formula:'原因 · '+z.reasons.join(', '),card)
 }
 if(Number.isInteger(x.n)) table(['统计项','观测'],Object.entries(x))
 const rows=f.table||(f.record_id?[f]:f.records?.filter?.(r=>r.record_id))
 if(rows?.length){
  if(f.total!=null)el('p','共 '+f.total+' 条'+(f.truncated?' · 已截断':''),box)
  const cols=[['relative_l2','相对 L2'],['runtime_seconds','用时 / s']].filter(([k])=>rows.some(r=>k in r))
  if(!x.orders)table(['编号','方法',...cols.map(c=>c[1])],rows.map(r=>[r.record_id,r.method,...cols.map(([k])=>r[k]?.value)]))
  for(const r of rows)el('p',[r.record_id,r.method,r.data_origin,r.hardware_id,r.protocol_id,r.source_id?.slice(0,12)].filter(Boolean).join(' · '),proof)
 }else if(result.records?.length){
  el('p',result.records.join(' / ')+' · '+result.version,proof)
  for(const id of result.records)read(api+'/experiments?version='+result.version+'&filters='+encodeURIComponent(JSON.stringify({record:id}))).then(data=>{
   if(t!==epoch)return
   const r=data.records[0];if(r)el('p',[id,r.method,r.hardware_id,r.data_origin,r.protocol_id].join(' · '),proof)
  }).catch(warn)
 }
 if(result.request)el('p',result.request.message,box)
 if(f.coverage||result.coverage){
  const c=f.coverage||result.coverage
  el('h3',({COMPLETE:'证据已覆盖',PARTIAL:'仅部分回答',MISSING:'缺少证据',OUT_OF_DOMAIN:'超出知识范围'})[c.status]||c.status,box)
  for(const a of c.requirements)el('p',(c.missing.includes(a.fid)?'未覆盖 · ':'有摘录 · ')+a.condition,box)
  el('p',c.limitations,box)
 }
 for(const claim of f.claims||[]){
  el('p',claim.extract,box)
  el('b',claim.source+' · '+claim.version,proof)
  el('p',claim.anchor+' · '+claim.start+'–'+claim.end,proof)
 }
 for(const ref of [...(f.claims||[]).map(c=>c.citation),...(f.source?.id?[f.source.id]:[])]){
  button(proof,'定位原文 · '+ref.slice(0,9),async()=>{
   const doc=await read(path+'/sources/'+ref);if(t===epoch)el('p',doc.text,proof,'excerpt')
  })
 }
 el('p','已验证工具回执 '+result.refs.length+' 条',proof)
}
async function display(t,path){
 const j=await read(path),a=await read(path+'/accounting')
 if(t!==epoch)return
 $('state').textContent=states[j.state];$('title').textContent=j.question
 $('meta').textContent=['本任务配置 '+j.retrieval.toUpperCase(),j.id.slice(0,10),((j.updated-j.created)*1000).toFixed(0)+' ms',j.outcome||j.state].join('　·　')
 $('summary').textContent=j.result?.request?.message||outcomes[j.outcome]||outcomes[j.state]||(j.code&&j.code!=='OK'?j.code:'')
 $('budget').textContent=(a.mode==='LIVE'?'峰价估算':'本地 / 模拟')+' · 收费请求 '+a.paid_posts+' · 估算 ¥'+a.known_e8/1e8+' · 预留 ¥'+a.held_e8/1e8+' · 未确认 '+a.unknown
 for(const k of ['actions','output','proof'])$(k).replaceChildren()
 el('h2',j.state==='WAITING_APPROVAL'?'待审批草案':'结果与观测',$('output'))
 const facts=j.result?.facts
 const search=facts?.claims?.length||facts?.source&&facts?.extract
 const observed=search?('文献证据 · '+j.retrieval.toUpperCase()):'当前结果无文献摘录'
 $('meta').textContent+='　·　'+observed+'　·　'+(j.state==='SUCCEEDED'?'流程已结束，科学结论仍需核对':'尚未确认科学结论')
 show(j.result,path,t)
 const bar=$('actions')
 async function act(action,body={}){
  if(t!==epoch)return
  $('state').textContent='正在处理';$('connection').textContent='核对回执'
  await request(path+'/'+action,body)
  if(t===epoch)await select(j.id)
 }
 if(j.actions.includes('approval')){
  const d=await read(path+'/draft');if(t!==epoch)return
  show(d.content,path,t)
  el('p','批准后写入正式报告，拒绝后终止。有效至 '+new Date(d.expires*1000).toLocaleString()+' · SHA-256 '+d.draft_digest,bar)
  for(const choice of ['approve','reject'])button(bar,choice==='approve'?'批准并保存':'拒绝草案',()=>act('approval',{approval_id:d.approval_id,draft_digest:d.draft_digest,decision:choice}),choice==='approve'?'primary':'')
  setTimeout(()=>{if(t===epoch)select(j.id).catch(warn)},Math.max(500,d.expires*1000-Date.now()+350))
 }
 if(j.actions.includes('report'))for(const f of ['html','md','json'])button(bar,'下载 '+f.toUpperCase(),async()=>{
  const r=await request(path+'/report/export?format='+f),blob=await r.blob();if(t!==epoch)return
  const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download='research-'+j.id+'.'+f;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),3000)
 })
 if(j.actions.includes('cancel'))button(bar,'取消执行',()=>act('cancel'))
 if(j.actions.includes('resume'))button(bar,'请求恢复',()=>act('resume'))
 return j
}
export async function frames(reader,accept){
 const dec=new TextDecoder('utf-8',{fatal:true});let buf=''
 for(;;){
  const {done,value}=await reader.read();if(done)break
  buf+=dec.decode(value,{stream:true});if(buf.length>131072)throw Error('帧过长')
  let match
  while((match=/\r?\n\r?\n/.exec(buf))){
   const lines=buf.slice(0,match.index).split(/\r?\n/);buf=buf.slice(match.index+match[0].length)
   const id=lines.find(l=>l.startsWith('id:')),data=lines.filter(l=>l.startsWith('data:')).map(l=>l.slice(5).trimStart()).join('\n')
   if(!id||!data)continue
   const event=JSON.parse(data)
   if(event.seq!==Number(id.slice(3)))throw Error('游标冲突')
   accept(event)
  }
 }
}
async function select(id,again=false){
 const t=++epoch;current=id;paused=false;stream?.abort();stream=new AbortController()
 const path=runs+'/'+id,key=cap.owner+':'+id
 if(!again){cursors.set(key,0);$('events').replaceChildren()}
 for(const name of ['actions','proof','summary','output','meta'])$(name).replaceChildren()
 $('title').textContent='正在读取…';$('state').textContent='同步中'
 $('stream').textContent='暂停订阅';$('connection').textContent=again?'正在续传':'正在连接';recent()
 try{
  const r=await request(path+'/events',null,null,{headers:{Authorization:'Bearer '+token,'Last-Event-ID':String(cursors.get(key)||0)},signal:stream.signal})
  if(t!==epoch)return
  $('connection').textContent='已连接 · 实时节点事件'
  const first=await read(path)
  if(t!==epoch)return
  $('title').textContent=first.question
  if(first.actions.includes('cancel')&&first.state!=='WAITING_APPROVAL')button($('actions'),'取消执行',async()=>{if(t===epoch)await request(path+'/cancel',{})})
  await frames(r.body.getReader(),e=>{
   if(t!==epoch||e.seq<=cursors.get(key))return
   if(e.seq!==cursors.get(key)+1)throw Error('事件不连续')
   const list=$('events');el('li','#'+String(e.seq).padStart(2,'0')+'  '+(states[e.detail]||e.detail),list)
   list.scrollTop=list.scrollHeight;cursors.set(key,e.seq)
   if(states[e.detail])$('state').textContent=states[e.detail]
  })
  if(t!==epoch)return
  const j=await display(t,path);if(t!==epoch)return
  if(j.cursor>cursors.get(key))return select(id,true)
  $('connection').textContent='已同步 · '+cursors.get(key)+' 条事件'
  if(['RUNNING','QUEUED','CANCEL_REQUESTED'].includes(j.state))throw Error('连接中断')
  await refresh()
 }catch(e){
  if(t!==epoch||paused||e.name==='AbortError')return
  $('connection').textContent='连接中断 · 可从上次游标继续';$('stream').textContent='重新连接';paused=true;warn(e)
 }
}
$('stream').onclick=()=>{
 if(!current)return
 if(paused){clear();select(current,true).catch(warn)}
 else{paused=true;stream?.abort();$('connection').textContent='已暂停订阅，后台继续';$('stream').textContent='重新连接'}
}
