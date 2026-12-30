async function winterLink(){
 try{
  const d=await (await fetch('/winter/state')).json();
  document.getElementById('winterLink').hidden=!d.enabled;
 }finally{setTimeout(winterLink,5000)}
}
winterLink();