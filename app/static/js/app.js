import { get } from './api.js';
import { stopAudio } from './audio.js';
import { placementScreen, readingScreen } from './placement.js';
import { sessionScreen } from './session.js';
import { statsScreen } from './stats.js';
import { graphScreen } from './graph.js';
import { talkScreen } from './conversation.js';
import { h, Scope, toast, plural, num, longDate, weekdayDate } from './ui.js';
import { calendarStrip, planView, ringRow, streakText, minimumText, freezeText } from './momentum.js';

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
  if (!st.placement) {
    root.replaceChildren(h('section', { class: 'page intro' },
      h('h1', {}, 'HSK 4 by June 2027'),
      h('p', {}, 'Thirty minutes a day: cards, listening and reading, then speaking. First, a 10-minute placement finds what you already know.'),
      h('a', { class: 'button primary big', href: '#/placement' }, 'Start placement')));
    return;
  }
  const w = await get('/api/stats').then(s => s.words);
  const m = st.momentum, q = st.queue;
  const [head, sub] = todayHeadline(st);
  const pace = Math.ceil(w.needed_per_day);
  root.replaceChildren(h('section', { class: 'page home' },
    h('p', { class: 'kicker' }, weekdayDate(new Date())),
    h('h1', { class: 'today-head' }, head),
    h('p', { class: 'today-sub' }, sub, q.later ? ` ${plural(q.later, 'more review')} wait for the next days.` : ''),
    h('div', { class: 'actions' },
      h('a', { class: 'button primary big', href: '#/session' }, st.resume ? 'Resume session' : "Start today's session"),
      h('a', { class: 'quiet', href: '#/session?quick=1' }, `${st.config.momentum.quick_minutes}-minute session`),
      h('a', { class: 'quiet', href: '#/talk' }, 'Talk with the tutor')),
    h('div', { class: 'home-streak' },
      h('div', {}, h('h2', { class: 'streak-n' }, streakText(m)),
        h('p', { class: 'muted streak-note' }, h('span', { class: 'minimum' }, minimumText(m.today)), ' ', h('span', { class: 'freezes' }, freezeText(m)))),
      calendarStrip(m.days)),
    ringRow(m.today.rings),
    h('div', { class: 'home-progress' },
      h('p', { class: 'big-number' }, h('b', {}, num(w.started)), ` of ${num(w.target)} words started`),
      h('div', { class: 'meter wide' }, h('div', { style: `width:${(100 * w.started) / w.target}%` }), h('div', { class: 'solid', style: `width:${(100 * w.solid) / w.target}%` })),
      h('p', { class: 'muted' }, `${plural(pace, 'new word')} a day reaches ${num(w.target)} by ${longDate(w.target_date)}.`,
        w.recent_per_day ? ` Lately you start ${num(w.recent_per_day)} a day.` : '')),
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
  } catch (e) {
    console.error(e);
    toast(e.message);
  }
}

window.addEventListener('hashchange', route);
window.addEventListener('pagehide', () => scope && scope.close());
window.addEventListener('unhandledrejection', e => toast(e.reason && e.reason.message ? e.reason.message : String(e.reason)));
route();
