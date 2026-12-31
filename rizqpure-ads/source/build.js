// Renders every ad in feed (1080x1350) and story (1080x1920). Run: node build.js
const {chromium}=require('playwright'),fs=require('fs'),path=require('path');
const F=[['Anton','anton',400],['Playfair','playfair-display',700],['PTS','pt-serif',400],['PTS','pt-serif',700],['Mono','space-mono',400],['Mono','space-mono',700],['DM','dm-sans',400],['DM','dm-sans',500],['DM','dm-sans',700]]
 .map(([n,f,w])=>`@font-face{font-family:${n};font-weight:${w};src:url(fonts/${f}-latin-${w}-normal.woff2)}`).join('');
const base=`${F}*{box-sizing:border-box;margin:0;padding:0}body{width:1080px;height:var(--h);position:relative;overflow:hidden;font-family:DM;color:#16213f;-webkit-font-smoothing:antialiased}.a{position:absolute}`;
const noise=(id,f,o,oct=2)=>`<svg class="a" style="inset:0;width:100%;height:100%;opacity:${o};mix-blend-mode:multiply;pointer-events:none"><filter id="${id}"><feTurbulence type="fractalNoise" baseFrequency="${f}" numOctaves="${oct}" seed="4"/><feColorMatrix type="saturate" values="0"/></filter><rect width="100%" height="100%" filter="url(#${id})"/></svg>`;

const news=s=>{const top=s?330:62,k=s?1.02:1;return `<style>
body{background:radial-gradient(circle at 25% 15%,#efe3d1,#d9c7ae 60%,#bfa888)}
.p{left:84px;top:${top}px;width:880px;height:1190px;transform:rotate(-3.5deg) scale(${k});background:#f6f2e9;box-shadow:0 2px 3px #0003,0 30px 60px #3a2a1866,14px 10px 0 -4px #e6dfd0,18px 14px 10px #0002;padding:26px 38px;font-family:PTS;color:#181818}
.m{background:#16213f;color:#fff;font:700 82px/1 Playfair;padding:14px 26px 24px;text-align:center}
.d{display:flex;justify-content:space-between;font-size:19px;padding:9px 2px;border-bottom:3px solid #181818}
h1{font:400 123px/1.1 Anton;white-space:nowrap;margin:22px 0 16px;text-transform:uppercase}
.s{font:700 31px/1.25 PTS;margin-bottom:18px}
.c{display:grid;grid-template-columns:500px 1fr;gap:26px}
.ph{height:496px;background:url(assets/hero.jpg) 50% 28%/590px}
.t{font-size:25px;line-height:1.33}.t b{display:block;font:400 34px/1.15 Anton;margin-bottom:10px}
</style>${noise('l','.9 .04',.16)}
<div class="a" style="inset:0;background:linear-gradient(115deg,transparent 30%,#fff5 31% 42%,transparent 43% 50%,#fff4 51% 60%,transparent 61%);filter:blur(16px)"></div>
<div class="a p"><div class="d" style="border:0;padding-top:0"><span>ADVERTISEMENT</span><span>rizqpure.com</span></div>
<div class="m">The Morning Scoop</div><div class="d"><span>Kitchen table edition</span><span>One scoop daily</span></div>
<h1>Tea still tastes<br>exactly like tea</h1>
<div class="s">Halal collagen stirred into the morning brew. Nobody at the table notices.</div>
<div class="c"><div class="ph"></div><div class="t"><b>Tasteless. Odourless. Halal.</b><p>RizqPure is halal bovine collagen with no flavour and no smell to give it away.</p><p style="margin-top:12px">Stir one 10g scoop into tea, coffee or oats. It dissolves hot or cold.</p><p style="margin-top:12px">Every pouch also helps provide meals for families in need.</p></div></div>
<div class="a" style="inset:0;background:linear-gradient(180deg,transparent 49%,#00000014 49.9%,#fff3 50.2%,transparent 52%),linear-gradient(90deg,#0001,transparent 12% 88%,#0002)"></div>${noise('n','.75',.13)}</div>
<svg class="a" style="right:-95px;top:${top+(s?1090:1050)}px;width:350px;height:350px;overflow:visible;transform:rotate(-40deg)" viewBox="0 0 400 400"><defs><radialGradient id="t" cx=".4" cy=".35"><stop offset="0" stop-color="#d49a5e"/><stop offset=".75" stop-color="#b97b42"/><stop offset="1" stop-color="#8b5528"/></radialGradient><linearGradient id="r" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#34487a"/><stop offset="1" stop-color="#0f1830"/></linearGradient><filter id="b"><feGaussianBlur stdDeviation="16"/></filter><filter id="b2"><feGaussianBlur stdDeviation="5"/></filter></defs>
<ellipse cx="215" cy="222" rx="172" ry="168" fill="#2a1a0a88" filter="url(#b)"/><path d="M75 105 L18 48" stroke="url(#r)" stroke-width="42" stroke-linecap="round"/><circle cx="200" cy="200" r="160" fill="url(#r)"/><circle cx="200" cy="200" r="145" fill="#f4efe6"/><circle cx="203" cy="204" r="134" fill="url(#t)"/><path d="M95 180a112 112 0 0 1 75-84" stroke="#fff" stroke-opacity=".5" stroke-width="13" fill="none" stroke-linecap="round" filter="url(#b2)"/><circle cx="200" cy="200" r="152" fill="none" stroke="#fff3" stroke-width="3"/></svg>`};

const ic={halal:'<circle cx="28" cy="25" r="16"/><path d="M40 37l13 13M22 21c1-7 12-7 12 0 0 5-6 5-6 9M28 34v.5"/>',
clump:'<path d="M12 18h30l-4 34H16zM42 25h8v14h-9"/><circle cx="22" cy="28" r="4"/><circle cx="31" cy="33" r="5"/><circle cx="24" cy="41" r="4"/>',
taste:'<circle cx="30" cy="30" r="22"/><path d="M20 24l5 3M40 24l-5 3M19 40c4-5 7 2 11-2s7 3 11-1"/>',
filler:'<path d="M16 8h22l8 8v36H16zM23 22h16M23 30h16M23 38h16M23 46h9"/>',
time:'<circle cx="30" cy="30" r="22"/><path d="M30 16v15l10 6"/>'};
const prob=s=>{const t=s?270:0,h=s?1300:1350;const rows=[['Never sure if<br>it’s halal.','halal'],['Clumps in<br>your drink.','clump'],['A strange<br>aftertaste.','taste'],['Fillers you didn’t<br>ask for.','filler'],['Another fiddly<br>routine.','time']];return `<style>
body{background:linear-gradient(100deg,#d9c6ac,#cdb797 55%,#c1a883)}
h2{font:700 50px/1 DM;letter-spacing:-1.5px}
.r{height:212px;display:flex;align-items:center;justify-content:space-between;font:500 34px/1.22 DM;border-bottom:2px solid #16213f55}.r:last-child{border:0}
.r svg{width:74px;height:74px;fill:none;stroke:#16213f;stroke-width:2.6;stroke-linecap:round;stroke-linejoin:round;flex:none}
</style><div class="a" style="inset:-10%;background:repeating-linear-gradient(97deg,transparent 0 120px,#fff3 170px 230px,transparent 290px 380px);filter:blur(22px)"></div>${noise('n','.8',.1)}
<div class="a" style="left:66px;top:${t+92}px;width:440px"><h2>Your problems:</h2><div style="margin-top:34px">${rows.map(([a,b])=>`<div class="r"><span>${a}</span><svg viewBox="0 0 60 60">${ic[b]}</svg></div>`).join('')}</div></div>
<div class="a" style="left:542px;top:${t+88}px;width:2px;height:${h-176}px;background:#16213f88"></div>
<div class="a" style="left:590px;top:${t+92}px"><h2>Our solution:</h2></div>
<div class="a" style="left:602px;top:${t+990}px;width:420px;height:60px;border-radius:50%;background:#3b270f;opacity:.55;filter:blur(20px)"></div>
<div class="a" style="left:585px;top:${t+300}px;width:462px;height:716px;overflow:hidden;transform:scale(.95)"><img src="assets/pouch.png" style="position:absolute;width:811px;left:-179px;top:-203px"></div>
<div class="a" style="left:590px;top:${t+1086}px;width:440px;font:500 32px/1.35 DM">Halal collagen. No taste, no clumps, one scoop a day.<div style="font-weight:700;margin-top:14px">rizqpure.com</div></div>`};

const skin=s=>{const sc=1080/380,ox=48,oy=s?500:598;const L=[['You check the sweets.',184,66,11],['You check the marshmallows.',150,112,16],['You check the stock cubes.',146,169,14],['Now check your collagen.',146,238,6]];
return `<style>body{background:#1b1410}.f{color:#fff;font:500 40px/1 DM;letter-spacing:-.6px;white-space:nowrap;transform-origin:0 50%;text-shadow:0 1px 5px #4a200a99}</style>
<img class="a" src="assets/hero.jpg" style="width:${1254*sc}px;left:${-ox*sc}px;top:${-oy*sc}px;filter:brightness(.8) contrast(1.1) saturate(1.08)">
<div class="a" style="inset:0;background:linear-gradient(180deg,#1b120a55,transparent 22% 52%,#120c08e8 88%)"></div>
${L.map(([t,x,y,r],i)=>`<div class="a f" style="left:${(x-ox)*sc}px;top:${(600+y-oy)*sc-20}px;transform:rotate(${r}deg);${i==3?'font-weight:700':''}">${t}</div>`).join('')}
${noise('g','.85',.16)}
<div class="a" style="left:70px;right:70px;bottom:${s?370:66}px;display:flex;justify-content:space-between;align-items:flex-end;color:#fff"><img src="assets/logo-white.png" style="width:290px"><div style="text-align:right;font:500 33px/1.35 DM">100% halal bovine collagen<br><b>rizqpure.com</b></div></div>`};

const rec=s=>{const t=s?275:112;const row=(a,b,c='')=>`<div class="l ${c}"><span>${a}</span><i></i><span>${b}</span></div>`;
let x=0,bars='';let seed=7;while(x<440){seed=(seed*73+41)%997;const w=2+seed%4*2,g=3+seed%3*2;bars+=`<rect x="${x}" width="${w}" height="70"/>`;x+=w+g}
let z='0 0,100% 0,100% 99%';for(let i=40;i>=0;i--)z+=`,${i*2.5}% ${i%2?100:98.9}%`;
return `<style>body{background:linear-gradient(140deg,#24375f,#16213f 70%)}
.w{left:170px;top:${t}px;width:740px;transform-origin:50% 0;transform:rotate(1.2deg) scale(${s?1.14:1});filter:drop-shadow(0 26px 34px #0009)}
.p{position:relative;background:#fbfaf6;clip-path:polygon(${z});padding:40px 52px 62px;font:400 25px/1.4 Mono;color:#1c1c1c;text-transform:uppercase}
.l{display:flex;align-items:baseline}.l i{flex:1;border-bottom:3px dotted #1c1c1c88;margin:0 8px}.l+.l{margin-top:8px}
hr{border:0;border-top:3px dashed #1c1c1c88;margin:21px 0}.b{font-weight:700}
</style>${noise('n','.8',.2)}<div class="a w"><div class="p"><div style="text-align:center"><img src="assets/logo-dark.jpg" style="width:275px;mix-blend-mode:multiply"></div>
<div style="display:flex;justify-content:space-between;font-size:21px;margin-top:8px"><span>rizqpure.com</span><span>3 month supply</span></div>
<div style="text-align:center;font:700 34px/1.25 Mono;margin:20px 0 22px">Your morning,<br>sorted</div>
<div style="display:flex;gap:20px;align-items:center"><div style="position:relative;width:88px;height:136px;overflow:hidden;flex:none"><img src="assets/pouch.png" style="position:absolute;width:154px;left:-34px;top:-38px"></div><div style="flex:1">Halal collagen 300g${row('3 x £20.00','£60.00')}<div style="margin-top:8px"></div>${row('Bundle saving','-£15.00','b')}</div></div>
<hr>${row('Artificial fillers','none')}${row('Aftertaste','none')}${row('Helping feed families','included')}${row('UK delivery','free')}
<hr><div class="l b" style="font-size:45px;line-height:1.2"><span>Total</span><i style="border:0"></i><span>£45.00</span></div>${row('90 servings','50p each')}
<div style="text-align:center;font:700 29px/1.3 Mono;margin:26px 0 18px">Shop the 3-pack<br>rizqpure.com</div>
<svg viewBox="0 0 440 70" style="display:block;margin:auto;width:440px;height:70px" fill="#1c1c1c">${bars}</svg>
<svg class="a" style="inset:0;width:100%;height:100%;mix-blend-mode:multiply;opacity:.5"><filter id="cr" x="0" y="0" width="100%" height="100%"><feTurbulence type="fractalNoise" baseFrequency=".0045 .006" numOctaves="4" seed="11"/><feDiffuseLighting surfaceScale="26" lighting-color="#fff"><feDistantLight azimuth="50" elevation="58"/></feDiffuseLighting></filter><rect width="100%" height="100%" filter="url(#cr)"/></svg></div>
<svg class="a" style="left:46px;top:-34px;width:70px;height:170px;transform:rotate(9deg)" viewBox="0 0 70 170" fill="none" stroke="#d2a94f" stroke-width="6" stroke-linecap="round"><path d="M20 50v78a15 15 0 0 0 30 0V30a22 22 0 0 0-44 0v104a29 29 0 0 0 58 0V52"/></svg></div>`};

const ads={'1-news-headline':news,'2-problem-solution':prob,'3-text-on-skin':skin,'4-the-receipt':rec};
(async()=>{const b=await chromium.launch();await Promise.all(Object.entries(ads).flatMap(([n,f])=>[0,1].map(async s=>{const h=s?1920:1350;const file=path.join(__dirname,`.${n}-${s}.html`);
fs.writeFileSync(file,`<!doctype html><meta charset="utf-8"><style>${base}</style><body style="--h:${h}px">${f(s)}</body>`);
const p=await b.newPage({viewport:{width:1080,height:h}});await p.goto('file://'+file);await p.evaluate(()=>document.fonts.ready);
await p.screenshot({path:path.join(__dirname,'..',`${n}-${s?'story-1080x1920':'feed-1080x1350'}.png`)});fs.unlinkSync(file)})));await b.close()})();
