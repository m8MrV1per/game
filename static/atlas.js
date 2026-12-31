let chosenRegion=null;
const atlas=el('ocean');
const names='Лиора Астэр Рифт Эйра Кайрон Соль Вега Тирра Инис Корд Норден Люмия Аурис Селен Леонта Мираль Хвойная Дельта Агора Синтра Ветра Эльба Фарос Лотос Нова Арден Руна Кораллия Борея Туман'.split(' ');
const palette=['#46bea6','#ee966c','#9486e4','#67b5dc','#debe5d','#dc809c','#8ec76c'];
const biome=['#558f76','#50897c','#628e68','#79966d','#668975'];
let chartData={states:[],links:[]},page=0,selected=null,meMap=null,previousMap='';
const ns='http://www.w3.org/2000/svg';
function mark(parent,tag,attrs,text){
  const n=document.createElementNS(ns,tag);
  for(const [k,v] of Object.entries(attrs)) n.setAttribute(k,v);
  if(text!==undefined)n.textContent=text;
  parent.append(n);
  return n;
}
function landAt(i){return chartData.states.find(s=>s.region===i);}
function selectLand(id,sync=true){
  selected=id;
  display?.highlight(id);
  if(window.selectPartner&&sync) selectPartner(id);
  document.querySelectorAll('.land').forEach(p=>p.classList.toggle('selected',+p.dataset.region===id));
  const s=landAt(id);
  const flag=el('flag');
  flag.replaceChildren();
  flag.toggleAttribute('hidden',!s);
  if(s){
    const base=palette[id%7],accent=palette[(id+3)%7];
    mark(flag,'rect',{x:0,y:2,width:63,height:42,rx:4,fill:base});
    if(id%3===0)mark(flag,'path',{d:'M0 2H63L0 44Z',fill:'#183046'});
    if(id%3===1)mark(flag,'path',{d:'M0 16H63V30H0Z',fill:'#183046'});
    if(id%3===2)mark(flag,'path',{d:'M20 2H42V44H20Z',fill:'#183046'});
    mark(flag,'circle',{cx:31,cy:23,r:10,fill:accent,stroke:'#ffefc2','stroke-width':2});
    mark(flag,'path',{d:'M31 14L34 21 41 23 34 25 31 32 28 25 21 23 28 21Z',fill:'#fff6cc'});
  }
  el('visitCity').hidden=!s||!display;
  el('openDesk').hidden=!s||!meMap?.country||meMap.country.region===id;
  el('claim').hidden=id===null||!!s||!meMap?.player||!!meMap.country;
  el('placeName').textContent=s?.name||(id===null?'Выберите территорию':names[id%30]);
  el('placeInfo').textContent=s?({republic:'Республика',federation:'Федерация',council:'Совет'})[s.charter]+' · '+names[id%30]+' · '+s.population.toLocaleString('ru')+' жителей · '+s.territory.toLocaleString('ru')+' км² · Заводы '+s.factories+' · Дороги '+s.roads+' · Школы '+s.schools:
    id===null?'Нажмите на землю, чтобы узнать о ней больше.':'Свободная территория · 50 000 км²';
  const stats=el('regionStats')||document.createElement('div');
  stats.id='regionStats';
  el('placeInfo').after(stats);
  stats.replaceChildren();
  if(s){
    el('placeInfo').textContent=el('placeInfo').textContent.split(' · ').slice(0,2).join(' · ');
    for(const [label,value] of [['Население',s.population.toLocaleString('ru')],['Площадь',s.territory.toLocaleString('ru')+' км²'],['Заводы',s.factories],['Дороги',s.roads],['Школы',s.schools]]){
      const row=document.createElement('div'),b=document.createElement('b');
      b.textContent=value;row.append(label,b);stats.append(row);
    }
  }
}
let yaw=0,display=null,zoomLevel=1,tilt=1.08,x0=0,z0=0,grab=null;
function drawAtlas(){
  display?.update();
  el('legend').textContent=({trade:'Маршруты за три дня',diplomacy:'Союзы · договоры · санкции · войны',industrial:'Яркость показывает число заводов',political:'Выберите территорию или столицу'})[el('layer').value];
  selectLand(selected,false);
}
let flight=null;
function fly(x,z,level,pitch,angle,ms=850){
 const from=[x0,z0,Math.log(zoomLevel),tilt,yaw];
 const to=[x,z,Math.log(level),pitch,yaw+Math.atan2(Math.sin(angle-yaw),Math.cos(angle-yaw))];
 flight={from,to,start:performance.now(),ms:matchMedia('(prefers-reduced-motion: reduce)').matches?0:ms};
 display?.paint();
}
function advanceCamera(){
 if(!flight)return;
 const {from,to,start,ms}=flight;
 const t=ms?Math.min(1,(performance.now()-start)/ms):1;
 const smooth=u=>u*u*(3-2*u);
 const f=from.map((v,i)=>v+(to[i]-v)*smooth(i<2&&to[2]>from[2]?Math.min(1,t*1.45):t));
 [x0,z0,zoomLevel,tilt,yaw]=f;zoomLevel=Math.exp(zoomLevel);
 if(t>=1)flight=null;else display?.paint();
}
function goHome(close){
 const id=meMap?.country?.region;
 if(id==null)return;
 page=Math.floor(id/30);el('arch').value=page;selected=id;
 if(close&&display)fly(...display.sites[id%30],3.1,.81,0);
 drawAtlas();
}
el('visitCity').onclick=()=>{
 const [x,z]=display.sites[selected%30];
 if(zoomLevel>display.cityZoom*.53&&Math.hypot(x-x0,z-z0)<5)fly(x,z,3.1,.81,0);
 else fly(x,z,display.cityZoom,.53,.57,1180);
};
el('rotate').onclick=()=>fly(x0,z0,zoomLevel,tilt,(flight?.to[4]??yaw)+Math.PI/6,360);
function resetCamera(){flight=null;yaw=0;x0=z0=0;zoomLevel=1;tilt=1.08;display?.paint();}
function zoom(f){
 const level=Math.min(display?display.cityZoom*2:6,Math.max(.82,(flight?Math.exp(flight.to[2]):zoomLevel)*f));
 fly(x0,z0,level,tilt,level<4?0:yaw,205);
}
el('plus').onclick=()=>zoom(1.35);
el('minus').onclick=()=>zoom(.74);
el('resetMap').onclick=()=>fly(0,0,1,1.08,0);
el('pitch').onclick=()=>fly(x0,z0,zoomLevel,tilt<.95?1.46:tilt>1.3?1.08:.68,yaw,420);
el('homeMap').onclick=()=>goHome(true);
el('layer').onchange=drawAtlas;
el('arch').onchange=()=>{page=+el('arch').value;selected=null;resetCamera();drawAtlas();};
atlas.onwheel=e=>{e.preventDefault();zoom(e.deltaY<0?1.15:1/1.15);};
atlas.onpointerdown=e=>{
 if(!e.isPrimary)return;
 flight=null;
 grab={x:e.clientX,y:e.clientY,a:x0,b:z0};
 atlas.setPointerCapture(e.pointerId);
};
atlas.onpointermove=e=>{
 if(!grab||!e.isPrimary)return;
 const rate=(display?.span||180)/atlas.clientWidth/zoomLevel;
 const dx=(e.clientX-grab.x)*rate,dz=(e.clientY-grab.y)*rate/Math.sin(tilt);
 x0=Math.max(-85,Math.min(85,grab.a-dx*Math.cos(yaw)-dz*Math.sin(yaw)));
 z0=Math.max(-49,Math.min(49,grab.b-dz*Math.cos(yaw)+dx*Math.sin(yaw)));
 display?.paint();
};
atlas.onpointerup=e=>{
 if(!grab||!e.isPrimary)return;
 if(Math.hypot(e.clientX-grab.x,e.clientY-grab.y)<6){
  const rect=atlas.getBoundingClientRect(),id=display?.hit(e.clientX-rect.left,e.clientY-rect.top);
  if(id>=0)selectLand(page*30+id);
 }
 grab=null;
};
atlas.onpointercancel=()=>{grab=null;};
const quality=el('eco');
quality.value=localStorage.getItem('worldQualityV2')||(matchMedia('(pointer:coarse)').matches?'lite':'high');
quality.onchange=()=>{
 localStorage.setItem('worldQualityV2',quality.value);
 location.reload();
};
function fallback(){
 if(quality.value==='flat')return;
 localStorage.setItem('worldQualityV2','flat');
 location.reload();
}
atlas.addEventListener('webglcontextlost',e=>{e.preventDefault();fallback();});
async function initDisplay(){
 let scene,sites,flat,ctx,mask;
 try{
   if(quality.value==='flat')throw Error('2D');
   scene=await buildLandscape(atlas,false,quality.value!=='high');
   sites=scene.sites;
 }catch(error){
   if(quality.value!=='flat'){console.warn('Резервная карта',error);fallback();return;}
   sites=await (await fetch('/static/sites.json')).json();
   flat=new Image();flat.src='/static/relief.jpg';await flat.decode();
   const zones=new Image();zones.src='/static/zones.png';await zones.decode();
   const c=document.createElement('canvas');c.width=1792;c.height=1024;
   const r=c.getContext('2d');r.drawImage(zones,0,0);mask=r.getImageData(0,0,1792,1024).data;
   ctx=atlas.getContext('2d');
   el('pitch').hidden=true;
 }
 let w,h,span,buttons=[],links=[],pending=false,prev='';
 // Coastal ports share the open sea connected to the western edge.
 let ports,sea;
 const W=175,N=W*100;
 function neighbors(k){
   return [k-W,k+W,k%W?k-1:-1,k%W<W-1?k+1:-1].filter(n=>n>=0&&n<N);
 }
 const coord=k=>[k%W-87,Math.floor(k/W)-49.5];
 function route(a,b){
   if(!scene)return null;
   if(!ports){
     sea=new Uint8Array(N);
     const cells=[0];sea[0]=1;
     for(let q=0;q<cells.length;q++)for(const n of neighbors(cells[q])){
       if(sea[n])continue;
       const [x,z]=coord(n);
       sea[n]=[0,.48,-.48].every(t=>scene.zone(x+t,z)<0&&scene.zone(x,z+t)<0)?1:2;
       if(sea[n]===1)cells.push(n);
     }
     ports=sites.map(([x,z])=>{
       let best=Infinity,port=0;
       for(const n of cells){
         const [u,v]=coord(n),dist=(x-u)**2+(z-v)**2;
         if(dist<best){best=dist;port=n;}
       }
       return port;
     });
   }
   const start=ports[a],end=ports[b];
   if(start===end)return null;
   const prev=new Int32Array(N).fill(-1),queue=[start];
   prev[start]=start;
   for(let q=0;q<queue.length&&prev[end]<0;q++){
     for(const n of neighbors(queue[q])){
       if(prev[n]!==-1||sea[n]!==1)continue;
       prev[n]=queue[q];queue.push(n);
     }
   }
   const points=[];
   for(let n=end;n!==start;n=prev[n])points.push(coord(n));
   points.push(coord(start));
   points.reverse();
   // Shorten bends only where the straight channel clears both shores.
   const smooth=[points[0]];
   for(let i=0;i<points.length-1;){
     const [x,z]=points[i];
     let j=Math.min(points.length-1,i+32);
     for(;j>i+1;j--){
       const [u,v]=points[j],n=Math.ceil(Math.hypot(u-x,v-z)*3);
       let safe=true;
       for(let k=1;k<n;k++){
         const a=x+(u-x)*k/n,b=z+(v-z)*k/n;
         if([0,.42,-.42].some(t=>scene.zone(a+t,b)>=0||scene.zone(a,b+t)>=0)){safe=false;break;}
       }
       if(safe)break;
     }
     const [u,v]=points[j],n=Math.ceil(Math.hypot(u-x,v-z));
     for(let k=1;k<=n;k++)smooth.push([x+(u-x)*k/n,z+(v-z)*k/n]);
     i=j;
   }
   return smooth;
 }
 function vessel(){
   const g=mark(el('connections'),'g',{});
   mark(g,'polygon',{points:'-10,-4 5,-4 11,0 5,4 -10,4',fill:'#fff3cd',stroke:'#163446','stroke-width':1.5});
   mark(g,'rect',{x:-7,y:-3,width:5,height:6,fill:'#bd552e'});
   return g;
 }

 function marker(i){
   const [x,z]=sites[i];
   if(!scene)return [w/2+(x-x0)*w*zoomLevel/span,h/2+(z-z0)*w*zoomLevel/span];
   const p=new THREE.Vector3(x,scene.height(x,z)+2.5,z).project(scene.camera);
   return [(1+p.x)*w/2,(1-p.y)*h/2];
 }
 let timer,trafficTime=0,lastTick=0;
 const saving=quality.value!=='high';
 const lighting=el('lighting'),reduced=matchMedia('(prefers-reduced-motion: reduce)');
 lighting.onchange=paint;
 for(const id of ['panel','cinema'])el(id).addEventListener('close',paint);
 document.addEventListener('visibilitychange',paint);
 window.addEventListener('worldclock',()=>{if(!lighting.hidden&&!document.hidden)paint();});
 function render(){
   clearTimeout(timer);
   pending=false;
   if(!w||!h||document.hidden)return;
   advanceCamera();
   if(scene){
      const dist=span/(2*Math.tan(21*Math.PI/180)*w/h)/zoomLevel;
      el('rotate').hidden=dist>30;
      const clock=window.worldClock||{seconds:43200,paused:false};
      const hour=clock.seconds/3600%24;
      const darkness=lighting.value==='auto'?1-THREE.MathUtils.smoothstep(Math.min(hour,24-hour),4.8,7.6):lighting.value==='sunset' ? .42 : Number(lighting.value==='night');
      const now=performance.now()/1000;
      const animate=!clock.paused&&!reduced.matches&&!document.hidden&&!el('cinema').open&&!el('panel').open;
      if(animate)trafficTime+=Math.min(.2,now-lastTick);
      lastTick=now;
      const city=scene.view(x0,z0,dist,yaw,tilt,trafficTime,darkness);
      lighting.hidden=!city;
      if(!flight&&animate&&(!saving||city||links.length))timer=setTimeout(paint,saving?120:city?24:48);
   }else{
      const k=w*zoomLevel/span;
      ctx.fillStyle='#0c2a45';ctx.fillRect(0,0,w,h);
      ctx.drawImage(flat,w/2-(87.5+x0)*k,h/2-(50+z0)*k,175*k,100*k);
      for(const s of chartData.states){
        if(Math.floor(s.region/30)!==page)continue;
        const [u,v]=sites[s.region%30];
        const cx=w/2+(u-x0)*k,cy=h/2+(v-z0)*k;
        if(cx<-4*k||cy<-4*k||cx>w+4*k||cy>h+4*k||k<6)continue;
        ctx.save();ctx.translate(cx,cy);ctx.scale(k,k);
        ctx.rotate(-.27);
        for(let i=-3;i<=3;i++)for(let j=-3;j<=3;j++){
          if(i*i+j*j>11+s.roads)continue;
          const x=i*.76,y=j*.76;
          ctx.fillStyle='#626361';ctx.fillRect(x-.38,y-.38,.77,.77);
          ctx.fillStyle='#adc18d';ctx.fillRect(x-.31,y-.31,.62,.62);
          for(const a of [-.16,.16])for(const b of [-.16,.16]){
            ctx.fillStyle='#27332e88';ctx.fillRect(x+a-.085,y+b-.08,.235,.235);
            ctx.fillStyle=i===0&&j===0?'#ead9aa':(i+j)%3?'#ae6346':'#586c75';
            ctx.fillRect(x+a-.115,y+b-.115,.23,.23);
            ctx.fillStyle='#fff4c633';ctx.fillRect(x+a-.115,y+b-.115,.23,.1);
          }
        }
        ctx.restore();
      }
   }
   const frame=[x0,z0,yaw,zoomLevel,tilt,w,h,page,selected].join('/');
   if(frame===prev&&!links.length)return;
   prev=frame;
   if(selected!=null){
     const [a,b]=sites[selected%30];
     el('visitCity').textContent=zoomLevel>display.cityZoom*.53&&Math.hypot(a-x0,b-z0)<5?'К стране':'В город';
   }
   el('north').style.transform='rotate('+(-yaw)+'rad)';
   el('scaleView').textContent='×'+zoomLevel.toFixed(1);
   const occupied=[];
   for(const i of [0,...buttons.keys()].slice(1).sort((a,b)=>buttons[b].priority-buttons[a].priority)){
     const [x,y]=marker(i),button=buttons[i];
     const wide=w<650?26:button.priority>=3?66:48;
     button.hidden=(zoomLevel>display.cityZoom*.53)||x<0||y<0||x>w||y>h;
     const compact=occupied.some(([a,b])=>Math.abs(x-a)<wide+(w<650?29:33)&&Math.abs(y-b)<(w<650?21:30));
     button.classList.toggle('pin',compact);
     if(!compact&&!button.hidden)occupied.push([x,y]);
     button.style.transform='translate('+x+'px,'+y+'px) translate(-50%,-100%)';
   }
   for(const [a,b,path,seaPath,ship] of links){
     if(seaPath){
       const pts=seaPath.map(([x,z])=>{
         const v=new THREE.Vector3(x,.08,z).project(scene.camera);
         return [(1+v.x)*w/2,(1-v.y)*h/2,v.z];
       });
       const visible=pts.every(p=>p[2]<1&&p[2]>-1);
       ship.setAttribute('visibility',visible?'visible':'hidden');
       if(!visible){path.setAttribute('d','');continue;}
       path.setAttribute('d',pts.map(([x,y],i)=>(i?'L':'M')+x+' '+y).join(''));
       const f=(trafficTime*.047+a*.13)%1*(pts.length-1),k=Math.floor(f),t=f-k;
       const [x,y]=pts[k],dx=pts[k+1][0]-x,dy=pts[k+1][1]-y;
       ship.setAttribute('transform','translate('+(x+dx*t)+' '+(y+dy*t)+') rotate('+Math.atan2(dy,dx)*180/Math.PI+')');
       continue;
     }
     const [x,y]=marker(a),[u,v]=marker(b);
     path.setAttribute('d','M'+x+' '+y+'Q'+(x+u)/2+' '+(Math.min(y,v)-46)+' '+u+' '+v);
   }
 }
 function paint(){if(!pending){pending=true;requestAnimationFrame(render);}}
 function resize(){
   w=atlas.clientWidth;h=atlas.clientHeight;
   span=Math.max(177,96*w/h);
   if(w<650)span=181;
   const ratio=Math.min(Math.max(devicePixelRatio,saving?1:1.28),saving?1.6:2,Math.sqrt((saving?1550000:4200000)/(w*h)));
   if(scene)scene.size(Math.round(w*ratio),Math.round(h*ratio));
   else{atlas.width=w;atlas.height=h;}
   paint();
 }
 function highlight(id){
   if(scene)scene.uniforms.focus.value=id==null?-1:id%30+1;
   buttons.forEach((b,i)=>{
     const active=id===page*30+i;
     b.classList.toggle('chosen',active);
     b.priority=active?4:(meMap?.country?.region===i+page*30?3:b.dataset.owned==='1'?2:1);
   });
   paint();
 }
 function update(){
   const layer=el('layer').value;
   scene?.setCities(sites.map((_,i)=>landAt(page*30+i)),paint);
   prev="";
   buttons=sites.map((site,i)=>{
     const id=i+page*30,s=landAt(id),b=document.createElement('button');
     const color=layer==='diplomacy'?relationColor(id):layer==='industrial'?['#95baa1','#58c5b7','#f7be63','#f56a54'][Math.min(3,s?.factories||0)]:palette[id%7];
     b.className='land';b.dataset.region=id;b.dataset.owned=s?'1':'0';
     b.classList.toggle('atWar',!!s?.atWar);b.textContent=(s?.atWar?'⚔ ':'')+(s?.name||names[i]);b.title=b.textContent;
     b.style.setProperty('--flag',s?color:'#d7d9be');
     b.onclick=()=>selectLand(id);
     if(scene){
       const c=new THREE.Color(color).convertLinearToSRGB();
       scene.colors[i+1].set(...(s?[c.r,c.g,c.b]:[0,0,0]));
     }
     return b;
   });
   el('landmarks').replaceChildren(...buttons);
   links=[];el('connections').replaceChildren();
   if(layer==='trade')for(const [a,b] of chartData.links){
      if(Math.floor(a/30)===page&&Math.floor(b/30)===page)
      {
        const points=route(a%30,b%30);
        links.push([a%30,b%30,mark(el('connections'),'path',{}),points,points?vessel():null]);
      }
   }
   highlight(selected);
 }
 function hit(x,y){
   if(!scene){
     const a=Math.round((x0+(x-w/2)*span/w/zoomLevel+87.5)*10.24);
     const b=Math.round((z0+(y-h/2)*span/w/zoomLevel+50)*10.24);
     return a>=0&&a<1792&&b>=0&&b<1024?mask[(b*1792+a)*4]-1:-1;
   }
   const ray=new THREE.Raycaster();
   ray.setFromCamera({x:x/w*2-1,y:1-y/h*2},scene.camera);
   const p=ray.intersectObject(scene.mesh)[0]?.point;
   return p?scene.zone(p.x,p.z):-1;
 }
 display={volume:!!scene,get cityZoom(){return scene?span/(2*Math.tan(21*Math.PI/180)*Math.min(w/h,1.8)*5.5):span/10;},sites,paint,highlight,update,hit,get span(){return span;}};
 new ResizeObserver(resize).observe(atlas);
 resize();update();selectLand(selected,false);
}
initDisplay();
el('claim').onclick=()=>{
  chosenRegion=selected;showPanel('player');
  el('found').querySelector('button').textContent='Основать · '+names[selected%30];
  el('found').querySelector('input').focus();
};
function atlasProfile(me){
  meMap=me;
  el('accountLink').textContent=me.player?'Профиль':'Войти';
  el('homeMap').hidden=!me.country;
  el('shortcuts').hidden=!me.country;
  if(me.country){if(selected==null||page!==Math.floor(me.country.region/30))goHome(false);else drawAtlas();}else {selectLand(selected);showPanel('player');}
  welcome();
  if(me.player&&!me.country)el('accountLink').textContent='Основать страну';
}
async function loadAtlas(){
  try{
    const r=await fetch('/api/atlas');
    if(!r.ok)throw Error();
    const data=await r.json(), signature=JSON.stringify(data);
    if(signature!==previousMap){
      previousMap=signature;chartData=data;
      const count=Math.floor(data.states.length/30)+1;
      el('arch').replaceChildren(...Array.from({length:count},(_,i)=>new Option('Архипелаг '+(i+1),i)));
      el('arch').value=page;
      drawAtlas();
    }
  }catch{el('legend').textContent='Карта недоступна. Проверьте запуск новой версии сервера.';previousMap='';}
  setTimeout(loadAtlas,5000);
}
loadAtlas();

const mapMenu=el('moreMap');
document.addEventListener('click',e=>{
  if(!mapMenu.querySelector('summary').contains(e.target))mapMenu.open=false;
});
el('labelToggle').onclick=()=>{
  const hidden=el('landmarks').toggleAttribute('hidden');
  el('labelToggle').textContent=hidden?'Показать названия':'Скрыть названия';
};
el('fullMap').onclick=()=>{el('atlas').classList.add('panorama');mapMenu.open=false;};
el('north').onclick=()=>fly(x0,z0,zoomLevel,tilt,0,410);
const closeWide=document.createElement('button');
closeWide.id='closeWide';closeWide.textContent='К управлению';
closeWide.onclick=()=>el('atlas').classList.remove('panorama');
document.querySelector('.tools').append(closeWide);
document.addEventListener('keydown',e=>{if(e.key==='Escape')closeWide.click();});
