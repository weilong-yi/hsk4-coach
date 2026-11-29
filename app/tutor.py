"""Conversation tutor: a spoken Mandarin partner held to the learner's vocabulary.

The learner speaks (browser recognition), a text model writes a short reply, Yunxi speaks it. Each reply is
checked with jieba against the words the learner knows; a reply with words outside the list is rewritten.

    backends: "ollama" (local Qwen, http://localhost:11434) and "codex" (codex exec on the ChatGPT plan)
"""
import atexit, json, queue, re, subprocess, tempfile, threading, time, urllib.error, urllib.request
from pathlib import Path

import jieba

HAN = re.compile(r"[一-鿿]")
OLLAMA = "http://localhost:11434/api/chat"
OLLAMA_MODEL = "qwen2.5:7b"
MAX_NEW = 2          # new HSK words a reply may teach
MAX_REWRITES = 2
INTERJECTIONS = set("哦啊嗯呢吧呀哈嘛哇欸诶噢喔")
SCHEMA = {"type": "object", "properties": {"fix": {"type": "string"}, "reply": {"type": "string"}}, "required": ["fix", "reply"]}

# HSKK intermediate asks the candidate to answer questions and describe; these are everyday Beijing tasks.
SCENARIOS = {
    "weekend": {"title": "Your weekend", "zh": "周末", "task": "Ask the learner what they did last weekend and what they will do next weekend. Ask about who, where, what they ate."},
    "food": {"title": "Ordering at a restaurant", "zh": "点菜", "task": "You are a waiter in a small Beijing restaurant. Help the learner order: ask how many people, what they want, spicy or not, what to drink, then the bill."},
    "directions": {"title": "Asking the way", "zh": "问路", "task": "The learner is lost near a subway station in Beijing. They ask you the way; you answer and ask where exactly they want to go."},
    "taxi": {"title": "Taking a taxi", "zh": "打车", "task": "You are a friendly Beijing taxi driver. Ask where they are going, chat about work, traffic and the weather."},
    "hobby": {"title": "Hobbies", "zh": "爱好", "task": "Ask the learner about their hobbies: what, since when, how often, with whom, why they like it."},
    "home": {"title": "Describe your home", "zh": "我的家", "task": "Ask the learner to describe their home and room: how big, what is in it, what they like or would change."},
}


_added = set()


def _add_words(words):
    """Teach jieba the HSK words once per process, so it segments 宫保鸡丁 the way the word list does."""
    for w in set(words) - _added:
        jieba.add_word(w)
        _added.add(w)


class Vocab:
    """What the learner can understand: known words, introduced cards, and anything jieba splits into those."""

    def __init__(self, known, hsk_words, targets=()):
        self.known = set(known) | set(targets)
        self.hsk = set(hsk_words)
        self.targets = list(targets)
        self.longest = max(map(len, self.hsk | self.known), default=1)
        _add_words(self.hsk)

    def _covered(self, tok, extra=frozenset()):
        """Max-match the token into known words (and the learner's own words); True if every piece is known.
        An erhua 儿 suffix and interjections are always understood."""
        known = self.known | extra
        if tok in known or all(ch in INTERJECTIONS for ch in tok):
            return True
        if len(tok) > 1 and tok.endswith("儿") and self._covered(tok[:-1], extra):
            return True
        i = 0
        while i < len(tok):
            for n in range(min(self.longest, len(tok) - i), 0, -1):
                if tok[i:i + n] in known or n == 1 and tok[i] in INTERJECTIONS:
                    i += n
                    break
            else:
                return False
        return True

    def learner_words(self, lines):
        """Words the learner said: fair for the tutor to say back (宫保鸡丁 after they ordered it)."""
        return frozenset(t for line in lines for t in jieba.lcut(line) if HAN.search(t))

    def check(self, text, extra=frozenset()):
        toks = [t for t in jieba.lcut(text) if HAN.search(t)]
        new, off = [], []
        for t in toks:
            if self._covered(t, extra):
                continue
            (new if t in self.hsk else off).append(t)
        n = max(len(toks), 1)
        return {"tokens": len(toks), "new": new, "off": off, "unknown_rate": round((len(new) + len(off)) / n, 3),
                "ok": not off and len(set(new) - set(self.targets)) <= MAX_NEW}


def system_prompt(vocab, scenario):
    s = SCENARIOS[scenario]
    words = " ".join(sorted(vocab.known))
    targets = "、".join(vocab.targets) or "none"
    return f"""You are a patient Mandarin conversation partner for an adult learner preparing for HSK 4. They speak with a Beijing accent; erhua (这儿, 那儿, 一会儿, 玩儿) is correct.

Situation: {s['task']}

Rules:
- Speak only simplified Chinese, in short spoken sentences: at most 2 sentences and 30 characters per reply.
- Use ONLY words from the learner's word list below, plus at most {MAX_NEW} words from HSK 1-4 they are learning. Never use rarer words, idioms or English.
- Let the learner talk. End almost every reply with one open question (什么, 为什么, 怎么, 跟谁, 哪儿).
- React to what the learner just said before asking anything new. Never ask the same question twice: if they did not answer it, drop it and follow their lead.
- If the learner's last sentence had a mistake (word order, a missing 了 or 的, a wrong word), recast it: repeat their idea back correctly as part of your reply, never explain grammar. Keep their meaning; do not change their facts.
- Try to use these words they are learning today: {targets}.

Return JSON only: {{"fix": "...", "reply": "..."}}
- fix: the learner's last sentence, rewritten as a native speaker would say it with the same meaning; "" if it was already natural or there was no learner sentence. Not a reply.
- reply: what you say next.

Learner's word list: {words}"""


def parse_reply(raw):
    m = re.search(r"\{.*\}", raw, re.S)
    try:
        d = json.loads(m.group(0)) if m else {}
    except json.JSONDecodeError:
        d = {}
    reply = str(d.get("reply") or "").strip() or raw.strip()
    if reply.startswith("{") and reply != raw.strip():  # a model nested the JSON inside "reply": unwrap, never read braces aloud
        return parse_reply(reply)
    if "{" in reply or '"reply"' in reply:
        reply = re.sub(r'[{}"]|\b(fix|reply)\b\s*:', "", reply).strip(" ,")
    return {"fix": str(d.get("fix") or "").strip(), "reply": reply}


def ollama_chat(messages, model=OLLAMA_MODEL, timeout=60):
    body = json.dumps({"model": model, "messages": messages, "stream": False, "format": SCHEMA, "keep_alive": "30m",
                       "options": {"temperature": 0.6, "num_ctx": 8192, "num_predict": 160}}).encode()
    req = urllib.request.Request(OLLAMA, body, {"Content-Type": "application/json"})
    for attempt in range(2):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.load(r)["message"]["content"]
        except urllib.error.HTTPError:
            if attempt:
                raise


def codex_chat(messages, model=None, timeout=120):
    convo = "\n".join(f"{m['role'].upper()}: {m['content']}" for m in messages)
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "reply.txt"
        subprocess.run(["codex", "exec", *(["-m", model] if model else []), "-s", "read-only", "--ephemeral", "--skip-git-repo-check", "-C", d,
                        "-c", "model_reasoning_effort=low", "-o", str(out),
                        convo + "\n\nWrite the next ASSISTANT message only, as the JSON object described in SYSTEM."],
                       stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout, check=True)
        return out.read_text()


AGY = Path.home() / ".local" / "bin" / "agy"
AGY_MODEL = "gemini-4-hydrogen-low"  # with a live session: median 2.9 s, best Gemini in tools/exp_tutor round 3


def agy_chat(messages, model=None, timeout=120):
    """Gemini through Antigravity CLI on the learner's Google subscription: sandboxed, in an empty folder,
    with the reply forced into SCHEMA. (Gemini CLI no longer serves personal AI Pro accounts.)"""
    convo = "\n".join(f"{m['role'].upper()}: {m['content']}" for m in messages)
    cmd = [str(AGY), "-p", convo + "\n\nWrite the next ASSISTANT message only, as the JSON object described in SYSTEM. Do not use tools.",
           "--model", model or AGY_MODEL, "--sandbox", "--disable-slash-commands", "--output-format", "json",
           "--json-schema", json.dumps(SCHEMA), "--print-timeout", f"{timeout}s"]
    with tempfile.TemporaryDirectory() as d:
        r = subprocess.run(cmd, cwd=d, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=timeout + 10)
    out = json.loads(r.stdout[r.stdout.index("{"):]) if "{" in r.stdout else {}
    if out.get("status") != "SUCCESS" or not out.get("structured_output"):
        raise RuntimeError(f"agy failed ({r.returncode}): {(r.stderr or r.stdout)[-300:]}")
    return json.dumps(out["structured_output"], ensure_ascii=False)


def is_learner(m):
    return m["role"] == "user" and not m["content"].startswith("(")  # "(…)" lines are instructions, not speech


class AgySession:
    """One live `agy` process per conversation (--input-format stream-json). Startup (~3 s) is paid once and
    Gemini reuses its cached context, so a turn costs ~2 s instead of ~7 s for a fresh `agy -p`.
    The session remembers what it was told; each turn sends only the learner's new line."""

    def __init__(self, model):
        self.dir = tempfile.TemporaryDirectory()
        self.proc = subprocess.Popen([str(AGY), "--input-format", "stream-json", "--output-format", "stream-json",
                                      "--model", model, "--sandbox", "--disable-slash-commands"],
                                     cwd=self.dir.name, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.DEVNULL, text=True, bufsize=1)
        self.lines = queue.Queue()
        threading.Thread(target=self._read, daemon=True).start()
        self.learner = []   # learner lines this session has heard, in order
        self.lock = threading.Lock()
        self.used = time.monotonic()

    def _read(self):
        for line in self.proc.stdout:
            self.lines.put(line)
        self.lines.put(None)

    def alive(self):
        return self.proc.poll() is None

    def send(self, text, timeout=60):
        self.proc.stdin.write(json.dumps({"event": "user", "message": {"content": text}}, ensure_ascii=False) + "\n")
        self.proc.stdin.flush()
        deadline = time.monotonic() + timeout
        while True:
            line = self.lines.get(timeout=max(0.1, deadline - time.monotonic()))
            if line is None:
                raise RuntimeError("agy session ended")
            try:
                d = json.loads(line)
            except json.JSONDecodeError:
                continue
            if d.get("event") == "result":
                r = d["result"]
                if r.get("status") != "SUCCESS":
                    raise RuntimeError(f"agy turn failed: {r.get('error')}")
                self.used = time.monotonic()
                return r["response"]

    def close(self):
        try:
            self.proc.stdin.close()
            self.proc.wait(timeout=5)
        except Exception:
            self.proc.kill()
        self.dir.cleanup()

    def chat(self, messages):
        """Send what this session has not heard yet; restart-safe: a fresh session gets the whole transcript."""
        system, rest = messages[0]["content"], messages[1:]
        heard = [m["content"] for m in rest if is_learner(m)]
        tail = "Reply with the JSON object only. Do not use tools."
        if self.learner and heard[:len(self.learner)] == self.learner:
            new = heard[len(self.learner):]
            parts = [f"LEARNER: {t}" for t in new]
            if rest and rest[-1]["role"] == "user" and not is_learner(rest[-1]):
                parts.append(rest[-1]["content"])
            prompt = "\n".join(parts) + "\n\n" + tail
        else:
            convo = "\n".join(f"{'TUTOR' if m['role'] == 'assistant' else 'LEARNER' if is_learner(m) else 'NOTE'}: {m['content']}" for m in rest)
            prompt = (f"{system}\n\nEach message I send from now on is what the learner said; answer as the tutor.\n\n"
                      f"Conversation so far:\n{convo}\n\n{tail}")
        raw = self.send(prompt)
        self.learner = heard
        return raw


class AgyPool:
    """Live sessions by conversation id; idle ones are closed so stray `agy` processes never pile up."""
    IDLE_S, MAX = 600, 4

    def __init__(self):
        self.sessions, self.lock = {}, threading.Lock()

    def get(self, key, model):
        with self.lock:
            now = time.monotonic()
            for k, s in list(self.sessions.items()):
                if now - s.used > self.IDLE_S or not s.alive():
                    s.close()
                    del self.sessions[k]
            s = self.sessions.get(key)
            if s is None or s.model != model:
                if len(self.sessions) >= self.MAX:
                    old = min(self.sessions, key=lambda k: self.sessions[k].used)
                    self.sessions.pop(old).close()
                s = self.sessions[key] = AgySession(model)
                s.model = model
            return s

    def chat(self, key, model, messages):
        s = self.get(key, model)
        with s.lock:
            try:
                return s.chat(messages)
            except (RuntimeError, queue.Empty):
                with self.lock:
                    self.sessions.pop(key, None)
                s.close()
                raise

    def close_all(self):
        with self.lock:
            for s in self.sessions.values():
                s.close()
            self.sessions.clear()


AGY_POOL = AgyPool()
atexit.register(AGY_POOL.close_all)
BACKENDS = {"ollama": ollama_chat, "codex": codex_chat, "agy": agy_chat}


def turn(backend, vocab, scenario, history, checked=True, key=None):
    """One tutor reply. history: [{"role": "user"|"assistant", "content": text}] of spoken lines.
    key names the conversation, so `agy` can keep one live session for it.
    Returns {fix, reply, check, rewrites, ms}."""
    name, _, model = backend.partition(":")  # "agy:gemini-4-hydrogen-low" picks a model
    if name == "agy" and key:
        chat = lambda m: AGY_POOL.chat(key, model or AGY_MODEL, m)
    else:
        chat = (lambda m: BACKENDS[name](m, model=model)) if model else BACKENDS[name]
    msgs = [{"role": "system", "content": system_prompt(vocab, scenario)}, *history]
    if not history:
        msgs.append({"role": "user", "content": "(Start the conversation with a greeting and your first question.)"})
    said = vocab.learner_words(m["content"] for m in history if m["role"] == "user")
    t0 = time.perf_counter()
    best = None
    for attempt in range(1 + (MAX_REWRITES if checked else 0)):
        raw = chat(msgs)
        out = parse_reply(raw)
        out["check"] = vocab.check(out["reply"], said)
        if best is None or len(out["check"]["off"]) + len(out["check"]["new"]) < len(best["check"]["off"]) + len(best["check"]["new"]):
            best = out
        if out["check"]["ok"]:
            break
        bad = "、".join(dict.fromkeys(out["check"]["off"] + out["check"]["new"]))
        msgs += [{"role": "assistant", "content": raw},
                 {"role": "user", "content": f"(Too hard: the learner does not know {bad}. Say the same thing again with only words from their list. JSON only.)"}]
    best["rewrites"] = attempt
    best["ms"] = round((time.perf_counter() - t0) * 1000)
    return best
