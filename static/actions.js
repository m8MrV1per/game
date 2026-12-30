let projects, loading = false, writing = false, reloadPending = false;
let lastCheck = 0;
const number = n => n.toLocaleString('ru');
function node(tag,text,cls){
  const element=document.createElement(tag);
  element.textContent=text;
  if(cls) element.className=cls;
  return element;
}
function control(label,click,disabled){
  const button=node('button',label);
  button.onclick=click;
  button.disabled=disabled;
  return button;
}
function requestKey(){
  return Array.from(crypto.getRandomValues(new Uint8Array(16)),b=>b.toString(16).padStart(2,'0')).join('');
}
async function change(path,body){
  if(writing) return;
  writing=true;
  const keyName='order:'+el('who').textContent+':'+body.kind;
  try {
    if(body.kind){
      body.key=sessionStorage.getItem(keyName)||requestKey();
      sessionStorage.setItem(keyName,body.key);
    }
    const response=await fetch('/api/actions'+path,{method:'POST',
      headers:{'X-CSRF':token,'Content-Type':'application/json'},body:JSON.stringify(body)});
    const result=await response.json();
    if(body.kind && response.status<500) sessionStorage.removeItem(keyName);
    el('result').textContent=result.error || (body.kind?'Заказ №'+result.id+' принят':'Возвращено в казну · '+number(result.refund));
  } catch {
    el('result').textContent='Ответ не получен. Проверьте очередь и повторите запрос.';
  } finally {
    await loadActions();
    writing=false;
  }
}
function drawProjects(d){
  drawHud(d);
  advice(d);
  drawResearch(d);
  drawCouncil(d);
  drawEconomy(d);
  const dev=d.development;
  el('stats').textContent='Население  '+number(dev.population)+' · Территория  '+number(dev.territory)+' км²';
  el('levels').textContent='Школы '+dev.schools+'/5　Районы '+dev.housing+'/10　Промышленность '+dev.industry+'/5　Реформы '+dev.reforms+'/4';
  el('projects').hidden=false;

  el('assets').textContent='Казна · '+number(d.treasury)+'　Заводы · '+d.factories+'　Инфраструктура · '+d.roads;
  el('catalog').replaceChildren();
  const first=['road','factory','contract'];
  const order=[...first,...Object.keys(d.catalog).filter(k=>!first.includes(k))];
  for(const kind of order){
    const t=d.catalog[kind];
    const card=node('section','');
    const poor=d.treasury<t.cost;
    const label=d.paused?'Пауза':poor?'Не хватает средств':d.active.length>=d.limit?'Очередь заполнена':'Заказать';
    card.append(node('strong',t.name),node('p',number(t.cost)+' монет · '+t.hours+' ч'),node('p',t.label),
      control(label,()=>change('',{kind}),d.paused||poor||d.active.length>=d.limit));
    el('catalog').append(card);
  }
  el('capacity').textContent='Очередь · '+d.active.length+' из '+d.limit+'　Параллельно · '+d.slots;
  el('active').replaceChildren();
  if(!d.active.length) el('active').textContent='Нет активных проектов';
  for(const item of d.active){
    const row=node('div','','row'), info=node('div','');
    info.append(node('strong','№'+item.id+'　'+item.name));
    row.append(info);
    if(item.status==='processing'){
      const bar=node('progress','');
      bar.max=item.due-item.started;
      bar.id='bar'+item.id;
      const left=node('p','');
      left.id='left'+item.id;
      info.append(bar,left);
    } else info.append(node('p','Ожидает свободного места'));
    if(item.cancellable){
      const refund=item.started===null?item.cost:Math.floor(item.cost/2);
      row.append(control('Отменить · +'+number(refund),
        ()=>change('/'+item.id+'/cancel',{expected:refund}),d.paused));
    }
    el('active').append(row);
  }
  const descriptions={completed:'Готово',cancelled:'Отменено',failed:'Ошибка'};
  el('past').textContent=d.history.map(i=>i.ended+' · №'+i.id+' '+i.name+' · '+descriptions[i.status]+
    (i.status==='completed'?' · '+i.label:' · возврат '+i.refund)).join('\n')||'Нет завершённых проектов';
  updateProjects(d);
}
async function loadActions(){
  if(loading){reloadPending=true;return;}
  loading=true;
  try{
    const res=await fetch('/api/actions');
    if(res.status===403){location.reload();return;}
    if(!res.ok) throw Error();
    projects=await res.json();
    lastCheck=Date.now();
    drawProjects(projects);
  } catch {el('feedback').textContent='Не удалось загрузить проекты';}
  finally {
    loading=false;
    if(reloadPending){reloadPending=false;loadActions();}
  }
}
function updateProjects(world){
  if(!projects) return;
  let refresh=world.paused!==projects.paused || Date.now()-lastCheck>5000 || Math.floor(world.seconds/86400)>Math.floor(projects.seconds/86400);
  for(const item of projects.active){
    if(item.status!=='processing') continue;
    const left=Math.max(0,Math.ceil((item.due-world.seconds)/60));
    el('bar'+item.id).value=Math.max(0,world.seconds-item.started);
    el('left'+item.id).textContent='Осталось · '+Math.floor(left/60)+' ч '+left%60+' мин';
    if(!left) refresh=true;
  }
  if(refresh&&!loading) loadActions();
}

profile().catch(()=>{el('status').textContent='Ошибка загрузки профиля';});
