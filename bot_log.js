// रोजचा बॉट लॉग: ॲप हेडलेस ब्राउझरमध्ये चालवून सगळ्या बॉट्सचे आजचे सिग्नल site/data/bot_log.json मध्ये जोडतो.
// वापर: node bot_log.js site [जुना_लॉग.json]
const fs=require('fs'),path=require('path'),http=require('http');
const {chromium}=require('playwright');
const site=path.resolve(process.argv[2]||'site'),prevFile=process.argv[3];
const OUT=path.join(site,'data','bot_log.json');
const MIME={'.html':'text/html','.json':'application/json','.js':'text/javascript','.png':'image/png','.webmanifest':'application/json'};
function load(f){try{const j=JSON.parse(fs.readFileSync(f,'utf8'));return Array.isArray(j.e)?j.e:[]}catch(e){return []}}
(async()=>{
  const srv=http.createServer((q,r)=>{let p=decodeURIComponent(q.url.split('?')[0]);if(p==='/')p='/index.html';const f=path.join(site,p);
    if(!f.startsWith(site)||!fs.existsSync(f)||fs.statSync(f).isDirectory()){r.writeHead(404);return r.end()}
    r.writeHead(200,{'Content-Type':MIME[path.extname(f)]||'application/octet-stream'});fs.createReadStream(f).pipe(r)}).listen(0);
  const port=srv.address().port;
  let prev=prevFile&&fs.existsSync(prevFile)?load(prevFile):load(OUT);
  let fresh=[],day='';
  try{
    const b=await chromium.launch(),p=await b.newPage();
    p.on('pageerror',e=>console.log('page error:',e.message));
    await p.addInitScript(()=>{try{localStorage.clear()}catch(e){}});
    await p.goto(`http://localhost:${port}/index.html`);
    await p.waitForFunction(()=>typeof ensureHist==='function'&&R&&R.status!=='loading',null,{timeout:120000});
    const r=await p.evaluate(async()=>{
      const wait=(f,ms)=>new Promise((res,rej)=>{const t0=Date.now();const i=setInterval(()=>{if(f()){clearInterval(i);res()}else if(Date.now()-t0>ms){clearInterval(i);rej(new Error('timeout'))}},300)});
      ensureHist();await wait(()=>H.status==='ok',120000);
      botRun();await new Promise(r=>setTimeout(r,500));await wait(()=>!BRUN&&S.bots,300000);
      BT=null;botTodayRun();await wait(()=>BT,300000);
      S.botFw=[];S.botFwDay=null;botFwLog();
      return{day:BT.d,e:S.botFw,n:S.bots.res.length};
    });
    fresh=r.e;day=r.day;console.log('आजचे सिग्नल:',fresh.length,'दिवस:',day,'बॉट्स:',r.n);
    await b.close();
  }catch(e){console.log('बॉट लॉग चुकला (जुना लॉग तसाच ठेवला):',e.message)}
  srv.close();
  const seen=new Set(),all=[];
  for(const x of prev.concat(fresh)){const k=x.b+'|'+x.s+'|'+x.d;if(seen.has(k))continue;seen.add(k);all.push(x)}
  all.sort((a,b)=>a.d<b.d?-1:a.d>b.d?1:0);
  const cut=all.slice(-9000);
  fs.mkdirSync(path.dirname(OUT),{recursive:true});
  fs.writeFileSync(OUT,JSON.stringify({v:1,upd:new Date().toISOString(),e:cut}));
  console.log('लॉग लिहिला:',cut.length,'नोंदी');
  process.exit(0);
})();
