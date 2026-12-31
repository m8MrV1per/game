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
  if(!Number.isFinite(t)||t<=data.now+2||t>data.now+604800)return alertUser('Выберите будущее время в пределах недели');
  run('schedule',t)
 };
 $('cancelPlan').onclick=()=>run('schedule',0);
 $('truce').onclick=()=>{if(!data.truce||confirm('Разрешить игровую войну и сражения?'))run('truce',!data.truce)};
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
 $('enable').disabled=false;
 $('enable').textContent=d.enabled?'Отключить саммит':'Открыть сбор гостей';
 $('begin').hidden=$('scheduleBox').hidden=!d.lobby;
 $('cancelPlan').disabled=!d.startAt;
 $('plan').textContent=d.startAt?'Изменить время':'Назначить старт';
 $('countdown').hidden=!d.lobby;
 $('overview').textContent=!d.enabled?'Саммит выключен':d.modeName+(d.family&&live?' · раунд '+Math.min(7,d.rounds+(d.event?1:0))+' из 7':'');
 $('hint').textContent=!d.enabled?'Откройте сбор гостей, чтобы показать приглашения.':d.lobby?'Пригласите гостей. Начните вручную или назначьте время.':done?'Итоги готовы. Газета и капсула времени внизу страницы.':d.event?d.event.title+' · '+Math.ceil(d.event.left/60)+' мин':d.breakUntil?'Автоперерыв до '+new Date(d.breakUntil*1000).toLocaleTimeString('ru-RU'):!ready?'Игра приостановлена':!d.auto?'Ручной режим · выберите событие':d.midnight&&!d.family?'Выберите событие вручную':'Следующий раунд через '+Math.max(1,Math.ceil(d.remaining/60))+' мин';
 $('programHelp').textContent=d.lobby?'Добавьте события в очередь до старта.':d.event?'Сначала завершите текущее событие или добавьте новое в очередь.':!ready?'Для запуска возобновите игру.':'Запустите событие сейчас или добавьте его в очередь.';
 $('truce').textContent=d.truce?'Снять перемирие':'Включить перемирие';
 $('truceHelp').textContent=d.truce?'Перемирие действует. Война и атаки недоступны.':'Объявление войны и сражения разрешены в активной игре.';
 for(const id of ['autoMode','truce','role','screen','setInterval','queue','template','zone','midnight','issue','linkTV'])if($(id))$(id).disabled=!d.enabled;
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
 document.querySelectorAll('[data-mode]').forEach(b=>{b.disabled=!live;b.setAttribute('aria-pressed',String(live&&+b.dataset.mode===d.mode))});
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
 const list=$('dispatches');list.replaceChildren(el('small',d.gameClock),el('h2','Вести мира'));
 const names=d.people;
 for(const [a,b,r] of d.relations)if(names[a]&&names[b])list.append(el('p',({war:'⚔ Война',alliance:'Союз',pact:'Договор',sanction:'Санкции'})[r]+' · '+names[a].name+' и '+names[b].name));
 for(const n of [...reports.slice(0,2),...news.slice(0,3)])list.append(el('p',n.text));
 if(!chartSites.length)return;
 const c=$('islandsTV'),x=c.getContext('2d'),points=[];
 x.clearRect(0,0,c.width,c.height);
 for(const [id,p] of Object.entries(names)){
  const r=d.regions[id];if(r==null||r>=30)continue;
  const [a,b]=chartSites[r];points.push({id,p,x:(a+87.5)*8,y:(b+50)*8})
 }
 // Voronoi boundaries from the same region centres as the game map.
 for(const a of points){
  let poly=[[0,0],[1400,0],[1400,800],[0,800]];
  for(const b of points){
   if(b===a)continue;
   const side=([u,v])=>(u-a.x)**2+(v-a.y)**2-(u-b.x)**2-(v-b.y)**2;
   const next=[];
   poly.forEach((v,i)=>{const w=poly[(i+1)%poly.length],m=side(v),n=side(w);
    if(m<=0)next.push(v);
    if((m<=0)!==(n<=0))next.push(v.map((f,j)=>f+(w[j]-f)*m/(m-n)))
   });poly=next;
  }
  const war=d.relations.some(([b,c,r])=>r==='war'&&(a.id===b||a.id===c));
  x.beginPath();poly.forEach(([u,v])=>x.lineTo(u,v));x.closePath();x.fillStyle=war?'#ff515166':a.p.color+'44';x.fill();x.strokeStyle=war?'#ff9383':'#fff9';x.lineWidth=4;x.stroke()
 }
 for(const a of points){
  x.font='bold 34px Segoe UI';x.textAlign='center';x.lineWidth=10;x.strokeStyle='#071629';x.fillStyle=a.p.color;
  const u=Math.max(105,Math.min(1295,a.x));
  x.strokeText(a.p.name,u,a.y,203);x.fillText(a.p.name,u,a.y,203)
 }
}
if(document.getElementById('atlasTV')){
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