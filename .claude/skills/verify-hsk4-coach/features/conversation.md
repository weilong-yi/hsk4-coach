# Conversation (voice tutor)

The learner picks a situation (weekend, restaurant, directions, taxi, hobbies, home) and talks with a tutor. The tutor speaks first in Yunxi's voice, with its text hidden until asked. The learner answers by voice, either press-to-talk (Space to start and to send) or hands-free (the mic opens after the tutor speaks and sends after a 1.6 s pause). Each reply is checked against the learner's words (`app/tutor.py`, jieba plus `known` and introduced cards). A reply with words outside HSK 1–4, or more than 2 new HSK words, is rewritten. Every turn is a `converse` event with its WAV, and it fills the speak ring.

## Sub-features

- `talk-picker` `#/talk` lists the scenarios; Home has **Conversation** and the nav has **Talk**.
- `talk-open` choosing a scenario logs an `open` event and puts the `C…` conversation id in the URL.
- `talk-turn` a spoken turn saves `recordings/<C…>/turn-N.wav` and logs a `converse` event with transcript, reply, `fix` (the recast), `check`, `backend`, `ms`, `tts_ms` and `mode`.
- `talk-recast` a learner line with a mistake shows **Better: …** under it.
- `talk-handsfree` with **Hands-free** on, the mic opens after the reply and sends after a pause.
- `talk-resume` reloading `#/talk/<scenario>/<C…>` rebuilds the same conversation from the event log.
- `talk-summary` **Finish** shows turns, speaking seconds, the learner's share of characters, recasts, and new words with **Add to my cards**.
- `talk-ring` turns with a WAV count towards the Speak ring (`app/momentum.py`, `RING_OF["converse"]`).

## How to get to it (user POV)

- Home → **Conversation**, or **Talk** in the top bar (`#/talk`).

## Driving it

Preconditions:

- A tutor backend. The default is `agy` (`app/config.json` `conversation.backend`): Antigravity CLI at `~/.local/bin/agy`, signed in; check with `agy models`. It keeps one live session per conversation (`tutor.AGY_POOL`). The fallback (`conversation.fallbacks`) is Ollama with `qwen2.5:7b` pulled (`brew services start ollama`; check with `curl -s localhost:11434/api/tags`).
- Placement done, so the learner has known words. With an empty DB every reply is "unknown" and is rewritten twice.

Steps:

- **verify.py.** `V drive <RUN> talk` after `V drive <RUN> placement`. It runs the same journey on the run's own server and saves `talk.json`: the screenshots, the DB delta (`converse` +3), and a `talk` block with the conversation id, backend per turn, tutor ms, replies and unknown-word rate.
- **e2e.** `.venv/bin/python app/e2e.py` runs `conversation_journey`: press-to-talk turn, reload, hands-free turn, Finish, Add to my cards. Screenshots are `40-`…`44-talk-*`.
- **API.** `POST /api/converse/start {scenario}`, then `POST /api/converse/turn {session_id, scenario, transcript, wav_b64}`, then `POST /api/converse/summary {session_id}`.
- **Proof.** `converse` events `open, turn-1, …` for the session; each turn has a WAV on disk, a reply, and `check.unknown_rate`. Momentum's speak count goes up by the number of turns with a WAV.

## Gotchas

- The recognizer in headless Chrome is the scripted stand-in (`FAKE_RECOGNITION`). Real-mic recognition, and how the tutor handles real misrecognitions, is verified only by the learner speaking.
- Tutor replies are model output, so assert on structure (counts, fields, WAVs), never on exact text.
- The server answers as soon as the tutor's text is ready, and `/tts` streams the voice (`tts.stream`). `tools/exp_tutor/latency.py` measures Send → first sound in the real page; the page records stages in `window.__talkTimings`.
