let lastNotice,toastTimer,deskData,deskBusy=false,deskSignature='';
const partner=()=>deskData?.partners.find(p=>p.region===+el('partner').value);
function relationColor(id){
  const r=deskData?.partners.find(p=>p.region===id);
  return ({secret:'#bda2ff',pledge:'#91dfcb',alliance:'#39dabc',pact:'#55b5eb',sanction:'#e99446',war:'#db5952'})[r?.status]||'#758998';
}
function selectPartner(id){
  const p=deskData?.partners.find(p=>p.region===id);
  el('openDesk').hidden=!p;
  if(p&&el('partner').value!==String(id)){
    el('partner').value=id;
    showPartner();
  }
}
function showPartner(){
  const p=partner();
  el('partner').hidden=el('mail').hidden=!p;
  el('commands').replaceChildren();
  if(!p){el('relation').textContent='Для переговоров нужна ещё одна страна.';return;}
  el('relation').textContent=[p.status==='war'?'Война':deskData.labels[p.status],'Отношения '+signed(p.score),
    p.proposal?(p.mine?'Предложено · ':'Входящее · ')+p.proposal:'',p.pending?'В пути · '+p.pending:''].filter(Boolean).join('　');
  for(const k of p.options.filter(k=>k!=='message')){
    el('commands').append(control(deskData.labels[k],()=>mission(k),!!p.pending));
  }
  el('mail').querySelector('button').disabled=!!p.pending;
}
el('partner').onchange=()=>{
  const p=partner();
  if(p&&Math.floor(p.region/30)===page)selectLand(p.region,false);
  showPartner();
};
el('mail').onsubmit=e=>{e.preventDefault();mission('message');};
async function mission(kind){
  if(deskBusy||!partner())return;
  if(['war','attack','betray','reset'].includes(kind)&&!confirm(deskData.labels[k]+' · '+partner().name+'?'))return;
  deskBusy=true;
  const data={kind,target:partner().region,body:kind==='message'?el('letter').value:''};
  const memo='mission:'+el('who').textContent+JSON.stringify(data);
  try{
    data.key=sessionStorage.getItem(memo)||requestKey();
    sessionStorage.setItem(memo,data.key);
    const r=await fetch('/api/actions/mission',{method:'POST',headers:{'X-CSRF':token,'Content-Type':'application/json'},body:JSON.stringify(data)});
    const result=await r.json();
    if(r.status<500)sessionStorage.removeItem(memo);
    if(r.ok&&kind==='message')el('letter').value='';
    el('answer').textContent=result.message||result.error;
    await loadActions();
    setTimeout(loadActions,5600);
  }catch{el('answer').textContent='Проверьте соединение и очередь';}
  finally{deskBusy=false;}
}
function drawCouncil(d){
  drawArgo(d.argo);
  el('council').hidden=false;
  const m=d.military;
  el('army').textContent='Силы '+m.forces+' · Подготовка '+m.training+' · Укрепления '+m.forts+' · Потери '+m.losses;
  if(!el('defense').dataset.dirty)el('defense').elements.budget.value=m.budget;
  const sig=JSON.stringify(d.foreign);
  if(sig===deskSignature)return;
  deskSignature=sig;
  deskData=d.foreign;
  const prev=el('partner').value;
  el('partner').replaceChildren(...deskData.partners.map(p=>new Option(p.name,p.region)));
  if(deskData.partners.some(p=>String(p.region)===prev))el('partner').value=prev;
  showPartner();
  if(el('layer').value==='diplomacy')drawAtlas();
  else if(el('openDesk').hidden)selectPartner(selected);
  el('news').replaceChildren(...deskData.news.map(n=>{
    const row=node('div','','dispatch');
    row.append(node('small',n.when+(n.private?' · Личное':' · Мир')),node('div',n.body));
    return row;
  }));
  if(!deskData.news.length)el('news').textContent='Событий пока нет';
}

el('defense').oninput=()=>el('defense').dataset.dirty='1';
el('defense').onsubmit=async e=>{
  e.preventDefault();
  el('defense').dataset.dirty='';
  await economicCommand({cmd:'defense',budget:+el('defense').elements.budget.value});
  el('answer').textContent=el('ecoResult').textContent;
};

function drawResearch(d){
  el('academy').hidden=false;
  el('tree').replaceChildren();
  for(const [code,t] of Object.entries(d.research)){
    const card=node('section','');
    const deps=t.requires.map(k=>d.research['tech_'+k]);
    const needs=deps.filter(p=>!p.level);
    const busy=d.active.some(a=>a.name===t.name);
    const blocked=needs.length||t.level===3||busy||d.paused||d.active.length>=d.limit||d.treasury<t.cost;
    card.append(node('strong',t.name+' · '+t.level+'/3'),node('p',t.label));
    if(deps.length)card.append(node('small','↳ '+deps.map(p=>p.name+(p.level?' ✓':'')).join(' + ')));
    const label=busy?'В очереди':t.level===3?'Освоено':needs.length?'Закрыто':number(t.cost)+' монет · '+t.hours+' ч';
    card.append(control(label,async()=>{
      await change('',{kind:code});
      el('scienceReply').textContent=el('result').textContent;
    },!!blocked));
    el('tree').append(card);
  }
}

function drawArgo(data){
  el('argo').hidden=false;
  el('argoTitle').textContent=data.title;
  el('argoText').textContent=data.text;
  el('argoCommands').replaceChildren(...Object.entries(data.commands).map(([cmd,label])=>control(label,async()=>{
    try{
      const response=await fetch('/api/actions/argo',{method:'POST',headers:{'X-CSRF':token,'Content-Type':'application/json'},body:JSON.stringify({cmd})});
      const result=await response.json();
      el('argoReply').textContent=result.message||result.error;
      await loadActions();
    }catch{el('argoReply').textContent='Ошибка связи';}
  },!data.ready)));
}

function drawHud(d){
  const hud=el('hud'),e=d.economy;
  hud.hidden=false;
  hud.replaceChildren();
  for(const [name,value,link,icon] of [
    ['Казна',number(d.treasury),'policy','M3 8L12 3 21 8V10H3ZM5 12V18M12 12V18M19 12V18M3 21H21'],
    ['Еда',number(e.food),'sale','M4 20L19 5M6 17Q2 4 21 3Q20 21 6 17Z'],
    ['Товары',number(e.goods),'sale','M3 7L12 2 21 7V17L12 22 3 17ZM3 7L12 12 21 7M12 12V22'],
    ['Силы',d.military.forces,'forces','M12 2L21 5V11Q21 17 12 22Q3 17 3 11V5ZM12 6V17'],
    ['Стабильность',e.stability+'%','economy','M2 12H7L10 4 14 20 17 12H22'],
    ['Проекты',d.active.length+' / '+d.limit,'projects','M3 21V10L10 14V9L16 13V4H20V21Z']]){
    const a=node('a','');a.href='#'+link;
    const iconBox=mark(a,'svg',{viewBox:'0 0 24 24',width:23,height:23,fill:'none',stroke:'currentColor','stroke-width':1.7,'stroke-linejoin':'round'});
    mark(iconBox,'path',{d:icon});
    a.append(node('small',name),node('strong',value));hud.append(a);
  }
  const last=d.foreign.news[0], done=d.history[0];
  const noticeKey=last?.id||0;
  if(lastNotice!==undefined&&noticeKey>lastNotice){
    const toast=el('signal');
    toast.textContent=last.body;
    toast.hidden=false;
    clearTimeout(toastTimer);
    toastTimer=setTimeout(()=>toast.hidden=true,7000);
  }
  lastNotice=noticeKey;
  el('dispatchBar').hidden=false;
  const title=done&&done.status==='completed'?'Готово · '+done.name:'Начните с завода или научного метода';
  el('latest').textContent=last?(last.private?'Почта　':'Сводка　')+last.body:title;
  el('latest').href=last?'#news':'#projects';
}

el('openDesk').onclick=()=>selectPartner(selected);
