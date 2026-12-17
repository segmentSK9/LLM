/* REWEAR — sample state shared by the three inspirations.
   Wardrobe, laundry, history and city are the real files in data/user/ (17 pieces, Lyon).
   Forecast, plans, preferences and the AI session are sample values: replace them with live data. */
(function () {
  const wardrobe = [
    { id: 'top_02', name: 'Navy sweater', category: 'top', color: 'navy', formality: 'formal', warmth: 2 },
    { id: 'top_03', name: 'Cream knit', category: 'top', color: 'cream', formality: 'casual', warmth: 3 },
    { id: 'top_04', name: 'Striped tee', category: 'top', color: 'blue', formality: 'casual', warmth: 1 },
    { id: 'top_05', name: 'Black turtleneck', category: 'top', color: 'black', formality: 'formal', warmth: 3 },
    { id: 'pants_01', name: 'Black trousers', category: 'bottom', color: 'black', formality: 'formal', warmth: 2 },
    { id: 'pants_02', name: 'Grey trousers', category: 'bottom', color: 'grey', formality: 'formal', warmth: 2 },
    { id: 'pants_03', name: 'Blue jeans', category: 'bottom', color: 'blue', formality: 'casual', warmth: 2 },
    { id: 'pants_04', name: 'Cream chinos', category: 'bottom', color: 'cream', formality: 'casual', warmth: 1 },
    { id: 'pants_05', name: 'Olive corduroy', category: 'bottom', color: 'olive', formality: 'casual', warmth: 3 },
    { id: 'shoes_01', name: 'Black loafers', category: 'shoes', color: 'black', formality: 'formal', warmth: 1 },
    { id: 'shoes_02', name: 'Leather boots', category: 'shoes', color: 'brown', formality: 'formal', warmth: 3 },
    { id: 'shoes_03', name: 'White sneakers', category: 'shoes', color: 'white', formality: 'casual', warmth: 1 },
    { id: 'shoes_04', name: 'Canvas trainers', category: 'shoes', color: 'navy', formality: 'casual', warmth: 1 },
    { id: 'jacket_01', name: 'Wool coat', category: 'jacket', color: 'camel', formality: 'formal', warmth: 3 },
    { id: 'jacket_02', name: 'Navy blazer', category: 'jacket', color: 'navy', formality: 'formal', warmth: 2 },
    { id: 'jacket_03', name: 'Denim jacket', category: 'jacket', color: 'blue', formality: 'casual', warmth: 2 },
    { id: 'jacket_04', name: 'Puffer jacket', category: 'jacket', color: 'black', formality: 'casual', warmth: 3 },
  ];
  const limits = { top: 3, bottom: 5, shoes: 2, jacket: 2 };
  const laundry = { top_03: 1, pants_03: 1, shoes_03: 1 };
  const history = [{ date: '2026-12-02', items: ['top_03', 'pants_03', 'shoes_03'] }];

  for (const x of wardrobe) {
    x.available = true;
    x.wear_count = history.filter(h => h.items.includes(x.id)).length;
    const lim = limits[x.category];
    x.remaining = lim ? lim - (laundry[x.id] || 0) : null;
  }
  const index = Object.fromEntries(wardrobe.map(x => [x.id, x]));

  // Lyon, mid-December (sample forecast). warmth: 1 light, 2 moderate, 3 warm.
  const forecast = [
    { date: '2026-12-17', t_min: 1, t_max: 6, feels: 2, rain: 20, warmth: 3 },
    { date: '2026-12-18', t_min: 0, t_max: 5, feels: 1, rain: 10, warmth: 3 },
    { date: '2026-12-19', t_min: 4, t_max: 9, feels: 6, rain: 60, warmth: 2 },
    { date: '2026-12-20', t_min: 3, t_max: 8, feels: 5, rain: 40, warmth: 2 },
    { date: '2026-12-21', t_min: -1, t_max: 4, feels: 0, rain: 5, warmth: 3 },
    { date: '2026-12-22', t_min: 2, t_max: 7, feels: 4, rain: 15, warmth: 2 },
    { date: '2026-12-23', t_min: 0, t_max: 3, feels: -1, rain: 30, warmth: 3 },
  ];

  // The week plan for the first 3 days (CP-SAT, verified).
  const plan = [
    { date: '2026-12-17', formality: 'casual', warmth: 3, items: { jacket: 'jacket_04', top: 'top_03', bottom: 'pants_05', shoes: 'shoes_03' } },
    { date: '2026-12-18', formality: 'formal', warmth: 3, items: { jacket: 'jacket_01', top: 'top_05', bottom: 'pants_02', shoes: 'shoes_02' } },
    { date: '2026-12-19', formality: 'casual', warmth: 2, items: { jacket: 'jacket_03', top: 'top_04', bottom: 'pants_03', shoes: 'shoes_04' } },
  ];

  const ai = {
    query: 'Plan three outfits: Tuesday interview, Wednesday cold, no repeated trousers on consecutive days.',
    examples: ['Interview + cold', 'No shoes available', 'Everyday outfits'],
    seconds: 58.4, calls: 1,
    days: [
      { date: '2026-12-22', feels: 4, formality: 'formal', warmth: 2, source: 'Warmth from the forecast',
        items: { jacket: 'jacket_02', top: 'top_02', bottom: 'pants_01', shoes: 'shoes_01' } },
      { date: '2026-12-23', feels: -1, formality: 'casual', warmth: 3, source: 'Warmth from your request',
        items: { jacket: 'jacket_04', top: 'top_03', bottom: 'pants_05', shoes: 'shoes_03' } },
      { date: '2026-12-24', feels: 3, formality: 'casual', warmth: 2, source: 'Warmth from the forecast',
        items: { jacket: 'jacket_03', top: 'top_04', bottom: 'pants_03', shoes: 'shoes_04' } },
    ],
    constraints: ['No same trousers two days running', 'Left out: nothing'],
    answer: 'For your Tuesday interview I chose the navy blazer over the navy sweater with black trousers and loafers. Wednesday is cold, so the puffer and the cream knit with corduroy. Thursday stays casual in denim. The trousers change every day.',
  };

  // Sample learned preferences (soft) — replace with prefs.describe(wardrobe).
  const prefs = [
    { text: 'Prefers the black turtleneck with grey trousers', weight: +0.6 },
    { text: 'Avoids olive with navy', weight: -0.8 },
    { text: 'Avoids canvas trainers on cold days', weight: -0.4 },
  ];

  // Pairs that can be worn together (same dress code, different categories).
  const cats = ['top', 'bottom', 'shoes', 'jacket'];
  let pairs = 0;
  for (let i = 0; i < wardrobe.length; i++) for (let j = i + 1; j < wardrobe.length; j++) {
    const a = wardrobe[i], b = wardrobe[j];
    if (a.category !== b.category && a.formality === b.formality) pairs++;
  }
  const rated = Math.round(pairs * 0.62);

  const WEEKDAY = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];
  const MONTH = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  const d = iso => new Date(iso + 'T12:00:00');
  const fmt = {
    weekday: iso => WEEKDAY[d(iso).getDay()],
    short: iso => `${WEEKDAY[d(iso).getDay()].slice(0, 3)} ${d(iso).getDate()} ${MONTH[d(iso).getMonth()]}`,
    long: iso => `${WEEKDAY[d(iso).getDay()]} ${d(iso).getDate()} ${['January','February','March','April','May','June','July','August','September','October','November','December'][d(iso).getMonth()]}`,
    deg: n => `${n < 0 ? "−" : ""}${Math.abs(n)}\u00a0°C`,
  };

  const clean = wardrobe.filter(x => x.available && x.remaining !== 0);
  const dueWash = wardrobe.filter(x => x.remaining === 0);
  const neverWorn = wardrobe.filter(x => x.wear_count === 0);
  const stats = { clean: clean.length, total: wardrobe.length, dueWash: dueWash.length,
    wornSinceWash: Object.keys(laundry).length, days: history.length, neverWorn: neverWorn.length };
  console.assert(stats.clean + stats.dueWash === stats.total, 'clean + due = total');
  console.assert(neverWorn.length + wardrobe.filter(x => x.wear_count > 0).length === wardrobe.length);

  window.RW = {
    today: '2026-12-17', city: 'Lyon', country: 'France',
    wardrobe, index, limits, laundry, history, forecast, plan, ai, prefs,
    compat: { pairs, rated, share: rated / pairs }, stats, neverWorn, fmt,
    LABELS: { top: 'Top', bottom: 'Trousers', shoes: 'Shoes', jacket: 'Outerwear' },
    WARMTH: { 1: 'Light', 2: 'Moderate', 3: 'Warm' },
    ORDER: ['jacket', 'top', 'bottom', 'shoes'],
    how: [
      ['Sense', 'The forecast sets the warmth.', 'Real forecasts from Open-Meteo set the warmth needed each day, from the mean feels-like temperature. You can override it per day.'],
      ['Plan', 'A solver optimises the whole period.', 'Google OR-Tools CP-SAT chooses every day at once. Dress code, warmth, laundry limits, exclusions and repetition are hard constraints; compatibility, rotation and your preferences are optimised. If no plan exists, it names the conflict and the single changes that would fix it.'],
      ['Learn', 'Your feedback shapes the next plans.', 'Accept or reject an outfit and say why. Preferences are soft: they change which outfits are chosen, never which rules are respected. Excluding a garment for good needs your confirmation.'],
      ['Verify', 'A separate check reads the result.', 'An independent validator re-checks every rule on the finished plan. Only a plan that passes is shown as verified.'],
      ['Understand', 'Plain language in, constraints out.', 'In the assistant a local LLM translates your words into the same constraints. Its free text is never treated as verified.'],
      ['Limits', 'What it does not promise.', 'Warmth is a simplified three-level scale, not a physical model. The plan assumes no laundry during the planned days. Verification covers the compiled rules, not whether the LLM understood every word.'],
    ],
  };
})();
