# HSK 4 Coach

A local study app for passing the new-format HSK 4 (HSK 3.0, 2025 syllabus, 1,950 words) with 30 minutes a day. It runs on your own computer and keeps your progress in a local SQLite file.

- **Placement test** (about 10 minutes): vocabulary with made-up words to catch guessing, listening, tones and timed reading. It marks what you know and queues the rest as flashcards.
- **Daily 30-minute session** in three timed blocks: FSRS flashcards, listening and reading at about 97% known words, and shadowing scored by speech recognition. Leave mid-session and it resumes where you stopped.
- **Audio** from native Tatoeba recordings when available, otherwise a neural voice that pronounces Beijing erhua.
- **Speaking scores** that measure whether you were understood, accept homophones and Beijing erhua, and never claim to judge tones.
- **Conversation**: a spoken tutor for everyday situations that keeps to the words you know, corrects you by recasting, and turns new words into cards. It uses Gemini through Antigravity CLI on your Google account, with local Qwen through Ollama as the offline fallback.
- **Showing up**: a 5-minute session that counts as a study day, three daily rings, a streak with freezes instead of resets, an if-then plan with a macOS reminder, and session feedback built from real progress. Reviews cap at 60 a day, so a comeback after a break stays a normal-sized session.
- **Progress**: a progress page, weekly report with streak and days met, and the pace needed to reach 1,950 words by 1 June 2027.
- **Graph page**: any word's characters, components and sound family as an interactive graph, coloured by what you know.
- **Obsidian graph**: the same graph as linked notes in your Obsidian vault.

**To learn how to use it, read the [user guide](docs/GUIDE.md).**

## Run it

Needs macOS or Linux, Python 3.12, [uv](https://github.com/astral-sh/uv), and Google Chrome for the speech features.

```sh
uv venv -p 3.12 .venv
uv pip install --python .venv/bin/python -r app/requirements.txt praat-parselmouth
```

Download the raw data into `data/raw/`, then build the corpus (about 25 s):

```sh
mkdir -p data/raw && cd data/raw
curl -LO https://raw.githubusercontent.com/drkameleon/complete-hsk-vocabulary/main/complete.json && mv complete.json hsk_complete.json
for f in per_language/cmn/cmn_sentences.tsv.bz2 per_language/eng/eng_sentences.tsv.bz2 sentences_with_audio.tar.bz2 links.tar.bz2; do
  curl -LO "https://downloads.tatoeba.org/exports/$f"; done
curl -L -o cedict.txt.gz https://www.mdbg.net/chinese/export/cedict/cedict_1_0_ts_utf-8_mdbg.txt.gz
curl -L -o makemeahanzi_dictionary.txt https://raw.githubusercontent.com/skishore/makemeahanzi/master/dictionary.txt  # for the Obsidian export
cd ../.. && .venv/bin/python tools/build_corpus.py
```

Start the app and open http://localhost:8766, then follow the [user guide](docs/GUIDE.md):

```sh
.venv/bin/python -m app.server
```

For Conversation, install [Antigravity CLI](https://antigravity.google/docs/cli/install) and sign in once by running `agy`. For the offline fallback: `brew install ollama && brew services start ollama && ollama pull qwen2.5:7b`.

Saving a plan on Home installs a daily reminder (a LaunchAgent in `~/Library/LaunchAgents/`). Remove it with `.venv/bin/python -m app.reminder --uninstall`.

Your study history lives in `data/study.db` and `data/recordings/`. Both stay on your machine and are not tracked by git, so back them up yourself.

## Obsidian graph

Set your vault name in `app/config.json` (`obsidian.vault`, `obsidian.folder`). Usage is in the [user guide](docs/GUIDE.md#8-use-the-obsidian-graph).


`.venv/bin/python -m app.obsidian` mirrors HSK 1-4 into the Obsidian vault named in `app/config.json` (`obsidian.vault`, `obsidian.folder`): one note per word, character and shared component, with typed links in properties (`characters`, `components`, `sound_part`, `meaning_part`, `sound_family`, `in_words`), example sentences, card state as `state/...` tags, and a `HSK words.base` view. Anything under `## My notes` is yours and is never overwritten. The server re-exports after each session block, but only for the real `data/study.db`. The lookup popup has an "Open in Obsidian" link.

## Check it

- `.venv/bin/python app/e2e.py` drives placement, a 5-minute session, a full session, session resume, stats, the plan and the review cap in headless Chrome against throwaway databases.
- `.venv/bin/python -m app.test_conversation` unit-tests the tutor's vocabulary check, rewrites, conversation log and speak ring.
- `.venv/bin/python -m app.test_momentum` unit-tests the study day, rings, minimum, streak and freezes.
- `.claude/skills/verify-hsk4-coach/` launches isolated instances and keeps evidence (see its `SKILL.md`).
- `tools/weekly.py` prints a progress report from the study database.

## Experiments behind the design

- `tools/exp_coverage.py`: reading bundles at 97% known words, and how many new words can be taught in context.
- `tools/exp_speech/`, results in `data/exp_speech.md`: speech-to-text does not catch tone errors, so shadowing is scored as "understood", not as a tone check.
- `tools/exp_tutor/`, results in `data/exp_tutor.md`: local Qwen, Gemini (via Antigravity) and Codex as the conversation tutor, with three blind judges. The app uses Gemini 4 Hydrogen in a live session (median 2.9 s per reply).
- `tools/exp_erhua/`: which voice pronounces erhua. The app uses a neural voice that r-colours all 12 test words.

## Data and services

- HSK word list: [drkameleon/complete-hsk-vocabulary](https://github.com/drkameleon/complete-hsk-vocabulary), MIT licence, see `data/LICENSE-complete-hsk-vocabulary`. `data/words.json` is derived from it.
- Example sentences and native audio: [Tatoeba](https://tatoeba.org), CC BY 2.0 FR; audio licences vary per recording. Downloaded locally, not redistributed here.
- Character decompositions and sound/meaning components: [Make Me a Hanzi](https://github.com/skishore/makemeahanzi). Downloaded locally, not redistributed here.
- Dictionary glosses: [CC-CEDICT](https://www.mdbg.net/chinese/dictionary?page=cc-cedict), CC BY-SA 4.0. Downloaded locally, not redistributed here.
- Word frequency: [wordfreq](https://github.com/rspeer/wordfreq).
- Conversation tutor: [Antigravity CLI](https://antigravity.google) (Gemini, through your Google account), or [Qwen 2.5](https://ollama.com/library/qwen2.5) run locally by [Ollama](https://ollama.com).
- Study characters are set in Kai (楷体), the regular script textbooks use. The server reads macOS's preinstalled Kai font in place at `/fonts/kai.ttf`; it is not copied or redistributed. Elsewhere the page falls back to Kaiti SC, then PingFang.
- Speech: synthesis through Microsoft's online neural voices via [edge-tts](https://github.com/rany2/edge-tts); recognition through the browser's Web Speech API (Chrome sends audio to Google).
