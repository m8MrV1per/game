let token;
async function profile(){
  const res = await fetch('/api/me');
  if(!res.ok) throw Error();
  const me = await res.json();
  token = me.csrf;
  el('player').hidden = false;
  el('auth').hidden = !!me.player;
  el('exit').hidden = !me.player || !!el('sample');
  el('found').hidden = !me.player || !!me.country;
  el('who').textContent = me.player ? (me.country?.name || 'Новое государство') + ' · ' + me.player : 'Вход в мир';
  const c = me.country;
  atlasProfile(me);
  if(c) loadActions();
  el('stats').textContent = c ? 'Население  '+c.population.toLocaleString('ru')+'  ·  Территория  '+c.territory.toLocaleString('ru')+' км²' : '';
}
async function submit(path, data){
  try {
    const res = await fetch('/api/'+path,{method:'POST',headers:{'X-CSRF':token,'Content-Type':'application/json'},body:JSON.stringify(data)});
    const result = await res.json().catch(()=>({}));
    if(!res.ok) {
      el('feedback').textContent = result.error || 'Обновите страницу и повторите вход';
      return;
    }
    location.reload();
  } catch { el('feedback').textContent = 'Нет связи с сервером'; }
}
for(const id of ['auth','found']){
  el(id).onsubmit = async e=>{
    e.preventDefault();
    const button = e.submitter;
    button.disabled = true;
    const data=Object.fromEntries(new FormData(e.target));
    if(id==='found' && chosenRegion!==null) data.region=chosenRegion;
    await submit(id==='auth'?button.value:'country',data);
    button.disabled = false;
  };
}
el('exit').onclick = ()=>submit('logout',{});

const channel = io({transports:['websocket']});
channel.on('world',data=>{
  renderWorld(data);
  const preset=data.scenario?.[1];
  if(preset){
    const select=el('found').querySelector('select');
    [...select.options].forEach((o,i)=>o.textContent=['Республика','Федерация','Совет'][i]+' · '+preset[0]+' монет');
  }
  else [...el('found').querySelector('select').options].forEach((o,i)=>o.textContent=['Республика · 10 000 монет','Федерация · 8 500 и дорога','Совет · 6 500 и завод'][i]);
  el('rulesInfo').textContent=(data.scenario?.[0]||'Обычный мир')+(preset?' · Еда '+preset[1]+' · Товары '+preset[2]:'')+(data.living?' · Демография включена':'');
  if(window.updateProjects) updateProjects(data);
  el('count').textContent = 'Государства мира · '+data.countries.length;
  el('countries').textContent = data.countries.join('   /   ') || 'Пока нет государств';
});
channel.on('disconnect',reason=>{
  el('status').textContent = 'Соединение прервано';
  if(el('topTime')) el('topTime').textContent='Нет связи';
  if(reason==='io server disconnect') location.reload();
});
channel.on('connect_error',()=>{el('status').textContent='Нет связи с миром';});
