// Conversation: talk with the tutor (app/tutor.py) in one of a few everyday situations.
// The tutor speaks first; its text stays hidden until you ask (listen first). You answer by voice:
// press-to-talk (Space starts and stops) or hands-free (the mic opens after the tutor speaks and sends after a pause).
// Every turn is saved with its WAV; the URL carries the conversation id, so a reload continues it.
import { get, post } from './api.js';
import { speak, stopAudio } from './audio.js';
import { Attempt, errorMessage, blobToBase64 } from './speech.js';
import { h, kbd, toast, pct } from './ui.js';
import { pinyin } from './pinyin.js';

const PAUSE_MS = 1600;   // hands-free: send after this long with no new words while Chrome is still guessing (interim)
const FINAL_PAUSE_MS = 700;  // ...or this long once Chrome has finalized everything heard (end of utterance)
const FINALIZE_MS = 500;  // after Send, wait at most this long for the recognizer; its interim words are kept anyway
window.__talkTimings = [];  // per turn: send -> reply text -> first sound (ms), read by app/e2e.py
const MAX_TURN_MS = 30000;
const setting = (k, d) => (localStorage.getItem(`talk.${k}`) ?? d) === 'true';
const save = (k, v) => localStorage.setItem(`talk.${k}`, String(v));

function parseHash() {
  const [, scenario, sid] = location.hash.replace(/\?.*$/, '').split('/').slice(1);
  return { scenario: scenario && decodeURIComponent(scenario), sid };
}

async function picker(root) {
  const { scenarios } = await get('/api/converse/scenarios');
  root.replaceChildren(h('section', { class: 'panel' },
    h('h1', {}, 'Conversation'),
    h('p', { class: 'muted' }, 'Talk with a tutor who keeps to the words you know, plus one or two you are learning. It speaks first; listen, then answer out loud. Each spoken turn counts towards today\'s Speak ring.'),
    h('div', { class: 'scenarios' }, scenarios.map(s =>
      h('a', { class: 'scenario', href: `#/talk/${s.id}` }, h('span', { class: 'hanzi md' }, s.zh), h('span', {}, s.title))))));
}

function toggleSetting(key, label, def, onChange) {
  const input = h('input', { type: 'checkbox', checked: setting(key, def) });
  input.addEventListener('change', () => { save(key, input.checked); onChange && onChange(input.checked); });
  return h('label', { class: 'toggle' }, input, ' ', label);
}

export async function talkScreen(root, scope) {
  const { scenario, sid } = parseHash();
  if (!scenario) return picker(root);

  const log = h('div', { class: 'talk-log', 'aria-live': 'polite' });
  const status = h('p', { class: 'muted status' });
  const live = h('div', { class: 'live' });
  const recBtn = h('button', { class: 'record big-record', onclick: () => toggle() });
  let pending = null;  // timings of the turn waiting for its reply to start playing
  let state = 'loading', attempt = null, convo = null, auto = setting('auto', false), lastUpdate = 0, lastReply = null;
  const tutorTurns = [];

  const render = () => {
    recBtn.replaceChildren(state === 'recording' ? '■ Send ' : '● Talk ', kbd('Space'));
    recBtn.disabled = !['ready', 'recording'].includes(state);
    recBtn.classList.toggle('on', state === 'recording');
    status.textContent = {
      loading: 'The tutor is getting ready…', ready: auto ? 'Your turn. Press Space or Talk to answer.' : 'Your turn: press Space, speak, press Space again to send.',
      starting: 'Starting the microphone…', recording: auto ? 'Listening… pause when you have finished.' : 'Listening… press Space to send.',
      thinking: 'The tutor is thinking…', speaking: 'The tutor is speaking. R replays it, T shows the text.', done: '',
    }[state];
  };
  const set = s => { state = s; render(); };

  function tutorBubble(t) {
    const veiled = !setting('text', false);
    const text = h('p', { class: `hanzi talk-text${veiled ? ' veiled' : ''}`, 'aria-hidden': veiled ? 'true' : null, title: veiled ? 'Show text' : null }, t.reply);
    const show = () => { text.classList.remove('veiled'); text.removeAttribute('aria-hidden'); text.removeAttribute('title'); reveal.remove(); };
    text.addEventListener('click', show);
    const reveal = h('button', { class: 'small', onclick: show }, 'Show text ', kbd('T'));
    const bubble = h('div', { class: 'bubble tutor' },
      h('div', { class: 'row' }, h('button', { class: 'small', 'aria-label': 'Replay', onclick: () => play(t.reply) }, '▶'), veiled ? reveal : null),
      text,
      t.new && t.new.length ? h('p', { class: 'muted' }, 'New: ', t.new.join(' ')) : null);
    bubble.reveal = show;
    tutorTurns.push(bubble);
    return bubble;
  }

  function learnerBubble(t) {
    return h('div', { class: 'bubble me' },
      t.transcript ? h('p', { class: 'hanzi talk-text' }, t.transcript) : h('p', { class: 'warn' }, errorMessage(t.error || 'empty')),
      t.fix && t.fix.replace(/[^一-鿿]/g, '') !== t.transcript.replace(/[^一-鿿]/g, '')
        ? h('p', { class: 'fix' }, h('span', { class: 'muted' }, 'Better: '), h('span', { class: 'hanzi' }, t.fix)) : null);
  }

  function append(t) {
    if (t.item !== 'open') log.append(learnerBubble(t));
    if (t.reply) { log.append(tutorBubble(t)); lastReply = t.reply; }
    log.lastElementChild && log.lastElementChild.scrollIntoView({ block: 'nearest' });
  }

  async function play(text) {
    stopAudio();
    set('speaking');
    await speak(text, { rate: 0.9, onStart: () => { if (pending) { pending.sound_ms = Math.round(performance.now() - pending.t0); window.__talkTimings.push(pending); pending = null; } } });
    if (scope.closed || state !== 'speaking') return;
    set('ready');
    if (auto) start();
  }

  async function start() {
    if (state === 'speaking') stopAudio();
    const a = new Attempt(x => {
      if (x !== attempt) return;
      lastUpdate = performance.now();
      live.replaceChildren(h('span', { class: 'muted' }, 'Heard: '), x.transcript || '…');
      if (x.error && x.error !== 'empty') live.append(h('p', { class: 'warn' }, errorMessage(x.error)));
    });
    attempt = a;
    a.tStart = performance.now();
    set('starting');
    live.replaceChildren(h('span', { class: 'muted' }, 'Heard: …'));
    try {
      await a.start();
    } catch (e) {
      if (a !== attempt) return;
      a.release();
      set('ready');
      live.replaceChildren(h('p', { class: 'warn' }, errorMessage(e.name === 'NotAllowedError' ? 'not-allowed' : e.name === 'NotFoundError' ? 'audio-capture' : e.message)));
      return;
    }
    if (a !== attempt || scope.closed) return a.release();
    lastUpdate = performance.now();
    set('recording');
    const watch = setInterval(() => {
      if (attempt !== a || state !== 'recording') return clearInterval(watch);
      const idle = performance.now() - lastUpdate, total = performance.now() - a.tStart;
      const pause = a.transcript && !a.interim ? FINAL_PAUSE_MS : PAUSE_MS;
      if (total > MAX_TURN_MS || auto && a.transcript && idle > pause) { clearInterval(watch); send(); }
    }, 200);
    scope.defer(() => clearInterval(watch));
  }

  async function send() {
    const a = attempt;
    set('thinking');
    const tSend = performance.now();
    const r = await a.stop(FINALIZE_MS);
    live.replaceChildren();
    const t0 = performance.now();
    let t;
    try {
      t = await post('/api/converse/turn', {
        session_id: convo.session_id, scenario, transcript: r.transcript, error: r.error, ms: Math.round(performance.now() - a.tStart),
        wav_b64: await blobToBase64(r.blob), extra: { rec_ms: r.recMs, mode: auto ? 'auto' : 'press' },
      });
    } catch (e) {
      toast(e.message);
      return set('ready');
    }
    if (scope.closed) return;
    append(t);
    if (!t.reply) return set('ready');
    pending = { t0: tSend, finalize_ms: Math.round(t0 - tSend), reply_ms: Math.round(performance.now() - tSend), tutor_ms: t.ms, backend: t.backend };
    play(t.reply);
  }

  function toggle() {
    if (state === 'recording') send();
    else if (state === 'ready' || state === 'speaking') start().catch(e => toast(e.message));
  }

  async function finish() {
    if (attempt) attempt.release();
    stopAudio();
    set('done');
    const s = await post('/api/converse/summary', { session_id: convo.session_id });
    const boxes = s.words.map(w => ({ w, box: h('input', { type: 'checkbox', checked: true }) }));
    const addBtn = h('button', { class: 'primary', onclick: async () => {
      const { added } = await post('/api/converse/cards', { words: boxes.filter(b => b.box.checked).map(b => b.w.w) });
      addBtn.disabled = true;
      addBtn.textContent = added.length ? `Added ${added.length} to your cards` : 'Nothing new to add';
    } }, 'Add to my cards');
    root.replaceChildren(h('section', { class: 'panel' },
      h('h1', {}, 'Conversation complete'),
      h('div', { class: 'tiles' },
        h('div', { class: 'tile' }, h('div', { class: 'label' }, 'Your turns'), h('div', { class: 'value' }, s.turns), h('div', { class: 'sub' }, `${s.seconds} s of speaking`)),
        h('div', { class: 'tile' }, h('div', { class: 'label' }, 'Your share of the talk'), h('div', { class: 'value' }, pct(s.my_share)), h('div', { class: 'sub' }, `${s.my_chars} of ${s.my_chars + s.tutor_chars} characters`))),
      s.fixes.length ? h('div', {}, h('h3', {}, 'Better ways to say it'),
        h('ul', { class: 'fixes' }, s.fixes.map(f => h('li', {}, h('div', { class: 'hanzi said' }, f.said), h('div', { class: 'hanzi' }, h('span', { class: 'muted' }, 'Better: '), f.fix))))) : h('p', { class: 'muted' }, 'No corrections this time.'),
      s.words.length ? h('div', {}, h('h3', {}, 'Words to learn'),
        h('ul', { class: 'word-picks' }, boxes.map(({ w, box }) => h('li', {}, h('label', {}, box, ' ', h('span', { class: 'hanzi' }, w.w), ' ', pinyin(w.num), ' ', h('span', { class: 'muted gloss' }, w.en))))),
        addBtn) : null,
      h('div', { class: 'row end' }, h('a', { class: 'button', href: '#/talk' }, 'Another conversation'), h('a', { class: 'button primary', href: '#/home' }, 'Home'))));
  }

  scope.defer(() => { if (attempt) attempt.release(); });
  scope.keys({
    ' ': toggle,
    r: () => { if (lastReply && state !== 'recording' && state !== 'thinking') play(lastReply); },
    t: () => { const last = tutorTurns.at(-1); if (last) last.reveal(); },
  });

  root.replaceChildren(h('section', { class: 'panel talk' },
    h('div', { class: 'row' }, h('h1', {}, 'Conversation'), h('span', { class: 'muted', id: 'talk-title' })),
    log,
    h('div', { class: 'talk-controls' }, status, live, h('div', { class: 'row center' }, recBtn)),
    h('div', { class: 'row end' },
      toggleSetting('auto', 'Hands-free', false, v => { auto = v; render(); }),
      toggleSetting('text', 'Show text', false, v => v && tutorTurns.forEach(b => b.reveal())),
      h('button', { onclick: () => finish() }, 'Finish'))));
  render();

  try {
    convo = await post('/api/converse/start', { scenario, session_id: sid });
  } catch (e) {
    status.textContent = '';
    log.replaceChildren(h('p', { class: 'warn' }, `The tutor is not available: ${e.message}. Check that Antigravity is signed in (run ~/.local/bin/agy once) or start Ollama (brew services start ollama).`));
    return;
  }
  if (scope.closed) return;
  if (!sid) history.replaceState(null, '', `#/talk/${scenario}/${convo.session_id}`);
  document.getElementById('talk-title').replaceChildren(h('span', { class: 'kai' }, convo.zh), ' ', convo.title);
  convo.turns.forEach(append);
  if (convo.turns.at(-1).reply) play(lastReply);
  else set('ready');
}
