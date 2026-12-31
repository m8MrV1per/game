// World coordinates: X east, Y elevation, Z south.
async function buildLandscape(canvas,film=false,lite=false){
 const T=THREE;
 const renderer=new T.WebGLRenderer({canvas,antialias:!film,preserveDrawingBuffer:film,alpha:false});
 const world=new T.Scene(),camera=new T.PerspectiveCamera(42,1,.25,650);
 const urls=['height.png','zones.png','relief.jpg','edges.png','grain.jpg','strata.png'];
 const images=await Promise.all(urls.map(async path=>{
   const im=new Image();im.src='/static/'+path;await im.decode();return im;
 }));
 const sites=await (await fetch('/static/sites.json')).json();
 function pixels(im){
   const c=document.createElement('canvas');c.width=im.width;c.height=im.height;
   const ctx=c.getContext('2d');ctx.drawImage(im,0,0);return ctx.getImageData(0,0,c.width,c.height).data;
 }
 const heights=pixels(images[0]),zones=pixels(images[1]);
 function index(x,z){
   const i=Math.round((x+87.5)*10.24),j=Math.round((z+50)*10.24);
   return i<0||j<0||i>=1792||j>=1024?-1:(j*1792+i)*4;
 }
 function height(x,z){return (heights[index(x,z)]||0)/24;}
 function zone(x,z){return (zones[index(x,z)]||0)-1;}
 const density=film?1.6:lite?3.2:6;
 const stride=175*density+1;
 const ground=new T.PlaneGeometry(175,100,stride-1,100*density);
 ground.rotateX(-Math.PI/2);
 const pos=ground.attributes.position,profile=pixels(images[5]);
 for(let i=0;i<pos.count;i++){
   const x=pos.getX(i),z=pos.getZ(i),h=height(x,z);
   const peak=profile[index(x,z)+2]*10/255;
   let elevated=T.MathUtils.lerp(h,peak,T.MathUtils.smoothstep(h,1.5,2.4));
   const capital=sites[zone(x,z)];
   if(!film&&capital&&h>.18&&Math.abs(x-capital[0])<3.6&&Math.abs(z-capital[1])<3.6){
     const delta=Math.hypot(x-capital[0],z-capital[1]);
     const flatten=(1-T.MathUtils.smoothstep(delta,1.32,3.55))*T.MathUtils.smoothstep(h,.18,.52);
     elevated=T.MathUtils.lerp(elevated,height(...capital),flatten*.93);
   }
   pos.setY(i,film?h:elevated);
 }
 ground.computeVertexNormals();
 const tex=images.map(im=>{const t=new T.Texture(im);t.needsUpdate=true;return t});
 tex[1].magFilter=tex[1].minFilter=T.NearestFilter;
 tex[4].wrapS=tex[4].wrapT=T.RepeatWrapping;
 tex[4].anisotropy=Math.min(4,renderer.capabilities.getMaxAnisotropy());
 for(const i of [2,3,5])tex[i].anisotropy=Math.min(8,renderer.capabilities.getMaxAnisotropy());
 const colors=Array.from({length:31},()=>new T.Vector3());
 const uniforms={lightMode:{value:+lite},strata:{value:tex[5]},grain:{value:tex[4]},land:{value:tex[2]},zones:{value:tex[1]},edges:{value:tex[3]},tints:{value:colors},focus:{value:-1},time:{value:0},night:{value:0},water:{value:0},movie:{value:+film}};
 const material=new T.ShaderMaterial({uniforms,vertexShader:`
 varying vec3 slope;varying vec2 v;varying float h; varying float dist;
 void main(){slope=normal;v=uv;h=position.y;vec4 p=modelViewMatrix*vec4(position,1.);dist=-p.z;gl_Position=projectionMatrix*p;}`,
 fragmentShader:`
 uniform sampler2D land,zones,edges,grain,strata; uniform float lightMode; uniform float focus,time,night,water,movie;
 uniform vec3 tints[31];varying vec3 slope;varying vec2 v;varying float h;varying float dist;
 void main(){
 vec3 c=texture2D(land,v).rgb;
 vec2 shore=texture2D(grain,v*vec2(56.,32.)).rg-.5;
 float reg=floor(texture2D(zones,v+shore*vec2(.00062,.0011)).r*255.+.5);
 float wave=sin(v.y*1340.+sin(v.x*423.+time)*2.+time*2.)*sin(v.x*136.+time);
 if(reg<.5||h<water){
   float depth=texture2D(strata,v).r;
   vec2 sea=v*vec2(175.,100.);
   vec2 drift=vec2(.014,-.009)*time;
   vec2 ripple=texture2D(grain,sea*vec2(.08,.27)+drift).rg-.5;
   vec2 swell=texture2D(grain,sea*vec2(.03,.095)-drift*.41).gb-.5;
   float wobble=dot(swell,vec2(.042,.038))+ripple.x*.016;
   float depthNoise=depth+wobble;
   vec3 blue=mix(vec3(.115,.585,.59),vec3(.034,.32,.45),smoothstep(.035,.38,depthNoise));
   c=mix(blue,vec3(.047,.165,.271),smoothstep(.28,.92,depthNoise));
   vec3 normal=normalize(vec3((ripple+swell*.68)*vec2(.31,.43),1.)).xzy;
   vec3 viewDir=normalize(cameraPosition-vec3(sea.x-87.5,h,50.-sea.y));
   float fresnel=pow(1.-clamp(dot(viewDir,normal),0.,1.),3.);
   c=mix(c,vec3(.62,.81,.91),.54*fresnel);
   float glint=max(dot(normal,normalize(viewDir+normalize(vec3(-.44,.68,-.72)))),0.);
   c+=vec3(1.,.88,.62)*(.65*pow(glint,380.)+.095*pow(glint,36.));
   float surf=1.-smoothstep(.095,.22,depthNoise);
   float breaker=smoothstep(.57,.98,sin(depthNoise*83.-time*2.1+swell.g*3.));
   c=mix(c,vec3(.83,.98,.92),surf*(.11+breaker*.48+ripple.r*.21));
   float foam=smoothstep(.76,.99,sin(113.*depthNoise+1.6*swell.r-time*1.6));
   c=mix(c,vec3(.71,.96,.96),foam*(1.-smoothstep(.045,.205,depth))*.18);
   float sunpath=pow(max(0.,dot(normalize(viewDir+normalize(vec3(-.6,.38,-.72))),normal)),90.);
   c+=vec3(.95,.78,.48)*sunpath*.24*(1.-smoothstep(20.,95.,dist));
   c+=.012*wave+vec3(.035,.085,.098)*(ripple.g+swell.g);
   if(movie>.5&&h<water&&reg>.5)c=mix(vec3(.045,.21,.33),vec3(.17,.62,.65),smoothstep(0.,water,h));

 }else if(movie<.5){
   vec2 km=v*vec2(175.,100.);
   vec3 detail=texture2D(grain,km*.086).rgb-.5;
   vec3 closeup=texture2D(grain,km*.39).rgb-.5;
   vec3 n=normalize(slope);
   float rough=1.-n.y;
   float cliff=smoothstep(1.7,3.8,h+detail.b*.82+rough*3.);
   float ice=smoothstep(4.5,6.1,h+detail.b*1.6+closeup.r*.55-rough*3.1);
   float sunlit=clamp(dot(n,normalize(vec3(-.84,1.,-.58))),0.,1.);
   float ao=texture2D(strata,v).g;
   vec3 granite=mix(vec3(.24,.252,.263),vec3(.57,.51,.445),.51+detail.b*.85);
   float fault=sin(h*42.+detail.r*7.+km.x*.94);
   granite*=1.+closeup.r*.33+detail.r*.52+.058*fault;
   vec3 grass=mix(vec3(.21,.368,.249),vec3(.68,.697,.397),smoothstep(.14,.72,c.g));
   grass*=1.+detail.g*.32+closeup.g*.26;
   c=mix(c,grass,.48);
   c=mix(c,granite,cliff);
   c=mix(c,vec3(.93,.957,1.)+detail.g*.15,ice*.96);
   c*=mix(vec3(.38,.51,.69),vec3(1.23,1.14,.99),sunlit)*(.59+.56*ao);
   float sand=1.-smoothstep(.14,.44,h+detail.g*.14);
   c=mix(c,vec3(.875,.795,.577)+detail.g*.21,sand*.86);
   vec3 tint=tints[int(reg)];
   if(length(tint)>.01)c=mix(c,tint*(.48+c.g),.135);
   float farView=smoothstep(14.,86.,dist);
   float valley=1.-smoothstep(.2,2.4,h);
   float grove=smoothstep(.44,.67,texture2D(grain,km*.105).g+closeup.b*.16);
   c=mix(c,c*vec3(.54,.78,.72),valley*grove*farView*.72);
   c+=vec3(.07,.058,.04)*farView*smoothstep(.35,.91,sunlit);
   c=mix(c,vec3(.58,.73,.81),.14*farView*(1.-sunlit));
   c+=texture2D(edges,v).r*vec3(.27,.233,.15)*(.23+.77*farView);
   if(abs(reg-focus)<.3)c=c*1.06+vec3(.045,.036,.00);
   float cloud=texture2D(grain,km*.0053+time*.00066).b;
   c*=1.-.21*smoothstep(.57,.88,cloud);

 }
 float rim=min(min(v.x,1.-v.x)*1.75,min(v.y,1.-v.y));
 c=mix(vec3(.047,.165,.271),c,smoothstep(.0,reg<.5?.082:.038,rim));
 if(movie>.5){
   c=mix(c,vec3(.54,.71,.76),smoothstep(40.,260.,dist)*.52);
   c=mix(c,c*vec3(.10,.19,.35),night);
 }
 if(movie<.5)c*=mix(vec3(1.),vec3(.16,.24,.42),night);
 gl_FragColor=vec4(movie>.5||lightMode>.5?c:pow(max(c,vec3(0.)),vec3(2.2)),1.);}`});
 const mesh=new T.Mesh(ground,material);world.add(mesh);
 const ocean=new T.Mesh(new T.PlaneGeometry(1400,1400),new T.ShaderMaterial({uniforms,vertexShader:'varying float d;void main(){vec4 p=modelViewMatrix*vec4(position,1.);d=-p.z;gl_Position=projectionMatrix*p;}',fragmentShader:'uniform float lightMode,movie,night;varying float d;void main(){vec3 c=vec3(.047,.165,.271); if(movie>.5){c=mix(c,vec3(.54,.71,.76),smoothstep(40.,260.,d)*.52);c=mix(c,c*vec3(.10,.19,.35),night);}else{c*=mix(vec3(1.),vec3(.16,.24,.42),night);}gl_FragColor=vec4(movie>.5||lightMode>.5?c:pow(max(c,vec3(0.)),vec3(2.2)),1.);}'}));
 ocean.rotation.x=-Math.PI/2;ocean.position.y=-.09;world.add(ocean);
 world.background=new T.Color(0xaccdd8);
 const sun=new T.DirectionalLight(0xffedcd,2.4);sun.position.set(-80,100,-36);
 const sky=new T.HemisphereLight(0xe4f6ff,0x405441,1.8);
 world.add(sun,sky);
 let seed=3411;
 const rand=()=>((seed=Math.imul(seed,1664525)+1013904223>>>0)/4294967296);
 function batch(geometry,n){
   const m=new T.InstancedMesh(geometry,new T.MeshLambertMaterial({flatShading:true}),n);
   m.count=0;m.frustumCulled=false;world.add(m);return m;
 }
 const tmp=new T.Object3D();
 function place(m,x,y,z,w,h,d,color,angle=0){
   tmp.position.set(x,y,z);tmp.scale.set(w,h,d);tmp.rotation.y=angle;tmp.updateMatrix();
   m.setMatrixAt(m.count,tmp.matrix);m.setColorAt(m.count++,new T.Color(color));
 }
 const groves=new Map();
 const pine=new T.ConeGeometry(1,1,6),bark=new T.CylinderGeometry(.5,.6,1,5);
 let treeCount=0;
 for(let i=0;i<(lite?12500:46000)&&treeCount<(lite?3500:14500);i++){
   const x=rand()*164-82,z=rand()*90-45,y=height(x,z);
   if(sites.some(([a,b])=>(x-a)**2+(z-b)**2<8))continue;
   if(y<.48||y>2.65||z>30||rand()<.15)continue;
   const tile=Math.floor(x/20)+Math.floor(z/20)*32;
   if(!groves.has(tile))groves.set(tile,[batch(pine,lite?900:3600),batch(bark,lite?300:1200)]);
   const [trees,trunks]=groves.get(tile);
   if(trunks.count>=(lite?300:1200))continue;
   treeCount++;
   const size=.085+rand()*.172;
   const base=film?y:grade(x,z);
   place(trunks,x,base+size*.18,z,size*.105,size*.55,size*.105,0x64503a);
   for(let j=0;j<3;j++){
     const w=size*(.41-j*.076);
     place(trees,x,base+size*(.55+j*.315),z,w,size*.89,w,[0x204632,0x2d5b41,0x396c4a][j]);
   }
 }
 for(const pair of groves.values())for(const m of pair){m.computeBoundingSphere();m.frustumCulled=true;}
 const shade=new T.Mesh(ground,new T.ShadowMaterial({opacity:.34,color:0x162638,polygonOffset:true,polygonOffsetFactor:-1,polygonOffsetUnits:-1}));
 shade.receiveShadow=true;shade.visible=false;world.add(shade);
 const blocks=batch(new T.BoxGeometry(),4000);
 const lights=new T.Group();world.add(lights);
 const lightGeometry=new T.BufferGeometry(),dots=[];
 if(film)sites.forEach(([x,z])=>{
   const y=height(x,z);
   dots.push(x,y+2.35,z);
   for(let j=0;j<20;j++){
     const a=x+(j%5-2)*.56+rand()*.21,b=z+(Math.floor(j/5)-2)*.55+rand()*.19,base=height(a,b);
     if(!base)continue;
     const h=.25+rand()*.68; if(j%7===0)continue;
     place(blocks,a,base+h/2-.16,b,.31,h+.2,.32,rand()<.5?0xeedca9:0xbcbba7);
     place(blocks,a,base+h,b,.34,.12,.34,0xa45231);
   }
   place(blocks,x,y+.9,z,.47,1.9,.47,0xe3d3a6);
   place(blocks,x,y+1.93,z,.56,.27,.56,0xe19838);
 });
 lightGeometry.setAttribute('position',new T.Float32BufferAttribute(dots,3));
 const lightMat=new T.ShaderMaterial({transparent:true,blending:T.AdditiveBlending,depthWrite:false,
 vertexShader:'void main(){vec4 p=modelViewMatrix*vec4(position,1.);gl_Position=projectionMatrix*p;gl_PointSize=clamp(2100./(-p.z),10.,100.);}',
 fragmentShader:'void main(){float d=length(gl_PointCoord-.5)*2.;gl_FragColor=vec4(1.,.72,.23,pow(max(0.,1.-d),3.));}'});
 lights.add(new T.Points(lightGeometry,lightMat));
 // Build stable neighbourhoods once. Only the nearest city runs its simulation.
 const towns=new Map();
 let states=[],focusTown=null;
 const previews=new Map();
 function discardTown(id){
   const town=towns.get(id);
   if(!town)return;
   world.remove(town.group);
   for(const m of town.group.children){m.geometry.dispose();m.material.dispose();m.dispose?.();}
   towns.delete(id);
   if(focusTown===town){focusTown=null;moveTraffic=()=>{};}
 }
 function miniature(id){
   const [x,z]=sites[id],m=batch(new T.BoxGeometry(),98);
   for(let i=-3;i<=3;i++)for(let j=-3;j<=3;j++){
     const a=x+i*.46,b=z+j*.46;
     if(zone(a,b)!==id)continue;
     const h=.14+.36*Math.exp(-.4*(i*i+j*j)),y=grade(a,b);
     place(m,a,y+h*.45,b,.30,h+.08,.31,0xcac1ab);
     place(m,a,y+h,b,.31,.05,.32,h>.26?0x627582:0x9e5136);
   }
   m.computeBoundingSphere();m.frustumCulled=true;previews.set(id,m);
 }
 const district={visible:false};
 function setCities(data,paint){
   states=data;
   data.forEach((s,id)=>{
     const stamp=s&&[s.region,s.factories,s.schools,s.roads,Math.floor(s.population/250000)].join('/');
     if(towns.get(id)?.stamp!==stamp)discardTown(id);
     if(s&&!previews.has(id))miniature(id);
     if(previews.has(id))previews.get(id).visible=!!s&&!towns.has(id);
   });
 }
 renderer.shadowMap.type=T.PCFSoftShadowMap;
 sun.shadow.mapSize.set(lite?512:2048,lite?512:2048);
 Object.assign(sun.shadow.camera,{left:-5,right:5,bottom:-5,top:5,near:1,far:40});
 sun.shadow.camera.updateProjectionMatrix();
 sun.shadow.normalBias=.0015;sun.shadow.bias=-.000035;
 world.add(sun.target);
 function grade(x,z){
   if(Math.abs(x)>=87.5||Math.abs(z)>=50)return 0;
   const u=(x+87.5)*density,v=(z+50)*density,i=Math.floor(u),j=Math.floor(v);
   const a=u-i,b=v-j,k=i+j*stride;
   const h=n=>pos.getY(n);
   return a+b<=1?h(k)*(1-a-b)+h(k+1)*a+h(k+stride)*b:
     h(k+stride+1)*(a+b-1)+h(k+1)*(1-b)+h(k+stride)*(1-a);
 }
 let moveTraffic=()=>{},blend=0;
 // Shared mesh pools for articulated pedestrians and patrols.
 const outfits=batch(new T.BoxGeometry(),440),heads=batch(new T.IcosahedronGeometry(.5,1),128);
 const contact=batch(new T.CylinderGeometry(.5,.5,1,10),40);
 contact.material=new T.MeshBasicMaterial({color:0x101a22,transparent:true,opacity:.32,depthWrite:false});
 const people=[outfits,heads,contact];
 const coats=[0x239ca2,0xe58552,0xd94e51,0xf5c758,0x4467a7,0x793f73];
 const skin=[0xf1ba8c,0x99563d,0xc7845a,0xffd0a6];
 function promenade(id,time,dist){
   const [X,Z]=sites[id],war=states[id].atWar;
   for(const m of people){m.count=0;m.visible=true}
   for(let i=0;i<(lite?14:30);i++){
     const guard=war&&i%3!==2,side=i%2?1:-1,row=guard?0:(i%3===0?-1:i%3===1?1:0);
     const vx=i%4<2?1:0,vz=1-vx,streets=towns.get(id).streets;
     const built=k=>streets.has(vx?k+','+row:row+','+k);
     if(!built(0))continue;
     let lo=0,hi=0;
     while(lo>-2&&built(lo-1))lo--;
     while(hi<2&&built(hi+1))hi++;
     const length=(hi-lo+1)*.69-.16;
     const phase=(time*(guard?.18:.105+.008*(i%4))/length+(guard?Math.floor(i/3)*.153+vx*.44:i*.731))%2;
     const path=(lo-.5)*.69+.08+(1-Math.abs(1-phase))*length;
     const dir=phase<1?1:-1;
     const cross=row*.69-.345+side*(guard?.036:row?.056:.078);
     const x=X+vx*path+vz*cross,z=Z+vz*path+vx*cross;
     if(zone(x,z)!==id||grade(x,z)<.27)continue;
     const y=grade(x,z)+(guard?.04:.029),walk=Math.sin(phase*length*52)*dir;
     const unit=(guard?.79:.65+.035*(i%4))*(1+.25*T.MathUtils.smoothstep(dist,6,16));
     const yaw=vx?Math.PI/2*dir:dir>0?0:Math.PI;
     const cloth=guard?0x52654d:coats[i%6],pants=guard?0x28382d:0x25334a;
     function part(m,u,h,v,w,l,d,tint,swing=0){
       tmp.position.set(x+unit*dir*(vx*v+vz*u),y+unit*h,z+unit*dir*(vz*v-vx*u));
       tmp.scale.set(w*unit,l*unit,d*unit);tmp.rotation.set(swing,yaw,0,'YXZ');tmp.updateMatrix();
       m.setMatrixAt(m.count,tmp.matrix);m.setColorAt(m.count++,new T.Color(tint));
     }
     place(contact,x,y,z,.072,.001,.04,0xffffff,yaw);
     const bounce=.003*Math.abs(walk);
     part(outfits,0,.063+bounce,0,.039,.045,.025,cloth);
     part(heads,0,.102+bounce,.001,.033,.036,.034,skin[i%4]);
     part(heads,0,.114+bounce,-.002,.039,.023,.039,guard?0x384437:i%2?0x402d27:cloth);
     part(outfits,0,.084+bounce,.001,.04,.008,.031,guard?0xdaba6d:0xffe6c6);
     if(guard)part(outfits,0,.065+bounce,-.018,.032,.034,.016,0x2d392c);
     for(const sign of [-1,1]){
       const f=sign*walk;
       part(outfits,.01*sign,.025,.01*f,.014,.043,.015,pants,-f*.48);
       part(outfits,.01*sign,.007+.006*Math.max(0,f),.018*f+.004,.016,.013,.022,0x251f24);
       part(outfits,.025*sign,.062+bounce,-.011*f,.012,.042,.014,cloth,.6*f);
       part(heads,.025*sign,.043+bounce,-.021*f,.012,.014,.012,skin[i%4]);
     }
   }
   for(const m of people){m.instanceMatrix.needsUpdate=true;if(m.instanceColor)m.instanceColor.needsUpdate=true}
 }
 function cityView(cx,cz,dist,time){
   let id=-1,nearest=7;
   sites.forEach(([x,z],i)=>{
     const r=Math.hypot(x-cx,z-cz);
     if(states[i]&&r<nearest){nearest=r;id=i;}
   });
   if(id>=0&&!towns.has(id)&&dist<45){
     const s=states[id];
     if(towns.size>=(lite?1:3))discardTown(towns.keys().next().value);
     buildTown(id,s,[s.region,s.factories,s.schools,s.roads,Math.floor(s.population/250000)].join('/'));
   }
   for(const [i,m] of previews)m.visible=!!states[i]&&!towns.has(i);
   const focus=towns.get(id);
   blend=focus?(1-T.MathUtils.smoothstep(dist,10,39))*(1-T.MathUtils.smoothstep(nearest,4,7)):0;
   const active=blend>0;
   blocks.visible=false;district.visible=active;
   for(const [i,town] of towns){
     const [x,z]=sites[i];
     const near=Math.hypot(x-cx,z-cz)<42;
     for(const m of town.detail)m.visible=near||dist>35;
     for(const m of town.dynamic)m.visible=active&&i===id;
   }
   shade.visible=renderer.shadowMap.enabled=sun.castShadow=active&&!lite;
   for(const m of people)m.visible=false;
   if(!active)return;
   if(dist<22)promenade(id,time,dist);
   const [X,Z]=sites[id];
   sun.position.set(X-10,15,Z-7);sun.target.position.set(X,0,Z);
   sun.shadow.autoUpdate=false;
   if(focusTown!==focus){sun.shadow.needsUpdate=true;focusTown=focus;}
   moveTraffic=focus.animate;
 }
 function buildTown(id,s,stamp){
   const [X,Z]=sites[id],district=new T.Group();
   world.add(district);
   seed=1345+s.region*2781;
   function group(g,n){
     const m=batch(g,n);district.add(m);m.castShadow=m.receiveShadow=true;return m;
   }
   const stone=group(new T.BoxGeometry(),8200),walls=group(new T.BoxGeometry(),800);
   const roofShape=new T.CylinderGeometry(.35,.76,1,4).rotateY(Math.PI/4);
   const rp=roofShape.attributes.position;
   for(let v=0;v<rp.count;v++)if(rp.getY(v)>0)rp.setZ(v,rp.getZ(v)*.06);
   roofShape.computeVertexNormals();
   const roofs=group(roofShape,650);
   roofs.material.onBeforeCompile=shader=>{
     shader.vertexShader='varying vec3 tile;\n'+shader.vertexShader.replace('#include <begin_vertex>',
       '#include <begin_vertex>\ntile=position;');
     shader.fragmentShader='varying vec3 tile;\n'+shader.fragmentShader.replace('#include <color_fragment>',`
       #include <color_fragment>
       float course=tile.y*9.;
       float column=(tile.x+tile.z)*14.+floor(course)*.5;
       float clarity=1.-smoothstep(.2,.8,fwidth(course));
       float seam=step(.87,fract(course))+.42*step(.86,fract(column));
       diffuseColor.rgb*=1.-clarity*(.33*seam+.065*cos(column*6.28));
     `);
   };
   const round=group(new T.CylinderGeometry(.5,.5,1,lite?6:16),700);
   const crownGeo=new T.IcosahedronGeometry(.5,lite?1:2);
   const cv=crownGeo.attributes.position;
   for(let i=0;i<cv.count;i++){
     const a=cv.getX(i),b=cv.getY(i),c=cv.getZ(i);
     const t=1+.09*Math.sin(18*a+5*b)*Math.cos(15*c-3*a)+.06*Math.sin(b*22+c*7);
     cv.setXYZ(i,a*t,b*t,c*t)
   }
   crownGeo.computeVertexNormals();
   const leaves=group(crownGeo,2400);
   leaves.material.onBeforeCompile=shader=>{
     shader.vertexShader='varying float sunTip;\n'+shader.vertexShader.replace('#include <begin_vertex>','#include <begin_vertex>\nsunTip=position.y+.5;');
     shader.fragmentShader='varying float sunTip;\n'+shader.fragmentShader.replace('#include <color_fragment>','#include <color_fragment>\ndiffuseColor.rgb*=mix(vec3(.32,.44,.51),vec3(1.48,1.27,.85),sunTip);');
   };
   const dome=group(new T.SphereGeometry(.5,36,22),2);
   dome.material=new T.MeshStandardMaterial({roughness:.48,metalness:.15});
   const trim=group(new T.CylinderGeometry(.5,.5,1,32),32);
   trim.material.flatShading=false;
   // Facade windows follow the actual floor count of each building.
   walls.material.onBeforeCompile=shader=>{
     shader.uniforms.darkness=uniforms.night;
     shader.fragmentShader='uniform float darkness;\n'+shader.fragmentShader;
     shader.vertexShader='varying vec3 local; varying vec3 side;\n'+shader.vertexShader.replace('#include <begin_vertex>',
       '#include <begin_vertex>\nlocal=(mat3(instanceMatrix)*position);side=normal;');
     shader.fragmentShader='varying vec3 local; varying vec3 side;\n'+shader.fragmentShader.replace('#include <color_fragment>',`
       #include <color_fragment>
       float litWindow=0.;
       if(abs(side.y)<.5){
        vec2 p=vec2(abs(side.x)>.5?local.z:local.x,local.y);
        vec2 f=abs(fract(p/vec2(.045,.065)+.5)-.5);
        float width=max(fwidth(p.x)/.045,fwidth(p.y)/.065);
        float fine=1.-smoothstep(.13,.56,width);
        float masonry=cos(p.y*760.)*cos(p.x*260.+floor(p.y*119.)*3.14);
        diffuseColor.rgb*=1.+.043*masonry*fine;
        if(f.y>.45)diffuseColor.rgb*=.8;
        if(f.x<.35&&f.y<.34){
          float hash=fract(sin(dot(floor(p/vec2(.045,.065)+.5),vec2(12.73,37.83)))*187.2);
          if(f.x<.28&&f.y<.26&&hash>.42&&f.x>.026)litWindow=hash*darkness;
          vec3 glass=mix(vec3(.055,.108,.15),vec3(.34,.55,.69),clamp(.42+p.y*1.6+.15*hash,0.,1.));
          float slat=step(.49,hash)*step(f.y,.16)*.08;
          vec3 pane=(f.x>.29||f.y>.28||f.x<.025)?vec3(.75):glass+slat;
          diffuseColor.rgb*=mix(vec3(.43),pane,fine);
        }
       }`).replace('#include <emissivemap_fragment>', '#include <emissivemap_fragment>\ntotalEmissiveRadiance+=litWindow*vec3(1.55,.76,.22);');
   };
   const pitch=.69,verts=[],rgb=[];
   function strip(x,z,dx,dz,width,length,col,lift){
     const c=new T.Color(col);
     function point(u,v){
       const a=x+dx*u-dz*v,b=z+dz*u+dx*v;
       verts.push(a,grade(a,b)+lift,b);rgb.push(c.r,c.g,c.b);
     }
     const n=Math.ceil(length/.09),r=width/2;
     for(let k=0;k<n;k++){
       const a=k*length/n,b=(k+1)*length/n;
       point(a,-r);point(a,r);point(b,r);point(a,-r);point(b,r);point(b,-r);
     }
   }
   function tree(x,z){
     const h=.12+rand()*.1,y=grade(x,z);
     place(round,x,y+h*.24,z,.021,h*.55,.021,0x645039);
     const crown=rand()<.5?0x357453:0x73974b;
     for(let k=0;k<4;k++){
       const a=x*16+k*2.39;
       place(leaves,x+.17*h*Math.cos(a),y+h*(.62+.079*k),z+.16*h*Math.sin(a),h*.53,h*.61,h*.49,crown,a);
     }
   }
   const streets=new Set(),lamps=[];
   const radius=2.08+Math.min(.7,s.roads*.18);
   for(let i=-4;i<=4;i++)for(let j=-4;j<=4;j++){
     seed=(s.region+1)*53741+(i+5)*17341+(j+5)*1217;
     const x=X+i*pitch,z=Z+j*pitch,r=Math.hypot(i,j)*pitch;
     if(r>radius+.22||zone(x,z)!==id||grade(x,z)<.25)continue;
     if([-.31,.31].some(a=>[-.31,.31].some(b=>zone(x+a,z+b)!==id)))continue;
     if(r<1.8){
       for(let k=-3;k<=3;k++){
         strip(x-.268,z+k*.076,1,0,.076,.536,k%2?0xa9a192:0xbab4a9,.012);
       }
     }
     streets.add(i+','+j);
     for(const [dx,dz] of [[1,0],[0,1]]){
       const u=x-pitch/2,v=z-pitch/2,main=dx?j===0:i===0;
       const w=main ? .138 : .089;
       strip(u,v,dx,dz,w+.035,pitch,0xbfb8a4,.019);
       strip(u,v,dx,dz,w,pitch,0x50565c,.03);
       if(main||s.roads>1)for(let k=1;k<7;k++)
         strip(u+dx*k*.094,v+dz*k*.094,dx,dz,.008,.05,0xf5ebca,.039);
       if(main||((i+j)%2===0&&dx)){
         const a=u+dx*.35-dz*(w/2+.011),b=v+dz*.35+dx*(w/2+.011),y=grade(a,b);
         place(stone,a,y+.086,b,.009,.15,.009,0x283644);
         lamps.push([a,y+.165,b]);
       }
     }
     tree(x+.225,z-.21);
     if(r<1.6){
       tree(x-.218,z+.217);
       if(i!==0)tree(x+.213,z+.218)
     }
     if(r<1.6){
       for(let q=-2;q<=2;q++){
         const px=x+q*.046;
         strip(px,z-.384,0,1,.021,.078,0xebe4ce,.038);
       }
     }
     if(!i&&!j){
       const y=grade(x,z);
       place(stone,x,y+.015,z,.49,.13,.49,0xcac1ab);
       place(walls,x,y+.21,z,.39,.29,.29,0xf6e8cd);
       for(let k=-3;k<=3;k++)place(round,x+k*.052,y+.22,z+.163,.026,.29,.026,0xfff4dd);
       place(stone,x,y+.37,z,.436,.045,.36,0xffefd6);
       place(round,x,y+.44,z,.22,.11,.22,0xe2d6c3);
       place(dome,x,y+.492,z,.226,.217,.226,0x36797b);
       for(const [h,w] of [[.391,.258],[.415,.233],[.482,.24],[.498,.231],[.598,.068],[.612,.049]])
         place(trim,x,y+h,z,w,.012,w,h>.49?0xd4ae64:0xfff0d7);
       for(let n=0;n<16;n++){
         const a=n*Math.PI/8;
         place(round,x+.11*Math.cos(a),y+.45,z+.11*Math.sin(a),.011,.063,.011,0xfff5dd)
       }
       for(let n=0;n<5;n++)place(stone,x,y+.025+n*.012,z+.232-n*.012,.26,.024,.044,0xe2d6c3);
       place(stone,x,y+.145,z+.148,.067,.124,.012,0x402c24);
       place(round,x,y+.638,z,.018,.104,.018,0xf2bc59);
       continue;
     }
     if(j===-2&&Math.abs(i)<=1&&i+1<s.factories){
       const y=grade(x,z);
       place(walls,x,y+.082,z,.42,.24,.34,0xbc7052);
       for(let k=-1;k<=1;k++)place(stone,x+.134*k,y+.208,z,.125,.047,.36,0x868f91);
       place(round,x+.13,y+.27,z-.1,.059,.61,.059,0xb04c35);
       place(round,x+.13,y+.52,z-.1,.061,.043,.061,0xeeeecc);continue;
     }
     if(j===1&&i>=0&&i<s.schools){
       const y=grade(x,z);
       place(walls,x,y+.09,z,.44,.25,.24,0xffcb78);
       place(roofs,x,y+.26,z,.44,.1,.24,0x435e76);continue;
     }
     if(r>.66&&rand()<.17){for(let k=0;k<6;k++)tree(x+rand()*.4-.2,z+rand()*.4-.2);continue;}
     for(const a of [-.117,.117])for(const b of [-.117,.117]){
       const u=x+a,v=z+b,y=grade(u,v);
       if(r>1.8&&rand()<.33){tree(u,v);continue;}
       const h=.105+.065*Math.floor(rand()*(r<1.1?6+Math.min(5,Math.floor(s.population/250000)):r<1.7?4:2));
       const w=.145+rand()*.059,d=.14+rand()*.062;
       const col=[0xf1dfbc,0xc8ae97,0xe6e1d7,0xb88563,0xe5c689][Math.floor(rand()*5)];
       place(walls,u,y+h/2-.04,v,w,h+.08,d,h>.39?0x9cbdcb:col);
       const side=b<0?-1:1;
       place(stone,u,y+.042,v+side*d*.506,.033,.059,.009,0x403635);
       place(stone,u,y+.075,v+side*(d*.5+.009),.057,.006,.026,h<.27?0x934135:0x3c5962);
       place(stone,u,y+.018,v,w+.005,.022,d+.005,0x948b7d);
       if(h<.27||h<.39&&rand()<.48){
         place(roofs,u,y+h+.044,v,w,.09,d,[0xad5032,0x804035,0x45535e][Math.floor(rand()*3)]);
         place(stone,u+w*.26,y+h+.076,v,.024,.098,.024,0xb79a80);
         place(stone,u,y+h-.004,v,w*1.07,.012,d*1.07,0x463c32);
       }
       else{
         place(stone,u,y+h,v,w+.01,.023,d+.01,0xd1cdc0);
         const rooftop=rand();
         if(rooftop<.4){
           place(stone,u-w*.14,y+h+.029,v,w*.35,.044,d*.43,0x848887);
           for(let n=-1;n<=1;n++)place(stone,u+w*.26,y+h+.02,v+n*d*.22,w*.29,.011,d*.185,0x304960)
         }else if(rooftop<.73){
           place(stone,u,y+h+.037,v,w*.79,.058,d*.75,0xcac0ad);
           place(stone,u,y+h+.072,v,w*.83,.012,d*.79,0xf1e3cc);
         }else{
           place(stone,u,y+h+.016,v,w*.84,.012,d*.86,0x647950);
           place(stone,u,y+h+.025,v,w*.51,.013,d*.42,0x928572)
         }
         for(let level=.11;level<h-.03;level+=.13)
           place(stone,u,y+level,v+d*.52,w*.86,.011,.031,0xd4cbb9);
         if(h>.46)place(stone,u,y+h+.105,v,.006,.136,.006,0x3f454f);
       }
     }
   }
   const routes=[];
   // Each circuit uses only roads that were built on dry land.
   for(const [i,j,n] of [[-2,-2,4],[-1,-1,2],[0,0,1],[-2,1,1],[1,-2,1],[-1,-2,1],[1,1,1]]){
     let valid=true;
     for(let k=0;k<n;k++)for(const [a,b] of [[i+k,j],[i+k,j+n],[i,j+k],[i+n,j+k]])
       if(!streets.has(a+','+b))valid=false;
     if(!valid)continue;
     const x=X+(i-.5)*pitch,z=Z+(j-.5)*pitch;
     for(const sign of [1,-1]){
       const offset=.023*sign,side=n*pitch-2*offset;
       const path=new T.CurvePath(),r=.062;
       const points=[[0,0],[side,0],[side,side],[0,side]].map(([a,b])=>new T.Vector2(x+a+offset,z+b+offset));
       for(let k=0;k<4;k++){
         const a=points[k],b=points[(k+1)%4],c=points[(k+2)%4];
         const enter=b.clone().lerp(a,r/side),exit=b.clone().lerp(c,r/side);
         path.add(new T.LineCurve(a.clone().lerp(b,r/side),enter));
         path.add(new T.QuadraticBezierCurve(enter,b,exit));
       }
       for(let k=0;k<n;k++)routes.push({path,sign,phase:(k+rand()*.45)/n,speed:.21/path.getLength()});
     }
   }
   const cars=group(new T.BoxGeometry(),128),bulbs=group(new T.SphereGeometry(.5,6,4),256);
   cars.castShadow=false;
   bulbs.material.dispose();bulbs.material=new T.MeshBasicMaterial();
   bulbs.castShadow=bulbs.receiveShadow=false;
   const glow=new T.Points(new T.BufferGeometry().setAttribute('position',new T.Float32BufferAttribute(lamps.flat(),3)),
     new T.ShaderMaterial({transparent:true,depthWrite:false,blending:T.AdditiveBlending,uniforms:{amount:uniforms.night,res:{value:1}},
     vertexShader:'uniform float res;void main(){vec4 p=modelViewMatrix*vec4(position,1.);gl_Position=projectionMatrix*p;gl_PointSize=clamp(res*.235/(-p.z),4.,120.);}',
     fragmentShader:'uniform float amount;void main(){float a=max(0.,1.-length(gl_PointCoord-.5)*2.);gl_FragColor=vec4(1.,.61,.21,a*a*amount*.62);}' }));
   district.add(glow);
   const beams=new T.Points(new T.BufferGeometry().setAttribute('position',new T.BufferAttribute(new Float32Array(routes.length*3),3)),glow.material.clone());
   beams.frustumCulled=false;
   beams.material.uniforms.amount=uniforms.night;
   district.add(beams);
   const animate=time=>{
     cars.count=bulbs.count=0;
     glow.material.uniforms.res.value=canvas.height;
     beams.material.uniforms.res.value=canvas.height*.52;
     for(const [x,y,z] of lamps)place(bulbs,x,y,z,.027,.023,.027,0xffedb5);
     routes.forEach(({path,sign,phase,speed},i)=>{
       const t=(1+phase+(time*speed%1)*sign)%1;
       const p=path.getPoint(t),d=path.getTangent(t).multiplyScalar(sign);
       const x=p.x,z=p.y,y=grade(x,z)+.057,a=Math.atan2(-d.y,d.x);
       beams.geometry.attributes.position.setXYZ(i,x+d.x*.055,y,z+d.y*.055);
       place(cars,x,y,z,.078,.028,.037,[0xe7dcb6,0xc33624,0x34527b,0xe5e5e5][i%4],a);
       place(cars,x,y+.019,z,.044,.014,.032,0x324657,a);
       for(const end of [-1,1])place(bulbs,x+d.x*.039*end,y,z+d.y*.039*end,.008,.01,.031,end===1?0xfff6cd:0xfe3b19,a);
     });
     beams.geometry.attributes.position.needsUpdate=true;
     for(const m of [cars,bulbs]){
       m.instanceMatrix.needsUpdate=true;
       if(m.instanceColor)m.instanceColor.needsUpdate=true;
     }
   };
   const road=new T.BufferGeometry();
   road.setAttribute('position',new T.Float32BufferAttribute(verts,3));
   road.setAttribute('color',new T.Float32BufferAttribute(rgb,3));road.computeVertexNormals();
   const surface=new T.Mesh(road,new T.MeshLambertMaterial({vertexColors:true,side:T.DoubleSide}));
   surface.material.onBeforeCompile=shader=>{
     shader.uniforms.center={value:new T.Vector2(X,Z)};
     shader.uniforms.dark=uniforms.night;
     shader.vertexShader='varying vec2 block;\n'+shader.vertexShader.replace('#include <begin_vertex>',
       '#include <begin_vertex>\nblock=position.xz;');
     shader.fragmentShader='varying vec2 block;uniform vec2 center;uniform float dark;\n'+shader.fragmentShader.replace('#include <emissivemap_fragment>',`
       #include <emissivemap_fragment>
       vec2 grid=block-center;
       vec2 offset=mod(grid+.345,.69)-.345;
       float bulb=distance(offset,vec2(.005,-.287));
       float pool=exp(-bulb*bulb*83.);
       totalEmissiveRadiance+=vec3(.33,.145,.041)*pool*dark;
       float grit=fract(sin(dot(floor(block*275.),vec2(17.215,59.7)))*2691.);
       diffuseColor.rgb*=.87+.22*grit;
     `);
   };
   surface.receiveShadow=true;district.add(surface);
   const dynamic=[cars,bulbs,beams,glow];
   for(const m of district.children){
     if(dynamic.includes(m)){m.visible=false;continue;}
     if(m.isInstancedMesh){m.computeBoundingSphere();m.frustumCulled=true;}
   }
   towns.set(id,{stamp,streets,group:district,animate,dynamic,detail:[round,leaves]});
 }
 // Linear scene buffer, camera-space haze, ambient contact shadows and glow.
 const frame=new T.WebGLRenderTarget(1,1,{samples:renderer.capabilities.isWebGL2?4:0});
 frame.depthTexture=new T.DepthTexture(1,1);
 frame.texture.colorSpace=T.SRGBColorSpace;
 const screen=new T.Scene(),lens=new T.OrthographicCamera(-1,1,1,-1,0,1);
 const gradeFilm=new T.ShaderMaterial({depthWrite:false,depthTest:false,
   uniforms:{picture:{value:frame.texture},depthMap:{value:frame.depthTexture},night:uniforms.night,
     pixel:{value:new T.Vector2()},distanceToEye:{value:100}},
   vertexShader:'varying vec2 v;void main(){v=uv;gl_Position=vec4(position.xy,0.,1.);}',
   fragmentShader:`
   varying vec2 v;
   uniform sampler2D picture,depthMap;
   uniform float night,distanceToEye;
   uniform vec2 pixel;
   float rangeAt(vec2 uv){return .25*650./(650.-texture2D(depthMap,uv).r*649.75);}
   void main(){
     float z=rangeAt(v);
     vec3 c=texture2D(picture,v).rgb;
     float contact=0.;
     vec3 glow=vec3(0.);
     for(int i=0;i<24;i++){
       float k=float(i)+.5,a=2.399963*k;
       vec2 ray=vec2(cos(a),sin(a))*pixel;
       float dz=(z-rangeAt(v+ray*(1.+mod(k,9.))))/max(.1,z);
       contact+=smoothstep(.002,.016,dz)*(1.-smoothstep(.02,.08,dz));
       vec3 halo=texture2D(picture,v+ray*(1.+k*.87)).rgb;
       glow+=max(halo-vec3(.46-.29*night),vec3(0.));
     }
     // Smooth high-contrast silhouettes before grading.
     vec3 leftC=texture2D(picture,v-vec2(pixel.x,0.)).rgb;
     vec3 rightC=texture2D(picture,v+vec2(pixel.x,0.)).rgb;
     vec3 upC=texture2D(picture,v+vec2(0.,pixel.y)).rgb;
     vec3 downC=texture2D(picture,v-vec2(0.,pixel.y)).rgb;
     vec3 weights=vec3(.21,.72,.07);
     vec2 edge=vec2(dot(upC-downC,weights),dot(leftC-rightC,weights));
     float strength=length(edge);
     vec2 along=pixel*edge/max(.001,strength)*.82;
     vec3 aa=(texture2D(picture,v+along).rgb+texture2D(picture,v-along).rgb)*.5;
     c=mix(c,aa,.41*smoothstep(.04,.31,strength));
     c*=1.-.81*contact/24.;
     c+=glow*(.19+.59*night)/24.;
     float farMist=smoothstep(.86,2.4,z/distanceToEye);
     float close=1.-smoothstep(27.,105.,distanceToEye);
     float amber=pow(max(0.,sin(night*3.14159)),4.);
     vec3 sky=mix(mix(vec3(.48,.656,.77),vec3(.027,.06,.133),night),vec3(1.,.43,.178),amber);
     c*=mix(vec3(1.),vec3(1.38,.92,.79),amber);
     c+=amber*vec3(.24,.065,.016)*pow(max(0.,v.y*.67+(1.-v.x)*.33),4.);
     c=mix(c,sky,farMist*(.055+.31*close));
     c=mix(c,sky,close*.18*smoothstep(1.2,3.8,z/distanceToEye));
     c*=vec3(1.045,1.012,.98);
     c=c/(1.+.25*max(c-.68,vec3(0.)));
     c=pow(max(c,vec3(0.)),vec3(.4545));
     c=mix(vec3(dot(c,vec3(.21,.72,.07))),c,1.08);
     c=(c-.45)*1.06+.45; c*=1.-.21*dot(v-.5,v-.5);
     c+=vec3(.005,.013,.024)*(1.-c.r);
     gl_FragColor=vec4(c,1.);
   }`});
 screen.add(new T.Mesh(new T.PlaneGeometry(2,2),gradeFilm));

 function size(w,h){frame.setSize(w,h);gradeFilm.uniforms.pixel.value.set(1/w,1/h);renderer.setSize(w,h,false);camera.aspect=w/h;camera.updateProjectionMatrix();}
 const drops=new Float32Array(1500*6);
 for(let i=0;i<drops.length;i+=6){
   const x=rand()*11-5.5,y=rand()*4,z=rand()*11-5.5;
   drops.set([x,y,z,x+.018,y+.09,z],i);
 }
 const rain=new T.LineSegments(new T.BufferGeometry().setAttribute('position',new T.BufferAttribute(drops,3)),
   new T.ShaderMaterial({transparent:true,depthWrite:false,uniforms:{time:uniforms.time,opacity:{value:0}},
   vertexShader:'uniform float time;void main(){vec3 p=position;float offset=mod(float(gl_VertexID),2.)*.09;p.y=mod(p.y-offset-time*3.,4.)+offset;gl_Position=projectionMatrix*modelViewMatrix*vec4(p,1.);}',
   fragmentShader:'uniform float opacity;void main(){gl_FragColor=vec4(.76,.87,1.,.28*opacity);}'}));
 rain.visible=false;world.add(rain);
 const crane=batch(new T.BoxGeometry(),18);
 function weather(x,z,time){
   const state=states.find((s,i)=>s&&towns.get(i)===focusTown);
   const day=Math.floor((window.worldClock?.seconds||0)/86400);
   rain.visible=district.visible&&!!state&&(state.region+day)%5===2;
   rain.material.uniforms.opacity.value=blend;
   if(rain.visible){
     rain.position.set(x,grade(x,z),z);
     sky.intensity*=1-.2*blend;sun.intensity*=1-.5*blend;
   }
   const work=state&&state.region===meMap?.country?.region&&projects?.active.find(p=>p.started!=null&&['Школьный округ','Жилой район','Дорожная сеть','Завод','Оборонный округ','Модернизация'].includes(p.name));
   crane.visible=district.visible&&!!work;
   if(!crane.visible)return;
   const [u,v]=sites[state.region%30],a=u+.224,b=v+.19,y=grade(a,b);
   const fraction=T.MathUtils.clamp(((window.worldClock?.seconds||0)-work.started)/Math.max(1,work.due-work.started),0,1);
   crane.count=0;
   const angle=time*.47;
   place(crane,a,y+.51,b,.04,1.02,.04,0xffae26);
   place(crane,a+.14*Math.cos(angle),y+1,b-.14*Math.sin(angle),.65,.035,.038,0xffbc28,angle);
   const h=.24+.09*Math.sin(time*1.6);
   const px=a+.35*Math.cos(angle),pz=b-.35*Math.sin(angle);
   place(crane,px,y+1-h/2,pz,.008,h,.008,0x423e32);
   place(crane,px,y+1-h,pz,.12,.046,.078,0xc99566,angle);
   for(let i=0;i<=Math.floor(6*fraction);i++)place(crane,a,y+.06+i*.088,b,.105,.05,.106,0xc7b99f);
   crane.instanceMatrix.needsUpdate=crane.instanceColor.needsUpdate=true;
 }

 function view(x,z,dist,angle,tilt,time,night=0,flood=0){
   const elevation=film?0:grade(x,z)*T.MathUtils.smoothstep(38-dist,0,28);
   // Keep the entire near plane above ridges, including the edges of a wide screen.
   if(!film&&dist<42){
     const reach=dist*Math.cos(tilt),dx=Math.sin(angle),dz=Math.cos(angle);
     let pitch=tilt;
     for(let i=1;i<=26;i++){
       const t=i/26,r=t*reach;
       for(const side of [-1,-.5,0,.5,1]){
         const offset=side*(.21+Math.min(1.3,dist*(1-t)*.48*camera.aspect));
         const h=grade(x+dx*r+dz*offset,z+dz*r-dx*offset);
         const clearance=(.22+.84*t)*T.MathUtils.smoothstep(r,.5,1.8);
         const required=Math.atan2(h+clearance-elevation,r);
         pitch=Math.max(pitch,T.MathUtils.lerp(tilt,required,T.MathUtils.smoothstep(t,.12,.58)));
       }
     }
     tilt=T.MathUtils.lerp(pitch,tilt,T.MathUtils.smoothstep(dist,30,42));
   }
   camera.position.set(x+dist*Math.cos(tilt)*Math.sin(angle),elevation+dist*Math.sin(tilt),z+dist*Math.cos(tilt)*Math.cos(angle));
   camera.lookAt(x,elevation,z);camera.updateMatrixWorld();
   uniforms.time.value=time;uniforms.night.value=night;uniforms.water.value=flood;
   blocks.visible=film&&flood<.08;lights.visible=film&&night>.15;
   if(film)for(const pair of groves.values())for(const m of pair)m.visible=flood<.55;
   sun.intensity=2.4*(1-night);world.background.setRGB(.37*(1-night),.55*(1-night),.64*(1-night));
   if(!film){
     cityView(x,z,dist,time);
     const dusk=night*blend;
     uniforms.night.value=dusk;
     sky.intensity=1.8-1.53*dusk;
     sky.color.setHex(0xe4f6ff).lerp(new T.Color(0x739fea),dusk);
     sun.intensity=2.4-2.14*dusk;
     sun.color.setHex(0xffedcd).lerp(new T.Color(0x86b9ff),dusk);
     const evening=Math.pow(Math.sin(Math.PI*dusk),4);
     if(district.visible){
       const lowSun=evening>.28;
       if(sun.userData.low!==lowSun){
         sun.userData.low=lowSun;sun.shadow.needsUpdate=true;
       }
       sun.position.y=lowSun?6.5:10.4;
       sun.color.lerp(new T.Color(0xffad6b),evening);
       sun.intensity+=evening*1.25;
       sky.color.lerp(new T.Color(0xdac6ed),evening*.6);
       shade.material.opacity=.32+.16*evening;
     }
     weather(x,z,time);
     if(district.visible)moveTraffic(time);
     lights.visible=false;
     if(!district.visible)sun.position.set(-80,100,-36),sun.target.position.set(0,0,0);
   }
   if(!film&&!lite)renderer.setRenderTarget(frame);
   renderer.render(world,camera);
   if(!film&&!lite){
     renderer.setRenderTarget(null);
     gradeFilm.uniforms.distanceToEye.value=dist;
     renderer.render(screen,lens);
   }
   return !film&&district.visible;
 }
 return {setCities,sites,world,camera,mesh,uniforms,size,view,zone,height,colors,renderer};
}
