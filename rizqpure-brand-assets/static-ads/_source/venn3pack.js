// "What your body needs daily" circles ad, 3-pack version with the real pouch photo. usage: node venn3pack.js outdir
const { chromium } = require('/opt/node22/lib/node_modules/playwright');
const fs = require('fs'), path = require('path');
const b64 = f => fs.readFileSync(f).toString('base64');
const F = f => path.join(__dirname, 'fonts', f);
const face = (n, f, w = 'normal') => `@font-face{font-family:'${n}';src:url(data:font/ttf;base64,${b64(F(f))});font-weight:${w}}`;
const FONTS = face('DM Sans', 'DMSans%5Bopsz,wght%5D.ttf', '100 1000') + face('Mono', 'SpaceMono-Bold.ttf', 700);
const POUCH = 'data:image/png;base64,' + b64(path.join(__dirname, '..', '..', 'photo-cutouts', 'photo-pouch-front-real.png'));
const C = '#1F2457';
const CLAIM = 'Vitamin C contributes to normal collagen formation for the normal function of skin and cartilage.';

// five overlapping circles round the 3-pack; each label sits in the outer part of its circle
const LABELS = [
  [-90, 'HALAL YOU<br>CAN TRUST'],
  [-18, 'JOINTS FOR<br>PRAYER*'],
  [54, 'SCIENTIFICALLY<br>PROVEN TO<br>SUPPORT MORE<br>YOUTHFUL,<br>GLOWING SKIN*'],
  [126, 'SUPPORTS<br>THICKER, FULLER<br>HAIR'],
  [198, 'ONE SCOOP,<br>NOT TEN PILLS'],
];
const R = 232, OFF = 196, CX = 540, CY = 735;
const pouch = (x, y, h, z) => `<img class="a" src="${POUCH}" style="left:${x}px;top:${y}px;height:${h}px;z-index:${z};
  filter:drop-shadow(0 ${h * .04}px ${h * .05}px rgba(30,25,20,.35))">`;
const W = h => h * 389 / 638;

const html = `<!doctype html><html><head><meta charset="utf-8"><style>${FONTS}
*{margin:0;padding:0;box-sizing:border-box} body{width:1080px;height:1350px;overflow:hidden;position:relative;font-family:'DM Sans';background:#F3E6A8;color:${C}}
.a{position:absolute} .m{font-family:Mono;line-height:1.25}</style></head><body>
  <div class="a m" style="top:62px;width:100%;text-align:center;font-size:66px;line-height:1.05">WHAT YOUR BODY<br>NEEDS DAILY</div>
  <div class="a m" style="top:226px;width:100%;text-align:center;font-size:26px">[ NOURISH, EVERY DAY ]</div>
  ${LABELS.map(([deg]) => { const a = deg * Math.PI / 180, x = CX + OFF * Math.cos(a), y = CY + OFF * Math.sin(a);
    return `<div class="a" style="left:${x - R}px;top:${y - R}px;width:${2 * R}px;height:${2 * R}px;border:2.5px solid ${C};border-radius:50%"></div>`; }).join('')}
  ${LABELS.map(([deg, t]) => { const a = deg * Math.PI / 180, d = OFF + R - 100, x = CX + d * Math.cos(a), y = CY + d * Math.sin(a);
    return `<div class="a m" style="left:${x - 100}px;top:${y}px;width:200px;transform:translateY(-50%);text-align:center;font-size:18px">${t}</div>`; }).join('')}
  ${pouch(CX - W(300) / 2 - 118, CY - 150, 300, 1)}${pouch(CX - W(300) / 2 + 118, CY - 150, 300, 1)}${pouch(CX - W(340) / 2, CY - 185, 340, 2)}
  <div class="a m" style="left:60px;bottom:96px;font-size:20px">HALAL COLLAGEN<br>PEPTIDES<br>+ VITAMIN C</div>
  <div class="a m" style="left:0;right:0;bottom:118px;text-align:center;font-size:20px">NOURISHMENT,<br>MADE SIMPLE.</div>
  <div class="a m" style="right:60px;bottom:96px;text-align:right;font-size:20px">THE<br>3 MONTH<br>BUNDLE</div>
  <div class="a" style="left:60px;right:60px;bottom:34px;text-align:center;font-size:17px;opacity:.75">*${CLAIM}</div>
</body></html>`;

(async () => {
  const out = process.argv[2]; fs.mkdirSync(out, { recursive: true });
  const b = await chromium.launch(); const p = await b.newPage({ viewport: { width: 1080, height: 1350 } });
  await p.setContent(html); await p.evaluate(() => document.fonts.ready);
  await p.screenshot({ path: path.join(out, 'ad-3pack-what-your-body-needs-daily-1080x1350.png') }); await b.close();
})();
