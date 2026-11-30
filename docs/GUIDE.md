# Using HanziPace

This guide is for the learner. It covers starting the app, choosing your goal, the placement test, the daily 30-minute session, speaking practice, the 5-minute minimum and your streak, progress, conversation practice, the Obsidian graph, and what to do when something goes wrong. For installation, see the [README](../README.md).

## Start the app

From the project folder:

```sh
.venv/bin/python -m app.server
```

Then open **http://localhost:8766** in Chrome or Safari. Keep the terminal open while you study; closing it stops the app. Your progress is saved as you go, so you can stop at any time.

Use `localhost`, not a file path. The microphone only works on a `localhost` address.

### On your phone

Start the app with `--lan`:

```sh
.venv/bin/python -m app.server --lan
```

It prints a Wi-Fi address such as `http://192.168.1.20:8766`. Open it on a phone on the same Wi-Fi, then use **Add to Home Screen** to get a HanziPace icon. The Mac has to stay on with the app running.

The microphone needs HTTPS or `localhost`, so on the phone Speak and Conversation do not work. Use the phone for Cards and Listen & read, and the Mac for speaking. Both read the same progress file, so a session counts wherever you do it.

## Choose your goal

The goal is an HSK level and a date, shown as, for example, "HSK 4 by June 2027". Each level includes all the levels below it:

| Goal | Words |
|---|---|
| HSK 1 | 294 |
| HSK 2 | 491 |
| HSK 3 | 978 |
| HSK 4 | 1,950 |
| HSK 5 | 3,497 |
| HSK 6 | 5,181 |
| HSK 7-9 | 10,057 |

Before the placement test, Home shows the level and date at the top. Set them there first, because the test only asks about levels up to your goal. Later, change the goal with the level and date picker under your word count on Home or Progress, then click **Update**.

Changing the goal never touches words you have started or marked as known. Raising it adds the new level's words as new cards. Lowering it removes the higher-level cards you have not started yet. Home, Progress, the pace and the Obsidian notes all follow the new goal.

## 1. Take the placement test (once, about 10 minutes)

The first time you open the app, Home shows **Start placement**. The test decides which words you already know and which become flashcards.

| Part | What you do | Keys |
|---|---|---|
| Vocabulary | Say whether you know each word, drawn from every level up to your goal: about 35 words for HSK 1 and up to 99 for higher goals. 15 of them are made up, to catch guessing. | **Y** yes, **N** no (or → and ←) |
| Quick check | Pick the meaning of 5 words you said you knew. | **1**–**4**, then **Enter** |
| Listening | Hear 10 sentences and pick what each one means. | **Space** replay, **1**–**4**, **Enter** |
| Tones | Hear 12 two-syllable words and pick each syllable's tone. | **Space** replay, **1**–**4** per syllable, **Enter** |
| Timed reading | Read a short text, then answer 3 questions about it. | **Enter** when finished reading |

Answer honestly. Saying yes to a word you only half know marks it as known and you will never review it. If you are unsure, say no; the app will teach it.

At the end, **Your starting profile** shows your estimate for each HSK level up to your goal, words known, and your listening, tone and reading scores. You can take it again later with **Retake placement** at the bottom of **Progress**.

## 2. Do the daily session (30 minutes)

Click **Start today's session** on Home. The headline above it says what today holds, such as "15 reviews and 8 new words today". The session has three timed blocks. Each block has its own timer at the top right; when it reaches zero, finish the current item and the next block starts. **Skip this block** moves on early.

### Cards (8 minutes)

Flashcards scheduled by FSRS, a spaced-repetition method: words come back just before you would forget them. Reviews come first, then up to 8 new words a day. New words fill in the lowest level first, most common words first within each level, so you finish the HSK 2 words you don't know before you start on HSK 4. Reviews stop at 60 a day (see section 3).

1. Listen to the word and try to recall its meaning before looking.
2. Press **Space** to reveal the characters, pinyin, meaning and an example sentence.
3. Rate how well you remembered it:

| Key | Rating | Use it when |
|---|---|---|
| **1** | Again | You did not remember it |
| **2** | Hard | You remembered it with effort |
| **3** | Good | You remembered it normally |
| **4** | Easy | It was instant |

Each button shows when the card will come back. **R** replays the word, **E** plays the example sentence.

### Listen & read (12 minutes)

Sentences chosen so that about 97% of their words are ones you know, with a few new ones mixed in.

1. Listen first, without the text. Press **Space** to replay or **S** to hear it slower.
2. Press **Y** if you understood it, **N** if not. Be honest: this is your listening score.
3. The text appears. Click any word you are unsure of to see its pinyin and meaning. HSK words you look up become flashcards. **Esc** closes the popup.
4. **T** shows the English translation. **Enter** goes to the next sentence.

The word popup also has **Show in graph** (see section 6) and **Open in Obsidian**, which opens that word's note in your vault (see section 8).

### Speak (10 minutes)

Shadowing: you repeat sentences from today's listening out loud.

1. Press **Space** to hear the sentence (**S** for slower).
2. Press **R**, say the sentence, then press **R** again to stop.
3. The app shows what speech recognition heard, colours each character green (understood) or red (missed), and gives a percentage.
4. **R** to try again, **Enter** for the next sentence.

What the score means:

- It measures whether you were **understood**, not whether your tones were perfect. Speech recognition guesses the most likely words, so it forgives small tone mistakes. Use the model audio for tones.
- Homophones count: if you say 她 and it hears 他, both are *tā*, so it counts.
- Beijing speech counts. 这儿 for 这里 (and 那儿, 哪儿) is accepted, adding 儿 costs nothing, and an erhua 儿 is never marked missed, because recognisers often drop it.

The first time, the browser asks for microphone access; allow it. In Chrome, your voice is sent to Google to be transcribed. Every attempt is also saved on your computer in `data/recordings/`.

### Leaving in the middle

You can click Home or Progress, reload, or close the tab. Your session is kept. While you are in a session, the top bar shows **Session**. Home will say **Pick up where you left off**, name the block that is next, and show **Resume session**; the block continues with its remaining time and your earlier answers. A session older than 12 hours starts fresh.

## 3. Keep showing up: the 5-minute minimum, rings and streak

A short day still counts. The top of Home shows today's three rings:

| Ring | Fills with | Full at | Counts as today's minimum at |
|---|---|---|---|
| Cards | card reviews | 20 | 10 |
| Listen | sentences you answered with **Y** or **N** | 15 | 8 |
| Speak | shadowing attempts with a saved recording | 5 | 3 |

- **Today's minimum** is met as soon as any one ring is half full: its arc reaches the small tick. Below the streak, Home says what would do it, for example "10 cards would count today", or "Today's minimum is met."
- **5-minute session** (next to **Start today's session** on Home) is one 5-minute cards block, enough for the 10 cards that meet the minimum. It is a session of its own: your 30-minute session is still there to start or resume.
- **A study day starts at 4 a.m.** Studying at 1:30 at night counts for the day before.
- **Streak** is the number of days you met the minimum. It is plain counting: no points, nothing to buy.
- **Freezes.** Seven met days in a row earn a freeze, and you can keep two. A missed day uses a freeze: the day shows as frozen and the streak carries on. With no freeze left, the streak starts again at 0. Today never breaks your streak; it joins once you meet the minimum.
- **The calendar strip** shows up to four weeks, Monday to Sunday, starting from the week you began: solid squares for met days, striped for frozen, grey for missed, an outline around today, and small dots for the days still to come. Hover a square for its date.

### After each session

**Session complete** shows what changed, all counted from your answers:

- Today's rings and streak, with **+1 today** when this session met the minimum.
- **Moved forward**: words you rated Good or Easy that are now in review, which means FSRS will next show them days from now instead of minutes.
- **New words** you started, and how many reviews you remembered.
- **Listening understood** over the last 7 days compared with the 7 days before.

Click a word to open it in the graph.

### Coming back after a break

Reviews stop at 60 a day. When you reach that, the cards block says "Today's reviews are done; N more are spread over the next days." The backlog comes back over the following days, so the first session after a break is a normal size. New words come after due reviews, so they wait while a backlog is left. Home's **Reviews due** tile shows today's share and how many wait for later.

### Your plan and the reminder

Under the calendar, **Plan** turns your study time into one sentence: pick a time and something you already do every day, such as "after dinner at my desk", and click **Save plan**. Home then shows "If it's 19:30 after dinner at my desk, I study." Click **Edit** to change it.

Saving the plan also sets a reminder on this Mac. At that time each day it shows a notification, "After dinner at my desk: time for Chinese (http://localhost:8766)", but only if today's minimum is not met yet. It runs even when the app is closed; start the app as usual to study.

- **Turn the reminder off:** `.venv/bin/python -m app.reminder --uninstall`. Saving the plan again turns it back on.
- **See what it would do right now:** `.venv/bin/python -m app.reminder --notify --print`.

## 4. Check your progress

- **Home** shows what today holds, today's first new word in its writing grid (田字格) with pinyin and meaning, your streak and calendar, today's rings, words started out of your goal's total (1,950 for HSK 4), and how many new words a day reach it by your goal date.
- **Progress** (top bar) shows your words and pace in plain sentences, your streak and freezes, the share of days you met the minimum over the last 7 and 28 days, minutes studied per day, cards reviewed, whether the review schedule matches your memory (after 20 reviews of older cards), your listening and speaking trends, and your reading speed.
- **Reading check**, at the bottom of Progress, runs another timed read to track reading speed over time.
- For a text report of the last week, streak and days met included: `.venv/bin/python tools/weekly.py` (add `--days 30` for a month).

## 5. Have a conversation

**Conversation** on Home (or **Talk** in the top bar) is spoken practice with a tutor. It's separate from the 30-minute session: do it whenever you like. Every turn you speak counts towards today's Speak ring.

1. Pick a situation: your weekend, ordering at a restaurant, asking the way, a taxi ride, hobbies, or describing your home.
2. The tutor speaks first. Its text is hidden so you practise listening. **R** replays it, **T** shows the text.
3. Press **Space**, answer out loud, then press **Space** again to send. With **Hands-free** ticked, the mic opens by itself after the tutor speaks and sends when you pause: about 0.7 s after you finish a sentence, or 1.6 s if the recognizer is still unsure.
4. If your sentence could be said better, **Better: …** appears under it. The tutor also works the corrected version into its reply, the way a person would.
5. Click **Finish** when you're done. You'll see your turns, how much of the talking was yours, the corrections, and the new words the tutor used. **Add to my cards** turns those words into flashcards.

What to know:

- The tutor keeps to the words you know (your known words and cards), plus one or two you're learning. If it uses a harder word, it rewrites the reply before you hear it.
- Beijing speech is fine: 这儿, 那儿, 一会儿 and 玩儿 are correct, and the tutor uses them too.
- Each reply takes about 4–5 seconds: the tutor writes it, then Yunxi speaks it.
- The tutor is Gemini (Gemini 4 Hydrogen) through Antigravity CLI on your Google subscription, so your words go to Google and use that plan's limits. It keeps one session open per conversation, so after the opening line (about 5 s) you hear each reply about 4 s after you send. If Gemini is unreachable, the app uses a local model (Qwen through Ollama). That model needs no internet, but its corrections are less reliable. How the tutor was chosen is in `data/exp_tutor.md`.
- Reloading the page continues the same conversation. Your recordings are saved in `data/recordings/`.

## 6. Explore the graph

**Graph** in the top bar shows how a word connects to others: its characters, the words that share them, each character's components, and characters with the same sound part.

- **Find a word** by typing characters (学) or toneless pinyin (xuesheng, qing). Exact syllables come first.
- **Colours show your progress**: aqua known, orange learning or in review, blue new. Hollow rings are characters that are not HSK words on their own; grey squares are components.
- **Lines show the link**: solid "contains", dashed "sound part", dotted "meaning part".
- **1 step / 2 steps** sets how far out to look. Two steps shows up to 60 nodes, keeping the most common words.
- **Click any node or chip** to move to it. Hover a node for its pinyin and meaning.
- The side panel lists every neighbour by type, plays the word (▶), and opens its note in Obsidian.

During a session, the word popup in Listen & read has **Show in graph**, which opens the graph in a new tab so your session keeps going.

## 7. Audio

Sentences with a native recording play that recording. Everything else is read by a neural voice (Yunxi) that pronounces erhua the Beijing way. The voice needs an internet connection the first time each sentence is played; after that it is saved and plays instantly. If the voice service is unreachable, the app falls back to your Mac's Tingting voice.

## 8. Use the Obsidian graph

The app mirrors every level up to your goal into your Obsidian vault (the vault named in `app/config.json`, folder `HSK`). It updates automatically at the end of every block. To update by hand:

```sh
.venv/bin/python -m app.obsidian
```

What you get:

- **One note per word, character and component.** 学 is both a word and a character, so it has one note.
- **Links.** Each note's properties link to its characters, components, meaning part, sound part, words containing it, and characters that share its sound part. For example 请 links to 讠 (meaning), 青 (sound) and 情 晴 清 猜 睛 精 (same sound part). The backlinks panel shows everything that points to a note.
- **Your progress.** Word notes carry `state/known`, `state/learning`, `state/review`, `state/relearning` or `state/new` as tags, plus `due` and `known_neighbors`.
- **Graph colours.** The same colours as the app's Graph page: aqua known, orange learning or review, blue new, dark grey components. Characters that are not words keep Obsidian's default grey (Obsidian cannot use shapes, and more colours would be hard to tell apart). Open a word, press **Cmd+P**, type "open local graph" to see its neighbourhood.
- **HSK words.base.** Two tables: *Next words through characters I know* (unlearned words grouped by how many known words share a character, highest first, which makes them the easiest to learn next) and *Learning now*.
- **Your own notes.** Write anything under **## My notes** at the bottom of a note. The export never touches that section. Everything above it is rewritten from the app, so edit only below it.

A new local graph pane starts without colours. Copy the groups from the main graph's **Groups** panel: `tag:#state/known` (#00a888), `tag:#state/learning OR tag:#state/review OR tag:#state/relearning` (#e76624), `tag:#state/new` (#338ced), `tag:#hsk/component` (#5c5c5c).

## 9. Back up your progress

Everything you have done is in `data/study.db`, and your recordings are in `data/recordings/`. Neither is in git, so neither is on GitHub. Copy both somewhere safe, for example iCloud Drive, now and then. If you lose `study.db`, you lose your flashcard history.

## 10. When something goes wrong

| Problem | What to do |
|---|---|
| "Mic error: not-allowed" | Allow the microphone in the address bar, and in System Settings → Privacy & Security → Microphone for your browser. |
| "Mic error: service-not-allowed" (Safari) | Turn on Dictation in System Settings → Keyboard. |
| "Mic error: no-speech" | Check the input device in System Settings → Sound → Input. |
| "Recognition returned no transcript" | Speak a little louder and closer, then try again. The recording is still saved. |
| No sound | Check the volume, then the internet connection (the neural voice needs it the first time). |
| Page does not load | Make sure the terminal running the app is still open, and that you are on `http://localhost:8766`. |
| Page does not load on the phone | Start the app with `--lan`, use the address it prints, and check that the phone is on the same Wi-Fi as the Mac. |
| "Microphone requires HTTPS or localhost" on the phone | Expected over Wi-Fi. Do Speak and Conversation on the Mac. |
| "Address already in use" when starting | The app is already running in another terminal. Use that one, or close it first. |
| No reminder at the plan's time | Run `.venv/bin/python -m app.reminder --notify --print`. If it prints a `notify:` line, allow notifications for Script Editor in System Settings → Notifications (macOS shows script notifications under that name). If it says the minimum is met, there is nothing to remind you of. |
| "The tutor is not available" | Check that Antigravity is signed in (run `agy` once and sign in), or start the local model: `brew services start ollama`. |
| Tutor replies are slow or odd | Gemini may be at its weekly limit; the app then uses the local model. Try again later for better corrections. |
| Obsidian notes not updating | Run `.venv/bin/python -m app.obsidian` and read its output. It only syncs your real `data/study.db`. |
