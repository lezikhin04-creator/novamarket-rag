// Free questions use the same request lifecycle and document reader as the demo.
let scope='guide', generate=false
const searchIcon=()=>ico('M17 17l5 5M19 11a8 8 0 1 1-16 0 8 8 0 0 1 16 0')
function liveForm(previous=null){
 if(!changeAllowed())return
 clearResult()
 current=previous
 if(!previous)original=''
 scope=previous?.kind||scope
 const order=scope==='order'
 $('.env').textContent=examples.hybrid?'Локально · bge-m3 + BM25':'Локально · поиск по словам'
 const now=new Date().toISOString().slice(0,19)+'Z'
 const date=previous?.as_of||now
 const list=order?examples.orders:[...examples.topics,'Сколько заказов в базе NovaMarket?']
 main.innerHTML=`<div class="context flex spread wrap"><h1>Помощник оператора</h1>
 <div class="switch flex" role="group" aria-label="Режим поиска">
 ${button('scope','База знаний',0,'mode')}${button('scope','По заказу',1,'mode')}</div></div>
 <div class="live-grid"><form id="ask" class="panel stack" autocomplete="off">
 <div class="flex spread wrap"><h2>${order?'Разбор заказа':'Вопрос по регламентам'}</h2>
 <span class="tag good">${order?'50 000 заказов':'1 000 документов'}</span></div>
 ${order?`<div class="fields"><label>Код клиента<input name="customer_id" required maxlength="64" placeholder="C-00002"></label>
 <label>Номер заказа<input name="order_id" required maxlength="64" placeholder="ORD-000002"></label></div>`:''}
 <label for="question">${order?'Обращение клиента':'Ваш вопрос'}</label>
 <div class="question-wrap"><textarea id="question" name="question" rows="5" placeholder="${order?'Укажите товар и что с ним нужно сделать…':'Например, как вернуть товар партнёра, если он уже получен?'}" required></textarea><small id="counter"></small></div>
 <div id="original" hidden><small>Исходный вопрос</small><p class="desc"></p></div>
 <label>Дата и время проверки<input name="as_of" required value="${esc(date)}" aria-describedby="time-help"></label>
 <small id="time-help">Время в UTC или с указанием смещения. Для учебных заказов учитываются только известные на эту дату события.</small>
 <p class="error" role="alert" hidden></p>
 <div class="live-actions flex spread wrap"><label class="toggle"><input type="checkbox" id="llm" ${generate?'checked':''} ${examples.qwen?'':'disabled'}> ${examples.qwen?'Использовать Qwen':'Qwen недоступна'}</label>
 <button class="primary" id="run">${searchIcon()} ${order?'Разобрать обращение':'Найти ответ'}</button></div>
 <small>${order?'Проверим принадлежность заказа клиенту перед разбором.':'Для решения по конкретной покупке переключитесь в режим «По заказу».'} Ctrl + Enter для отправки.</small>
 </form>
 <aside class="panel suggestions"><div class="head"><h2>${order?'Учебные заказы':'Примеры вопросов'}</h2><small>${order?'Выберите заказ и измените вопрос':'Выберите вопрос или напишите свой'}</small></div>
 ${list.map((v,k)=>button('suggest',`<span>${order?`<b>${esc(v.label)}</b><small>${esc(v.order_id)} · ${esc(v.customer_id)}</small>`:esc(v)}</span>${arrow}`,k,'suggest')).join('')}
 </aside></div>`
 document.querySelectorAll('.mode').forEach((b,k)=>b.setAttribute('aria-pressed',String(k===Number(order))))
 const f=$('#ask'),el=f.elements
 const refresh=()=>{
  $('#counter').textContent=[...el.question.value].length+' / 2 000'
  $('#run').disabled=!el.question.value.trim()
  $('.error').hidden=true
 }
 const fillLive=v=>{
  for(const input of f.querySelectorAll('[name]'))input.value=v[input.name]||''
  refresh()
  el.question.focus()
 }
 if(previous)fillLive(previous)
 if(original){$('#original').hidden=false;$('#original p').textContent=original}
 f.oninput=e=>{
  if(['customer_id','order_id'].includes(e.target.name)){
   el.question.value=''; original='';$('#original').hidden=true;$('#original p').textContent=''
  }
  refresh()
 }
 $('#llm').onchange=e=>{generate=e.target.checked}
 for(const b of document.querySelectorAll('.suggest'))b.onclick=()=>{
  const v=list[Number(b.dataset.i)]
  if(order){
   original='';$('#original').hidden=true;$('#original p').textContent=''
   fillLive(v)
  }else{el.question.value=v;refresh();el.question.focus()}
 }
 document.querySelectorAll('.mode').forEach((b,i)=>b.onclick=()=>{
  const target=i?'order':'guide'
  if(target!==scope){
   const text=order?'':el.question.value
   scope=target
   liveForm(text?{kind:target,question:text,as_of:now}:null)
  }
 })
 f.onsubmit=e=>{
  e.preventDefault()
  if(!f.isConnected)return
  const req=Object.fromEntries(new FormData(f))
  const err=(input,text)=>{$('.error').hidden=false;$('.error').textContent=text;input.focus()}
  if(!req.question.trim()||[...req.question].length>2000)return err(el.question,'Вопрос должен содержать от 1 до 2 000 знаков.')
  const t=req.as_of.trim()
  if(!/^\d{4}-\d\d-\d\dT\d\d:\d\d(:\d\d)?(Z|[+-]\d\d:\d\d)$/.test(t)||isNaN(Date.parse(t))||
     new Date(t.slice(0,10)+'T00:00Z').toISOString().slice(0,10)!==t.slice(0,10)||+t.slice(11,13)>23)
   return err(el.as_of,'Пример даты с часовой зоной — 2026-07-01T12:00:00Z')
  if(!original)original=req.question
  launch({...req,kind:scope,profile:'full',generate})
 }
 el.question.onkeydown=e=>{if(e.key==='Enter'&&(e.ctrlKey||e.metaKey)){e.preventDefault();f.requestSubmit()}}
 refresh()
 if(!previous)el.question.focus({preventScroll:true})
}
function conditionText(g){
 return g.condition.replace(/\bown\b/g,'NovaMarket').replace(/\bpartner\b/g,'партнёра')
 .replace(/\bbonus\b/g,'по бонусам').replace(/\bcard\b/g,'по карте').replace(/\bcredit\b/g,'в кредит')
 .replace(/\bwallet\b/g,'по электронному кошельку').replace(/\bsbp\b/g,'по СБП')
}
function infoLabel(){
 const method={lexical:'Поиск по словам',hybrid:'bge-m3 + BM25',facts:'Данные заказа'}[model.search_mode]||'Локальная база'
 $('.env').textContent='Локально · '+method
 if(model.mode==='retrieval_only')return 'Без пояснения модели'
 if(model.mode==='full')return model.kind==='guide'?'Qwen · выбор формулировки':'Qwen · проверенное пояснение'
 return method+' · без генерации'
}
function about(){
 openDialog('О проверке',`<p>Полная учебная база NovaMarket · 1 000 документов. ${model.search_mode==='hybrid'?'Векторы bge-m3 и поиск по словам.':model.search_mode==='lexical'?'Поиск по словам без векторной модели.':'Проверка фактов по SQLite.'}</p>
 <p class="thin">${infoLabel()} · ${model.elapsed} с</p><p class="thin">Данные на ${esc(model.context.as_of)}</p>
 <p class="sourcefile thin">Индекс · ${esc(model.version)}</p>
 ${model.interpreted?`<p class="message">Для расчёта использована формулировка «${esc(model.interpreted)}».</p>`:''}
 ${model.explanation?`<p class="message">${esc(model.explanation)}</p>`:''}`)
}
function showCount(){
 const c=model.context
 main.innerHTML=`<div class="context"><h1 tabindex="-1">Данные NovaMarket</h1></div>
 <div class="live-grid"><section class="panel padded stack"><b>${esc(c.question)}</b>
 <div class="resolution"><h2>Всего ${esc(model.entity)} — ${fmt(model.total)}</h2></div>
 <p class="desc">Учитываются записи, созданные по ${esc(c.as_of)} включительно.</p>
 ${button('edit','Изменить вопрос')}</section>
 <aside class="panel padded stack"><h2>Источник</h2><p>Учебная база NovaMarket · ${esc(model.table)}</p>
 <p class="desc">Прямой подсчёт строк в SQLite. Модель для подсчёта не используется.</p></aside></div>`
 $('h1').focus({preventScroll:true})
}
function guideResult(){
 const steps=model.steps
 const dt=new Date(model.context.as_of).toLocaleDateString('ru-RU',{timeZone:'UTC'})
 main.innerHTML=`<div class="context flex spread wrap"><h1 tabindex="-1">База знаний</h1><span class="sub">${dt} · ${infoLabel()} · ${model.elapsed} с</span></div>
 <div class="live-grid guide">
 <div class="stack">
 <section class="panel padded">
 <div class="flex spread wrap"><b>Вопрос</b>${button('info','О проверке')}</div><p class="message">${esc(model.context.question)}</p>
 ${button('edit','Изменить вопрос')}</section>
 ${(model.facts||[]).map(f=>`<section class="panel padded stack aggregate"><h2>Всего ${esc(f.entity)} — ${fmt(f.total)}</h2><small>SQLite · ${esc(f.table)} · ${dt}</small></section>`).join('')}
 ${model.message?`<section class="panel padded stack"><h2>${model.outcome==='partial'?'Остались вопросы':'Недостаточно оснований для ответа'}</h2><p>${esc(model.message)}</p></section>`:''}
 ${steps.map((s,n)=>`<section id="guide-${n}" class="panel padded result stack">
 <div class="flex spread wrap"><h2>${esc(s.title)}</h2><span class="count">${n+1}</span></div>
 <p class="lead-answer">${esc(s.summary)}</p>
 ${s.conflict?'<p class="callout">Есть конфликтующие условия. Передайте вопрос специалисту для сверки.</p>':''}
 ${s.multiple?'<p class="variation">Условия различаются. Сверьте подходящую редакцию или откройте заказ для точной проверки.</p>':''}
 <div id="answer-${n}"></div>
 <div class="flex spread wrap divider">${button('references','Основания · '+s.grounds.length+' '+arrow,n)}${button('read-guide',s.conditional && s.multiple?'Проверить условие':'Открыть документ',n)}</div>
 </section>`).join('')}
 </div>
 ${steps.length?'<aside class="panel rightbar" id="right" tabindex="-1" aria-label="Условия применения"></aside>':''}
 </div>`
 for(const [i,step] of steps.entries()){
  step.selected=step.conditional && step.multiple ? -1 : 0
  renderAnswer(i)
 }
 if(steps.length)selectRule(0,false)
 $('h1').focus({preventScroll:true})
 announce(steps.length?'Найдено групп правил — '+steps.length:'Достаточных оснований нет')
}
function renderAnswer(n){
 const s=model.steps[n],g=s.grounds[s.selected]
 if(!g){
  $('#answer-'+n).innerHTML='<p class="thin">Выберите подходящее условие в основаниях, чтобы увидеть цитату.</p>'
  return
 }
 $('#answer-'+n).innerHTML=`<p class="overline">Выбранное условие</p><p class="thin">${esc(conditionText(g))}</p>
 <div class="resolution"><p class="overline">${g.review_only?'Конфликт · только для проверки':'По регламенту'}</p><p class="thin">${esc(g.quote)}</p></div>
 ${g.exceptions.length?`<p class="sub">Исключения · ${esc(g.exceptions.join(' · '))}</p>`:''}
 <p class="sub thin">Ответственный · ${esc(g.owner||s.owner)}</p>`
}
function selectRule(n,focus){
 index=n
 const s=model.steps[n]
 document.querySelectorAll('.result').forEach((el,k)=>el.classList.toggle('active',k===n))
 $('#right').innerHTML=`<div class="head"><h2>Условия применения</h2><p class="desc thin">${esc(s.title)}</p>
 <small>Пунктов · ${s.grounds.length}</small>${s.grounds.length>5?'<input type="search" id="rulefilter" aria-label="Фильтр условий" placeholder="Найти условие">':''}</div>
 <div class="rules">${s.grounds.map((g,k)=>button('edition',`<span><small>Ред. ${esc(g.revision)} · с ${esc(g.effective_from)}</small><span>${g.review_only?'Конфликт · ':''}${esc(conditionText(g))}</span></span>`,k,'edition')).join('')}</div>
 <div class="padded">${button('read-guide','Открыть выбранную редакцию '+arrow,n)}${button('back-guide','К ответу',n,'textlink return')}</div>`
 document.querySelectorAll('.edition').forEach((b,k)=>b.setAttribute('aria-pressed',String(k===s.selected)))
 if($('#rulefilter'))$('#rulefilter').oninput=e=>{
  const q=e.target.value.toLowerCase().replaceAll('ё','е').trim()
  for(const b of document.querySelectorAll('.edition'))b.hidden=!b.innerText.toLowerCase().replaceAll('ё','е').includes(q)&&!b.textContent.toLowerCase().replaceAll('ё','е').includes(q)
  $('.rules').classList.toggle('no-match',!document.querySelector('.edition:not([hidden])'))
 }
 checkHeight()
 if(focus){$('#right').focus();$('#right').scrollIntoView({block:'nearest'})}
}
function guideAction(act,n){
 if(act==='references')selectRule(n,true)
 if(act==='edition'){
  model.steps[index].selected=n
  renderAnswer(index)
  document.querySelectorAll('.edition').forEach((b,k)=>b.setAttribute('aria-pressed',String(k===n)))
  announce('Ответ обновлён для выбранной редакции')
  if(innerWidth<=820)$('#guide-'+index).scrollIntoView({block:'start'})
 }
 if(act==='read-guide'){selectRule(n,false);model.steps[n].selected<0?selectRule(n,true):openSource(model.steps[n].selected)}
 if(act==='back-guide')$('#guide-'+n+' button').focus()
}
