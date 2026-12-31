(()=>{
 const node=document.createElement('aside'),btn=document.createElement('button'),list=document.createElement('div'),popup=document.createElement('button');
 node.id='inbox2027';node.hidden=list.hidden=popup.hidden=true;
 popup.setAttribute('role','status');node.append(popup,btn,list);document.body.append(node);
 let last=null,player=null,timer,unread=0,partners=[],marked='',lock=false;
 const country=document.getElementById('partner'),choices=document.getElementById('choices');
 function flash(text){popup.textContent=text;popup.hidden=false;clearTimeout(timer);timer=setTimeout(()=>popup.hidden=true,6500)}
 btn.onclick=()=>{list.hidden=!list.hidden;popup.hidden=true;unread=0;btn.textContent='Уведомления'};
 popup.onclick=()=>popup.hidden=true;
 function options(d){
  if(!country||!choices)return;
  const sig=JSON.stringify(d.partners);
  if(sig===marked)return;
  marked=sig;partners=d.partners;
  const selected=country.value;
  country.replaceChildren(...partners.map(p=>new Option(p.name+' · '+(d.labels[p.status]||p.status),p.region)));
  if(partners.some(p=>String(p.region)===selected))country.value=selected;
  country.onchange=()=>{
   choices.replaceChildren();
   const p=partners.find(v=>String(v.region)===country.value);
   if(!p){choices.textContent='Ожидаем другие страны';return}
   if(p.pending){choices.textContent=p.pending;return}
   const summary=document.createElement('p');
   summary.textContent='Доверие '+p.score+(p.proposal?' · '+(p.mine?'Ожидаем ответа · ':'Предложение · ')+p.proposal:'');
   choices.append(summary);
   for(const kind of p.options){
    const button=document.createElement('button');button.textContent=d.labels[kind];choices.append(button);
    button.onclick=async()=>{
     if(lock)return;
     if(['war','attack','reset','sanction','betray'].includes(kind)&&!confirm(d.labels[kind]+' · '+p.name+'?'))return;
     const body=kind==='message'?prompt('Сообщение для '+p.name):'';
     if(body===null)return;
     lock=true;
     const key=Array.from(crypto.getRandomValues(new Uint8Array(16)),b=>b.toString(16).padStart(2,'0')).join('');
     try{
      const res=await fetch('/api/actions/mission',{method:'POST',headers:{'Content-Type':'application/json','X-CSRF':document.body.dataset.token},body:JSON.stringify({kind,target:p.region,key,body})});
      const v=await res.json();flash(v.message||v.error||'Проверьте статус');marked='';
     }catch{flash('Проверьте связь и статус действия')}finally{lock=false}
    }
   }
  };country.onchange()
 }
 let loading=false,disabled=false;
 async function check(){
  if(loading||document.hidden||disabled)return;
  loading=true;
  const ctl=new AbortController(),timeout=setTimeout(()=>ctl.abort(),8500);
  try{
   const res=await fetch('/winter/notifications'+(country?'?desk=1':''),{signal:ctl.signal});
   if(res.status===403){disabled=true;node.hidden=true;return}
   if(!res.ok)return;
   const d=await res.json();node.hidden=!d.player;
   if(!d.player){last=null;return}
   if(player!==d.player){last=null;player=d.player}
   const rows=[...d.items.map(v=>[String(v.id),(v.private?'Лично · ':'')+v.body]),...d.news.map(v=>['n'+v.at+v.text,v.text])];
   const fresh=last?rows.filter(v=>!last.has(v[0])):[];
   if(fresh.length&&list.hidden){unread+=fresh.length;if(!d.muted)flash(fresh[0][1])}
   last=new Set(rows.map(v=>v[0]));
   btn.textContent='Уведомления'+(unread?' · '+unread:'');
   list.replaceChildren(...rows.map(v=>{const p=document.createElement('p');p.textContent=v[1];return p}));
   if(!rows.length)list.textContent='Пока нет сообщений';
   options(d)
  }catch{}finally{clearTimeout(timeout);loading=false}
 }
 setInterval(check,3500);document.addEventListener('visibilitychange',check);check()
})();