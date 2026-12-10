const {chromium}=require('playwright');const path=require('path');
const caps=[
["I wasn't ready for this sound","Pop the bubble wrap 👇"],
["Don't swipe until you've popped one","Every bubble sounds different 🤯"],
["POV: you found the most satisfying post on TikTok","Tap to pop the wrap 💥"],
["This shouldn't work… but it does","Pop the bubbles, hear the magic ✨"],
["99% can't stop at one pop","Are you the 1%? 👀"],
["Pop one. Just one. I dare you","Unwrapping it the satisfying way 💙"],
["Turn your sound ON 🔊","Let's pop some bubble wrap"],
["The sound your brain has been craving","Pop the wrap on your daily collagen ✨"],
["Wait for the LOUD pop…","Swipe to pick your favourite 👉"],
["Unboxing day, but make it ASMR","Which pop hits different? 💥"]];
const img='data:image/png;base64,'+require('fs').readFileSync(path.join(__dirname,'captions','clean_final.png')).toString('base64');
const css=`*{margin:0}body{width:1080px;height:1166px;position:relative;background:url(${img})}
.c{position:absolute;left:50%;transform:translateX(-50%);color:#fff;font-family:Inter,'Noto Color Emoji',sans-serif;font-weight:800;text-wrap:balance;
text-align:center;line-height:1.12;letter-spacing:-.5px;-webkit-text-stroke:2px rgba(0,0,0,.55);paint-order:stroke fill;
text-shadow:0 0 4px rgba(0,0,0,.9),0 2px 8px rgba(0,0,0,.8),0 0 22px rgba(0,0,0,.45)}
#t{top:140px;width:700px}#b{top:592px;width:720px}`;
(async()=>{const b=await chromium.launch();const p=await b.newPage({viewport:{width:1080,height:1166}});
for(let i=0;i<caps.length;i++){
 await p.setContent(`<html><head><style>${css}</style></head><body><div class=c id=t></div><div class=c id=b></div></body></html>`);
 await p.evaluate(([t,bo])=>{const T=document.getElementById('t'),B=document.getElementById('b');
  T.textContent=t;B.textContent=bo;
  let s=74;T.style.fontSize=s+'px';while(T.offsetHeight>172&&s>40){s-=2;T.style.fontSize=s+'px'}
  B.style.width='auto';B.style.whiteSpace='nowrap';let s2=76;B.style.fontSize=s2+'px';while(B.offsetWidth>740&&s2>40){s2-=2;B.style.fontSize=s2+'px'}
  T.style.top=(212-T.offsetHeight/2)+'px';B.style.top=(632-B.offsetHeight/2)+'px';},caps[i]);
 await p.waitForTimeout(150);
 await p.screenshot({path:path.join(__dirname,'captions',`variation-${String(i+1).padStart(2,'0')}.png`)});}
await b.close()})();
