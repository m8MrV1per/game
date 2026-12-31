function rankTitle(d){
 return d.settled?'Итоги · Мировое лидерство':'Мировое лидерство · до полуночи'
}
function rankReport(d){
 if(!d.ranking.length)return 'Ждём участников';
 const leaders=d.ranking.filter(r=>r.place===1);
 if(!d.settled&&leaders.length===d.ranking.length)return 'Равный счёт · '+leaders[0].total+' из 100';
 return leaders.map(r=>r.name).join(' · ')+' — '+leaders[0].total+' из 100'
}
function awardSlide(d){
 const ids=Object.keys(d.awards);
 const slide=Math.floor(Math.max(0,d.now-d.target-35)/5)%(ids.length+2);
 return d.settled?(slide<2?null:ids[slide-2]):ids[Math.floor(d.now/5)%ids.length]
}
function leaderboard(d){
 const board=el('div','','standings');
 for(const r of d.ranking){
   const line=el('div','','rankLine');
   line.append(el('b',r.place+'. '+r.name),el('strong',r.total+' / 100'));
   if(r.id===d.me?.id)line.classList.add('myRank');
   board.append(line)
 }
 return board
}
const $=id=>document.getElementById(id),kind=document.body.dataset.kind,admin=kind==='host'&&document.body.dataset.host==='1',tv=kind==='display';
let data,delta=0,first=true,last='',pending=false,busy=false,alertTimer,lesson=0,source=0;
const el=(tag,txt='',cls='')=>{let e=document.createElement(tag);e.className=cls;e.textContent=txt;return e};
function button(txt,fn){const b=el('button',txt);b.onclick=fn;return b}
function alertUser(t){$('alert').textContent=t;clearTimeout(alertTimer);alertTimer=setTimeout(()=>$('alert').textContent='',4300)}
async function post(path,body){
 if(busy){alertUser("Дождитесь выполнения предыдущего действия");return}
 busy=true;
 try{
  const r=await fetch('/winter/'+path,{method:'POST',headers:{'Content-Type':'application/json','X-CSRF':document.body.dataset.token},body:JSON.stringify(body)});
  if(r.status===403&&admin){location.replace('/admin/');return}
  if(!r.ok)throw Error(r.status===429?'Слишком много попыток. Подождите минуту.':
   path==='pair'?'QR больше не действует. Откройте новый QR на компьютере в браузере без входа игрока.':
   body.action==='confirm-device'?'Проверьте код. После трёх ошибок нужен новый QR.':
   path==='return'?'Код не подошёл. Попросите ведущего выдать новый.':
   path==='claim'?'Билет уже закрыт или вы вошли. Попросите новый QR, если нужно.':
   path==='ticket'?'Проверьте название. Возможно, такая страна уже есть.':
   path==='screen'?'Проверьте код на телевизоре.':
   r.status===403?'Нужен повторный вход.':r.status===400?'Проверьте поля и длину текста.':'Действие недоступно.');
  if(path==='return'){location.replace('/summit');return}
  if(path==='pair'){
   const pin=(await r.json()).pin;
   $('pairing').replaceChildren(el('small','СВЕРЬТЕ ТЕЛЕФОН'),el('h1',pin),el('p','Введите эти цифры на компьютере организатора в течение двух минут. Никому не сообщайте код.'));
   const end=Date.now()+120000;
   const check=async()=>{
    try{if((await (await fetch('/winter/paired')).json()).ready){location.replace('/admin/');return}}catch{}
    if(Date.now()<end)setTimeout(check,1200);else $('pairing').textContent='Время подтверждения истекло. Запросите новый QR на компьютере.';
   };
   check();return
  }
  if(path==='claim'){
   const v=await r.json();document.body.dataset.token=v.csrf;
   $('digits').textContent=v.pin;$('personal').hidden=false;
  }
  if(path==='ticket'&&!body.hide){$('ticketName').value='';$('ticketName').blur()}
  if(path==='screen'){alertUser('Экран подключён');$('tvCode').value=''}
  if(path==='reset-pin'){
   $('newPin').textContent=data.people[body.id].name+' · '+(await r.json()).pin;
   $('replacement').hidden=false;$('replacement').scrollIntoView({block:'center'});
  }
  if(body.action==='reset'){const v=await r.json();alertUser('Копия сохранена · '+v.backup)}
  if(body.action==='schedule')alertUser(body.value?'Старт назначен':'Таймер отменён');
  last='';await refresh();return true;
 }catch(e){alertUser(e.message)}finally{busy=false}
}
const act=(action,value,extra={})=>data&&post('manage',{action,value,epoch:data.epoch,...extra});
const line=(name,...controls)=>{const row=el('div','','row');row.append(el('span',name),...controls);return row};
if(admin){
 $('autoMode').onclick=()=>act('auto',!data.auto);
 document.querySelectorAll('[data-quiet]').forEach(b=>b.onclick=()=>act('quiet',+b.dataset.quiet));
 setupEvening();
 $('stopEvent').onclick=()=>act('end',data.event?.id);
 document.querySelectorAll('[data-mode]').forEach(b=>b.onclick=()=>{if(+b.dataset.mode!==5||confirm('Завершить вечер и показать результаты?'))act('mode',+b.dataset.mode)});
 document.querySelectorAll('[data-do]').forEach(b=>b.onclick=()=>act(b.dataset.do));
 document.querySelectorAll('[data-santa]').forEach(b=>b.onclick=()=>act('santa',b.dataset.santa));
 document.querySelectorAll('[data-msg]').forEach(b=>b.onclick=()=>act(b.dataset.msg,$('message').value));
 $('template').onchange=()=>$('custom').hidden=$('template').value!=='-1';
 for(const id of ['start','queue'])$(id).onclick=()=>act(id,+$('template').value,{minutes:+$('minutes').value,title:$('title').value,body:$('body').value,room:$('room').checked,first:$('first').value,second:$('second').value});
 $('role').onchange=()=>act('role',+$('role').value);
 $('screen').onchange=()=>act('screen',$('screen').value);
 $('zone').onclick=()=>act('clock',+$('offset').value);
 $('setInterval').onclick=()=>act(data.family?'rest':'interval',+$('interval').value);
 $('copy').onclick=()=>$('message').value=$('draft').textContent;
 $('midnight').onclick=()=>{if(confirm('Запустить настоящее новогоднее поздравление и вручить награды сейчас? Это действие однократное.'))act('midnight')};
 if($('lockAll'))$('lockAll').onsubmit=()=>confirm('Отключить телефон и выйти на компьютере? Игра гостей продолжится.');
 if($('revoke')){
  $('revoke').onclick=()=>{if(confirm('Отключить телефон и отменить ожидающие подключения?'))act('revoke')};
  $('confirmDevice').onsubmit=async e=>{
   e.preventDefault();
   const pin=$('devicePin').value;$('devicePin').value='';
   if(await act('confirm-device',pin))alertUser('Телефон подтверждён');
  };
 }
 if($('pair'))$('pair').onclick=async()=>{
  if(await act('pair')){
    const qr=el('img');qr.src='/winter/qr?host=1&i='+source+'&t='+Date.now();
    $('private').replaceChildren('Отсканируйте сами за 2 минуты. Доступ появится после ввода кода на компьютере.',qr);
    setTimeout(()=>{if($('private').contains(qr))$('private').replaceChildren()},120000);
  }
 };
}
if($('pairing')&&location.hash){const code=location.hash.slice(1);history.replaceState(null,'','/admin/');post('pair',{code})}
if($('issue')){
 $('issue').onclick=()=>post('ticket',{name:$('ticketName').value,i:source});
 $('hideQR').onclick=()=>post('ticket',{hide:true});
 $('linkTV').onclick=()=>post('screen',{pin:$('tvCode').value.trim()});
 $('closePin').onclick=()=>{$('newPin').textContent='';$('replacement').hidden=true};
}
if(kind==='summit'){
 if(location.hash.startsWith('#ticket=')){
  const code=location.hash.slice(8);history.replaceState(null,'','/summit');post('claim',{code});
 }
 $('back').onsubmit=e=>{e.preventDefault();post('return',{pin:$('pin').value})};
 $('saved').onclick=()=>{$('digits').textContent='';$('personal').hidden=true};
 $('share').onclick=()=>{if($('wish').value.trim())post('play',{action:'wish',message:$('wish').value.trim()})};
 $('erase').onclick=async()=>{if(await post('play',{action:'wish',message:''}))$('wish').value=''};
 $('send').onclick=()=>post('play',{action:'gift',message:$('note').value,card:$('card').value,goods:+$('goods').value});
 $('teach').onclick=()=>{
  const steps=['1 / 3 · Цель — набрать больше всех очков влияния к полуночи.','2 / 3 · Голосуйте одним касанием. В заданиях за столом телефон не нужен, ведущий отметит участие.','3 / 3 · Выберите стратегию в рейтинге. Звёзды дают отдельные награды и не меняют влияние.'];
  $('lesson').textContent=steps[lesson++%3];$('teach').textContent=lesson%3?'Дальше':'Повторить';
 };
}
function hostUI(d){
 if($('ownerStatus')&&d.device){
  $('ownerStatus').textContent='Личный доступ до '+d.device.until+' · после отключения потребуется войти снова';
  $('ownerLog').replaceChildren(...d.device.audit.map(t=>el('p',t)));
 }
 if($('security')&&d.device){
  const v=d.device;
  $('trustStatus').textContent=v.ip?'Доверенный телефон · '+v.ip+' · до '+v.until:'Доверенных телефонов нет';
  if(!v.qr)$('private').replaceChildren();
  $('confirmDevice').hidden=!v.pending;
  $('pendingPhone').textContent=v.pending?'Запрос с '+v.pending+' · введите код с вашего телефона':'';
  if(!v.pending)$('devicePin').value='';
  $('audit').replaceChildren(...v.audit.map(t=>el('p',t)));
  $('revoke').disabled=!(v.pending||v.qr||v.ip);
 }
 const n=Object.keys(d.people).length;
 $('guestCount').textContent=d.rehearsal?'Репетиция · '+n+' виртуальных стран':'Гостей за столом · '+n+' / 10 · в сети '+d.online.length;
 $('ready').textContent=[d.urls[0].includes('127.0.0.1')?'Локальный режим':'Сеть · '+d.urls[0],d.tvReady?'ТВ на связи':'ТВ не подключён',d.soundReady?'Звук включён на ТВ':'Проверьте звук на ТВ'].join('   /   ');
 $('presence').replaceChildren(...Object.entries(d.people).map(([k,p])=>el('span',(d.rehearsal?'✧ ':d.online.includes(k)?'● ':'○ ')+p.name,'chip')));
 $('autoMode').textContent=d.auto?'Автоведущий ✓':'Ручная программа';
 $('quietText').textContent=d.quietUntil?'Без звука '+(d.quietUntil<0?'до отмены':'ещё '+Math.ceil((d.quietUntil-d.now)/60)+' мин')+' · нажмите «Продолжить» для отмены':'Автоведущий учитывает число ответов. За 10 минут до полуночи наступает пауза.';

 if($('issue')){
  $('issue').disabled=!d.enabled;$('hideQR').disabled=!d.invite;
  $('ticketBox').textContent=d.invite?'На ТВ · '+d.invite.name+' · ждём сканирования':d.enabled?'В игре · '+Object.keys(d.people).length+' · выберите следующую страну':'Включите саммит для регистрации';
  if(!$('ticketName').value&&document.activeElement!==$('ticketName')){
   const names=['Северия','Вьюгоград','Искрия','Звездолесье','Ледяния','Мандариния','Снежное','Лукоморье','Златогорье','Морозия'];
   $('ticketName').value=names.find(n=>n!==d.invite?.name&&!Object.values(d.people).some(p=>p.name===n))||'';
  }
 }


 $('stopEvent').disabled=!d.event;
 $('draft').textContent=d.draft;
 $('greet').textContent=d.greeting;
 $('santa').textContent=({off:'Не начат',active:'Сбор подарков',closed:'Приём закрыт',revealed:'Раскрыто'})[d.santa]+' · '+d.giftCount+' открыток'+(d.santa==='active'?' · Новые гости получают пару по двое.':'');
 if(first){for(const id of ['role','screen','interval','offset'])$(id).value=d[id]}
 $('lineup').replaceChildren(...d.queue.map((e,i)=>line(e.title,button('Убрать',()=>act('remove',i)))));
 $('members').replaceChildren(...Object.entries(d.people).map(([k,p])=>{
  const r=line(p.name+' · '+p.stars+' ★');
  if(d.event&&!d.event.options.length&&!d.confirmed.includes(k))r.append(button('Задание ✓',()=>act('approve',k,{id:d.event.id})));
  if(!p.badges.includes('Звезда ведущего'))r.append(button('+2 ★',()=>act('award',k)));
   if($('ticketBox'))r.append(button('Новый код',()=>{if(confirm('Заменить код страны «'+p.name+'»? Старый код перестанет работать.'))post('reset-pin',{id:k})}));
   return r;
  }));
}
function paint(d,slide){
 document.body.classList.toggle('silent',!!d.quietUntil);
 if(d.quietUntil&&window.speechSynthesis)window.speechSynthesis.cancel();
 $('paperTools').hidden=!d.enabled||d.mode!==5||tv;
 if(tv)showTown(d);
 if(admin){hostUI(d);panelState(d)}
 if(tv)mapTV(d);
 if($('talk'))$('talk').hidden=!d.canPlay;
 if(!d.enabled)$('waiting').hidden=true;
 first=false;
 if(!d.enabled){
   $('export').hidden=true;
   $('stage').replaceChildren(el('h2','Саммит пока выключен'));$('info').replaceChildren();
   if($('guest'))$('guest').hidden=$('join').hidden=true;
   return;
 }
 const p=d.me;
 if(kind==='summit'){
   $('join').hidden=!!p;$('guest').hidden=!p;
   if(p){
    $('letter').hidden=d.mode===5;
    if(!$('wish').dataset.loaded){$('wish').value=d.wish||'';$('wish').dataset.loaded='1'}
    $('wishState').textContent=d.wish?'Сохранено · '+d.wish:'';
    $('identity').textContent=p.flag+' '+p.name+' · '+p.stars+' ★';$('identity').style.color=p.color;
    const card=$('goalCard'),mine=d.ranking.find(r=>r.id===p.id);
    const opened=card.querySelector('details')?.open;
    card.replaceChildren(el('strong',rankTitle(d)),el('p',d.settled?rankReport(d):'К полуночи наберите больше всех очков влияния. При равенстве очков победа общая.'));
    if(mine){
      card.append(el('strong',mine.place+' место · '+mine.total+' из 100'));
      const details=el('details');details.open=!!opened;
      details.append(el('summary','Рейтинг и способы набрать влияние'),leaderboard(d));
      const rules=['Экономика · +4 за завод, +2 за дорогу или уровень промышленности, +1 за каждую полную тысячу монет сверх 10 000','Дипломатия · +5 за помощь каждой стране и +5 обеим сторонам за мир с новым партнёром','Технологии · +5 за каждый изученный уровень','Союзы · +10 за действующий открытый союз, +5 за торговый договор или ненападение','Конфликты · +10 за первую победу над каждым противником, включая успешную оборону'];
      rules.forEach((v,i)=>details.append(el('p',mine.parts[i]+'/20 · '+v)));
      details.append(el('small','Тайные союзы дают поддержку в обороне. Звёзды учитываются отдельно от влияния.'));
      card.append(details)
    }
    $('gift').hidden=!p.recipient||p.sent||d.santa!=='active';
    $('recipient').textContent='Подготовьте подарок для страны '+p.recipient;
   }
 }
 document.body.classList.toggle('important',tv&&d.mode===4&&!!d.event&&d.canPlay&&!d.invite);
 const stage=$('stage'),info=$('info');stage.replaceChildren();info.replaceChildren();
 if(tv&&d.invite){
  $('welcome').hidden=true;
  const img=el('img');img.id='tvInvite';img.alt='Одноразовый вход';img.src='/winter/qr?invite='+d.invite.key;
  stage.append(el('small','ПЕРВЫЙ ВХОД · ОДИН ГОСТЬ'),el('h1',d.invite.name),img,el('p','Сканирует только приглашённый гость. Сохраните код на телефоне.'));
  info.hidden=true;return;
 }
 info.hidden=false;
 if(tv&&d.tvPin)stage.append(el('p','Код подключения экрана для ведущего · '+d.tvPin));
 stage.append(el('small',d.modeName+' · '+rankTitle(d)),el('p',rankReport(d)));
 if(d.enabled&&!d.midnight&&!d.rehearsal&&d.target-d.now<=300)stage.append(el('h1','До полуночи меньше пяти минут. Встречаем Новый год вместе!'));
 if(d.announcement)stage.append(el('h2',d.announcement));
 const event=d.event,show=!tv||d.screen==='event'||d.screen==='auto'||d.mode===4;
 if(d.lobby)stage.append(el('h2','Сбор гостей · '+Object.keys(d.people).length+' стран'));
 else if(!d.canPlay&&d.mode!==5)stage.append(el('h1','Время для общения. Телефоны можно отложить.'));
 else if(event&&show){
  const card=el('section');card.id='event';
  card.append(el('small',event.category+' · '+Math.ceil(event.left/60)+' мин'),el('h1',event.title),el('p',event.body));
  event.options.forEach((v,i)=>{
   const label=event.hidden?v:v+' · '+event.counts[i];
   if(p&&p.vote==null&&d.canPlay)card.append(button(label,()=>post('play',{action:'vote',option:i,id:event.id})));
   else card.append(el('p',(p?.vote===i?'✓ ':'')+label));
  });
  card.append(el('small',event.options.length?'Один голос от страны · +1 ★':'Добровольно · ведущий подтверждает · +3 ★'));
  stage.append(card);
 }
 const box=el('div','','tile');
 if(tv&&d.mode===5&&!d.tvPin){
  const entries=Object.entries(d.awards);
  if(entries.length){
   const key=awardSlide(d),title=d.awards[key];
   if(!key){
    stage.replaceChildren(el('small','ИТОГИ САММИТА'),el('div','♛','medallion'),el('h1','Мировое лидерство'),el('h2',rankReport(d)));
    info.hidden=true;return
   }
   stage.replaceChildren(el('small',rankTitle(d)+' · '+rankReport(d)),el('div','✦','medallion'),el('h1',d.people[key].name),el('h2',title),el('p',d.reasons[key]));
   info.hidden=true;return;
  }
 }
 if(tv&&!d.event&&d.screen==='auto'&&(slide===0||!$('welcome').hidden)&&!d.tvPin){
  info.hidden=true;return
 }
 const view=tv?(d.screen==='auto'?['news','people','qr'][slide]:d.screen):'news';
 if(d.mode===5){
  box.append(el('h1','Гала-церемония'));
  for(const entry of d.capsule)box.append(el('p',entry.name+' · '+entry.text));
  for(const [k,v] of Object.entries(d.awards))box.append(el('p',d.people[k].name+' — '+v+' · '+d.reasons[k]));
  for(const e of d.history)box.append(el('p',e.title+' · '+(e.options.map((o,i)=>o+' '+e.counts[i]).join(' / ')||e.approved+' участников')));
 }
 if(view==='people'||view==='event'||!tv||d.mode===5){
  box.append(el('h2','Влияние стран'),leaderboard(d),el('h2','Делегации'));
  for(const person of Object.values(d.people).slice(0,tv&&d.mode!==5?10:100)){
   const r=el('p',person.flag+' '+person.name+' · '+person.stars+' ★ '+person.badges.join(' · '));r.style.color=person.color;box.append(r);
  }
 }
 if(view==='news'||!tv||d.mode===5){
  box.append(el('h2','Вестник саммита'));
  for(const n of d.news.slice(0,d.mode===5?300:5))box.append(el('p',n.text));
  if(d.last)box.append(el('p',d.last.title+' · '+d.last.options.map((o,i)=>o+' '+d.last.counts[i]).join(' / ')));
 }
 if(view==='qr')box.append(el('h1','Повторный вход'),el('p','Введите личный код на телефоне. Для первого входа дождитесь приглашения.'));
 if(d.gifts)for(const g of d.gifts)box.append(el('section',g.card+' · '+g.sender+' → '+g.recipient+' · '+g.message+' · Товары '+g.goods));
 info.append(box);
 if(tv||admin){
  const link=el('div','','tile'),img=el('img'),url=el('p');
  const select=el('select');d.urls.forEach((v,i)=>select.append(new Option(v,i)));if(source>=d.urls.length)source=0;select.value=source;
  select.onchange=()=>{source=+select.value;img.src='/winter/qr?i='+source;url.textContent=d.urls[source]+'/summit'};
  select.onchange();link.append(el('small','Повторный вход · по коду'),img,url);
  if(d.urls.length>1)link.append(select);
  if(d.urls[0].includes('127.0.0.1'))link.append(el('p','Только этот компьютер. Для телефонов запустите LAN.'));
  info.append(link);
 }
 $('export').hidden=d.mode!==5;
}
$('export').onclick=()=>{
 const a=el('a');a.href=URL.createObjectURL(new Blob(['WORLD 2027\n'+rankTitle(data)+' · '+rankReport(data)+'\n'+$('info').firstChild.innerText],{type:'text/plain;charset=utf-8'}));a.download='World-2027.txt';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),3000);
};
async function refresh(){
 if(pending||$('pairing')||document.hidden)return;
 pending=true;
 try{
  const ctl=new AbortController(),timeout=setTimeout(()=>ctl.abort(),8000);
  const r=await fetch('/winter/state?view='+kind+(tv&&sound?'&sound=1':''),{signal:ctl.signal}).finally(()=>clearTimeout(timeout));
  if(r.status===403&&admin){clearInterval(poll);location.replace('/admin/');return}
  if(!r.ok)throw Error();
  const updated=await r.json();
  if(data?.epoch!==undefined&&updated.epoch!==undefined&&updated.epoch!==data.epoch){location.reload();return}
  data=updated;failures=0;$('connection').textContent='● Подключено';
  delta=data.now*1000-Date.now();
  const slide=data.mode===5?Math.floor(data.now/5):Math.floor(data.now/12)%3;
  const signature=(data.quietUntil>0?Math.ceil((data.quietUntil-data.now)/60):'')+(data.target-data.now<600?'close':'far')+(data.target-data.now<300?'soon':'')+JSON.stringify(data,(k,v)=>k==='now'||k==='gameClock'?null:k==='left'||k==='remaining'?Math.ceil(v/60):v)+(tv?slide:'');
  if(signature!==last){paint(data,slide);last=signature}
 }catch(e){failures++;$('connection').textContent=failures>2?'Нет связи с сервером':'Восстановление соединения…';console.warn(e)}finally{pending=false}
}
let animation=!matchMedia('(prefers-reduced-motion: reduce)').matches&&localStorage.getItem('snow')!=='off',sound,spoken=0,party=false;
function effects(){$('fx').textContent=animation?'Эффекты ✓':'Эффекты выкл.';document.body.classList.toggle('quiet',!animation)}
effects();$('fx').onclick=()=>{animation=!animation;localStorage.setItem('snow',animation?'on':'off');effects()};
$('audio').onclick=async()=>{
 if(sound){window.speechSynthesis?.cancel();sound.close();sound=null}else{sound=new AudioContext();await sound.resume();speak('Добро пожаловать на новогодний саммит!')}
 $('audio').textContent=sound?'Звук ✓':'Звук выкл.';
};
function burst(){
 if(!sound||data?.quietUntil)return;
 const b=sound.createBuffer(1,sound.sampleRate*.65,sound.sampleRate),v=b.getChannelData(0);
 let a=0;for(let i=0;i<v.length;i++){a=.92*a+.08*(Math.random()-.5);v[i]=a*Math.exp(-i/v.length*6)}
 const n=sound.createBufferSource();n.buffer=b;n.connect(sound.destination);n.start();
}
setInterval(()=>{
 const d=data,final=$('final');
 if(d)tickClock(d,(Date.now()+delta)/1000);
 if(!d?.enabled){final.hidden=true;party=false;return}
 const t=(Date.now()+delta)/1000;
 const target=d.test&&t<d.test+22?d.test:d.show||d.target;
 const left=Math.ceil(target-t);
 party=left<=0&&left> -22;
 const focus=!admin&&left<=10&&left> -22;
 final.hidden=!focus;
 if(focus){
  const tag=left>0?String(left):'2027';
  if(final.dataset.tag!==tag){final.dataset.tag=tag;final.replaceChildren(el('b',tag),el('span',left>0?'До Нового года':d.greeting))}
 }
 $('clock').textContent=left<=0?'С Новым годом!':(left<=300?'Скоро полночь · ':'')+Math.floor(left/86400)+' д '+[Math.floor(left/3600)%24,Math.floor(left/60)%60,left%60].map(n=>String(n).padStart(2,'0')).join(':');
 if(party&&spoken!==target){spoken=target;burst();speak(d.greeting)}
},150);
const canvas=$('sky'),ctx=canvas.getContext('2d');
const flakes=Array.from({length:95},()=>[Math.random(),Math.random(),1+Math.random()*2]);
let sparks=[];
setInterval(()=>{
 if(canvas.width!==innerWidth||canvas.height!==innerHeight){canvas.width=innerWidth;canvas.height=innerHeight}
 ctx.clearRect(0,0,innerWidth,innerHeight);
 if(!animation||!data?.enabled||document.hidden)return;
 if(tv&&data.spirit>=75){
  const t=performance.now()/3600;
  for(let i=0;i<innerWidth;i+=6){
   const y=innerHeight*(.14+.06*Math.sin(t+i*.006)+.03*Math.sin(i*.012-t));
   const grad=ctx.createLinearGradient(0,y-135,0,y+75);
   grad.addColorStop(0,'#2fd5df00');grad.addColorStop(.54,'#5affc333');grad.addColorStop(1,'#818bff00');
   ctx.fillStyle=grad;ctx.fillRect(i,y-135,6,210);
  }
 }
 ctx.fillStyle='#fff9';
 for(const f of flakes){f[1]=(f[1]+f[2]*.0007)%1;ctx.beginPath();ctx.arc(f[0]*innerWidth,f[1]*innerHeight,f[2]*.6,0,7);ctx.fill()}
 if(party&&Math.random()<.095){
  const x=Math.random()*innerWidth,y=Math.random()*innerHeight*.65,c=['#f9cd72','#acf3ff','#ff9da7'][Math.floor(Math.random()*3)];
  burst();for(let i=0;i<80;i++){const a=i*.79,r=1+Math.random()*5;sparks.push({x,y,vx:r*Math.cos(a),vy:r*Math.sin(a),life:42,c})}
 }
 sparks=sparks.filter(p=>p.life-->0);
 for(const p of sparks){ctx.fillStyle=p.c;ctx.globalAlpha=p.life/42;ctx.fillRect(p.x+=p.vx,p.y+=p.vy,3,3);p.vy+=.09}
 ctx.globalAlpha=1;
},40);
let knownGuests=null,lastSpeech='',lastAward='',helloTimer;
function speak(message){
 if(!tv||!sound||data?.quietUntil||!window.speechSynthesis)return;
 const voice=speechSynthesis.getVoices().find(v=>v.localService&&v.lang.toLowerCase().startsWith('ru'));
 if(!voice){alertUser('Для диктора нужен русский голос на устройстве');return}
 const speech=new SpeechSynthesisUtterance(message);speech.voice=voice;speech.lang='ru-RU';speech.rate=.96;
 speechSynthesis.cancel();speechSynthesis.speak(speech)
}
function showTown(d){
 document.body.classList.toggle('arrival',false);
 const canvas=$('village'),welcome=$('welcome');
 canvas.dataset.spirit=d.spirit||0;
 const keys=Object.keys(d.people||{}),fresh=knownGuests&&keys.find(k=>!knownGuests.includes(k));
 knownGuests=keys;
 if(!d.enabled||d.invite||d.quietUntil||d.mode===5||d.event)welcome.hidden=true;
 if(d.event&&fresh){window.townFocus?.(keys.indexOf(fresh));speak('Встречаем делегацию страны '+d.people[fresh].name);return}
 if(!d.enabled||d.invite||d.quietUntil)return;
 if(fresh&&d.mode!==5){
  const guest=d.people[fresh];
  welcome.replaceChildren(el('small','НА САММИТ ПРИБЫВАЕТ'),el('h1',guest.flag+' '+guest.name));
  welcome.hidden=false;document.body.classList.add('arrival');clearTimeout(helloTimer);
  helloTimer=setTimeout(()=>{welcome.hidden=true;document.body.classList.remove('arrival');last=''},5500);
  window.townFocus?.(keys.indexOf(fresh));speak('Встречаем делегацию страны '+guest.name+'!');
 }else if(d.mode===5&&keys.length){
  const k=awardSlide(d);
  if(!k){if(lastAward!=='champion')speak('Мировое лидерство. '+rankReport(d));lastAward='champion';return}
  if(k!==lastAward){lastAward=k;speak(d.people[k].name+'. '+d.awards[k]+'. '+d.reasons[k])}
 }else if(d.event&&lastSpeech!==d.event.id&&d.mode!==1&&d.mode!==2){
  lastSpeech=d.event.id;speak(d.event.title+'. '+d.event.body)
 }
}
$('printPaper').onclick=()=>{
 const d=data,paper=$('paper');
 paper.replaceChildren(el('small','СЕМЕЙНЫЙ ВЫПУСК     /     1 ЯНВАРЯ 2027'),el('h1','WORLD TIMES'),el('h2','Как мы встретили Новый год'),el('p',Object.keys(d.people).length+' делегаций · '+d.history.length+' событий · '+rankTitle(d)+' · '+rankReport(d)),el('p',d.greeting));
 const add=(title,rows)=>{if(rows.length)paper.append(el('h2',title),...rows.map(t=>el('p',t)))};
 add('Мировое лидерство',d.ranking.map(r=>r.place+'. '+r.name+' — '+r.total+' / 100'));
 add('Герои вечера',Object.entries(d.awards).map(([k,v])=>d.people[k].name+' — '+v+' · '+d.reasons[k]));
 add('Наши решения',d.history.map(e=>e.title+' · '+(e.options.map((o,i)=>o+' — '+e.counts[i]).join(', ')||'Участников — '+e.approved)));
 add('Письма в будущее',d.capsule.map(n=>n.name+' · '+n.text));
 add('Лента вечера',d.news.slice(0,12).map(n=>n.text));
 window.print()
};
$('saveLetters').onclick=()=>{
 const link=el('a'),content=['КАПСУЛА ВРЕМЕНИ · 2027','Откройте вместе 31 декабря 2027 года',...data.capsule.map(n=>n.name+'\n'+n.text)].join('\n\n');
 link.href=URL.createObjectURL(new Blob([content],{type:'text/plain;charset=utf-8'}));link.download='World-2027-Capsule.txt';link.click();setTimeout(()=>URL.revokeObjectURL(link.href),2000)
};
let failures=0;
const poll=setInterval(refresh,1500);
document.addEventListener('visibilitychange',refresh);window.addEventListener('online',refresh);refresh();
