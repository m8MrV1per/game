function shape(parent, tag, attrs){
  const n=document.createElementNS('http://www.w3.org/2000/svg',tag);
  for(const [k,v] of Object.entries(attrs)) n.setAttribute(k,v);
  parent.append(n);
  return n;
}
function block(parent,x,y,width,height,fill){
  return shape(parent,'rect',{x,y,width,height,fill});
}
function drawCity(d){
  const skyline=el('skyline'), industry=el('industry'), road=el('highway');
  const signature=[d.roads,d.factories,d.economy.capital].join('-');
  if(skyline.dataset.signature===signature) return;
  skyline.dataset.signature=signature;
  skyline.replaceChildren(); industry.replaceChildren(); road.replaceChildren();
  for(let i=0;i<19;i++){
    const x=i*31, height=28+(i*43)%78+(i%4===0?Math.floor(d.economy.capital/130):0);
    block(skyline,x,185-height,30,height,'#25385a');
    block(skyline,x+20,185-height,10,height,'#172744');
    block(skyline,x+2,191-height,16,height-12,'url(#windows)').setAttribute('opacity',i%3?'.7':'.3');
  }
  for(const x of [140,305,378]){
    block(skyline,x,62,47,123,'#12253f');
    block(skyline,x+10,47,26,17,'#12253f');
    block(skyline,x+22,21,2,27,'#12253f');
    block(skyline,x+5,70,37,96,'url(#windows)');
    shape(skyline,'circle',{cx:x+23,cy:21,r:3,fill:'#ff7d75'});
  }
  for(let i=0;i<Math.min(d.factories,6);i++){
    const x=610+i*48;
    block(industry,x,139,46,46,'#14283d');
    block(industry,x+7,83,10,57,'#1c3551');
    block(industry,x+7,92,10,6,'#fa987f');
    block(industry,x+6,150,34,17,'url(#windows)');
  }
  if(d.roads){
    block(road,0,186,900,8,'#465872');
    shape(road,'path',{d:'M0 190H900',stroke:'#c1d9e3','stroke-dasharray':'12 12'});
    for(let i=0;i<Math.min(15,d.roads);i++) block(road,i*55,185,18,8,'#69ffe7').classList.add('car');
  }
}
function chart(rows,balance){
  const svg=el('budget');
  svg.replaceChildren();
  const values=rows.map(r=>r.balance);
  if(!values.length) values.push(balance);
  const lo=Math.min(...values), hi=Math.max(...values);
  const xy=values.map((v,i)=>[12+i*770/Math.max(1,values.length-1), hi===lo?65:108-(v-lo)*90/(hi-lo)]);
  for(const y of [18,63,108]) shape(svg,'path',{d:'M0 '+y+'H800',stroke:'#304457'});
  shape(svg,'polyline',{points:xy.join(' '),fill:'none',stroke:'#70edcd','stroke-width':4});
  xy.forEach(([cx,cy],i)=>{
    const dot=shape(svg,'circle',{cx,cy,r:5,fill:'#defcf9'});
    shape(dot,'title',{}).textContent=(rows[i]?'День '+rows[i].day:'Сейчас')+' · '+number(values[i]);
  });
  const last=rows.at(-1);
  el('report').textContent=last?'Мин. '+number(lo)+'  /  Макс. '+number(hi)+'  ·  Последний день  '+last.day+'  ·  Не покрыто '+last.unpaid:'Первый отчёт появится в полночь';
}
const signed=v=>v>0?'+'+v:String(v);
let ecoBusy=false;
async function economicCommand(body){
  if(ecoBusy) return;
  ecoBusy=true;
  const memo='sale:'+el('who').textContent+JSON.stringify(body);
  try{
    if(body.cmd==='sell'){
      body.key=sessionStorage.getItem(memo)||requestKey();
      sessionStorage.setItem(memo,body.key);
    }
    const response=await fetch('/api/actions/economy',{method:'POST',
      headers:{'X-CSRF':token,'Content-Type':'application/json'},body:JSON.stringify(body)});
    const result=await response.json();
    if(body.cmd==='sell'&&response.status<500) sessionStorage.removeItem(memo);
    if(body.cmd==='policy'&&response.ok) el('policy').dataset.dirty='';
    el('ecoResult').textContent=result.message||result.error;
    if(body.cmd==='policy') el('policyReply').textContent=result.message||result.error;
    await loadActions();
  } catch {el('ecoResult').textContent='Нет ответа. Проверьте состояние рынка.';}
  finally {ecoBusy=false;}
}
el('policy').oninput=()=>{el('policy').dataset.dirty='yes';};
el('policy').onsubmit=e=>{
  e.preventDefault();
  const f=e.target.elements;
  economicCommand({cmd:'policy',tax:+f.tax.value,investment:+f.investment.value});
};
el('sale').onsubmit=e=>{
  e.preventDefault();
  const f=e.target.elements;
  economicCommand({cmd:'sell',resource:f.resource.value,quantity:+f.quantity.value,price:+f.price.value});
};
function drawEconomy(d){
  el('economy').hidden=false;
  const e=d.economy,f=e.forecast;
  drawCity(d);
  chart(e.ledger,d.treasury);
  el('health').textContent='Стабильность '+e.stability+'%';
  el('stocks').replaceChildren();
  for(const [label,value,info] of [
    ['Казна',d.treasury,signed(f.net)+' за день'],
    ['Еда',e.food,'+'+f.harvest+' / −'+f.food_need],
    ['Товары',e.goods,'+'+f.output+' / −'+f.goods_need],
    ['Работники',f.workers,'Капитал '+number(e.capital)]]){
    const tile=node('div','');
    tile.append(node('p',label),node('strong',number(value)),node('p',info));
    el('stocks').append(tile);
  }
  el('estimate').textContent='Налоги +'+f.income+' · Расходы −'+f.expenses+' · Вложения −'+f.invested+' · Дефицит ресурсов '+f.shortage;
  const policy=el('policy');
  if(!policy.dataset.dirty){
    policy.elements.tax.value=e.tax;
    policy.elements.investment.value=e.investment;
  }
  for(const form of [policy,el('sale')]) form.querySelector('button').disabled=d.paused;
  el('offers').replaceChildren();
  if(!e.offers.length) el('offers').textContent='Лотов пока нет. Выставьте часть запасов на продажу.';
  for(const o of e.offers){
    const row=node('div',o.name+' · '+(o.resource==='food'?'Еда':'Товары')+' × '+o.quantity+' · '+number(o.price)+' монет','row');
    row.append(control(o.mine?'Снять':'Купить',()=>economicCommand({cmd:o.mine?'withdraw':'buy',id:o.id}),d.paused||(!o.mine&&o.price>d.treasury)));
    el('offers').append(row);
  }
}
