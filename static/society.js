let civicPage=0,civicRequest=0,civicBusy=false;
async function openSociety(id,page=0,message=''){
  const requestId=++civicRequest,root=el(id),observer=id==='observer';
  civicPage=page;
  const tabs=observer?['Обзор','Хроника','Итоги']:['Решение дня','Ассамблея','Выборы','Жители'];
  el('tabs').replaceChildren(...tabs.map((name,i)=>control(name,()=>openSociety(id,i),i===page)));
  const add=(tag,text,cls)=>root.appendChild(node(tag,text,cls));
  root.replaceChildren(node('p','Получаем сводку…'));
  try{
    const response=await fetch('/api/society');
    if(!response.ok)throw Error();
    const d=await response.json();
    if(requestId!==civicRequest)return;
    root.replaceChildren();
    const post=async(kind,value)=>{
      if(civicBusy)return;
      civicBusy=true;
      let result;
      try{
        const r=await fetch('/api/society',{method:'POST',headers:{'X-CSRF':token,'Content-Type':'application/json'},
          body:JSON.stringify({kind,value,day:d.day})});
        result=r.ok?'Решение записано в хронику.':'Проверьте запасы и срок решения. Возможно, день уже сменился.';
        if(r.ok)loadActions();
      }catch{result='Связь прервалась. Проверьте хронику перед повтором.';}
      finally{civicBusy=false;}
      if(requestId===civicRequest)openSociety(id,page,result);
    };
    function action(text,kind,value){
      root.append(control(text,()=>post(kind,value),d.paused||d.own.includes(kind)));
    }
    add('small','ДЕНЬ '+(d.day+1)+'   /   НЕДЕЛЯ '+(1+Math.floor(d.day/7))+(d.paused?'   ·   ПАУЗА':''),'eyebrow');
    if(message)add('p',message,'notice');
    if(observer){
      if(page===0){
        const grid=add('div','','civicGrid');
        d.stats.forEach((v,i)=>grid.append(node('b',v+' '+['стран','союзов','войн сейчас','случаев помощи'][i])));
        const avg=Math.round(d.table.reduce((sum,c)=>sum+c.trust,0)/Math.max(1,d.table.length));
        if(d.table.length)add('p','Среднее доверие '+avg+'%   ·   Неравенство казны по индексу Джини '+d.gini+'%');
        if(d.headlines.length)add('h2','Вестник мира');
        for(const headline of d.headlines)add('p',headline);
        add('h2','Репутация стран');
        add('p','Доверие жителей · выполненные обещания / пропущенные взносы / помощь другим. Учитываются события с момента обновления.');
        for(const s of d.table){
          const line=add('div','','civicRow');
          const link=node('a',s.name);link.href='#atlas';
          link.onclick=()=>{el('arch').value=Math.floor(s.region/30);el('arch').onchange();selectLand(s.region,false);};
          line.append(link,node('b',s.trust+'%'),node('span',s.rep.join(' / ')));
        }
        if(!d.table.length)add('p','Страны ещё не основаны.');
      }else if(page===1){
        add('h2','Лента публичных событий');
        const label=add('label','По день '+(d.day+1)),slider=add('input','');
        Object.assign(slider,{type:'range',min:1,max:d.day+1,value:d.day+1});
        slider.setAttribute('aria-label','Показать историю по день');
        const play=control('Смотреть на карте',()=>replayNews(events));
        const events=[];
        root.append(play);
        add('p','Воспроизводятся загруженные события от ранних к поздним. Карта показывает современные границы. Кнопка «Раньше» добавляет записи.');
        const list=add('div','','timeline');
        let serial=0;
        async function read(before){
          const n=++serial;
          play.disabled=true;
          if(!before){list.replaceChildren();events.length=0;}
          try{
            const r=await fetch('/api/history?day='+(slider.value-1)+(before?'&before='+before:''));
            const {items}=await r.json();
            if(n!==serial)return;
            events.unshift(...items.slice().reverse());
            play.disabled=!events.length;
            if(!items.length)list.append(node('p','Более ранних записей нет.'));
            for(const row of items)list.append(node('p','День '+(row.day+1)+'   ·   '+row.text));
            if(items.length===60){
              const more=control('Раньше',()=>{more.remove();read(items.at(-1).id);});
              list.append(more);
            }
          }catch{list.append(node('p','Не удалось получить историю.'));}
        }
        slider.oninput=()=>label.textContent='По день '+slider.value;
        slider.onchange=()=>read();read();
      }else{
        add('h2','Летопись АРГО · сезон '+(1+Math.floor(d.day/28)));
        add('p',d.season,'notice');
        if(d.previous.length)add('h2','Последние завершённые сезоны');
        for(const report of d.previous)add('p',report);
        add('p','Каждые 28 дней итог сохраняется в хронике. Мир продолжается без единственного победителя.');
        add('p','Сводка основана на игровых событиях. Она не оценивает личность участников.');
      }
      root.append(control('Обновить',()=>openSociety(id,page)));
      return;
    }
    if(!d.ratings.length){add('p','Сначала основайте страну.');return;}
    if(page===0){
      add('h2',d.question);
      add('p','Одно решение в день. Изменения доверия действуют до конца недели.');
      if(d.own.includes('choice'))add('p','Вы уже приняли решение. Завтра появится новая ситуация.','notice');
      else d.options.forEach(([label,cost,food,change,delta],i)=>{
        const btn=control(label,()=>post('choice',String(i)),d.paused);
        btn.className='caseOption';
        const changes=delta.map((v,k)=>v?d.groups[k]+' '+(v>0?'+':'')+v:'').filter(Boolean);
        btn.append(node('small','Казна '+(-cost)+' · Еда '+(-food)+' · Стабильность '+(change>0?'+':'')+change),
          node('small',changes.join(' · ')));
        root.append(btn);
      });
    }else if(page===1){
      const f=d.info;
      add('h2',d.project);
      add('p','Для принятия нужно минимум два голоса за и больше голосов за, чем против. Если поступят два взноса, все страны получат '+d.benefit+'. Взносы не возвращаются.');
      add('p','За '+f.yes+'   ·   Против '+f.no+'   ·   Обещано '+f.pledged+'   ·   Внесено '+f.paid,'notice');
      if(d.day%7<4){
        add('p','Голосование и обещания до '+d.deadline+'. Голос и обещание независимы.');
        if(!d.own.includes('vote')){action('За','vote','yes');action('Против','vote','no');}
        else add('p','Ваш голос учтён.');
        if(!d.own.includes('pledge'))action('Обещать 300 монет','pledge','yes');
        else add('p','Вы обещали 300. Если проект примут, вернитесь после голосования для оплаты.');
      }else if(f.accepted){
        add('p','Проект принят. Срок оплаты до '+d.deadline+'. Пропущенный взнос останется в хронике.');
        if(d.own.includes('pledge')&&!d.own.includes('paid'))action('Внести 300 монет','paid','yes');
        else add('p',d.own.includes('paid')?'Взнос получен.':'Вносить средства могут страны, давшие обещание.');
      }else add('p','Проект отклонён. Обязательства отменены.');
      root.append(control('Обновить',()=>openSociety(id,page)));
    }else if(page===2){
      const trust=Math.floor(d.ratings.reduce((a,b)=>a+b)/7);
      add('h2','Поддержка правительства · '+trust+'%');
      add('p','Выберите программу до конца недели. В начале следующей недели жители голосуют по уровню доверия семи групп.');
      add('p','От 55% вы получаете +2 стабильности и бонус программы. Ниже 55% побеждает оппозиция, стабильность снижается на 2. Управление остаётся у вас.');
      if(d.own.includes('platform'))add('p','Программа зарегистрирована. Итог появится в хронике.','notice');
      else {action('Продовольствие · +25 еды','platform','food');action('Рабочие места · +15 товаров','platform','jobs');}
    }else{
      add('h2','Движение населения');
      if(!d.living)add('p','Демография выключена. Администратор может включить её в разделе «Сценарий».');
      else if(!d.demography.length)add('p','Первый отчёт появится в конце игрового дня.');
      if(d.demography.length){
        const sum=k=>d.demography.reduce((n,r)=>n+r[k],0);
        const delta=sum('births')-sum('deaths')+sum('arrivals')-sum('departures')+sum('adjustment');
        add('p','За '+d.demography.length+' дн. с включённым расчётом за последнюю неделю · '+delta.toLocaleString('ru',{signDisplay:'always'})+' жителей','notice');
        add('p','Родились '+sum('births')+' · Умерли '+sum('deaths')+' · Приехали '+sum('arrivals')+' · Уехали '+sum('departures'));
        const risk=[...new Set(d.demography.flatMap(r=>r.risks))];
        if(risk.length)add('p','Причины повышенной смертности — '+risk.join(', '));
        if(sum('adjustment'))add('p','Поправка из-за пределов населения '+sum('adjustment'));
      }
      add('p','Жильё и школы повышают рождаемость. Медицина и стабильность снижают смертность. Переезды возможны раз в неделю.');
      add('h2','Чего хотят жители');
      d.groups.forEach((name,i)=>{
        const row=add('div','','civicRow');
        const bar=node('progress','');bar.max=100;bar.value=d.ratings[i];
        row.append(node('span',name+' · '+d.ratings[i]+'%'),bar,node('small',d.needs[i]));
      });
    }
    add('p','Решения и голоса страны публичны. Личные сообщения в летопись не входят.');
    const link=add('a','Открыть мировую хронику →');link.href='#observer';
  }catch{if(requestId===civicRequest)root.replaceChildren(node('p','Сводка недоступна. Обновите игру.'));}
}
window.addEventListener('worldclock',()=>{
  const day=Math.floor(window.worldClock.seconds/86400);
  if(panel.open&&panel.dataset.current==='society'&&openSociety.lastDay!==undefined&&openSociety.lastDay!==day&&!civicBusy)
    openSociety('society',civicPage);
  openSociety.lastDay=day;
});
function replayNews(events){
  if(!events.length)return;
  const box=el('replay'),old={page,selected,x0,z0,yaw,zoomLevel,tilt,layer:el('layer').value};
  let index=0,playing=true,timer;
  panel.close();box.hidden=false;
  el('layer').value='political';
  function draw(){
    clearTimeout(timer);
    const item=events[index];
    resetCamera();
    if(item.region!=null){
      page=Math.floor(item.region/30);
      selected=item.region;
      if(display){[x0,z0]=display.sites[selected%30];zoomLevel=2.3;}
    }else selected=null;
    el('arch').value=page;
    drawAtlas();
    box.querySelector('small').textContent='ЛЕТОПИСЬ   /   ДЕНЬ '+(item.day+1)+'   ·   '+(index+1)+' из '+events.length;
    box.querySelector('strong').textContent=item.text;
    el('rewind').disabled=!index;
    el('forward').disabled=index===events.length-1;
    if(index===events.length-1)playing=false;
    el('hold').textContent=playing?'Пауза':index===events.length-1?'Сначала':'Продолжить';
    if(playing)timer=setTimeout(()=>{index++;draw();},4400);
  }
  el('hold').onclick=()=>{if(index===events.length-1)index=0;playing=!playing;draw();};
  el('rewind').onclick=()=>{index--;playing=false;draw();};
  el('forward').onclick=()=>{index++;playing=false;draw();};
  el('leaveReplay').onclick=()=>{
    clearTimeout(timer);box.hidden=true;
    ({page,selected,x0,z0,yaw,zoomLevel,tilt}=old);
    el('layer').value=old.layer;el('arch').value=page;drawAtlas();
  };
  draw();
}
