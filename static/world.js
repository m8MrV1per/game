function renderWorld(data){
    window.worldClock={seconds:data.seconds,paused:data.paused};
    window.dispatchEvent(new Event('worldclock'));
    if(el('topTime'))el('topTime').textContent=(data.paused?'Ⅱ Пауза  ·  ':'●  ')+data.calendar+(data.speed>1?' · ×'+data.speed:'');
    el('status').textContent = data.paused ? 'Ⅱ  Пауза' : '●  Время идёт';
    el('clock').textContent = data.calendar;
    if(el('broadcast')){
      el('broadcast').hidden=!data.announcement;
      el('broadcast').textContent=data.announcement || '';
    }
    el('message').textContent = data.announcement || 'Пока нет объявлений';
}
const el = id => document.getElementById(id);
const privateView = !!el('csrf');
async function refresh(){
  try {
    const response = await fetch(privateView ? '/admin/state' : '/api/state');
    if(response.status === 403) return location.replace('/admin/login');
    if(!response.ok) throw Error();
    const data = await response.json();
    renderWorld(data);
    if(privateView) {
      el('model').textContent=data.model+' · '+data.intelligence.phase+' · '+data.intelligence.strategy;
      el('memory').textContent=JSON.stringify(data.intelligence,null,2);
      renderPlayers(data.players);
      renderSettings(data);
      el('engine').textContent = data.alive ? 'Движок работает' : 'Нет сигнала от движка';
      el('pause').disabled = false;
      el('pause').dataset.action = data.paused ? 'resume' : 'pause';
      el('pause').textContent = data.paused ? 'Возобновить' : 'Пауза';
      for(const id of ['logs','queue']) el(id).textContent = data[id].join('\n') || 'Нет записей';
    }
  } catch {
    el('status').textContent = 'Нет связи с сервером';
  }
}
async function poll(){ await refresh(); setTimeout(poll,1000); }
if(privateView) poll();