/* Flat drawings of the garments, ported from garment_shape() in app.py.
   Garment colours are the wardrobe's own data, so they are the one place colour is allowed to be loud. */
(function () {
  const COLORS = { white: '#fffdf7', navy: '#34465b', cream: '#d8c6a2', blue: '#6886a1', black: '#343638',
    grey: '#929698', olive: '#777b4f', brown: '#855d45', camel: '#ba9367' };

  function shape(item, stroke) {
    const c = COLORS[item.color] || '#aaa', cat = item.category, name = item.name.toLowerCase();
    const s = `stroke="${stroke}" stroke-width="1.4" stroke-linejoin="round"`;
    if (cat === 'bottom')
      return `<path d="M30 10 H90 L98 91 H66 L60 43 L54 91 H22 Z" fill="${c}" ${s}/><path d="M30 21 H90 M60 21 V37 M34 23 L43 35 M86 23 L77 35" fill="none" ${s}/>`;
    if (cat === 'shoes')
      return [10, 64].map(x => `<path d="M${x} 32 Q${x + 12} 25 ${x + 24} 45 L${x + 33} 60 Q${x + 47} 63 ${x + 45} 77 H${x} Z" fill="${c}" ${s}/><path d="M${x} 77 H${x + 45} V83 H${x} Z" fill="#d2c9b6" ${s}/>`).join('');
    const short = name.includes('tee');
    let out = `<path d="M38 12 L51 7 Q60 20 69 7 L82 12 L111 33 L${short ? 94 : 103} ${short ? 49 : 83} L83 40 V92 H37 V40 L${short ? 26 : 17} ${short ? 49 : 83} L9 33 Z" fill="${c}" ${s}/>`;
    if (cat === 'jacket' || name.includes('shirt')) out += `<path d="M51 7 L47 28 L60 20 L73 28 L69 7 M60 20 V92" fill="none" ${s}/>`;
    if (name.includes('striped')) for (let y = 32; y < 90; y += 10) out += `<path d="M38 ${y} H82" stroke="#f8f5ea" stroke-width="3"/>`;
    if (name.includes('turtleneck')) out += `<path d="M50 7 Q60 16 70 7 L70 2 Q60 9 50 2 Z" fill="${c}" ${s}/>`;
    if (name.includes('puffer')) for (let y = 30; y < 90; y += 14) out += `<path d="M37 ${y} H83" fill="none" ${s}/>`;
    return out;
  }

  /** One garment, 120 x 100. */
  function garment(item, stroke = '#6c746c', label) {
    return `<svg viewBox="0 0 120 100" role="img" aria-label="${label || item.name}">${shape(item, stroke)}</svg>`;
  }

  /** The day's flat-lay: outerwear and top side by side, trousers and shoes below. */
  function look(items, stroke = '#6c746c', label = 'Outfit') {
    let body = '';
    items.forEach((item, k) => {
      const row = Math.floor(k / 2), col = k % 2;
      const x = (k === items.length - 1 && items.length % 2) ? 60 : col * 120;
      body += `<g transform="translate(${x} ${row * 100})">${shape(item, stroke)}</g>`;
    });
    const rows = Math.ceil(items.length / 2);
    return `<svg viewBox="0 0 240 ${rows * 100}" role="img" aria-label="${label}">${body}</svg>`;
  }

  window.Garments = { COLORS, garment, look };
})();
