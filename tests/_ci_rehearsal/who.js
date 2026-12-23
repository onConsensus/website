const pw=require('playwright');const [,,E,label]=process.argv;
(async()=>{const b=await pw[E].launch();const p=await b.newPage();
const look=()=>p.evaluate(()=>{const W=document.documentElement.clientWidth,s=document.documentElement.scrollWidth;
  const o=[...document.querySelectorAll('body *')].filter(e=>{const q=e.getBoundingClientRect();return q.width&&q.right>W+1}).slice(0,6).map(e=>e.tagName+'.'+(e.className.baseVal??e.className)+' '+Math.round(e.getBoundingClientRect().left)+'-'+Math.round(e.getBoundingClientRect().right));return{W,s,o}});
for(const u of['/','/verify/','/glossary/','/feed/what-a-quorum-certificate-proves.html'])for(const [from,to] of[[768,1024],[430,1024],[810,1080],[834,1194],[1440,1024]]){
 await p.setViewportSize({width:from,height:900});await p.goto('http://127.0.0.1:4611'+u,{waitUntil:'load',timeout:15000}).catch(()=>console.log('RESULT load',u));await p.evaluate(()=>document.fonts.ready);
 await p.setViewportSize({width:to,height:800});const out=[];
 for(const t of[0,50,300,1500]){await p.waitForTimeout(t);const r=await look();out.push([t,r.s-r.W,r.s>r.W+1?r.o:''])}
 if(out.some(x=>x[1]>1))console.log('RESULT',label,E,u,from,to,JSON.stringify(out));}
 console.log('RESULT done',label,E);await b.close()})();
