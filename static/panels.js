const chapters={society:'Общество',observer:'Мировая хроника',player:'Профиль',projects:'Строительство',academy:'Академия',economy:'Экономика',council:'Совет',argo:'АРГО'};
const destinations={policy:'economy',sale:'economy',negotiations:'council',forces:'council',news:'council'};
const panel=el('panel'),cinema=el('cinema'),intro=el('intro');
for(const id of Object.keys(chapters))el('contents').append(el(id));
function showPanel(target){
  if(!el('replay').hidden)el('leaveReplay').click();
  if(target==='atlas'){panel.close();return;}
  const id=destinations[target]||target;
  if(!chapters[id])return;
  for(const name of Object.keys(chapters))el(name).classList.toggle('show',name===id);
  el('tabTitle').textContent=chapters[id];
  const sub={economy:{economy:'Обзор',policy:'Бюджет',sale:'Рынок'},council:{forces:'Оборона',negotiations:'Переговоры',news:'События'}};
  el('tabs').replaceChildren(...Object.entries(sub[id]||{}).map(([name,label])=>{
    const a=document.createElement('a');a.textContent=label;a.href='#'+name;return a;
  }));
  panel.dataset.current=id;
  if(!panel.open)panel.showModal();
  if(id==='society'||id==='observer')openSociety(id);

  if(target==='news')el('news').parentElement.open=true;
  el('contents').scrollTop=0;
  if(target!==id)requestAnimationFrame(()=>el(target).scrollIntoView({block:'start'}));
}
document.addEventListener('click',e=>{
  const link=e.target.closest('a[href^="#"]');
  if(!link)return;
  e.preventDefault();showPanel(link.hash.slice(1));
});
el('backMap').onclick=()=>panel.close();
panel.addEventListener('click',e=>{if(e.target===panel)panel.close();});
el('story').onclick=()=>{cinema.showModal();intro.currentTime=0;intro.play().catch(()=>{});};
el('playFilm').onclick=()=>intro.paused?intro.play():intro.pause();
intro.onplay=()=>el('playFilm').textContent='Ⅱ Пауза';
intro.onpause=()=>el('playFilm').textContent='▶ Смотреть предысторию';
intro.onended=el('skipFilm').onclick=()=>cinema.close();
cinema.onclose=()=>{intro.pause();localStorage.setItem('argo-film-seen','1');};
function welcome(){
  const target=location.hash.slice(1);
  if(target==='atlas'||Object.hasOwn(chapters,target)||Object.hasOwn(destinations,target)){
    history.replaceState(null,'',location.pathname+location.search);
    showPanel(target);return
  }
  if(!localStorage.getItem('argo-film-seen'))cinema.showModal();
}
function advice(d){
  const box=el('advice'),e=d.economy;
  const [label,text,cmd]=d.paused?['Пауза','Мир остановлен','']:
    d.active.length?['В работе',d.active[0].name+' · '+d.active.length+' в очереди','']:
    d.treasury<1000?['Пополните казну','Госконтракт даст 500 монет','contract']:
    e.forecast.shortage?['Дефицит','Закупите запасы на рынке','market']:
    !d.factories?['Развитие','Завод увеличит доход и выпуск товаров',d.treasury>=3000?'factory':'contract']:
    !d.roads?['Связь городов','Дорога повысит производство','road']:
    !d.research.tech_science.level?['Открытие','Научный метод ускорит исследования','tech_science']:
    ['Следующий шаг','Выберите проект для своей страны',''];
  const b=box.querySelector('button');
  box.hidden=false;box.querySelector('small').textContent=label;box.querySelector('span').textContent=text;
  const spec=d.catalog[cmd]||d.research[cmd];
  b.textContent=spec?spec.name+(spec.cost?' · '+number(spec.cost):' · бесплатно'):cmd==='market'?'На рынок':'Мои проекты';
  b.onclick=async()=>{
    if(!spec)return showPanel(cmd==='market'?'sale':'projects');
    b.disabled=true;
    await change('',{kind:cmd});
    b.disabled=false;
    el('signal').textContent=el('result').textContent;
    el('signal').hidden=false;
    clearTimeout(toastTimer);
    toastTimer=setTimeout(()=>el('signal').hidden=true,6000);
  };
}
