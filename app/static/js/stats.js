import { get, post } from './api.js';
import { h, pct, num, plural, longDate, syncBrand, goalSwitch } from './ui.js';
import { freezeText } from './momentum.js';

const NS = 'http://www.w3.org/2000/svg';
const W = 640, H = 180, M = { l: 40, r: 12, t: 12, b: 24 };
const BLOCKS = [{ key: 'cards', label: 'Cards', color: 'var(--s1)' }, { key: 'listen', label: 'Listen & read', color: 'var(--s2)' }, { key: 'speak', label: 'Speak', color: 'var(--s3)' }];
const WINDOW_DAYS = 28;
const shortDate = iso => new Date(`${iso.slice(0, 10)}T12:00:00`).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' });

const s = (tag, attrs = {}, ...kids) => {
  const el = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) if (v != null) el.setAttribute(k, v);
  el.append(...kids);
  return el;
};

// Four clean gridline steps: the top is 4x a 1/2/2.5/5 step.
function niceMax(v) {
  const raw = Math.max(v, 0.001) / 4, p = 10 ** Math.floor(Math.log10(raw)), f = raw / p;
  return 4 * (f <= 1 ? 1 : f <= 2 ? 2 : f <= 2.5 ? 2.5 : f <= 5 ? 5 : 10) * p;
}

const tip = h('div', { class: 'viz-tip', hidden: true });
function hover(el, lines) {
  el.addEventListener('pointermove', e => {
    if (e.pointerType !== 'mouse') return;
    tip.replaceChildren(...lines.map(([strong, rest]) => h('div', {}, h('b', {}, strong), rest ? ` ${rest}` : '')));
    tip.style.left = `${Math.min(window.innerWidth - 220, e.clientX + 14)}px`;
    tip.style.top = `${e.clientY + 14}px`;
    tip.hidden = false;
  });
  el.addEventListener('pointerleave', () => { tip.hidden = true; });
}

function frame(yMax, fmt, labels) {
  const svg = s('svg', { viewBox: `0 0 ${W} ${H}`, class: 'viz', role: 'img' });
  const ih = H - M.t - M.b;
  for (let i = 0; i <= 4; i++) {
    const y = M.t + ih - (ih * i) / 4;
    svg.append(s('line', { x1: M.l, x2: W - M.r, y1: y, y2: y, class: i ? 'grid' : 'axis' }),
      s('text', { x: M.l - 6, y: y + 4, 'text-anchor': 'end', class: 'tick' }, fmt((yMax * i) / 4)));
  }
  const band = (W - M.l - M.r) / labels.length;
  const every = Math.ceil(labels.length / 10);
  labels.forEach((l, i) => {
    if (i % every === 0 || i === labels.length - 1) svg.append(s('text', { x: M.l + band * (i + 0.5), y: H - 6, 'text-anchor': 'middle', class: 'tick' }, l));
  });
  return { svg, band, y: v => M.t + ih - (ih * v) / yMax, x: i => M.l + band * (i + 0.5) };
}

const roundTop = (x, y, w, hgt, r) => (hgt <= r ? `M${x},${y + hgt}V${y}H${x + w}V${y + hgt}Z`
  : `M${x},${y + hgt}V${y + r}Q${x},${y} ${x + r},${y}H${x + w - r}Q${x + w},${y} ${x + w},${y + r}V${y + hgt}Z`);

function columns(days, series, fmt) {
  const totals = days.map(d => series.reduce((a, se) => a + (d.values[se.key] || 0), 0));
  const yMax = niceMax(Math.max(...totals, 0.001));
  const f = frame(yMax, fmt, days.map(d => d.label));
  const bw = Math.min(24, f.band * 0.6);
  days.forEach((d, i) => {
    let acc = 0;
    const present = series.filter(se => d.values[se.key] > 0);
    present.forEach((se, k) => {
      const bottom = f.y(acc) - (k ? 2 : 0);
      acc += d.values[se.key];
      const top = f.y(acc), hgt = Math.max(0, bottom - top), x = f.x(i) - bw / 2;
      f.svg.append(k === present.length - 1 ? s('path', { d: roundTop(x, top, bw, hgt, 4), fill: se.color })
        : s('rect', { x, y: top, width: bw, height: hgt, fill: se.color }));
    });
    const hit = s('rect', { x: f.x(i) - f.band / 2, y: M.t, width: f.band, height: H - M.t - M.b, fill: 'transparent' });
    hover(hit, [[d.label, ''], ...series.map(se => [fmt(d.values[se.key] || 0), se.label])]);
    f.svg.append(hit);
  });
  return f.svg;
}

function line(points, fmt, yMax) {
  yMax = yMax || niceMax(Math.max(...points.map(p => p.y || 0), 0.001));
  const f = frame(yMax, fmt, points.map(p => p.label));
  let d = '';
  points.forEach((p, i) => {
    if (p.y == null) return;
    const prev = points[i - 1];
    d += `${prev && prev.y != null ? 'L' : 'M'}${f.x(i)},${f.y(p.y)}`;
  });
  f.svg.append(s('path', { d, class: 'line' }));
  points.forEach((p, i) => {
    if (p.y == null) return;
    f.svg.append(s('circle', { cx: f.x(i), cy: f.y(p.y), r: 4, class: 'dot' }));
    const hit = s('circle', { cx: f.x(i), cy: f.y(p.y), r: 12, fill: 'transparent' });
    hover(hit, [[fmt(p.y), p.label], ...(p.extra || []).map(e => [e, ''])]);
    f.svg.append(hit);
  });
  return f.svg;
}

function figure(title, subtitle, chart, table, legend) {
  return h('figure', { class: 'viz-root' },
    h('figcaption', {}, h('b', {}, title), subtitle ? h('span', {}, subtitle) : null),
    legend ? h('div', { class: 'legend' }, legend.map(l => h('span', {}, h('i', { style: `background:${l.color}` }), l.label))) : null,
    chart,
    h('details', {}, h('summary', {}, 'Table'), table));
}

const table = (head, rows) => h('table', {}, h('thead', {}, h('tr', {}, head.map(x => h('th', {}, x)))),
  h('tbody', {}, rows.map(r => h('tr', {}, r.map(x => h('td', {}, x == null ? '' : x))))));

function lastDays(n) {
  const out = [];
  const now = new Date();
  for (let i = n - 1; i >= 0; i--) {
    const d = new Date(now.getFullYear(), now.getMonth(), now.getDate() - i);
    out.push(`${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`);
  }
  return out;
}

// A labelled number in a row, instead of a bordered box.
const stat = (label, value, note) => h('div', { class: 'stat' }, h('div', { class: 'stat-label' }, label), h('div', { class: 'stat-value' }, value),
  note ? h('div', { class: 'stat-note' }, note) : null);

// Days before the first study day are not in the window, and today joins it once its minimum is met.
const shareStat = (label, x, n) => stat(label, x.days ? `${x.met} of ${x.days}` : 'none yet',
  x.days ? `${pct(x.rate)} of days${x.days < n ? ', counted from your first study day' : ''}` : 'No finished study days yet.');

const CAL_MIN = 20;  // reviews of older cards before the predicted-vs-remembered table says anything
const BIN = { '0.00-0.50': 'under 50%', '0.50-0.70': '50 to 70%', '0.70-0.80': '70 to 80%', '0.80-0.90': '80 to 90%', '0.90-0.95': '90 to 95%', '0.95-1.00': 'over 95%' };

export async function statsScreen(root) {
  const [st, state] = await Promise.all([get('/api/stats'), get('/api/state')]);
  syncBrand(state.goal);
  const placement = state.placement;
  const byDate = Object.fromEntries(st.per_day.map(d => [d.date, d]));
  const days = lastDays(WINDOW_DAYS).map(date => ({ date, label: shortDate(date), d: byDate[date] }));
  const w = st.words;
  const minutes = days.map(x => ({ label: x.label, values: x.d ? x.d.minutes : {} }));
  const active = st.per_day.slice(-WINDOW_DAYS);
  const m = st.momentum;
  const pace = Math.ceil(w.needed_per_day);

  root.replaceChildren(h('section', { class: 'page stats' },
    h('h1', {}, 'Progress'),
    h('p', { class: 'big-number' }, h('b', {}, num(w.started)), ` of ${num(w.target)} ${w.target_label} words started`),
    h('div', { class: 'meter wide' }, h('div', { style: `width:${(100 * w.started) / w.target}%` }), h('div', { class: 'solid', style: `width:${(100 * w.solid) / w.target}%` })),
    h('p', { class: 'muted' }, `${num(w.known_placement)} you knew at placement and ${plural(w.learning + w.mature, 'card')} you are learning. `,
      `${plural(pace, 'new word')} a day reaches ${num(w.target)} by ${longDate(w.target_date)}. `,
      w.projected_date ? `At your recent pace of ${num(w.recent_per_day)} a day you reach it on ${longDate(w.projected_date)}.` : 'You have not started new cards in the last two weeks.'),
    goalSwitch(state.goal, async (target_level, target_date) => {
      const res = await post('/api/goal', { target_level, target_date });
      syncBrand(res.goal);
      await statsScreen(root);
    }),
    h('div', { class: 'stat-row' },
      stat('Streak', m.streak ? plural(m.streak, 'day') : 'None yet', freezeText(m)),
      shareStat('Minimum met, last 7 days', m.share.last7, 7),
      shareStat('Minimum met, last 28 days', m.share.last28, 28)),

    figure('Minutes studied', `Last ${WINDOW_DAYS} days, by block`,
      columns(minutes, BLOCKS, v => (v < 10 ? v.toFixed(1).replace(/\.0$/, '') : Math.round(v))),
      table(['Date', ...BLOCKS.map(b => b.label)], active.map(d => [shortDate(d.date), ...BLOCKS.map(b => num(d.minutes[b.key] || 0))])), BLOCKS),

    figure('Cards reviewed', `Each day, last ${WINDOW_DAYS} days`,
      columns(days.map(x => ({ label: x.label, values: { cards: x.d ? x.d.cards : 0 } })), [{ key: 'cards', label: 'reviews', color: 'var(--s1)' }], v => Math.round(v)),
      table(['Date', 'Reviews', 'New'], active.map(d => [shortDate(d.date), d.cards, d.new_cards]))),

    h('figure', { class: 'viz-root' },
      h('figcaption', {}, h('b', {}, 'Does the schedule match your memory?'),
        h('span', {}, st.calibration_reviews >= CAL_MIN
          ? `For ${plural(st.calibration_reviews, 'review')} of cards in review: how likely the scheduler thought you were to remember, and how often you did.`
          : `This fills in after ${CAL_MIN} reviews of cards that have moved into review, past the first day's learning steps. So far: ${num(st.calibration_reviews)}.`)),
      st.calibration_reviews >= CAL_MIN ? table(['Expected to remember', 'Reviews', 'You remembered'],
        st.calibration.filter(b => b.n).map(b => [BIN[b.bin] || b.bin, b.n, pct(b.recalled)])) : null),

    figure('Listening understood', 'Sentences you understood before seeing the text',
      line(days.map(x => ({ label: x.label, y: x.d ? x.d.understood_rate : null, extra: x.d ? [plural(x.d.listened, 'sentence')] : [] })), v => pct(v), 1),
      table(['Date', 'Sentences', 'Understood', 'Words looked up'], active.map(d => [shortDate(d.date), d.listened, pct(d.understood_rate), d.lookups]))),

    figure('Speaking understood', 'How much of each shadowed sentence speech recognition understood. It does not check tones.',
      line(days.map(x => ({ label: x.label, y: x.d ? x.d.shadow_score : null, extra: x.d ? [`${x.d.shadow_scored} of ${plural(x.d.shadow_attempts, 'attempt')} scored`] : [] })), v => pct(v), 1),
      table(['Date', 'Attempts', 'Scored', 'Understood'], active.map(d => [shortDate(d.date), d.shadow_attempts, d.shadow_scored, pct(d.shadow_score)]))),

    figure('Reading speed', 'Characters a minute in timed reads',
      st.reading.length > 1 ? line(st.reading.map(r => ({ label: shortDate(r.date), y: r.cpm, extra: [`${pct(r.accuracy)} of questions right`] })), v => num(v))
        : h('p', { class: 'muted' }, st.reading.length ? `One timed read so far: ${num(st.reading[0].cpm)} characters a minute.` : 'No timed reads yet.'),
      table(['Date', 'Characters a minute', 'Characters', 'Questions right'], st.reading.map(r => [shortDate(r.date), num(r.cpm), r.chars, pct(r.accuracy)]))),

    h('div', { class: 'checks' },
      h('h2', {}, 'Check your level'),
      placement ? h('p', { class: 'muted' }, `Placement on ${longDate(placement.date)}: ${placement.listen.correct} of ${placement.listen.n} listening questions, `,
        `${pct(placement.tone.correct / placement.tone.n)} of tones, reading at ${num(placement.read.cpm || 0)} characters a minute.`) : null,
      h('div', { class: 'actions' },
        h('a', { class: 'button', href: '#/reading' }, 'Reading check'),
        h('a', { class: 'quiet', href: '#/placement' }, 'Retake placement'))),
    tip));
}
