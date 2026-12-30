// Winter town for the shared screen. Batch repeated geometry into instanced meshes.
(()=>{
 if(!window.THREE)return;
 const T=THREE,canvas=document.getElementById('village');
 let renderer;
 try{renderer=new T.WebGLRenderer({canvas,alpha:true,antialias:true})}catch{return}
 const scene=new T.Scene(),camera=new T.PerspectiveCamera(42,1,.2,300);
 scene.fog=new T.FogExp2(0x456499,.012);
 scene.add(new T.HemisphereLight(0xbcdcff,0x354664,1.35));
 const moon=new T.DirectionalLight(0xffe6c6,1.3);moon.position.set(-25,40,20);scene.add(moon);
 const box=new T.BoxGeometry(),pine=new T.ConeGeometry(1,1,7),roof=new T.ConeGeometry(1,1,4),ball=new T.SphereGeometry(1,8,6);
 const batches=new Map(),tmp=new T.Object3D();
 function part(g,c,x,y,z,w,h,d,angle=0,lit=false){
  const key=g.id+':'+c+':'+lit;
  if(!batches.has(key))batches.set(key,{g,c,lit,matrices:[]});
  tmp.position.set(x,y,z);tmp.rotation.set(0,angle,0);tmp.scale.set(w,h,d);tmp.updateMatrix();
  batches.get(key).matrices.push(tmp.matrix.clone());
 }
 let seed=2027;const rand=()=>((seed=seed*16807%2147483647)/2147483647);
 part(box,0xb7d3ef,0,-.55,0,180,1,180);
 for(let i=0;i<36;i++){
  const a=i*2.4,r=64+rand()*18,h=10+rand()*29,x=r*Math.cos(a),z=r*Math.sin(a);
  part(pine,0x506691,x,h*.4,z,19,h,18,a);part(pine,0xc0d9fa,x,h*.74,z,6.6,h*.35,6.3,a);
 }
 for(let i=-3;i<=3;i++){
  part(box,0x52667f,i*14,0,0,3,.12,100);part(box,0x52667f,0,.01,i*14,100,.12,3);
 }
 const colors=[0x903d3d,0x294969,0x416365,0xb4784f,0x654d6d];
 for(let i=-3;i<3;i++)for(let j=-3;j<3;j++){
  const x=i*14+7,z=j*14+7,h=3+Math.floor(rand()*3)*1.6;
  part(box,colors[Math.floor(rand()*5)],x,h/2,z,7,h,7);
  part(roof,0x293853,x,h+1.25,z,5.9,2.7,5.9,Math.PI/4);
  part(roof,0xe8f5ff,x,h+1.55,z,5.8,2.7,5.8,Math.PI/4);
  part(box,0x874746,x+2,h+1.3,z,1,3,1);
  part(box,0xeaf4ff,x+2,h+2.85,z,1.15,.22,1.15);
  for(let side of [-1,1])for(let q=-2;q<=2;q+=2)for(let y=1.2;y<h;y+=1.65){
   const c=rand()<.72?0xffcc79:0x203353;
   part(box,c,x+q,y,z+side*3.51,.85,.96,.08,0,true);
   part(box,c,x+side*3.51,y,z+q,.08,.96,.85,0,true);
  }
  for(let n=0;n<3;n++)tree(x+4.6,z-4+n*3,2+rand()*3);
  for(let n=0;n<13;n++)part(ball,n%2?0xff7366:0xffeba2,x-3+n*.5,h-.25,z+3.65,.095,.095,.095,0,true);
 }
 function tree(x,z,h){
  part(box,0x49343c,x,.5,z,.4,1,.4);
  for(let i=0;i<3;i++){
   const r=h*(.29-i*.05),y=h*(.37+i*.22);
   part(pine,0x145355,x,y,z,r,h*.61,r);
   part(pine,0xe0f3ff,x,y+h*.09,z,r*.8,h*.5,r*.8);
  }
 }
 tree(0,0,10);
 for(let i=0;i<115;i++){
  const a=i*.56,h=1.2+i*.075,r=(11-h)*.31;
  part(ball,[0xffd469,0xff5569,0x83ffdc][i%3],Math.cos(a)*r,h,Math.sin(a)*r,.14,.14,.14,0,true);
 }
 part(ball,0xffe990,0,11.1,0,.56,.56,.56,0,true);
 const pole=new T.Mesh(new T.CylinderGeometry(.065,.08,9),new T.MeshBasicMaterial({color:0xffe6ac}));
 pole.position.set(3.5,4.5,1.5);scene.add(pole);
 const flag=new T.Mesh(new T.PlaneGeometry(3,1.8,14,4),new T.MeshBasicMaterial({color:0xefc979,side:T.DoubleSide}));
 flag.position.set(5,7.9,1.5);scene.add(flag);
 const lights=[];
 for(const {g,c,lit,matrices} of batches.values()){
  const m=lit?new T.MeshBasicMaterial({color:c}):new T.MeshLambertMaterial({color:c});
  if(lit&&c!==0x203353)lights.push([m,m.color.clone()]);
  const mesh=new T.InstancedMesh(g,m,matrices.length);matrices.forEach((v,i)=>mesh.setMatrixAt(i,v));scene.add(mesh);
 }
 const cars=[];
 for(let i=0;i<14;i++){
  const car=new T.Group();
  for(const [w,h,d,x,y,z,c] of [[1.1,.55,2,0,.46,0,colors[i%5]],[.93,.44,1,0,.87,-.1,0x243855],[.22,.19,.1,.32,.5,1,0xfff0a8],[.22,.19,.1,-.32,.5,1,0xfff0a8]]){
   const m=new T.Mesh(box,new T.MeshBasicMaterial({color:c}));m.scale.set(w,h,d);m.position.set(x,y,z);car.add(m)
  }
  car.rotation.y=i%2?Math.PI/2:0;scene.add(car);cars.push(car);
 }
 function resize(){renderer.setSize(innerWidth,innerHeight,false);camera.aspect=innerWidth/innerHeight;camera.updateProjectionMatrix()}
 resize();addEventListener('resize',resize);
 let last=0,angle=.6,goal=0,zoom=0,still=false;
 window.townFocus=(index)=>{goal=index*Math.PI/5;zoom=1;still=false;flag.material.color.set([0xefc979,0x78e5d9,0xff959e,0xb8b2ff,0xa3d8ff,0xbde78c][index%6])};
 function frame(ms){
  requestAnimationFrame(frame);
  if(document.hidden||ms-last<50)return;
  const moving=!document.body.classList.contains('quiet');
  if(!moving&&still)return;
  still=!moving;last=ms;
  const spirit=Number(canvas.dataset.spirit||0)/100;
  lights.forEach(([m,c])=>m.color.copy(c).multiplyScalar(.52+spirit*.65));
  if(moving){angle+=.0016+Math.sin(goal-angle)*.02*zoom;zoom*=.991}
  const dist=49-zoom*23;
  camera.position.set(Math.sin(angle)*dist,19-zoom*5,Math.cos(angle)*dist);camera.lookAt(0,7.7,0);
  const positions=flag.geometry.attributes.position;
  for(let i=0;i<positions.count;i++){
   const x=positions.getX(i)+1.5;
   positions.setZ(i,.085*x*Math.sin(x*3-ms*.004))
  }
  positions.needsUpdate=true;flag.position.y=7.95-zoom*4;
  cars.forEach((car,i)=>{const a=(ms*.004+i*13)%86-43,b=(Math.floor(i/2)-3)*14+.8;car.position.set(i%2?a:b,0,i%2?b:a)});
  renderer.render(scene,camera)
 }
 requestAnimationFrame(frame)
})();