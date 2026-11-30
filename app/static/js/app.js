import { get, post } from './api.js';
import { stopAudio } from './audio.js';
import { placementScreen, readingScreen } from './placement.js';
import { sessionScreen } from './session.js';
import { statsScreen } from './stats.js';
import { graphScreen } from './graph.js';
import { talkScreen } from './conversation.js';
import { h, Scope, toast, plural, num, longDate, monthYear, weekdayDate, writeIn, hskLabel, syncBrand, goalSelect, goalSwitch } from './ui.js';
import { pinyin } from './pinyin.js';
import { calendarStrip, planView, ringRow, streakText, minimumText, freezeText } from './momentum.js';

const short = en => en.split(/;\s*/).slice(0, 2).join('; ');  // the first senses fit under the word

export { hskLabel };

// Home: what today holds and one button to start it. Streak, rings, progress and the plan sit quietly below.
function todayHeadline(st) {
  const q = st.queue, block = st.resume && st.config.blocks[st.resume.block];
  if (block) return [`Pick up where you left off`, `${block.title} is next. Your answers so far are saved.`];
  const parts = [q.due && plural(q.due, 'review'), q.new && plural(q.new, 'new word')].filter(Boolean);
  const minutes = st.config.blocks.reduce((a, b) => a + b.minutes, 0);
  return [parts.length ? `${parts.join(' and ')} today` : 'No cards due today',
          `${parts.length ? 'Then' : 'Still worth'} listening and speaking. About ${minutes} minutes.`];
}

async function homeScreen(root) {
  const st = await get('/api/state');
  syncBrand(st.goal);
  if (!st.placement) {
    const goal = st.goal;
    const head = h('h1', {}, `${goal.label} by ${monthYear(goal.target_date)}`);
    let pending = null;
    const dateIn = h('input', { type: 'date', value: goal.target_date, required: true, 'aria-label': 'Target date' });
    let sel;
    const saveGoal = () => {
      const target_level = Number(sel.value);
      const target_date = dateIn.value || goal.target_date;
      pending = post('/api/goal', { target_level, target_date }).then(res => {
        syncBrand(res.goal);
        head.textContent = `${res.goal.label} by ${monthYear(res.goal.target_date)}`;
      }).catch(err => toast(err.message));
      return pending;
    };
    sel = goalSelect(goal, saveGoal);
    dateIn.addEventListener('change', saveGoal);
    const startBtn = h('a', {
      class: 'button primary big',
      href: '#/placement',
      onclick: async e => {
        if (!pending) return;
        e.preventDefault();
        await pending;
        location.hash = '#/placement';
      },
    }, 'Start placement');
    root.replaceChildren(h('section', { class: 'page intro' },
      head,
      h('p', {}, 'Thirty minutes a day: cards, listening and reading, then speaking. First, a 10-minute placement finds what you already know.'),
      h('div', { class: 'goal-picker' },
        h('label', { class: 'goal-field' }, 'Target level', sel),
        h('label', { class: 'goal-field' }, 'Target date', dateIn)),
      startBtn));
    return;
  }
  const w = await get('/api/stats').then(s => s.words);
  const m = st.momentum, q = st.queue;
  const [head, sub] = todayHeadline(st);
  const pace = Math.ceil(w.needed_per_day);
  root.replaceChildren(h('section', { class: 'page home' },
    h('div', { class: 'home-hero' },
      h('div', {},
        h('p', { class: 'kicker', lang: 'zh-CN', title: weekdayDate(new Date()) }, new Date().toLocaleDateString('zh-CN', { month: 'long', day: 'numeric', weekday: 'long' })),
        h('h1', { class: 'today-head' }, head),
        h('p', { class: 'today-sub' }, sub, q.later ? ` ${plural(q.later, 'more review')} wait for the next days.` : ''),
        h('div', { class: 'actions' },
          h('a', { class: 'button primary big', href: '#/session' }, st.resume ? 'Resume session' : "Start today's session"),
          h('a', { class: 'quiet', href: '#/session?quick=1' }, `${st.config.momentum.quick_minutes}-minute session`),
          h('a', { class: 'quiet', href: '#/talk' }, 'Talk with the tutor'))),
      st.next_new && !st.resume ? h('figure', { class: 'first-word' },
        writeIn(st.next_new.w), pinyin(st.next_new.num, 'py lg'),
        h('figcaption', {}, h('span', { class: 'gloss' }, short(st.next_new.en)), h('span', { class: 'muted' }, "Today's first new word"))) : null),
    h('div', { class: 'home-streak' },
      h('div', {}, h('h2', { class: 'streak-n' }, streakText(m)),
        h('p', { class: 'muted streak-note' }, h('span', { class: 'minimum' }, minimumText(m.today)), ' ', h('span', { class: 'freezes' }, freezeText(m)))),
      calendarStrip(m.days)),
    ringRow(m.today.rings),
    h('div', { class: 'home-progress' },
      h('p', { class: 'big-number' }, h('b', {}, num(w.started)), ` of ${num(w.target)} ${w.target_label} words started`),
      h('div', { class: 'meter wide' }, h('div', { style: `width:${(100 * w.started) / w.target}%` }), h('div', { class: 'solid', style: `width:${(100 * w.solid) / w.target}%` })),
      h('p', { class: 'muted' }, `${plural(pace, 'new word')} a day reaches ${num(w.target)} by ${longDate(w.target_date)}.`,
        w.recent_per_day ? ` Lately you start ${num(w.recent_per_day)} a day.` : ''),
      goalSwitch(st.goal, async (target_level, target_date) => {
        const res = await post('/api/goal', { target_level, target_date });
        syncBrand(res.goal);
        await homeScreen(root);
      })),
    planView(m)));
}

const ROUTES = { home: homeScreen, placement: placementScreen, session: sessionScreen, stats: statsScreen, reading: readingScreen, graph: graphScreen, talk: talkScreen };
let scope = null;

async function route() {
  if (scope) scope.close();
  stopAudio();
  scope = new Scope();
  const name = location.hash.replace(/^#\/?/, '').split(/[/?]/)[0] || 'home';
  document.querySelectorAll('nav a').forEach(a => a.classList.toggle('active', a.dataset.route === name));
  document.querySelector('nav a[data-route=session]').hidden = name !== 'session';  // shown only while you are in one
  const main = document.getElementById('main');
  main.replaceChildren();
  window.scrollTo(0, 0);
  try {
    await (ROUTES[name] || homeScreen)(main, scope);
    const pill = document.getElementById('goal-pill');
    if (pill && pill.hidden) get('/api/state').then(st => syncBrand(st.goal)).catch(() => {});
  } catch (e) {
    console.error(e);
    toast(e.message);
  }
}

window.addEventListener('hashchange', route);
window.addEventListener('pagehide', () => scope && scope.close());
window.addEventListener('unhandledrejection', e => toast(e.reason && e.reason.message ? e.reason.message : String(e.reason)));
if ('serviceWorker' in navigator) {
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('/sw.js').catch(() => {});
  });
}
route();
