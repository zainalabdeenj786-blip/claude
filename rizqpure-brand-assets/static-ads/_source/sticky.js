// "Products on a bedsheet + sticky notes" format, for the 3-pack + free guide. usage: node sticky.js outdir
const { chromium } = require('/opt/node22/lib/node_modules/playwright');
const fs = require('fs'), path = require('path');
const b64 = f => fs.readFileSync(f).toString('base64');
const F = f => path.join(__dirname, 'fonts', f);
const face = (n, f, fmt, w = 'normal') => `@font-face{font-family:'${n}';src:url(data:font/${fmt};base64,${b64(F(f))});font-weight:${w}}`;
const FONTS = face('Mont', 'Montserrat-latin.woff2', 'woff2', '100 900') + face('Playfair', 'PlayfairDisplay%5Bwght%5D.ttf', 'ttf', '400 900') +
  face('Hand', 'ArchitectsDaughter-Regular.ttf', 'ttf') + face('Marker', 'PermanentMarker-Regular.ttf', 'ttf');
const POUCH = 'data:image/png;base64,' + b64(path.join(__dirname, 'pouch.png'));
const LOGO = 'data:image/png;base64,' + b64(path.join(__dirname, '..', '..', 'png-transparent', 'logo-color-on-dark-transparent.png'));
const NAVY = '#1A1F52', GOLD = '#C9A35E', RED = '#C8282B', NOTE = '#FBF1A9';
const CLAIM = 'Vitamin C contributes to normal collagen formation for the normal function of skin and cartilage.';

// rumpled white bedsheet: turbulence lit from the top-left
const sheet = `<svg class="a" style="left:0;top:0" width="1080" height="1350"><defs><filter id="sh" x="0" y="0" width="100%" height="100%">
  <feTurbulence type="fractalNoise" baseFrequency="0.0035 0.006" numOctaves="3" seed="7"/>
  <feDiffuseLighting surfaceScale="38" lighting-color="#fff" diffuseConstant="1.05"><feDistantLight azimuth="235" elevation="58"/></feDiffuseLighting>
  <feColorMatrix type="matrix" values=".26 0 0 0 .72  0 .26 0 0 .72  0 0 .25 0 .72  0 0 0 0 1"/></filter></defs>
  <rect width="1080" height="1350" filter="url(#sh)"/></svg>`;

const S = 'fill="none" stroke="#1B1B1B" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"';
const icons = {
  skin: `<svg width="150" height="120" viewBox="0 0 150 120" ${S}><path d="M50 20c-18 0-30 16-30 36s12 40 30 40 30-20 30-40-12-36-30-36z"/><path d="M22 46c10-4 22-14 28-24 6 10 18 20 28 24"/>
    <path d="M38 62q4-4 8 0M54 62q4-4 8 0M42 80q8 6 16 0"/><path d="M108 30l4 10 10 4-10 4-4 10-4-10-10-4 10-4zM126 70l3 6 6 3-6 3-3 6-3-6-6-3 6-3z"/></svg>`,
  hair: `<svg width="150" height="120" viewBox="0 0 150 120" ${S}><path d="M75 26c-26 0-40 20-40 46 0 18 4 34 10 44M75 26c26 0 40 20 40 46 0 18-4 34-10 44"/>
    <path d="M75 26c-6 20-20 30-36 34M75 26c6 20 20 30 36 34"/><path d="M60 34c-6 24-8 50-4 80M90 34c6 24 8 50 4 80M75 30v86"/><path d="M128 20l3 7 7 3-7 3-3 7-3-7-7-3 7-3z"/></svg>`,
  joints: `<svg width="150" height="120" viewBox="0 0 150 120" ${S}><path d="M30 14c8 18 22 36 36 50"/><path d="M50 10c8 16 18 30 30 42"/>
    <path d="M66 64c-6 14-14 30-20 46"/><path d="M80 52c0 18-6 38-12 58"/><circle cx="73" cy="58" r="11"/>
    <path d="M96 46l12-6M100 62h14M96 76l12 6"/></svg>`,
  guide: `<svg width="150" height="120" viewBox="0 0 150 120" ${S}><path d="M75 30c-14-8-34-10-52-6v74c18-4 38-2 52 6 14-8 34-10 52-6V24c-18-4-38-2-52 6z"/><path d="M75 30v74"/>
    <path d="M36 44h26M36 58h26M36 72h20M88 44h26M88 58h26M88 72h20"/></svg>`,
};
const note = (x, y, rot, iconKey, text) => `<div class="a" style="left:${x}px;top:${y}px;width:215px;height:215px;background:${NOTE};transform:rotate(${rot}deg);
  box-shadow:0 10px 14px -6px rgba(0,0,0,.28),0 2px 3px rgba(0,0,0,.08);display:flex;flex-direction:column;align-items:center;padding-top:14px">
  ${icons[iconKey]}<div style="font-family:Hand;font-size:25px;line-height:1.05;text-align:center;color:#1B1B1B;margin-top:4px;padding:0 10px">${text}</div></div>`;
const pouch = x => `<img class="a" src="${POUCH}" style="left:${x}px;top:120px;height:390px;filter:drop-shadow(10px 22px 18px rgba(60,50,40,.28)) drop-shadow(2px 4px 4px rgba(60,50,40,.2))">`;
const guide = `<div class="a" style="left:858px;top:200px;width:200px;height:300px;transform:rotate(4deg);border-radius:6px;background:linear-gradient(160deg,#252A66,${NAVY});
  box-shadow:12px 22px 22px rgba(60,50,40,.3),inset 6px 0 0 rgba(255,255,255,.08);padding:26px 18px;text-align:center;color:#fff">
  <img src="${LOGO}" style="width:140px;margin-top:4px">
  <div style="width:60px;height:2px;background:${GOLD};margin:12px auto"></div>
  <div style="font-family:Mont;font-weight:700;font-size:14px;letter-spacing:3px;color:${GOLD}">HALAL COLLAGEN</div>
  <div style="font-family:Playfair;font-weight:700;font-size:34px;line-height:1.05;margin-top:8px">Maximise<br>Guide</div>
  <div style="font-family:Mont;font-size:12px;margin-top:10px;opacity:.8;line-height:1.35">Get the most from<br>every scoop</div></div>`;

const html = `<!doctype html><html><head><meta charset="utf-8"><style>${FONTS}
*{margin:0;padding:0;box-sizing:border-box} body{width:1080px;height:1350px;overflow:hidden;position:relative;background:#EDEDEB} .a{position:absolute}</style></head><body>
  ${sheet}
  ${pouch(28)}${pouch(300)}${pouch(572)}
  ${guide}
  ${note(30, 590, -1.5, 'skin', 'Supports a<br>glowy complexion')}
  ${note(300, 596, 1.2, 'hair', 'Thicker, fuller-<br>looking hair')}
  ${note(572, 588, -.8, 'joints', 'Joints that keep<br>up with prayer*')}
  ${note(845, 594, 1.8, 'guide', 'FREE guide:<br>max your results')}
  <div class="a" style="left:200px;top:880px;width:680px;height:330px;background:${NOTE};transform:rotate(-1deg);
    box-shadow:0 14px 18px -8px rgba(0,0,0,.3),0 2px 3px rgba(0,0,0,.08);text-align:center;padding-top:30px">
    <div style="font-family:Marker;font-size:52px;color:${RED};line-height:1">3 MONTH BUNDLE</div>
    <div style="font-family:Marker;font-size:150px;white-space:nowrap;color:${RED};line-height:1.15;margin-top:4px">25% OFF</div>
    <div style="font-family:Marker;font-size:46px;color:#1B1B1B;line-height:1.1;margin-top:4px">+ FREE Maximise Guide</div></div>
  <div class="a" style="bottom:14px;width:100%;text-align:center;font-family:Mont;font-size:13px;color:#8C8A86">*${CLAIM}</div>
</body></html>`;

(async () => {
  const out = process.argv[2]; fs.mkdirSync(out, { recursive: true });
  const b = await chromium.launch(); const p = await b.newPage({ viewport: { width: 1080, height: 1350 } });
  await p.setContent(html); await p.evaluate(() => document.fonts.ready);
  await p.screenshot({ path: path.join(out, 'ad-3pack-sticky-notes-25-off-guide-1080x1350.png') }); await b.close();
})();
