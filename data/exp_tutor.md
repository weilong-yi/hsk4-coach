# Experiment: which conversation tutor backend

`tools/exp_tutor/run.py`, 2026-11-28, on an M5 MacBook with 16 GB, using the learner's real vocabulary (759 known words and introduced cards, from a copy of `study.db`). There were 22 scripted turns per condition: an opening line and 10 learner lines in each of two scenarios (weekend and restaurant), with typical learner mistakes. Latency is the time from the learner's turn to the tutor's reply text being ready. Speaking the reply adds about 1.4 s for a new sentence, which isn't included here. "Unknown" means jieba tokens that aren't covered by the learner's words; erhua, interjections and words the learner said themselves count as known.

| Condition | Median | 90th pct | Unknown words | Off HSK 1-4 | Replies in range | Rewrites | Ends with a question |
|---|---|---|---|---|---|---|---|
| Qwen 2.5 7B (Ollama), prompt only | 1.59 s | 1.95 s | 10.7% | 9 | 64% | 0 | 100% |
| Qwen 2.5 7B (Ollama), checked | 1.20 s | 1.60 s | 3.9% | 0 | 100% | 1 | 86% |
| Codex (`codex exec`, low effort), prompt only | 3.66 s | 4.30 s | 4.2% | 3 | 86% | 0 | 100% |
| Codex, checked | 3.82 s | 6.93 s | 1.6% | 0 | 100% | 4 | 95% |

"In range" means no word outside HSK 1–4 and at most 2 new HSK words. "Checked" rewrites a reply that fails, up to twice.

**Quality.** A Codex (OpenAI) judge scored the 8 transcripts blind, without knowing the backend (`exp_tutor/judge.md`). Each transcript was rated 1–5 on level, naturalness, recast quality and keeping the learner talking, for a total out of 20:

| Backend | Weekend | Restaurant |
|---|---|---|
| Qwen, prompt only | 8 | 10 |
| Qwen, checked | 10 | 11 |
| Codex, prompt only | 17 | 18 |
| Codex, checked | 18 | 15 |

Qwen's recasts scored 1 out of 5 every time. After a few turns its `fix` field held unrelated sentences, for example a recap of the previous weekend given as the correction of "下个周末我想去看电影". A wrong correction teaches a mistake.

**Decision:** Codex, checked. The checker brings unknown words down to 1.6% with no words outside HSK 1–4, and the recasts are accurate. It costs about 2.5 s more per turn than Qwen. Qwen stays installed as the fallback when Codex is unreachable or out of quota (`app/conversation.py`).

**Not measured here:** real-microphone recognition, the press-to-talk vs hands-free trial (that needs the learner's own timed use), and full turn latency including speech.

## Round 2: Codex vs Gemini (2026-11-28)

The learner has a Google AI Pro subscription. Gemini CLI now refuses personal AI Pro accounts ("This client is no longer supported for Gemini Code Assist for individuals"), so Gemini runs through Antigravity CLI (`agy -p`, sandboxed, with `--json-schema`). Each call carries about 19,000 tokens of Antigravity's own agent setup, which is most of its delay. I timed one reply per model, with low effort:

| Model | Seconds |
|---|---|
| 3.8 Flash | 7.4–7.8 |
| 4 Hydrogen | 8.0–8.3 |
| 4 Neon | 10.6–11.8 |
| 4 Carbon | 9.9–16.6 |
| 4 Argon | 13.4–21.0 |

The two fastest ran the same 22-turn test as Codex, with the check on (`exp_tutor/round2/`):

| Condition | Median | 90th pct | Unknown words | Off HSK 1-4 | In range | Rewrites |
|---|---|---|---|---|---|---|
| Codex | 3.68 s | 4.26 s | 2.6% | 0 | 100% | 3 |
| Gemini 3.8 Flash (agy) | 6.97 s | 7.71 s | 2.9% | 0 | 100% | 3 |
| Gemini 4 Hydrogen (agy) | 8.71 s | 10.14 s | 0.5% | 0 | 100% | 0 |

**Quality.** Three judges scored the six transcripts under shuffled labels: Claude (Anthropic), Codex (OpenAI) and Gemini 4 Carbon (Google). The mapping was revealed after scoring (`round2/blind/mapping.json`; each judge's report is `round2/judge-*.md`). Totals are out of 40, from two transcripts × 20:

| Backend | Claude | Codex | Gemini | Sum (of 120) |
|---|---|---|---|---|
| Codex | 33 | 31 | 29 | **93** |
| Gemini 4 Hydrogen | 28 | 29 | 25 | 82 |
| Gemini 3.8 Flash | 29 | 23 | 23 | 75 |

All three judges put Codex first, including Gemini judging its own transcripts. Gemini's specific failures:
- Flash made unneeded recasts that changed the meaning: it rewrote 买单 to 结账, although 买单 is natural Beijing usage, and turned "不能吃辣" into "微辣就行".
- Flash asked odd questions, such as "您想怎么做这个菜？" to a diner.
- Hydrogen missed obvious recasts (走路→散步, 很好吃的) and once nested raw JSON inside a spoken reply.

**Final decision: Codex** (`app/config.json` `conversation.backend`). It scored best with all three judges and is twice as fast. The fallbacks, in order, are Gemini 3.8 Flash through agy (slower, but its corrections are usable), then local Qwen (offline; corrections unreliable).

**Fixes from this round:**
- `parse_reply` unwraps nested JSON and strips braces, so formatting is never read aloud.
- A new prompt rule says "react first; never ask the same question twice". It fixed Codex asking "您想喝什么茶？" four times. In a re-run with the rule (`round2/after-fix/`), it asked once. Median latency was 3.86 s, with 2.6% unknown words.

## Round 3: faster Gemini with a live session (2026-11-28)

A one-shot `agy -p` costs about 3 s of startup on every call, and `--json-schema` added a second model turn: 19,000 tokens instead of 10,000. Antigravity's `--input-format stream-json` keeps one process open and remembers the conversation, so `app/tutor.py` now keeps one `agy` session per conversation (`AgyPool`):
- Each turn sends only the learner's new line.
- The reply's JSON is parsed from the text, without `--json-schema`.
- Gemini reuses its cached context.
- A session idle for 10 minutes is closed, with at most 4 open.
- A session that died is restarted with the whole transcript.

Same 22-turn test, with the check on (`exp_tutor/round3/`):

| Condition | Median | 90th pct | Unknown words | Off HSK 1-4 | In range | Rewrites |
|---|---|---|---|---|---|---|
| Gemini 3.8 Flash, session | 2.64 s | 7.44 s | 2.5% | 0 | 100% | 5 |
| Gemini 4 Hydrogen, session | 2.94 s | 3.89 s | 0.5% | 0 | 100% | 0 |
| Codex (round 2, after the fix) | 3.86 s | 6.73 s | 2.6% | 0 | 100% | 4 |

The opening line costs about 4–5 s while the session starts.

**Quality, blind, three judges** (`round3/judge-*.md`, `round3/blind/mapping.json`). Totals are out of 40, from two transcripts × 20:

| Backend | Claude | Codex | Gemini | Sum (of 120) |
|---|---|---|---|---|
| Codex | 34 | 34 | 29 | **97** |
| Gemini 4 Hydrogen, session | 30 | 32 | 30 | 92 |
| Gemini 3.8 Flash, session | 30 | 29 | 29 | 88 |

The session made Gemini more coherent: Hydrogen went from 82 to 92. Codex still writes the most accurate recasts, for example 散了会儿步. Gemini's misses were unneeded edits (买单→结账) and off-topic questions about the service in the middle of an order.

**Decision unchanged:** Codex stays the tutor, for the best recasts with all three judges. Gemini 4 Hydrogen in a live session is now the first fallback, and the fastest option at a median of 2.9 s. To prefer speed, set `conversation.backend` to `"agy"` in `app/config.json`.

## Change: Codex removed (2026-11-28)

The learner's ChatGPT plan ends on 9 December 2026, so Codex is no longer a tutor option. The tutor is now Gemini 4 Hydrogen in a live `agy` session, the second-best in round 3 (92/120, median 2.9 s), with local Qwen as the offline fallback. The Codex results above are kept as the record of how the options compared.

## Latency: Send to the tutor's voice (2026-11-28)

`tools/exp_tutor/latency.py` drives the real page in headless Chrome: 10 press-to-talk turns in the restaurant scenario, with Gemini 4 Hydrogen in a session. It measures the time from pressing Send to the reply's first sound. The scripted recognizer takes an assumed 800 ms to finalize, because real Chrome's delay can't be measured headless.

| Code | Run 1 median | Run 2 median | 90th pct (run 1 / run 2) |
|---|---|---|---|
| Before | 5.02 s | 5.69 s | 5.85 / 7.31 s |
| After | 3.97 s | 4.64 s | 5.14 / 5.06 s |

The new code is about 1 s faster per turn. The changes:
- **Recognizer wait.** After Send, the page waits at most 0.5 s for Chrome's recognizer, down from 1.5 s, then uses the words it has already heard.
- **Streamed voice.** The server answers as soon as the tutor's text is ready. `/tts` streams Yunxi's audio as it arrives and caches the clip when complete, instead of the server synthesising the whole clip before replying.
- **Hands-free.** It sends after 0.7 s of silence once Chrome has finalized the words, and still waits 1.6 s while Chrome is mid-guess. That saves about 0.9 s per hands-free turn on top of the table above.

Where the remaining time goes, per turn: 0.5 s finalize, 2.0–4.3 s for Gemini to write the reply, and 1.0–1.3 s until the first sound plays (the voice service's first chunk plus Chrome buffering).
