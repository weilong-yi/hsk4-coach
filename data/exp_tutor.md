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
