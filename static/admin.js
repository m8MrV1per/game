async function send(action, body={}){
  el('error').textContent = '';
  try {
    const res = await fetch('/admin/'+action,{method:'POST',
      headers:{'Content-Type':'application/json','X-CSRF':el('csrf').value},
      body:JSON.stringify(body)});
    if(res.status===403) return location.replace('/admin/login');
    const data = await res.json().catch(()=>({}));
    if(!res.ok) throw Error(data.error||'Действие недоступно');
    if(action==='notice') el('notice').reset();
    el('error').textContent=data.message||'Изменения применены';
    await refresh();
  } catch(e){ el('error').textContent = e.message || 'Ошибка запроса'; }
}
el('pause').onclick = () => send(el('pause').dataset.action);
el('notice').onsubmit = async e => {
  e.preventDefault();
  const button = e.target.querySelector('button');
  button.disabled = true;
  await send('notice',{message:el('text').value,hours:Number(el('hours').value)});
  button.disabled = false;
};
function renderPlayers(players){
  el('online').textContent = 'В сети '+players.filter(p=>p.online).length+' из '+players.length;
  el('roster').replaceChildren(...players.map(p=>{
    const row = document.createElement('div');
    row.className='row';
    row.textContent=(p.online?'● ':'○ ')+p.name+' · '+(p.country||'Без государства');
    const btn=document.createElement('button');
    btn.textContent=p.banned?'Разблокировать':'Заблокировать';
    btn.onclick=()=>{if(p.banned||confirm('Заблокировать игрока '+p.name+' и отключить от мира?'))send(p.banned?'unban':'ban',{id:p.id});};
    row.append(btn);
    return row;
  }));
}

el('settings').onsubmit=e=>{
  e.preventDefault();
  el('slots').dataset.dirty='';
  send('slots',{value:+el('slots').value});
};
el('slots').oninput=()=>el('slots').dataset.dirty='1';
function renderSettings(data){
  drawControl(data);
  overviewAdmin(data);
  if(!el('slots').dataset.dirty)el('slots').value=data.slots;
  el('notices').replaceChildren(...data.notices.map(n=>{
    const row=document.createElement('div');
    row.className='row';
    row.textContent=n.due+' · '+n.body;
    const b=document.createElement('button');
    b.textContent='Отменить';
    b.onclick=()=>send('withdraw',{value:n.id});
    row.append(b);return row;
  }));
  el('economies').replaceChildren(...data.economies.map(s=>{
    const row=document.createElement('div');
    row.className='row';
    row.textContent=s.name+' · Казна '+s.balance+' · За день '+s.net+' · Еда '+s.food+' · Товары '+s.goods+' · Стабильность '+s.stability+'%';
    return row;
  }));
}

function selectPage(id){
  document.querySelectorAll('.view').forEach(v=>v.hidden=v.id!==id);
  document.querySelectorAll('#menu button').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.page===id)));
}
for(const button of el('menu').children)button.onclick=()=>selectPage(button.dataset.page);
selectPage('atlasAdmin');
function filterPlayers(){
  const q=el('searchPlayer').value.trim().toLowerCase();
  for(const row of el('roster').children)row.hidden=!row.firstChild.textContent.toLowerCase().includes(q);
}
el('searchPlayer').oninput=filterPlayers;
function item(tag,text){
  const n=document.createElement(tag);n.textContent=text;return n;
}
let lastSummary='';
function overviewAdmin(data){
  filterPlayers();
  const d=data.society,f=d.info;
  const online=data.players.filter(p=>p.online).length;
  const signature=JSON.stringify([d,data.timeline,online,data.players.length]);
  if(signature===lastSummary)return;
  lastSummary=signature;
  el('metrics').replaceChildren(...[
    ['Игроки в сети',online+' / '+data.players.length],['Государства',d.stats[0]],
    ['Союзы',d.stats[1]],['Активные войны',d.stats[2]]
  ].map(([label,value])=>{const box=item('div',label);box.append(item('strong',value));return box;}));
  el('season').textContent='СЕЗОН '+(Math.floor(d.day/28)+1)+'   /   НЕДЕЛЯ '+(Math.floor(d.day/7)+1);
  el('project').textContent='Ассамблея · '+d.project;
  el('votes').textContent='За '+f.yes+'   ·   Против '+f.no+'   ·   Обещано '+f.pledged+'   ·   Внесено '+f.paid;
  el('deadline').textContent=(d.day%7<4?'Голосование до ':f.accepted?'Сбор взносов до ':'Отклонено. Следующий проект ')+d.deadline;
  el('summary').textContent=d.season;
  el('trust').replaceChildren(...d.table.sort((a,b)=>a.trust-b.trust).map(s=>{
    const row=item('div',s.name+' · '+s.trust+'%');row.className='row';
    const bar=item('progress','');bar.max=100;bar.value=s.trust;
    row.append(bar,item('small','Выполнено '+s.rep[0]+' · Пропущено '+s.rep[1]+' · Помощь '+s.rep[2]));return row;
  }));
  if(!d.table.length)el('trust').textContent='Пока нет государств';
  el('timeline').replaceChildren(...data.timeline.map(r=>item('p','День '+r.day+' · '+r.text)));
  if(!data.timeline.length)el('timeline').textContent='Здесь появятся первые решения стран.';
}
let controlData,positions=[],focusRegion=null,plotKey='',pinKey='';
fetch('/static/sites.json').then(r=>r.json()).then(data=>{positions=data;if(controlData)drawMap();});
el('pace').onchange=()=>{
  const value=+el('pace').value;
  if(value>=25&&!confirm('При ×'+value+' игровой день длится '+60/value+' с. Ускорить весь мир?')){
    el('pace').value=controlData.speed;return;
  }
  send('speed',{value});
};
el('living').onclick=()=>send('living',{value:!controlData.living});
el('preset').onchange=()=>send('scenario',{value:el('preset').value});
if(el('backup'))el('backup').onclick=async e=>{
  const button=e.currentTarget;button.disabled=true;
  await send('backup');button.disabled=false;
};
el('effect').onsubmit=async e=>{
  e.preventDefault();
  const b=e.target.querySelector('button');b.disabled=true;
  await send('phenomenon',{value:el('effectType').value,hours:+el('delay').value});
  b.disabled=false;
};
el('islands').onchange=()=>{focusRegion=null;drawMap();};
function drawMap(){
  const data=controlData,table=data.society.table;
  if(!positions.length)return;
  const page=+el('islands').value;
  const key=JSON.stringify([page,focusRegion,table]);
  if(key!==pinKey){
    pinKey=key;
    el('pins').replaceChildren();
    for(const s of table){
      if(Math.floor(s.region/30)!==page)continue;
      const [x,z]=positions[s.region%30],b=item('button',s.name);
      b.title=s.name+' · '+s.trust+'%';
      b.className=s.trust<40?'low':s.trust<65?'mid':'';
      b.classList.toggle('chosen',s.region===focusRegion);
      b.style.left=Math.max(7,Math.min(93,(x+87.5)/1.75))+'%';
      b.style.top=(z+50)+'%';
      b.onclick=()=>{focusRegion=s.region;drawMap();};
      el('pins').append(b);
    }
  }
  const s=table.find(v=>v.region===focusRegion),e=s&&data.economies.find(v=>v.name===s.name);
  el('inspect').textContent=e?s.name+' · Население '+e.population.toLocaleString('ru')+' · Доверие '+s.trust+'% · Казна '+e.balance+' · Стабильность '+e.stability+'% · Еда '+e.food+' · Товары '+e.goods:
    'Выберите страну. Доверие жителей — красный до 40%, золотой до 65%, зелёный от 65%.';
}
function drawControl(data){
  controlData=data;
  for(const [id,value] of [['pace',data.speed],['preset',data.scenario]])
    if(document.activeElement!==el(id))el(id).value=value;
  el('duration').textContent='День за '+(60/data.speed).toLocaleString('ru')+' с';
  el('living').textContent=data.living?'Выключить демографию':'Включить демографию';
  el('preset').disabled=data.society.table.length>0;
  const count=1+Math.floor(Math.max(0,...data.society.table.map(s=>s.region))/30);
  if(el('islands').options.length!==count)el('islands').replaceChildren(...Array.from({length:count},(_,i)=>new Option(i+1,i)));
  drawMap();
  const key=JSON.stringify(data.trends);
  if(key===plotKey)return;
  plotKey=key;
  const rows=data.trends;
  el('noTrends').hidden=!!rows.length;
  el('charts').replaceChildren();
  if(!rows.length)return;
  for(const [field,title] of Object.entries({population:'Население',treasury:'Общая казна',trust:'Доверие, %',wars:'Войны'})){
    const card=item('div',''),label=item('p',''),canvas=item('canvas','');
    card.append(label,canvas);el('charts').append(card);
    canvas.width=760;canvas.height=235;
    const values=rows.map(r=>r[field]),min=Math.min(...values),max=Math.max(...values);
    const ctx=canvas.getContext('2d');
    ctx.font='20px Segoe UI';ctx.fillStyle='#b8d5dc';
    ctx.fillText(max.toLocaleString('ru'),14,30);
    if(max!==min)ctx.fillText(min.toLocaleString('ru'),14,181);
    ctx.fillText('День '+rows[0].day,140,220);
    ctx.textAlign='right';ctx.fillText('День '+rows.at(-1).day,740,220);
    ctx.lineWidth=4;ctx.strokeStyle='#7ee2c0';ctx.beginPath();
    values.forEach((v,i)=>{
      const x=140+600*i/Math.max(1,rows.length-1),y=max===min?95:180-156*(v-min)/(max-min);
      ctx.lineTo(x,y);ctx.fillRect(x-3,y-3,6,6);
    });
    ctx.stroke();
    function show(i){label.textContent=title+' · '+values[i].toLocaleString('ru')+' · день '+rows[i].day;}
    canvas.onpointermove=e=>show(Math.max(0,Math.min(rows.length-1,Math.round((e.offsetX/canvas.clientWidth*760-140)/600*(rows.length-1)))));
    canvas.onpointerleave=()=>show(rows.length-1);canvas.onpointerleave();
  }
}
