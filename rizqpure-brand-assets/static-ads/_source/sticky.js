// "Products on a bed + sticky notes" format, for the 3-pack + free guide. usage: BED_BG=bed.jpg node sticky.js outdir
const { chromium } = require('/opt/node22/lib/node_modules/playwright');
const fs = require('fs'), path = require('path');
const b64 = f => fs.readFileSync(f).toString('base64');
const F = f => path.join(__dirname, 'fonts', f);
const face = (n, f, fmt, w = 'normal') => `@font-face{font-family:'${n}';src:url(data:font/${fmt};base64,${b64(F(f))});font-weight:${w}}`;
const FONTS = face('Mont', 'Montserrat-latin.woff2', 'woff2', '100 900') + face('Playfair', 'PlayfairDisplay%5Bwght%5D.ttf', 'ttf', '400 900') +
  face('Hand', 'ArchitectsDaughter-Regular.ttf', 'ttf') + face('Marker', 'PermanentMarker-Regular.ttf', 'ttf');
// real product photo cutout (the earlier rendered pouch looked fake on a real photo)
const POUCH = 'data:image/png;base64,' + b64(path.join(__dirname, '..', '..', 'photo-cutouts', 'photo-pouch-front-real.png'));
const BED = 'data:image/jpeg;base64,' + b64(process.env.BED_BG);
const NAVY = '#1A1F52', GOLD = '#C9A35E', RED = '#C8282B', NOTE = '#FBF1A9';
const CLAIM = 'Vitamin C contributes to normal collagen formation for the normal function of skin and cartilage.';


const S = 'fill="none" stroke="#1B1B1B" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"';
const icons = {
  skin: `<svg width="150" height="120" viewBox="0 0 150 120" ${S}><path d="M50 20c-18 0-30 16-30 36s12 40 30 40 30-20 30-40-12-36-30-36z"/><path d="M22 46c10-4 22-14 28-24 6 10 18 20 28 24"/>
    <path d="M38 62q4-4 8 0M54 62q4-4 8 0M42 80q8 6 16 0"/><path d="M108 30l4 10 10 4-10 4-4 10-4-10-10-4 10-4zM126 70l3 6 6 3-6 3-3 6-3-6-6-3 6-3z"/></svg>`,
  hair: `<svg width="150" height="120" viewBox="0 0 150 120" ${S}><path d="M75 26c-26 0-40 20-40 46 0 18 4 34 10 44M75 26c26 0 40 20 40 46 0 18-4 34-10 44"/>
    <path d="M75 26c-6 20-20 30-36 34M75 26c6 20 20 30 36 34"/><path d="M60 34c-6 24-8 50-4 80M90 34c6 24 8 50 4 80M75 30v86"/><path d="M128 20l3 7 7 3-7 3-3 7-3-7-7-3 7-3z"/></svg>`,
  joints: `<svg width="150" height="120" viewBox="0 0 150 120" ${S}><path d="M30 14c8 18 22 36 36 50"/><path d="M50 10c8 16 18 30 30 42"/>
    <path d="M66 64c-6 14-14 30-20 46"/><path d="M80 52c0 18-6 38-12 58"/><circle cx="73" cy="58" r="11"/>
    <path d="M96 46l12-6M100 62h14M96 76l12 6"/></svg>`,
  nails: `<svg width="150" height="120" viewBox="0 0 150 120" ${S}><path d="M58 112V44c0-12 7-22 17-22s17 10 17 22v68"/><path d="M64 50c0-9 5-16 11-16s11 7 11 16v12H64z"/><path d="M114 22l3 7 7 3-7 3-3 7-3-7-7-3 7-3zM34 40l2 5 5 2-5 2-2 5-2-5-5-2 5-2z"/></svg>`,
  halal: `<svg width="150" height="120" viewBox="0 0 150 120" ${S}><path d="M75 10l34 12v30c0 26-16 44-34 54-18-10-34-28-34-54V22z"/><path d="M58 60l12 12 24-26"/></svg>`,
  guide: `<svg width="150" height="120" viewBox="0 0 150 120" ${S}><path d="M75 30c-14-8-34-10-52-6v74c18-4 38-2 52 6 14-8 34-10 52-6V24c-18-4-38-2-52 6z"/><path d="M75 30v74"/>
    <path d="M36 44h26M36 58h26M36 72h20M88 44h26M88 58h26M88 72h20"/></svg>`,
};
const note = (x, y, rot, iconKey, text) => `<div class="a" style="left:${x}px;top:${y}px;width:202px;height:240px;background:linear-gradient(170deg,#F7EFB6,#EFE4A4);z-index:3;transform:rotate(${rot}deg);
  box-shadow:0 10px 14px -6px rgba(0,0,0,.28),0 2px 3px rgba(0,0,0,.08);display:flex;flex-direction:column;align-items:center;padding-top:14px">
  ${icons[iconKey]}<div style="font-family:Hand;font-size:22px;line-height:1.05;text-align:center;color:#1B1B1B;margin-top:4px;padding:0 10px">${text}</div></div>`;

const notePos = [26, 240, 442, 646, 856]; // over the reference photo's five notes
const html = `<!doctype html><html><head><meta charset="utf-8"><style>${FONTS}
*{margin:0;padding:0;box-sizing:border-box} body{width:1080px;height:1350px;overflow:hidden;position:relative;background:url(${BED}) 0 0/1080px 1350px} .a{position:absolute}</style></head><body>
  ${[[22, 1, 1.5, 34], [652, 1, -1, 38], [328, 2, 0, 28]].map(([x, z, r, y]) => `<img class="a" src="${POUCH}" style="left:${x}px;top:${y}px;height:700px;z-index:${z};transform:rotate(${r}deg);
     filter:drop-shadow(16px 20px 18px rgba(70,60,55,.3)) drop-shadow(3px 5px 4px rgba(70,60,55,.22)) brightness(1.06) saturate(.95)">`).join('')}
  ${[['skin', 'Supports a<br>glowy complexion'], ['hair', 'Thicker, fuller-<br>looking hair'], ['nails', 'Stronger,<br>healthier nails'], ['joints', 'Joints that keep<br>up with prayer'], ['halal', '100% halal,<br>no fillers']].map(([k, t], i) =>
    note(notePos[i], 727 + (i % 2) * 3, [-1.2, .8, -.5, 1, -.9][i], k, t)).join('')}
  <div class="a" style="left:320px;top:972px;width:440px;height:300px;transform:rotate(-1deg);background:linear-gradient(170deg,#F7EFB6,#EFE4A4);
    box-shadow:0 14px 18px -8px rgba(0,0,0,.3),0 2px 3px rgba(0,0,0,.08);text-align:center;padding-top:26px">
    <div style="font-family:Marker;font-size:40px;color:${RED};line-height:1">3 MONTH BUNDLE</div>
    <div style="font-family:Marker;font-size:112px;white-space:nowrap;color:${RED};line-height:1.15">25% OFF</div>
    <div style="font-family:Marker;font-size:34px;color:#1B1B1B;line-height:1.1;margin-top:2px">+ FREE Maximise Guide</div></div>
</body></html>`;

(async () => {
  const out = process.argv[2]; fs.mkdirSync(out, { recursive: true });
  const b = await chromium.launch(); const p = await b.newPage({ viewport: { width: 1080, height: 1350 } });
  await p.setContent(html); await p.evaluate(() => document.fonts.ready);
  await p.screenshot({ path: path.join(out, 'ad-3pack-sticky-notes-25-off-guide-1080x1350.png') }); await b.close();
})();
