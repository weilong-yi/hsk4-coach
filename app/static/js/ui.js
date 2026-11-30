export function h(tag, attrs, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v == null || v === false) continue;
    if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
    else if (k === 'class') el.className = v;
    else if (k === 'html') el.innerHTML = v;
    else el.setAttribute(k, v === true ? '' : v);
  }
  for (const kid of kids.flat(Infinity)) {
    if (kid != null && kid !== false) el.append(kid instanceof Node ? kid : String(kid));
  }
  return el;
}

// A Scope owns listeners, timers, and teardown (mic, audio). Closing a scope closes its children,
// so leaving a screen or step releases everything it started.
export class Scope {
  constructor(parent) {
    this.fns = [];
    this.closed = false;
    if (parent) parent.defer(() => this.close());
  }
  defer(fn) {
    if (this.closed) fn();
    else this.fns.push(fn);
  }
  child() { return new Scope(this); }
  close() {
    if (this.closed) return;
    this.closed = true;
    while (this.fns.length) {
      try { this.fns.pop()(); } catch (e) { console.error(e); }
    }
  }
  on(target, type, fn) {
    target.addEventListener(type, fn);
    this.defer(() => target.removeEventListener(type, fn));
  }
  keys(map) {
    this.on(window, 'keydown', e => {
      if (e.metaKey || e.ctrlKey || e.altKey || e.repeat) return;
      const fn = map[e.key] || map[e.code];
      if (fn) { e.preventDefault(); fn(e); }
    });
  }
  interval(fn, ms) {
    const id = setInterval(fn, ms);
    this.defer(() => clearInterval(id));
  }
  timeout(fn, ms) {
    const id = setTimeout(fn, ms);
    this.defer(() => clearTimeout(id));
  }
}

// Run one UI step in a child scope; resolves with the value passed to done().
export function step(scope, build) {
  return new Promise(resolve => {
    if (scope.closed) return;
    const s = scope.child();
    build(s, value => { s.close(); resolve(value); });
  });
}

// ?timescale=N runs block timers N times faster (used by app/e2e.py).
export const TIMESCALE = Number(new URLSearchParams(location.search).get('timescale')) || 1;
export const clock = () => performance.now() * TIMESCALE;
export const elapsed = t0 => Math.round(performance.now() - t0);

export class BlockTimer {
  constructor(minutes, el, scope, usedMs = 0) {
    this.total = minutes * 60000;
    this.t0 = clock() - usedMs;  // a resumed block continues from the time it had used
    this.el = el;
    scope.interval(() => this.render(), 250);
    this.render();
  }
  get ms() { return Math.round(clock() - this.t0); }
  get expired() { return this.ms >= this.total; }
  render() {
    const left = Math.max(0, this.total - this.ms) / 1000;
    this.el.textContent = this.expired ? "Time's up. Finish this item."
      : `${Math.floor(left / 60)}:${String(Math.floor(left % 60)).padStart(2, '0')}`;
    this.el.classList.toggle('expired', this.expired);
    this.el.style.setProperty('--progress', Math.min(1, this.ms / this.total));
  }
}

export function toast(msg, kind = 'error') {
  const el = document.getElementById('toast');
  el.textContent = msg;
  el.className = `show ${kind}`;
  clearTimeout(toast.t);
  toast.t = setTimeout(() => { el.className = ''; }, 5000);
}

export const kbd = k => h('kbd', {}, k);

// Multiple-choice question: keys 1-4 pick; marks right/wrong and calls onPick(index, correct).
export function choices(scope, options, answer, onPick) {
  let picked = false;
  const buttons = options.map((o, i) => h('button', { class: 'choice', onclick: () => pick(i) }, kbd(i + 1), h('span', {}, o)));
  function pick(i) {
    if (picked || i >= options.length) return;
    picked = true;
    buttons.forEach((b, j) => {
      b.disabled = true;
      b.classList.toggle('right', j === answer);
      b.classList.toggle('wrong', j === i && i !== answer);
    });
    onPick(i, i === answer);
  }
  scope.keys({ 1: () => pick(0), 2: () => pick(1), 3: () => pick(2), 4: () => pick(3) });
  return h('div', { class: 'choices' }, buttons);
}

export function nextButton(scope, label, onNext) {
  const b = h('button', { class: 'primary', onclick: onNext }, label, ' ', kbd('Enter'));
  scope.keys({ Enter: onNext });
  return b;
}

export const pct = x => (x == null ? '–' : `${Math.round(x * 100)}%`);

// Plain-language formatting shared by every screen (tools/ui_check.py flags ISO dates, long decimals and "1 days").
const parseDay = iso => new Date(`${iso.slice(0, 10)}T12:00:00`);
export const monthYear = iso => parseDay(iso).toLocaleDateString('en-GB', { month: 'long', year: 'numeric' });
export const longDate = iso => parseDay(iso).toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric' });
export const dayMonth = iso => parseDay(iso).toLocaleDateString('en-GB', { day: 'numeric', month: 'long' });
export const weekdayDate = d => d.toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long' });
export const num = n => Math.round(n).toLocaleString('en-GB');
export const plural = (n, one, many = `${one}s`) => `${num(n)} ${Math.round(n) === 1 ? one : many}`;
export const hskLabel = lvl => (Number(lvl) === 7 ? 'HSK 7-9' : `HSK ${lvl}`);
export const hskRange = lvl => (Number(lvl) === 1 ? 'HSK 1' : Number(lvl) === 7 ? 'HSK 1-9' : `HSK 1-${lvl}`);

export function syncBrand(goal) {
  if (!goal) return;
  const pill = document.getElementById('goal-pill');
  if (pill) {
    pill.textContent = goal.label;
    pill.hidden = false;
  }
  document.title = `HanziPace (${goal.label})`;
}

export function goalSelect(goal, onChange) {
  const levels = (goal.levels && goal.levels.length)
    ? goal.levels
    : [1, 2, 3, 4, 5, 6, 7].map(l => ({ level: l, label: hskLabel(l), words: null }));
  const sel = h('select', { 'aria-label': 'Target level' }, levels.map(l =>
    h('option', { value: l.level, selected: l.level === goal.target_level },
      l.words != null ? `${l.label}, ${num(l.words)} words` : l.label)));
  if (onChange) sel.addEventListener('change', () => onChange(Number(sel.value)));
  return sel;
}

export function goalSwitch(goal, onSubmit) {
  const sel = goalSelect(goal);
  const dateIn = h('input', { type: 'date', value: goal.target_date, required: true, 'aria-label': 'Target date' });
  const btn = h('button', { type: 'submit', class: 'small' }, 'Update');
  const form = h('form', {
    class: 'goal-form',
    onsubmit: async e => {
      e.preventDefault();
      btn.disabled = true;
      try {
        await onSubmit(Number(sel.value), dateIn.value);
      } catch (err) {
        toast(err.message);
      } finally {
        btn.disabled = false;
      }
    },
  }, sel, dateIn, btn);
  return h('details', { class: 'goal-switch' }, h('summary', {}, 'Change target'), form);
}

// A study word as it appears in a writing book: each character in Kai (the textbook model script) inside its own
// 田字格 square, whose dashed cross shows the character's balance. The text stays plain for copying and tests.
export const writeIn = (word, tag = 'div') => h(tag, { class: 'hanzi xl', lang: 'zh-CN' },
  [...word].map(ch => h('span', { class: 'tzg' }, ch)));
