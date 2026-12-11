// 20 posts, 1080x1350 (4:5). kind: '3d' -> scene3d.html, '2d' -> overlay.html
const LIGHT='radial-gradient(ellipse at 50% 42%, #ffffff 0%, #eef0f5 60%, #dfe3ec 100%)';
const CREAM='radial-gradient(ellipse at 50% 40%, #fdf8ee 0%, #f1e4c6 60%, #dcc28c 100%)';
const NAVY='radial-gradient(ellipse at 50% 40%, #2a3a86 0%, #141c48 65%, #0b1030 100%)';
const ICE='radial-gradient(ellipse at 50% 40%, #ffffff 0%, #e3ecfa 60%, #c9d8f2 100%)';

const rollCam={fov:30,pos:[0.0,3.6,8.6],look:[-0.4,1.0,0.5]};

module.exports=[
 {kind:'3d',top:'No way this<br>actually works',bottom:"Let's pop some<br>bubble wrap",
  cfg:{bg:LIGHT,items:[{type:'roll',color:'royal'}],cam:rollCam}},
 {kind:'2d',top:'Pop one bubble',bottom:'I dare you <span class="e">👀</span>',
  cfg:{bg:CREAM,layers:[{img:'assets/pouch.png',x:290,y:250,w:500,shadow:1},{bubbles:1,x:230,y:205,w:620,h:880,d:104,clip:'polygon(3% 3%,30% 0,60% 2%,97% 1%,99% 40%,97% 75%,99% 98%,60% 100%,25% 98%,1% 99%,2% 60%,0 25%)'}]}},
 {kind:'2d',top:'Sound ON for<br>this one <span class="e">🔊</span>',bottom:'Pop the bubble wrap',
  cfg:{bg:'#ddd',layers:[{img:'assets/wrapped.png',x:-85,y:0,w:1250}]}},
 {kind:'3d',top:"Can't stop popping",bottom:'Try it yourself',
  cfg:{bg:CREAM,items:[{type:'roll',color:'gold'}],cam:rollCam}},
 {kind:'3d',top:'Tap a bubble',bottom:'See what happens <span class="e">👀</span>',
  cfg:{bg:'#1c2b72',items:[{type:'sheet',color:'royal',w:5,h:6,logos:[[0.5,0.5,700,-0.08]],rot:[-0.9,0,0.12],pos:[0,0,0]}],cam:{fov:35,pos:[0,2.2,2.6],look:[0,0,0]}}},
 {kind:'2d',top:'The most<br>satisfying sound',bottom:'Pop pop pop <span class="e">💥</span>',
  cfg:{bg:'#c9a35b',layers:[{img:'assets/lifestyle.jpg',x:-135,y:0,w:1350},{bubbles:1,x:0,y:0,w:1080,h:1350,d:120}]}},
 {kind:'3d',top:"Bet you can't<br>pop just one",bottom:'Go on then',
  cfg:{bg:NAVY,exposure:1.25,items:[{type:'roll',color:'royal'}],cam:rollCam}},
 {kind:'3d',top:'Stressed?',bottom:'Pop some bubbles',
  cfg:{bg:LIGHT,key:1.1,items:[{type:'lying',color:'royal',z:-1.2,logos:[[0.5,0.55,620]]}],cam:{fov:34,pos:[0,4.3,6.4],look:[0,0.45,0.2]}}},
 {kind:'3d',top:'Every bubble<br>sounds different',bottom:'Pick your favourite',
  cfg:{bg:LIGHT,items:[{type:'roll',color:'gold',x:1.25,z:-0.9,flap:false,rotY:-0.35},{type:'roll',color:'royal',x:-0.6,z:0.4,flap:false,rotY:0.25}],cam:{fov:32,pos:[0.2,3.8,9.6],look:[0.3,1.0,0]}}},
 {kind:'2d',top:'This is weirdly<br>satisfying',bottom:'Pop the wrap',
  cfg:{bg:NAVY,layers:[{img:'assets/pouch.png',x:300,y:255,w:480,rot:-6,shadow:1},{bubbles:1,x:250,y:215,w:580,h:840,d:100,rot:-6,clip:'polygon(2% 2%,35% 0,70% 2%,98% 0,100% 50%,98% 99%,60% 97%,30% 100%,0 98%,2% 50%)'}]}},
 {kind:'3d',top:'Need a break?',bottom:'Pop a few bubbles',
  cfg:{bg:CREAM,items:[{type:'sheet',color:'gold',w:5,h:6,logos:[[0.5,0.5,700,0.06]],rot:[-1.0,0,-0.15],pos:[0,0,0]}],cam:{fov:35,pos:[0,2.2,2.6],look:[0,0,0]}}},
 {kind:'3d',top:'POV: you found<br>bubble wrap',bottom:'Pop it <span class="e">💥</span>',
  cfg:{bg:ICE,items:[{type:'roll',color:'clear'}],cam:rollCam}},
 {kind:'2d',top:'Wait for the<br>loud one',bottom:'Keep popping',
  cfg:{bg:'#ddd',layers:[{img:'assets/wrapped.png',x:-365,y:-236,w:1700}]}},
 {kind:'3d',top:'Your daily dose<br>of satisfying',bottom:'Pop the bubbles',
  cfg:{bg:LIGHT,items:[{type:'roll',color:'royal',flap:false,rotY:0}],cam:{fov:30,pos:[0,8.2,5.2],look:[0,1.0,0.1]}}},
 {kind:'2d',top:'Wanna hear something<br>satisfying?',bottom:'Turn your sound up <span class="e">🔊</span>',
  cfg:{bg:'#c9a35b',layers:[{img:'assets/lifestyle.jpg',x:-420,y:-330,w:1950},{bubbles:1,x:0,y:0,w:1080,h:1350,d:150,gap:18}]}},
 {kind:'3d',top:'Pop it before<br>you scroll',bottom:'Just one <span class="e">👀</span>',
  cfg:{bg:LIGHT,items:[{type:'roll',color:'royal'}],cam:{fov:30,pos:[1.25,2.1,3.6],look:[0.0,1.22,0.95]}}},
 {kind:'3d',top:'Bubble wrap<br>therapy',bottom:'Start popping',
  cfg:{bg:'#0b1030',exposure:1.3,key:2.2,items:[{type:'sheet',color:'navy',w:5,h:6,logos:[[0.5,0.5,700,0]],rot:[-0.75,0,0],pos:[0,0,0]}],cam:{fov:35,pos:[0,2.2,2.6],look:[0,0,0]}}},
 {kind:'3d',top:'Found a fresh roll',bottom:"Let's pop it <span class=\"e\">💥</span>",
  cfg:{bg:CREAM,key:1.1,items:[{type:'lying',color:'gold',z:-1.2,rotY:0.25,logos:[[0.5,0.55,620,-0.04]]}],cam:{fov:34,pos:[0.4,4.3,6.4],look:[0,0.45,0.2]}}},
 {kind:'2d',top:"Don't scroll yet",bottom:'Pop a bubble first',
  cfg:{bg:'#1c2b72',layers:[{img:'assets/pouch.png',x:-170,y:-240,w:1420},{bubbles:1,x:0,y:0,w:1080,h:1350,d:170,gap:20}]}},
 {kind:'3d',top:"I can't believe<br>this works",bottom:'Pop and see <span class="e">🤯</span>',
  cfg:{bg:LIGHT,items:[{type:'roll',color:'navy',x:-1.9,z:-1.2,flap:false,rotY:0.5},{type:'roll',color:'gold',x:1.9,z:-1.2,flap:false,rotY:-0.5},{type:'roll',color:'royal',x:0,z:0.5,flap:false}],cam:{fov:40,pos:[0,4.4,11.0],look:[0,0.9,-0.3]}}},
];
