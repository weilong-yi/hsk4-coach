"""Conversation tutor: a spoken Mandarin partner held to the learner's vocabulary.

The learner speaks (browser recognition), a text model writes a short reply, Yunxi speaks it. Each reply is
checked with jieba against the words the learner knows; a reply with words outside the list is rewritten.

    backends: "ollama" (local Qwen, http://localhost:11434) and "codex" (codex exec on the ChatGPT plan)
"""
import json, re, subprocess, tempfile, time, urllib.error, urllib.request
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
AGY_MODEL = "gemini-3.8-flash-low"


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


BACKENDS = {"ollama": ollama_chat, "codex": codex_chat, "agy": agy_chat}


def turn(backend, vocab, scenario, history, checked=True):
    """One tutor reply. history: [{"role": "user"|"assistant", "content": text}] of spoken lines.
    Returns {fix, reply, check, rewrites, ms}."""
    name, _, model = backend.partition(":")  # "gemini:gemini-3-flash" picks a model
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
