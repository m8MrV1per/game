function setupEvening(){
 const run=(action,value)=>act(action,value);
 for(const id of ['messages','screens','delegates']){
  const section=$(id),head=section.querySelector('h2'),details=el('details');
  const label=el('summary',head.textContent);head.remove();
  details.append(label,...Array.from(section.childNodes));section.append(details);
  document.querySelector('a[href="#'+id+'"]').addEventListener('click',()=>details.open=true);
 }
 $('enable').onclick=()=>{if(!data.enabled)run('lobby',true);else if(confirm('Отключить саммит и завершить текущее событие? Для паузы используйте «Перерыв».'))run('enable',false)};
 $('begin').onclick=()=>run('begin');
 $('plan').onclick=()=>{
  const t=Math.floor(new Date($('startTime').value).getTime()/1000);
  if(!Number.isFinite(t)||t<=data.now+2||t>data.now+604800||t>=data.deadline)return alertUser('Выберите время до финала в 23:00 в пределах ближайшей недели');
  run('schedule',t)
 };
 $('cancelPlan').onclick=()=>run('schedule',0);
 $('resetGame').onclick=async()=>{
  if(confirm('Удалить все регистрации и прогресс этой партии? Будет создана резервная копия.')&&prompt('Для подтверждения напишите СБРОС')==='СБРОС'){
   if(await run('reset','СБРОС'))location.replace('/admin/')
  }
 };
 if($('exitOrganizer'))$('exitOrganizer').onsubmit=()=>confirm('Выйти из пульта? Для возврата понадобится авторизация.');
 $('room').onchange=()=>{$('first').hidden=$('second').hidden=$('room').checked};
}
function panelState(d){
 const live=d.enabled&&!d.lobby,ready=d.canPlay,done=d.mode===5;
 $('enable').disabled=!!d.settled&&!d.enabled;
 $('enable').textContent=d.enabled?'Отключить саммит':'Открыть сбор гостей';
 $('begin').hidden=$('scheduleBox').hidden=!d.lobby;
 $('begin').disabled=d.now>=d.deadline;
 if(d.lobby&&d.startAt&&$('startTime').dataset.stamp!==String(d.startAt)){
  const start=new Date(d.startAt*1000);
  $('startTime').value=new Date(+start-start.getTimezoneOffset()*60000).toISOString().slice(0,16);
  $('startTime').dataset.stamp=String(d.startAt)
 }
 $('cancelPlan').disabled=!d.startAt;
 $('plan').textContent=d.startAt?'Изменить время':'Назначить старт';
 $('countdown').hidden=!d.lobby;
 $('overview').textContent=!d.enabled?'Саммит выключен':d.modeName+(d.family&&live?' · раунд '+Math.min(9,d.rounds+(d.event?1:0))+' из 9':'');
 $('hint').textContent=!d.enabled?'Откройте сбор гостей, чтобы показать приглашения.':d.lobby?(d.now>=d.deadline?'Время игры истекло':d.startAt?'Старт по таймеру · финал в 23:00':'Пригласите гостей и начните вручную. Финал в 23:00.'):done?'Итоги готовы. Газета и капсула времени внизу страницы.':d.event?d.event.title+' · '+Math.ceil(d.event.left/60)+' мин':d.breakUntil?'Автоперерыв до '+new Date(d.breakUntil*1000).toLocaleTimeString('ru-RU'):!ready?'Игра приостановлена':!d.auto?'Ручной режим · выберите событие':d.midnight&&!d.family?'Выберите событие вручную':'Следующий раунд через '+Math.max(1,Math.ceil(d.remaining/60))+' мин';
 if(d.settled)$('hint').textContent='Результаты зафиксированы · '+rankReport(d);
 else if(d.rounds>=9&&d.mode===1)$('hint').textContent='Раунды завершены. Мирового лидера объявим в 23:00.';
 $('programHelp').textContent=d.lobby?'Добавьте события в очередь до старта.':d.event?'Сначала завершите текущее событие или добавьте новое в очередь.':!ready?'Для запуска возобновите игру.':'Запустите событие сейчас или добавьте его в очередь.';
 for(const id of ['autoMode','role','screen','setInterval','queue','template','zone','midnight','issue','linkTV'])if($(id))$(id).disabled=!d.enabled;
 $('start').disabled=!ready||!!d.event;
 $('stopEvent').disabled=!d.event||d.lobby;
 $('zone').disabled=!d.enabled||d.midnight;
 $('midnight').disabled=!live||d.midnight||done;
 $('autoMode').setAttribute('aria-pressed',String(d.auto));
 $('interval').min=d.family?15:1;$('interval').max=d.family?25:180;
 if(first||$('interval').dataset.family!==String(d.family)){
  $('interval').value=d.family?d.rest:d.interval;$('interval').dataset.family=String(d.family)
 }
 for(const id of ['role','screen'])if(document.activeElement!==$(id))$(id).value=d[id];
 document.querySelectorAll('[data-mode]').forEach(b=>{b.disabled=!live||d.settled;b.setAttribute('aria-pressed',String(live&&+b.dataset.mode===d.mode))});
 document.querySelectorAll('[data-quiet]').forEach(b=>b.disabled=!live||done);
 document.querySelectorAll('[data-msg],[data-do]').forEach(b=>b.disabled=!d.enabled);
 document.querySelector('[data-do="next"]').disabled=!ready||!!d.event||!d.queue.length;
 document.querySelectorAll('[data-santa]').forEach(b=>b.disabled=!d.enabled||({active:d.santa!=='off'||Object.keys(d.people).length<2,closed:d.santa!=='active',revealed:!['active','closed'].includes(d.santa)})[b.dataset.santa]);
 if($('issue'))$('issue').disabled=!d.enabled||done;
 if(!ready)document.querySelectorAll('#members button').forEach(b=>b.disabled=b.textContent!=='Новый код');
 if($('ready'))$('ready').textContent+=' · ИИ · '+d.ai;
}
function tickClock(d,t){
 const fmt=timestamp=>new Date(timestamp*1000).toLocaleTimeString('ru-RU');
 if(admin)$('gameTime').textContent='Сервер на связи · '+fmt(t)+' · '+d.gameClock;
 if(!d.enabled)return;
 const until=d.lobby?d.startAt:d.breakUntil||d.quietUntil;
 const sec=Math.max(0,Math.ceil(until-t));
 const text=until>0?(d.lobby?'Начало ':'Возвращаемся ')+fmt(until)+' · '+Math.floor(sec/3600)+' ч '+Math.floor(sec/60)%60+' мин '+sec%60+' с':'Ждём старта от организатора';
 if(admin&&d.lobby)$('countdown').textContent=text;
 $('waiting').hidden=!(d.lobby||until>0);
 if(!$('waiting').hidden)$('waiting').textContent=text;
 if(tv&&$('dispatches').firstElementChild)$('dispatches').firstElementChild.textContent=d.gameClock
}
let chartSites=[],newsQueue=[],knownReports,knownNews,activeHeadline='',deadline=0;
function mapTV(d){
 const holder=$('atlasTV');
 holder.hidden=!d.enabled||!!d.invite||d.mode===5||d.mode===4&&!!d.event||!!d.event&&d.canPlay&&['event','auto'].includes(d.screen);
 if(!d.enabled){newsQueue=[];activeHeadline='';knownNews=knownReports=undefined;return}
 const reports=d.reports||[],news=d.news||[];
 const fresh=(items,old,key)=>old===undefined?[]:items.filter(n=>!old.includes(key(n))).reverse();
 const key=n=>n.at+' '+n.text;
 for(const n of fresh(reports,knownReports,n=>n.id))newsQueue.push(n.body||n.text);
 for(const n of fresh(news,knownNews,key))if(!n.text.startsWith('Добро пожаловать')&&n.text!==d.greeting&&!reports.some(r=>r.text===n.text))newsQueue.push(n.text);
 knownReports=reports.map(n=>n.id);knownNews=news.map(key);
 if(holder.hidden)return;
 const list=$('dispatches');list.replaceChildren(el('small',d.gameClock),el('h2','Влияние стран'),el('p',rankReport(d)),el('small','Вести мира'));
 const names=d.people;
 for(const [a,b,r] of d.relations)if(names[a]&&names[b])list.append(el('p',({war:'⚔ Война',pledge:'Ненападение',alliance:'Союз',pact:'Договор',sanction:'Санкции'})[r]+' · '+names[a].name+' и '+names[b].name));
 for(const n of [...reports.slice(0,2),...news.slice(0,3)])list.append(el('p',n.text));
 if(!chartSites.length)return;
 const c=$('islandsTV'),x=c.getContext('2d'),points=[];
 x.clearRect(0,0,c.width,c.height);
 for(const [id,p] of Object.entries(names)){
  const r=d.regions[id];if(r==null||r>=30)continue;
  const [a,b]=chartSites[r];points.push({id,p,x:(a+87.5)*8,y:(b+50)*8})
 }
 if(!atlasBase)return;
 x.drawImage(atlasBase,0,0,c.width,c.height);
 const labels=[];
 for(const a of points){
  a.war=d.relations.some(([b,f,r])=>r==='war'&&(a.id===b||a.id===f));
  const color=a.war?'#ff785f':a.p.color;
  const glow=x.createRadialGradient(a.x,a.y,1,a.x,a.y,67);
  glow.addColorStop(0,color);glow.addColorStop(1,'transparent');
  x.fillStyle=glow;x.fillRect(a.x-67,a.y-67,134,134);
  x.beginPath();x.arc(a.x,a.y,10,0,Math.PI*2);x.fillStyle=color;x.fill();x.strokeStyle='#fff4db';x.lineWidth=3;x.stroke();
 }
 for(const a of points){
  const u=Math.max(121,Math.min(1279,a.x));
  let v=Math.max(30,Math.min(767,a.y-40));
  for(let i=0;i<16&&labels.some(b=>Math.abs(b.u-u)<238&&Math.abs(b.v-v)<52);i++)
    v=28+(v+26)%741;
  labels.push({u,v});
  x.beginPath();x.moveTo(a.x,a.y);x.lineTo(u,v);x.strokeStyle='#fff2ca';x.lineWidth=2;x.stroke();
  x.fillStyle='#061725ed';x.fillRect(u-115,v-23,230,46);
  x.fillStyle=a.war?'#ff856d':a.p.color;x.fillRect(u-115,v-23,5,46);
  x.font='600 27px Segoe UI';x.textAlign='center';x.textBaseline='middle';
  x.fillText((a.war?'⚔ ':'')+a.p.name,u,v,206)
 }
}
let atlasBase;
if(document.getElementById('atlasTV')){
 const layers=['relief.jpg','edges.png'].map(file=>{const img=new Image();img.src='/static/'+file;return img});
 Promise.all(layers.map(img=>img.decode())).then(()=>{
  atlasBase=document.createElement('canvas');atlasBase.width=1400;atlasBase.height=800;
  const ctx=atlasBase.getContext('2d');
  ctx.filter='saturate(1.22) contrast(1.1)';ctx.drawImage(layers[0],0,0,1400,800);
  ctx.filter='none';ctx.globalCompositeOperation='screen';ctx.globalAlpha=.46;ctx.drawImage(layers[1],0,0,1400,800);
  if(data?.enabled)mapTV(data)
 }).catch(()=>{atlasBase=layers[0].naturalWidth?layers[0]:null});
 fetch('/static/sites.json').then(r=>r.json()).then(v=>{chartSites=v;if(data?.enabled)mapTV(data)}).catch(()=>{});
 setInterval(()=>{
  const banner=$('headline');
  if(!data?.enabled||data.invite||data.quietUntil||!$('final').hidden||data.mode===5||!$('welcome').hidden||data.tvPin){
   if(activeHeadline){newsQueue.unshift(activeHeadline);activeHeadline='';deadline=0}
   banner.hidden=true;return
  }
  if(Date.now()>deadline){activeHeadline=newsQueue.shift()||'';deadline=Date.now()+(activeHeadline?4600:250)}
  banner.hidden=!activeHeadline;
  if(activeHeadline&&banner.textContent!==activeHeadline){banner.textContent=activeHeadline;speak(activeHeadline)}
 },300)
}