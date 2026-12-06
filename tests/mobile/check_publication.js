// Run after a production build: node tests/mobile/check_publication.js
// Optional OLD_CSS points to a pre-edition stylesheet for an exact cache replay.
const {serveSite, chromium} = require('./check_mobile');
const fs=require('node:fs'), path=require('node:path');
const root=path.resolve(process.argv[2] || '_site');
function pages(dir){
  return fs.readdirSync(dir,{withFileTypes:true}).flatMap(f=>{
    const fp=path.join(dir,f.name);
    if(f.isDirectory()) return pages(fp);
    if(!fp.endsWith('.html') || !fs.readFileSync(fp,'utf8').includes('class="page__main"')) return [];
    return ['/'+path.relative(root,fp).split(path.sep).join('/').replace(/(^|\/)index\.html$/,'$1').replace(/\.html$/,'')];
  });
}
const routes=pages(root), failures=[];
let screens=0,checks=0;
const check=(ok,msg)=>{checks++;if(!ok)failures.push(msg);};
const specimen='/feed/prover-markets-against-themselves';
const legacy='.reading{display:grid;grid-template-columns:minmax(0,680px) 224px}.reading__body{max-width:680px}';
async function inspect(page,base,route,w,note=''){
  // Measure what a reader can be shown: wait for `load`, which every stylesheet
  // delays. Without JavaScript no deferred script holds DOMContentLoaded back,
  // so main.css could still be in flight, and reading scrollWidth then lays out
  // the unstyled page, which is never painted (hero image at its natural
  // 1280px: scrollWidth 1328 at any width).
  await page.goto(base+route,{waitUntil:'load'});
  const m=await page.evaluate(async()=>{
    await document.fonts.ready;
    const rect=sel=>{let a=document.querySelector(sel);return a?a.getBoundingClientRect().toJSON():null;};
    return {wide:document.documentElement.scrollWidth,heads:document.querySelectorAll('main h1').length,
      paragraph:rect('#article-text > p'),post:document.body.classList.contains('page--post'),title:rect('h1'),art:rect('.article__hero'),body:rect('#article-text'),
      toc:rect('.edition-reader > .article-contents'),
      css:document.querySelector('link[href*="/assets/css/main.css"]')?.href,
      script:document.querySelector('script[src*="/js/reading.js"]')?.src};
  });
  screens++;
  const label=route+' '+w+'px'+note;
  check(m.wide<=w+1,label+' overflow '+m.wide);
  check(m.heads===1,label+' headings '+m.heads);
  if (!m.post)return;
  const expected=w<960?Math.min(w*.8,730):Math.min(w*.56,760);
  check(m.title && m.title.width>=expected,label+' heading width '+m.title?.width);
  if(m.body)check(m.body.width>=expected,label+' body width '+m.body.width);
  if(m.paragraph)check(m.paragraph.width>=expected,label+' prose width '+m.paragraph.width);
  if(m.toc && m.body && m.toc.bottom>m.body.y && m.toc.y<m.body.bottom)
    check(m.toc.x>=m.body.right && m.toc.width<m.body.width/1.7,label+' contents takes the text column');
  const rev=x=>x && new URL(x).searchParams.get('v');
  check(rev(m.css) && rev(m.css)===rev(m.script),label+' mismatched asset versions');
}
(async()=>{
 const server=await serveSite(root);
 let browser;
 try{
  browser=await chromium.launch(process.env.CHROMIUM_PATH?{executablePath:process.env.CHROMIUM_PATH}:{});
  const base='http://127.0.0.1:'+server.address().port;
  check(routes.includes(specimen),'article missing from route discovery');
  console.log(routes.length+' routes with publication layout');
  await Promise.all([320,768,1440].map(async w=>{
    const page=await browser.newPage({viewport:{width:w,height:900},reducedMotion:'reduce'});
    for (const route of routes) await inspect(page,base,route,w);
    await page.close();
  }));
  for (const js of [true,false]){
    const page=await browser.newPage({javaScriptEnabled:js,reducedMotion:'reduce'});
    for(const w of [390,959,960,1024,1151,1152,1280,1719,2048]){
      await page.setViewportSize({width:w,height:900});await inspect(page,base,specimen,w,js?'':' without JavaScript');
    }
    await page.close();
  }
  const p=await browser.newPage({viewport:{width:1440,height:900}});
  await p.route('**/assets/css/main.css*',route=>route.fulfill({contentType:'text/css',
    body:process.env.OLD_CSS?fs.readFileSync(process.env.OLD_CSS,'utf8'):legacy}));
  await inspect(p,base,specimen,1440);await p.close();
  const q=await browser.newPage({viewport:{width:1440,height:900},colorScheme:'dark',reducedMotion:'reduce'});
  await inspect(q,base,specimen,1440);
  const toc=q.locator('.story-frame > .article-contents');
  const target=toc.locator('a').first();
  await target.focus();
  await q.setViewportSize({width:390,height:844});
  check(await target.isVisible() && await target.evaluate(e=>document.activeElement===e),'retain focused link on resize');
  const fragment=await target.getAttribute('href');
  await target.press('Enter');
  check(await q.evaluate(id=>document.activeElement.id===decodeURIComponent(id.slice(1)),fragment),'contents link focuses the section');
  check(await toc.locator('details').evaluate(e=>!e.open),'phone contents closes on navigation');
  await q.setViewportSize({width:1440,height:900});
  const library=q.locator('.masthead__library'),follow=q.locator('.masthead__follow');
  await library.locator('summary').press('Enter');
  await library.locator('a').first().press('Escape');
  check(await library.evaluate(e=>!e.open && document.activeElement===e.querySelector('summary')),'Escape returns focus');
  await library.locator('summary').click();await follow.locator('summary').click();
  check(await library.evaluate(e=>!e.open) && await follow.evaluate(e=>e.open),'one masthead menu at a time');
  await q.goto(base+'/contact/');
  for(const label of ['Your name','Email for our reply','Message']){
    const field=q.getByLabel(label,{exact:true});
    check(await field.evaluate(e=>e.required && e.labels[0].offsetWidth>20),'visible label for '+label);
  }
  check(await q.locator('.form-box form').evaluate(f=>!f.checkValidity()),'empty form blocked locally');
 }finally{if(browser)await browser.close();server.close();}
 console.log(screens+' page views, '+checks+' checks, '+failures.length+' failures');if(failures.length){console.log(failures.join('\n'));process.exitCode=1}
})().catch(e=>{console.error(e);process.exitCode=2});
