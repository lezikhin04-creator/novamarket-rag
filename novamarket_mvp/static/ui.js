const $=s=>document.querySelector(s),esc=v=>String(v).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;');
const ico=d=>`<svg aria-hidden="true" class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="${d}"/></svg>`;
const user=ico('M16 7a4 4 0 1 1-8 0 4 4 0 0 1 8 0M4 21v-2a6 6 0 0 1 6-6h4a6 6 0 0 1 6 6v2'),arrow=ico('M5 12h14m-6-6 6 6-6 6'),down=ico('m6 9 6 6 6-6');
function art(product){
 const shapes={
 HP:'<path d="M9 29v-5a15 16 0 0 1 30 0v5" stroke="#263b48" stroke-width="4" fill="none"/><path d="M12 14Q24 0 36 14" stroke="#576f7e" stroke-width="5" fill="none"/><rect x="6" y="23" width="10" height="17" rx="5" fill="#536979"/><rect x="32" y="23" width="10" height="17" rx="5" fill="#536979"/><rect x="12" y="22" width="6" height="19" rx="3"/><rect x="30" y="22" width="6" height="19" rx="3"/>',
 MS:'<g transform="rotate(24 24 24)"><rect x="11" y="5" width="26" height="38" rx="13"/><rect x="11" y="5" width="24" height="36" rx="12" fill="#496075"/><path d="M24 5v19M11 24h24" stroke="#1a3441"/><rect x="22" y="10" width="4" height="9" rx="2" fill="#a6d8ce"/></g>',
 NB:'<rect x="6" y="10" width="36" height="25" rx="2"/><path fill="#829dab" d="M8 12h32v21H8z"/><path fill="#547389" d="M8 33 40 18v15z"/><path fill="#526477" d="M2 35h44l-3 4H5z"/>'};
 const box='<path d="M5 14 24 4l19 10v21L24 45 5 35Z" fill="#536f7a"/><path d="M5 14 24 4l19 10-19 10Z" fill="#85abb1"/><path d="M24 24v21L5 35V14Z" fill="#3b5964"/><path d="m15 9 19 10v9" fill="none" stroke="#d2e7df" stroke-width="4"/>'
 const graphic=/аудио|наушник/i.test(product)?shapes.HP:/ноутбук/i.test(product)?shapes.NB:/мышь/i.test(product)?shapes.MS:box
 return `<span class="art"><svg aria-hidden="true" viewBox="0 0 48 48" fill="#1c3342">${graphic}</svg></span>`
}

const main=$('#workspace'), dialog=$('#dialog')
function openDialog(title,body){
 dialog.innerHTML=`<div class="head flex spread"><h2 id="dialogtitle">${esc(title)}</h2><button data-do="close" aria-label="Закрыть">×</button></div><article>${body}</article>`
 dialog.showModal()
}


const live=document.documentElement.dataset.app==='live'
let epoch=0,controller,examples=[],current,model,index=0,draft='',edited=false,original='',tab='source'
const button=(act,label,idx='',cls='textlink')=>`<button type="button" class="${cls}" data-do="${act}" data-i="${idx}">${label}</button>`
function announce(text){$('#status').textContent=text}
function clearResult(){
 ++epoch
 controller?.abort()
 if(dialog.open)dialog.close()
 dialog.replaceChildren()
 main.replaceChildren()
 model=null; draft=''; edited=false; index=0; tab='source'
 $('.new').hidden=true
 window.scrollTo(0,0)
}
function changeAllowed(){
 return !edited||confirm('При переходе правки черновика будут потеряны. Продолжить?')
}
function form(initial=null){
 if(live)return liveForm(initial)
 if(!changeAllowed())return
 clearResult()
 current=initial
 if(!initial)original=''
 main.innerHTML=`<div class="context flex spread wrap"><h1 tabindex="-1">${initial?'Исправить запрос':'Новое обращение'}</h1><span class="sub">Учебные заказы · Ответы из примеров</span></div>
 <div class="entry"><section class="panel library"><div class="head flex spread"><h2>Примеры</h2><span class="count">${examples.length}</span></div>
 <div class="filter"><input type="search" id="filter" aria-label="Поиск по примерам" placeholder="Найти пример" autocomplete="off"></div><div class="choices">${examples.map((v,n)=>button('choose',`<span class="key">${esc(v.key)}</span><span>${esc(v.label)}</span>`,n,'scenario')).join('')}</div></section>
 <form id="ask" class="panel padded stack" novalidate>
 <div class="flex spread wrap"><h2>Данные обращения</h2>${button('clear','Очистить')}</div>
 <div class="fields"><label>Клиент<select name="customer_id"><option value="C-DEMO">C-DEMO</option><option value="C-OTHER">C-OTHER</option></select></label>
 <label>Номер заказа<input name="order_id" autocomplete="off" placeholder="DEMO-A" maxlength="64" required><small role="alert"></small></label></div>
 <label>Дата и время с часовым поясом<input name="as_of" autocomplete="off" placeholder="2026-03-13T12:00:00Z" required><small role="alert"></small></label>
 <details id="original" hidden><summary>Исходное обращение</summary><p class="desc"></p></details>
 <label>Вопрос клиента<textarea rows="4" name="question" placeholder="Выберите пример, чтобы заполнить поля" required></textarea><small role="alert"></small></label>
 <div class="flex spread wrap"><small id="counter"></small><button class="primary" id="run" disabled>Разобрать обращение ${arrow}</button></div>
 <p class="desc hint">В учебном режиме доступны точные запросы из списка. Для проверки выберите пример и нажмите «Разобрать обращение».</p></form></div>`
 $('#filter').oninput=e=>{
  const term=e.target.value.trim().toLowerCase()
  const rows=[...document.querySelectorAll('.scenario')]
  for(const row of rows)row.hidden=!row.textContent.toLowerCase().includes(term)
  const total=rows.filter(row=>!row.hidden).length
  $('.library .count').textContent=total
  announce(total?'Найдено примеров '+total:'Нет подходящих примеров')
  $('.choices').classList.toggle('noresults',!total)
 }
 const f=$('#ask'), el=f.elements
 f.oninput=e=>{
  e.target.removeAttribute('aria-invalid')
  if(e.target.nextElementSibling)e.target.nextElementSibling.textContent=''
  if(['customer_id','order_id'].includes(e.target.name)){
   el.question.value='';original='';$('#original').hidden=true;$('#original p').textContent=''
   document.querySelectorAll('.scenario').forEach(b=>b.setAttribute('aria-pressed','false'))
  }
  count()
 }
 f.onsubmit=e=>{
  if(!f.isConnected){e.preventDefault();return}
  e.preventDefault()
  const req=Object.fromEntries(new FormData(f))
  const time=req.as_of.trim()
  if(!req.order_id.trim())return invalid(el.order_id,'Укажите номер заказа')
  if(!/^\d{4}-\d\d-\d\dT\d\d:\d\d(:\d\d)?(Z|[+-]\d\d:\d\d)$/.test(time)||isNaN(Date.parse(time))||
    new Date(time.slice(0,10)+'T00:00Z').toISOString().slice(0,10)!==time.slice(0,10)||+time.slice(11,13)>23)
    return invalid(el.as_of,'Укажите дату и зону, например 2026-03-13T12:00:00Z')
  if(!req.question.trim()||[...req.question].length>2000)return invalid(el.question,'Введите от 1 до 2 000 знаков')
  if(!original)original=req.question
  launch(req)
 }
 if(initial)fill(initial)
 else el.order_id.focus({preventScroll:true})
 count()
}
function count(){
 const el=$('#ask').elements
 $('#counter').textContent=[...el.question.value].length+' / 2 000'
 $('#run').disabled=!(el.order_id.value&&el.as_of.value&&el.question.value)
}
function invalid(input,message){
 input.setAttribute('aria-invalid','true')
 input.nextElementSibling.textContent=message
 input.focus()
}
function fill(v,reset=false){
 const f=$('#ask')
 for(const el of f.querySelectorAll('[name]')){
  el.value=v[el.name]
  el.removeAttribute('aria-invalid')
  if(el.nextElementSibling)el.nextElementSibling.textContent=''
 }
 if(reset)original=''
 $('#original').hidden=!original
 $('#original p').textContent=original
 document.querySelectorAll('.scenario').forEach((b,k)=>b.setAttribute('aria-pressed',String(examples[k].order_id===v.order_id)))
 count()
 announce('Выбран заказ '+v.order_id)
}
function notice(title,info,retry=false){
 main.innerHTML=`<section class="zero panel"><h1 tabindex="-1">${title}</h1><p>${info}</p>
 <div class="flex wrap">${retry?button('retry','Повторить','','primary'):''}${button('edit','Исправить запрос','','secondary')}</div></section>`
 $('h1').focus();announce(title)
}
async function launch(req){
 clearResult()
 const id=epoch
 current=req
 controller=new AbortController()
 const signal=controller.signal, timeout=setTimeout(()=>controllerFor(id)?.abort(),live?170000:15000)
 $('.new').hidden=false
 main.innerHTML=`<section class="zero panel"><h1>Проверяем обращение</h1>${live?'<p>Ищем основания в локальной базе. Первый запуск моделей может занять больше времени.</p>':''}${button('cancel','Прервать ожидание','','secondary')}</section>`
 announce('Проверяем обращение')
 $('[data-do=cancel]').focus()
 try{
  const response=await fetch('/analyse',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(req),signal})
  const data=await response.json()
  if(id!==epoch)return
  if(data.status==='order_required')return notice('Нужна проверка заказа','В режиме «По заказу» укажите код клиента и номер заказа.')
  if(data.code==='busy')return notice('Предыдущая проверка ещё идёт','Повторите запрос через несколько секунд.',true)
  if(data.code==='verification')return notice('Не удалось проверить ответ','Проверьте доступность Ollama, модели bge-m3 и локального индекса. Непроверенный ответ скрыт.',true)
  if(data.status==='denied')return notice('Не удалось подтвердить заказ','Уточните номер заказа и данные клиента.')
  if(data.status==='unavailable')return notice('Нет такого учебного запроса','Выберите пример с исходными временем и вопросом. Свободный поиск пока не подключён.')
  if(data.status==='invalid')return notice('Проверьте поля','Исправьте номер заказа, вопрос и время обращения.')
  if(live&&response.ok&&data.kind==='count'&&data.status==='ok'){model=data;return showCount()}
  if(!response.ok||data.status!=='ok'||(!data.steps.length&&data.kind!=='guide'))throw Error()
  model=data
  if(data.kind==='guide')guideResult()
  else present()
 }catch{
  if(id===epoch){
   model=null
   notice('Не удалось проверить ответ','Повторите проверку или измените запрос.',true)
  }
 }finally{clearTimeout(timeout)}
}
function controllerFor(id){return id===epoch?controller:null}
function present(){
 const first=model.steps.findIndex(s=>s.state!=='confirmed')
 index=first<0?0:first
 const ctx=model.context,open=model.steps.filter(s=>s.state!=='confirmed').length
 const date=new Intl.DateTimeFormat('ru-RU',{dateStyle:'long',timeStyle:'short',timeZone:'UTC'}).format(new Date(ctx.as_of))
 const items=new Map()
 for(const [n,s] of model.steps.entries()){
  if(!s.item_id)continue
  if(!items.has(s.item_id))items.set(s.item_id,{...s,n,actions:[]})
  items.get(s.item_id).actions.push(n)
 }
 const count=items.size+model.other.length
 main.innerHTML=`<div class="context flex spread wrap"><div class="flex wrap"><h1 tabindex="-1">Заказ ${esc(ctx.order_id)}</h1>
 <span class="tag ${open?'warn':'good'}">Шагов · ${model.steps.length}${open?' / На проверке · '+open:''}</span></div>
 <span class="sub">${live?infoLabel():['DEMO-A','DEMO-B','DEMO-U'].includes(ctx.order_id)?'Пример аудита':'Симуляция'} · ${esc(date)} UTC</span></div>
 <div class="shortcuts flex wrap">${button('jump','К обращению') }${button('jump','К шагам',1)}${button('jump','К основаниям',2)}</div>
 <div class="grid"><aside class="side panel"><div class="head flex spread"><b>Известные позиции</b><span class="count">${count}</span></div>
 ${[...items.values()].map(itemView).join('')}
 ${model.other.length?`<div class="group">Без изменений</div>${model.other.map(v=>itemView({...v,n:-1,facts:{status:v.status}})).join('')}`:''}</aside>
 <div class="stack"><section class="panel padded"><div class="flex spread wrap"><div class="flex"><span class="avatar">${user}</span><b>Обращение клиента</b></div><small>${esc(ctx.customer_id)}</small></div>
 <p class="message">${esc(ctx.question)}</p>
 ${model.mode==='retrieval_only'?'<p class="tag gray">Без пояснения модели</p>':''}<div class="flex spread wrap thin">${button('edit','Исправить запрос') }${button('info','О проверке')}</div></section>
 <div class="sectionhead flex spread wrap"><h2>Действия по заказу</h2>${button('draft',ico('M5 16 18 3l3 3L8 19l-5 2zM15 6l3 3')+'Черновик ответа','','primary')}</div>
 ${model.steps.map(card).join('')}</div>
 <aside class="rightbar panel selectedInfo" id="right" tabindex="-1" aria-label="Детали шага"></aside></div>`
 draft=model.steps.map(s=>s.phrase).join('\n\n')
 if(model.other.length&&!live)draft+='\n\nБез изменений в заказе — '+model.other.map(v=>v.product).join(', ')+'.'
 selectStep(index,'source',false)
 $('h1').focus({preventScroll:true})
}
const labels={confirmed:'Есть основание',review:'Нужна проверка',clarify:'Нужно уточнить',conflict:'Конфликт',gap:'Нет основания',escalate:'Передать специалисту'}
function itemView(v){
 const status={delivered:'Получен',in_transit:'В пути',returned:'Возвращён',cancelled:'Отменён',pending:'Ожидает'}[v.facts.status]||'Статус не указан'
 const tag=v.n===-1?'div':'button'
 const num=v.actions?.length>1?'Шаги '+v.actions.map(i=>i+1).join(', '):''
 return `<${tag} class="item flex" ${tag==='button'?`data-do="item" data-i="${v.n}"`:''}>${art(v.product)}
 <span class="meta"><b>${esc(v.product)}</b><small>${v.facts.seller_name?esc(v.facts.seller_name)+' · ':''} ${esc(v.item_id)}</small>
 <span class="tag ${v.facts.status==='in_transit'?'':'gray'}">${status}</span>${num?`<small>${num}</small>`:''}</span></${tag}>`
}
function card(s,n){
 return `<section class="panel step" id="step-${n}" aria-labelledby="title-${n}">
 <div class="flex spread wrap"><div class="flex"><span class="num">${n+1}</span><b>${esc(s.product)}</b></div>
 <span class="tag ${s.state==='confirmed'?'good':'warn'}">${labels[s.state]}</span></div>
 <h3 id="title-${n}">${esc(s.title)}</h3><p class="desc">${esc(s.detail)}</p>
 ${s.notes.length?`<div class="callout">${s.notes.map(v=>`<p>${esc(v)}</p>`).join('')}</div>`:''}
 ${financial(s,n)}
 ${s.deadlines.map(d=>`<p class="sub thin">По регламенту · ${d.days} ${d.calendar==='business'?'раб.':'кал.'} дн. · Начало срока не подтверждено</p>`).join('')}
 <div class="bottom flex spread"><small class="flex">${user}${esc(s.owner||'Ответственный не указан')}</small>
 ${button('source','Основания · '+s.grounds.length+' '+arrow,n)}</div></section>`
}
const fmt=n=>n.toLocaleString('ru-RU')
const rub=k=>(k/100).toLocaleString('ru-RU',{minimumFractionDigits:k%100?2:0})+' ₽'
function financial(s,n){
 const c=s.money
 if(s.history)return `<p class="callout">${esc(s.history)}</p>`
 if(!c)return ''
 return `<div class="amount"><div><small>Деньгами</small><b>${rub(c.refund_money_kop)}</b></div>
 <div><small>Баллами</small><b>${fmt(c.refund_bonus_points)}</b></div>${button('calc','Расчёт '+arrow,n)}</div>
 <small>При одобрении возврата · ${c.requested_quantity} шт.</small>`
}
function calculation(c){
 const rows=[['Количество',c.requested_quantity+' шт.'],['Цена позиции',rub(c.price_kop)],['Скидка',rub(c.discount_kop)],['Оплачено деньгами',rub(c.paid_kop)],['Списано баллов',fmt(c.bonus_points)],['При одобрении',''],['Деньгами',rub(c.refund_money_kop)],['Баллами',fmt(c.refund_bonus_points)]]
 return `<div class="totals">${rows.map(([label,v])=>v?`<div class="flex spread"><span>${label}</span><b>${v}</b></div>`:`<div class="divider"></div><b>${label}</b>`).join('')}<p class="sub">По сохранённой разбивке. Возврат ещё не выполнен.</p></div>`
}
function chosen(s){
 const delivery={seller:'продавец',nova_logistics:'NovaMarket'}[s.facts.delivery_executor]
 return `<div class="chosen"><b>Шаг ${s.number} · ${esc(s.product)}</b><small>${esc(s.item_id||'Позиция не определена')}${delivery?' · Доставка — '+delivery:''}</small></div>`
}
function selectStep(n,which,focus=true){
 index=n
 tab=which
 const s=model.steps[n]
 document.querySelectorAll('button.item').forEach(b=>{
  const active=model.steps[Number(b.dataset.i)].item_id===s.item_id
  b.setAttribute('aria-pressed',String(active))
  b.classList.toggle('active',active)
 })
 document.querySelectorAll('.step').forEach((el,i)=>{
  el.classList.toggle('active',i===n)
  el.classList.toggle('related',i!==n&&s.item_id!==null&&model.steps[i].item_id===s.item_id)
  for(const b of el.querySelectorAll('button')){
   b.setAttribute('aria-label',b.textContent.trim()+', шаг '+(i+1)+', '+model.steps[i].product)
  }
 })
 $('#right').innerHTML=details(s)+button('return','Вернуться к шагу '+s.number,'','textlink return')
 const tabs=[...document.querySelectorAll('.tabs button')]
 tabs.forEach((b,k)=>{
  b.setAttribute('role','tab')
  b.setAttribute('aria-selected',String(b.classList.contains('current')))
  b.tabIndex=b.classList.contains('current')?0:-1
  b.id='tab'+k
  b.setAttribute('aria-controls','details')
  b.onkeydown=e=>{
   if(!['ArrowLeft','ArrowRight','Home','End'].includes(e.key)||tabs.length<2)return
   e.preventDefault()
   const next=e.key==='Home'?0:e.key==='End'?1:1-k
   selectStep(index,next?'calc':'source',false)
   $('#tab'+next).focus()
  }
 })
 for(const b of document.querySelectorAll('[data-do=file]')){
  const g=s.grounds[Number(b.dataset.i)]
  b.setAttribute('aria-label','Открыть документ «'+g.title+'», шаг '+s.number)
 }
 checkHeight()
 announce('Шаг '+(n+1)+' из '+model.steps.length+'. '+s.product)
 if(focus){
  $('#right').focus({preventScroll:true})
  $('#right').scrollIntoView({block:'nearest'})
 }
}
function interact(act,n,b){
 if(live&&act==='info')return about()
 if(live&&model?.kind==='guide')return guideAction(act,n)
 if(act==='jump'){
  const target=[$('.message'),$('.step.active'),$('#right')][n]
  target.tabIndex=-1;target.focus();target.scrollIntoView({block:'start'})
 }
 if(act==='return')$('#step-'+index+' [data-do=source]').focus()
 if(b.closest('.tabs')){
  const id=b.id
  selectStep(n,act,false);$('#'+id).focus()
  return
 }
 if(act==='item'||act==='source')selectStep(n,'source',act==='source'||innerWidth<=965)
 if(act==='calc')selectStep(n,'calc')
 if(act==='file')openSource(n)
 if(act==='draft'){
  openDialog('Черновик ответа',`<textarea id="draft" aria-label="Ответ клиенту" autocomplete="off">${esc(draft)}</textarea>
   <p class="sub thin">Проверьте формулировки. Черновик остаётся в этой вкладке до смены обращения или перезагрузки страницы. Отправка недоступна.</p>
   <div class="bottom flex spread">${button('close','Вернуться к заказу','','secondary')}</div>`)
  $('#draft').oninput=e=>{draft=e.target.value;edited=true}
  $('#draft').focus()
 }
 if(act==='info')openDialog('О проверке',`<p>${model.mode==='full'?'В примере получено пояснение модели':model.mode==='retrieval_only'?'Без пояснения модели':'Учебный сценарий без генерации'}</p><p>Публичный учебный пример. Данные на ${esc(model.context.as_of)}.</p><p class="sourcefile">Версия индекса · ${esc(model.version)}</p>${model.explanation?`<details><summary>Пояснение модели из примера</summary><p class="message">${esc(model.explanation)}</p></details>`:''}`)
}
document.addEventListener('click',e=>{
 const b=e.target.closest('[data-do]')
 if(!b)return
 const n=Number(b.dataset.i)
 switch(b.dataset.do){
 case 'new':case 'clear':form();break
 case 'edit':case 'cancel':form(current);break
 case 'choose':fill(examples[n],true);break
 case 'retry':launch(current);break
 case 'close':dialog.close();break
 default:interact(b.dataset.do,n,b)
 }
})
async function init(){
 try{
  const r=await fetch('/examples')
  if(!r.ok)throw Error()
  examples=await r.json()
  form()
 }catch{main.textContent='Не удалось открыть примеры. Обновите страницу.'}
}
init()

function sources(s){
 return `<div class="sources">${s.grounds.map((g,n)=>`<details name="ground" ${n?'':'open'}>
 <summary><span class="docnum">${String(n+1).padStart(2,'0')}</span>${esc(g.title)}${down}</summary>
 <div class="quote"><small>Ред. ${esc(g.revision)} · ${esc(g.section_title)} · стр. ${g.start_line}${g.end_line!==g.start_line?'–'+g.end_line:''}</small>
 ${g.review_only?'<p class="tag warn">Только для проверки</p>':''}
 <blockquote>${esc(g.quote)}</blockquote></div>${button('file','Открыть документ '+arrow,n)}</details>`).join('')||'<p class="desc empty">Нет подтверждённых пунктов. Нужна ручная проверка.</p>'}</div>`
}
function details(s){
 return `<div class="tabs" role="tablist" aria-label="Сведения о шаге">${button('source','Основания <span class="count">'+s.grounds.length+'</span>',index,tab==='source'?'current':'')}${s.money?button('calc','Расчёт',index,tab==='calc'?'current':''):''}</div><div id="details" role="tabpanel" aria-labelledby="tab${tab==='calc'?1:0}">`+chosen(s)+(tab==='calc'&&s.money?calculation(s.money):sources(s))+'</div>'
}
function openSource(n){
 const g=model.steps[index].grounds[n]
 openDialog(g.title,`<div class="sourcefile">${esc(g.source_id)} · Редакция ${esc(g.revision)} · Опубликовано ${esc(g.published_at)} · Действует с ${esc(g.effective_from)}${g.effective_to?' по '+esc(g.effective_to):''}</div><br>
 ${g.lines.map((s,k)=>`<div class="line ${k+1>=g.start_line&&k+1<=g.end_line?'hl':''}"><small>${k+1}</small><span>${esc(s)}</span></div>`).join('')}`)
 $('.hl').scrollIntoView({block:'center'})
}


function checkHeight(){
 const right=$('#right')
 if(right)right.classList.toggle('tall',right.offsetHeight>innerHeight-28)
}
window.addEventListener('resize',checkHeight)
document.addEventListener('toggle',checkHeight,true)

