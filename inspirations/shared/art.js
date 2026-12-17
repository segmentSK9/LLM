/* Drawings for the second round: a dressed mannequin, an outfit on a hanger, shoes, care symbols.
   Every garment keeps the wardrobe's own colour (Garments.COLORS). Canvas for figure/hanger: 200 wide. */
(function () {
  const C = () => window.Garments.COLORS;
  const col = x => C()[x.color] || '#aaa';
  const nm = x => x.name.toLowerCase();

  // A limb or sleeve drawn as a thick stroke with an outline: a wider dark stroke under a colour stroke.
  const tube = (d, w, fill, stroke) =>
    `<path d="${d}" fill="none" stroke="${stroke}" stroke-width="${w + 3}" stroke-linecap="round" stroke-linejoin="round"/>` +
    `<path d="${d}" fill="none" stroke="${fill}" stroke-width="${w}" stroke-linecap="round" stroke-linejoin="round"/>`;

  const ARMS = {
    figure: { l: 'M74 82 L58 142 L52 204', r: 'M126 82 L142 142 L148 204', ls: 'M74 82 L63 118', rs: 'M126 82 L137 118' },
    hanger: { l: 'M74 82 L66 150 L64 206', r: 'M126 82 L134 150 L136 206', ls: 'M74 82 L68 118', rs: 'M126 82 L132 118' },
  };

  function top(x, s, pose) {
    const c = col(x), a = ARMS[pose], short = nm(x).includes('tee');
    let o = tube(short ? a.ls : a.l, 18, c, s) + tube(short ? a.rs : a.r, 18, c, s);
    o += `<path d="M68 74 Q100 64 132 74 L139 198 L61 198 Z" fill="${c}" stroke="${s}" stroke-width="1.5" stroke-linejoin="round"/>`;
    if (nm(x).includes('striped')) {
      o += `<clipPath id="cl${x.id}${pose}"><path d="M68 74 Q100 64 132 74 L139 198 L61 198 Z"/></clipPath><g clip-path="url(#cl${x.id}${pose})">`;
      for (let y = 88; y < 198; y += 12) o += `<path d="M55 ${y} H145" stroke="#f8f5ea" stroke-width="4"/>`;
      o += '</g>';
    }
    if (nm(x).includes('turtleneck')) o += `<rect x="88" y="54" width="24" height="18" rx="5" fill="${c}" stroke="${s}" stroke-width="1.5"/>`;
    else o += `<path d="M88 69 Q100 80 112 69" fill="none" stroke="${s}" stroke-width="1.5"/>`;
    if (nm(x).includes('knit') || nm(x).includes('sweater')) o += `<path d="M62 190 H138" stroke="${s}" stroke-width="1.2" stroke-dasharray="2 3"/>`;
    return o;
  }

  function jacket(x, s, pose) {
    const c = col(x), a = ARMS[pose], n = nm(x);
    const len = n.includes('coat') ? 272 : n.includes('blazer') ? 226 : n.includes('puffer') ? 214 : 206;
    let o = tube(a.l, 22, c, s) + tube(a.r, 22, c, s);
    o += `<path d="M64 72 Q80 64 91 70 L88 ${len} L58 ${len} Z" fill="${c}" stroke="${s}" stroke-width="1.5" stroke-linejoin="round"/>`;
    o += `<path d="M136 72 Q120 64 109 70 L112 ${len} L142 ${len} Z" fill="${c}" stroke="${s}" stroke-width="1.5" stroke-linejoin="round"/>`;
    if (n.includes('puffer')) for (let y = 96; y < len; y += 22) o += `<path d="M59 ${y} H88 M112 ${y} H141" stroke="${s}" stroke-width="1.2"/>`;
    if (n.includes('blazer') || n.includes('coat')) o += `<path d="M91 70 L80 112 L90 128 M109 70 L120 112 L110 128" fill="none" stroke="${s}" stroke-width="1.3"/>`;
    if (n.includes('denim')) o += `<path d="M66 110 H90 M110 110 H134" stroke="#e7d9a8" stroke-width="1.4" stroke-dasharray="3 2"/>`;
    return o;
  }

  function trousers(x, s, y0 = 192, y1 = 378) {
    const c = col(x);
    let o = `<path d="M68 ${y0} H132 L128 ${y1} H104 L100 ${y0 + 40} L96 ${y1} H72 Z" fill="${c}" stroke="${s}" stroke-width="1.5" stroke-linejoin="round"/>`;
    o += `<path d="M68 ${y0 + 10} H132" stroke="${s}" stroke-width="1.2"/>`;
    if (nm(x).includes('corduroy')) for (let i = 0; i < 6; i++) o += `<path d="M${78 + i * 4} ${y0 + 16} L${78 + i * 4 - 2} ${y1 - 8} M${108 + i * 4} ${y0 + 16} L${110 + i * 4} ${y1 - 8}" stroke="${s}" stroke-opacity=".35" stroke-width="1"/>`;
    if (nm(x).includes('jeans')) o += `<path d="M74 ${y0 + 14} Q80 ${y0 + 26} 90 ${y0 + 16} M126 ${y0 + 14} Q120 ${y0 + 26} 110 ${y0 + 16}" fill="none" stroke="#e7d9a8" stroke-width="1.3"/>`;
    return o;
  }

  function shoes(x, s, y = 372) {
    const c = col(x), sole = nm(x).includes('sneaker') || nm(x).includes('trainer') ? '#f1efe9' : '#3b3430';
    const boot = nm(x).includes('boot');
    const h = boot ? 18 : 0;
    return `<path d="M72 ${y - h} h24 v${16 + h} q0 6 -6 6 h-30 q-6 0 -3 -7 q5 -6 15 -8 z" fill="${c}" stroke="${s}" stroke-width="1.5"/>` +
      `<path d="M104 ${y - h} h24 q0 ${8 + h} 12 ${10 + h} q6 2 6 8 q0 4 -6 4 h-36 z" fill="${c}" stroke="${s}" stroke-width="1.5"/>` +
      `<path d="M51 ${y + 21} H96 M104 ${y + 21} H146" stroke="${sole}" stroke-width="3" stroke-linecap="round"/>`;
  }

  const SKIN = '#e9e1d6';
  /** A mannequin wearing the outfit. items: {jacket, top, bottom, shoes} as garment objects. */
  function figure(o, opts = {}) {
    const s = opts.stroke || '#3b3a37', skin = opts.skin || SKIN;
    let g = '';
    g += tube('M88 196 L87 372', 22, skin, s) + tube('M112 196 L113 372', 22, skin, s);
    g += tube(ARMS.figure.l, 13, skin, s) + tube(ARMS.figure.r, 13, skin, s);
    g += `<path d="M70 74 Q100 66 130 74 L136 198 L64 198 Z" fill="${skin}" stroke="${s}" stroke-width="1.5"/>`;
    if (o.bottom) g += trousers(o.bottom, s);
    if (o.shoes) g += shoes(o.shoes, s);
    if (o.top) g += top(o.top, s, 'figure');
    if (o.jacket) g += jacket(o.jacket, s, 'figure');
    g += `<rect x="92" y="52" width="16" height="20" fill="${skin}" stroke="${s}" stroke-width="1.5"/>`;
    if (o.top && nm(o.top).includes('turtleneck')) g += `<rect x="88" y="54" width="24" height="18" rx="5" fill="${col(o.top)}" stroke="${s}" stroke-width="1.5"/>`;
    g += `<ellipse cx="100" cy="34" rx="19" ry="22" fill="${skin}" stroke="${s}" stroke-width="1.5"/>`;
    g += `<circle cx="51" cy="210" r="7" fill="${skin}" stroke="${s}" stroke-width="1.5"/><circle cx="149" cy="210" r="7" fill="${skin}" stroke="${s}" stroke-width="1.5"/>`;
    return `<svg viewBox="30 0 140 400" role="img" aria-label="${opts.label || 'Outfit on a mannequin'}">${g}</svg>`;
  }

  /** Jacket and top on a hanger, trousers folded over the hanger's bar. Shoes are drawn separately. */
  function hanger(o, opts = {}) {
    const s = opts.stroke || '#3b3a37', metal = opts.metal || '#6f6a63';
    let g = `<path d="M100 26 V14 a8 8 0 1 0 -8 -8" fill="none" stroke="${metal}" stroke-width="3" stroke-linecap="round"/>`;
    g += `<path d="M100 26 L60 70 H140 Z" fill="none" stroke="${metal}" stroke-width="3" stroke-linejoin="round"/>`;
    if (o.bottom) g += trousers(o.bottom, s, 170, 330);
    if (o.top) g += top(o.top, s, 'hanger');
    if (o.jacket) g += jacket(o.jacket, s, 'hanger');
    if (!o.top && !o.jacket && !o.bottom) g += `<path d="M60 70 H140" stroke="${metal}" stroke-width="3"/>`;
    return `<svg viewBox="40 0 120 340" role="img" aria-label="${opts.label || 'Outfit on a hanger'}">${g}</svg>`;
  }

  function pairOfShoes(x, opts = {}) {
    return `<svg viewBox="44 340 108 60" role="img" aria-label="${x.name}">${shoes(x, opts.stroke || '#3b3a37')}</svg>`;
  }

  // Care symbols (ISO 3758 shapes, simplified). n = wears left, printed in the tub.
  const care = {
    tub: (n, ink = 'currentColor') => `<svg viewBox="0 0 40 32" class="care" aria-label="${n} wears before the wash"><path d="M3 8 L8 28 H32 L37 8" fill="none" stroke="${ink}" stroke-width="2.2" stroke-linejoin="round"/><path d="M3 8 Q9 3 14 8 T26 8 T37 8" fill="none" stroke="${ink}" stroke-width="2.2"/><text x="20" y="24" text-anchor="middle" font-size="12" font-weight="700" fill="${ink}" font-family="inherit">${n}</text></svg>`,
    iron: (dots, ink = 'currentColor') => `<svg viewBox="0 0 40 32" class="care" aria-label="Warmth ${dots} of 3"><path d="M4 26 H36 Q36 12 26 10 H12 L10 6" fill="none" stroke="${ink}" stroke-width="2.2" stroke-linejoin="round" stroke-linecap="round"/><path d="M4 26 Q6 16 14 14" fill="none" stroke="${ink}" stroke-width="2.2"/>${[0, 1, 2].slice(0, dots).map(i => `<circle cx="${16 + i * 6}" cy="20" r="1.8" fill="${ink}"/>`).join('')}</svg>`,
    hang: (ink = 'currentColor') => `<svg viewBox="0 0 40 32" class="care" aria-label="Hang to dry"><rect x="6" y="4" width="28" height="24" fill="none" stroke="${ink}" stroke-width="2.2"/><path d="M6 10 Q20 2 34 10" fill="none" stroke="${ink}" stroke-width="2.2"/></svg>`,
    circle: (letter, ink = 'currentColor') => `<svg viewBox="0 0 40 32" class="care" aria-label="Dress code ${letter === 'F' ? 'formal' : 'casual'}"><circle cx="20" cy="16" r="12" fill="none" stroke="${ink}" stroke-width="2.2"/><text x="20" y="21" text-anchor="middle" font-size="13" font-weight="700" fill="${ink}" font-family="inherit">${letter}</text></svg>`,
  };

  window.Art = { figure, hanger, pairOfShoes, care };
})();
