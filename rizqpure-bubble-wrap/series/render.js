// Usage: node render.js [comma-separated post numbers]   (renders all 20 by default)
const {chromium}=require('playwright');const http=require('http');const fs=require('fs');const path=require('path');
const posts=require('./series.js');
const types={'.html':'text/html','.js':'text/javascript','.css':'text/css','.png':'image/png','.jpg':'image/jpeg'};
const srv=http.createServer((q,r)=>{const f=path.join(__dirname,decodeURIComponent(q.url.split('?')[0]));
 fs.readFile(f,(e,d)=>{if(e){r.writeHead(404);return r.end()}r.writeHead(200,{'Content-Type':types[path.extname(f)]||'application/octet-stream'});r.end(d)})}).listen(8766);
const only=process.argv[2]?process.argv[2].split(',').map(Number):null;
fs.mkdirSync(path.join(__dirname,'out'),{recursive:true});
(async()=>{
 const b=await chromium.launch({args:['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader']});
 for(let i=0;i<posts.length;i++){const n=i+1;if(only&&!only.includes(n))continue;
  const P=posts[i];
  const caps=`<div class="cap" style="top:${P.topY??55}px">${P.top}</div><div class="cap" style="bottom:${P.botY??60}px">${P.bottom}</div>`;
  const cfg=Object.assign({},P.cfg,{caps});
  const p=await b.newPage({viewport:{width:1080,height:1350}});
  p.on('pageerror',e=>console.log(n,'err:',e.message));
  await p.addInitScript(c=>{window.CFG=c},cfg);
  await p.goto(`http://localhost:8766/${P.kind==='3d'?'scene3d':'overlay'}.html`);
  await p.waitForFunction('window.DONE',{timeout:300000});await p.waitForTimeout(300);
  await p.screenshot({path:path.join(__dirname,'out',`post-${String(n).padStart(2,'0')}.png`)});
  await p.close();console.log('done',n);
 }
 await b.close();srv.close();
})();
