// "OFF / ON" toggle-switch ads (format from a high-converting competitor ad), with the cartoon face. usage: node toggle.js outdir
const { chromium } = require('/opt/node22/lib/node_modules/playwright');
const fs = require('fs'), path = require('path');
const { cartoon, person } = require('./cartoon.js');
const b64 = f => fs.readFileSync(f).toString('base64');
const F = f => path.join(__dirname, 'fonts', f);
const face = (n, f, fmt, w = 'normal') => `@font-face{font-family:'${n}';src:url(data:font/${fmt};base64,${b64(F(f))});font-weight:${w}}`;
const FONTS = face('Mont', 'Montserrat-latin.woff2', 'woff2', '100 900') + face('Playfair', 'PlayfairDisplay%5Bwght%5D.ttf', 'ttf', '400 900');
const POUCH = 'data:image/png;base64,' + b64(path.join(__dirname, 'pouch.png'));
const NAVY = '#1F2457', GOLD = '#C9A35E', INK = '#211D33';
const CLAIM = 'Vitamin C contributes to normal collagen formation for the normal function of skin and cartilage. Illustration only.';

// one cartoon face (bad or good), with the gradient/pattern defs it needs
const portrait = (id, mood, opt, h) => {
  const full = cartoon({ id, variant: opt.hair ? 'hair' : 'skin' });
  const defs = full.slice(full.indexOf('<defs>'), full.indexOf('</defs>') + 7);
  return `<svg height="${h}" viewBox="40 70 520 620" xmlns="http://www.w3.org/2000/svg">${defs}${person(id, mood, opt)}</svg>`;
};
const toggle = on => on
  ? `<div style="width:250px;height:120px;border-radius:60px;background:${NAVY};position:relative;box-shadow:inset 0 3px 8px rgba(0,0,0,.25)">
      <div style="position:absolute;right:8px;top:8px;width:104px;height:104px;border-radius:50%;background:#fff;box-shadow:0 4px 10px rgba(0,0,0,.25)"></div>
      <img src="${POUCH}" style="position:absolute;right:16px;top:-26px;height:150px;filter:drop-shadow(0 6px 8px rgba(0,0,0,.35))"></div>`
  : `<div style="width:250px;height:120px;border-radius:60px;background:#9C9AA3;position:relative;box-shadow:inset 0 3px 8px rgba(0,0,0,.2)">
      <div style="position:absolute;left:8px;top:8px;width:104px;height:104px;border-radius:50%;background:#fff;box-shadow:0 4px 10px rgba(0,0,0,.2)"></div></div>`;
const card = (top, on, label, bg, svg) => `
  <div class="a" style="left:70px;right:70px;top:${top}px;height:520px;border-radius:36px;overflow:hidden;background:${bg};box-shadow:0 16px 36px rgba(60,40,60,.14)">
    <div style="position:absolute;left:10px;bottom:-30px">${svg}</div>
    <div style="position:absolute;left:520px;right:30px;top:0;bottom:0;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:34px">
      <div style="font-weight:900;font-size:50px;letter-spacing:1px;color:${on ? NAVY : '#5E5A66'};text-align:center;line-height:1.05">${label}</div>${toggle(on)}</div></div>`;

const ad = (k, offLabel, onLabel, opt) => `<!doctype html><html><head><meta charset="utf-8"><style>${FONTS}
*{margin:0;padding:0;box-sizing:border-box} body{width:1080px;height:1350px;overflow:hidden;position:relative;font-family:Mont;
  background:linear-gradient(180deg,#FBF4F1,#F4ECF2)} .a{position:absolute}</style></head><body>
  ${card(80, false, offLabel, 'linear-gradient(135deg,#DCD6CE,#C9C2BA)', portrait(k + 'b', 'bad', opt, 560))}
  ${card(640, true, onLabel, 'linear-gradient(135deg,#FFF6EC,#F6E2D2)', portrait(k + 'g', 'good', opt, 560))}
  <div class="a" style="top:1190px;width:100%;text-align:center;font-family:Playfair;font-weight:600;font-size:52px;letter-spacing:8px;color:${NAVY}">RIZQPURE</div>
  <div class="a" style="top:1262px;width:100%;text-align:center;font-weight:600;font-size:22px;letter-spacing:6px;color:${GOLD}">HALAL COLLAGEN PROTEIN</div>
  <div class="a" style="bottom:14px;width:100%;text-align:center;font-size:13px;color:#9A93A0">*${CLAIM}</div></body></html>`;

const ADS = {
  'glow-off-on': ad('s', 'GLOW<br>OFF', 'GLOW<br>ON', {}),
  'confidence-off-on': ad('c', 'CONFIDENCE<br>OFF', 'CONFIDENCE<br>ON', {}),
  'fuller-hair-off-on': ad('h', 'FULLER HAIR<br>OFF', 'FULLER HAIR<br>ON', { hair: true }),
};
(async () => {
  const out = process.argv[2]; fs.mkdirSync(out, { recursive: true });
  const b = await chromium.launch(); const p = await b.newPage({ viewport: { width: 1080, height: 1350 } });
  for (const [name, html] of Object.entries(ADS)) {
    await p.setContent(html); await p.evaluate(() => document.fonts.ready);
    await p.screenshot({ path: path.join(out, `ad-toggle-${name}-1080x1350.png`) }); console.log(name);
  }
  await b.close();
})();
