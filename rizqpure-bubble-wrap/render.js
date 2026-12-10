const {chromium}=require('playwright');
(async()=>{const b=await chromium.launch();const p=await b.newPage({viewport:{width:1080,height:1920}});
await p.goto('file://'+__dirname+'/src/slides.html');await p.waitForTimeout(800);
for(const id of ['s1','s2'])await (await p.$('#'+id)).screenshot({path:__dirname+'/'+(id=='s1'?'slide1':'slide2')+'.png'});
await b.close()})();
