const {chromium}=require('playwright');const http=require('http');const fs=require('fs');const path=require('path');
const types={'.html':'text/html','.js':'text/javascript','.png':'image/png'};
const srv=http.createServer((q,r)=>{const f=path.join(__dirname,decodeURIComponent(q.url.split('?')[0]));
 fs.readFile(f,(e,d)=>{if(e){r.writeHead(404);return r.end()}r.writeHead(200,{'Content-Type':types[path.extname(f)]||'application/octet-stream'});r.end(d)})}).listen(8765);
(async()=>{const b=await chromium.launch({args:['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader']});
const p=await b.newPage({viewport:{width:1080,height:1920}});p.on('console',m=>console.log('console:',m.text()));p.on('pageerror',e=>console.log('err:',e.message));
const jobs=(process.argv[2]||'roll,close').split(',');
for(const j of jobs){const [mode,caps]=j.split(':');
 await p.goto(`http://localhost:8765/roll.html?mode=${mode}&caps=${caps||1}`);await p.waitForFunction('window.DONE',{timeout:300000});await p.waitForTimeout(300);
 await p.screenshot({path:path.join(__dirname,`${mode==='roll'?'slide1-roll':'slide2-closeup'}${caps==='0'?'-nocap':''}.png`)});console.log('done',j);}
await b.close();srv.close();})();
