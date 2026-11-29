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
