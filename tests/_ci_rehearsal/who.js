const pw=require('playwright');const [,,E,label]=process.argv;
(async()=>{const b=await pw[E].launch();const p=await b.newPage();
for(const u of['/','/verify/','/about/','/glossary/'])for(const w of[960,980,1000,1024,1040,1060,1080,1100,1152,1180,1194,1280]){
 await p.setViewportSize({width:w,height:800});try{await p.goto('http://127.0.0.1:4611'+u,{waitUntil:'load',timeout:15000})}catch(e){console.log('RESULT load',u)}
 await p.evaluate(()=>document.fonts.ready);
 const r=await p.evaluate(()=>{const W=document.documentElement.clientWidth,s=document.documentElement.scrollWidth;if(s<=W+1)return null;
  const o=[...document.querySelectorAll('body *')].filter(e=>{const q=e.getBoundingClientRect();return q.width&&q.right>W+1}).slice(0,8).map(e=>e.tagName+'.'+(e.className.baseVal??e.className)+' '+Math.round(e.getBoundingClientRect().left)+'-'+Math.round(e.getBoundingClientRect().right));return{s,o}});
 if(r)console.log('RESULT',label,E,u,w,JSON.stringify(r));}
 await p.setViewportSize({width:1024,height:800});await p.goto('http://127.0.0.1:4611/',{waitUntil:'load'});await p.evaluate(()=>document.fonts.ready);
 console.log('RESULT head',label,E,JSON.stringify(await p.evaluate(()=>[...document.querySelectorAll('header *')].map(e=>{const q=e.getBoundingClientRect();return[e.tagName+'.'+(e.className.baseVal??e.className),Math.round(q.left),Math.round(q.right)]}).filter(x=>x[2]>x[1]).slice(0,40))));
 console.log('RESULT done',label,E);await b.close()})();
