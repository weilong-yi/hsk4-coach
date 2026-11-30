"""Conversation mode: spoken practice with the tutor (app/tutor.py), stored in the event log.

A conversation is a session "C…". Every turn is one `converse` event: the learner's transcript and WAV (item
"turn-N"), the tutor's reply, its recast of the learner's line and the vocabulary check. The opening line is
item "open". History is rebuilt from these events, so a reloaded page continues the same conversation.
Turns with a WAV fill the speak ring (app/momentum.py).
"""
import base64, io, time, wave

from . import db, study, tutor
from .corpus import han

PREFIX = "C"


def vocab(con, c, target_level=4):
    known = study.known_set(con)
    focus = study.focus_words(con)
    scoped = c.words_up_to(target_level)
    targets = sorted((w for w in focus if w in scoped), key=lambda w: (-focus[w], scoped[w]["rank"]))[:4]
    return tutor.Vocab(known, scoped, targets)


def turns(con, session_id):
    return db.events(con, session_id, "converse")


def history(evs):
    out = []
    for e in evs:
        r = e["result"]
        if r.get("transcript"):
            out.append({"role": "user", "content": r["transcript"]})
        if r.get("reply"):
            out.append({"role": "assistant", "content": r["reply"]})
    return out


def public(e):
    r = e["result"]
    return {"item": e["item"], "transcript": r.get("transcript", ""), "error": r.get("error"), "fix": r.get("fix", ""),
            "reply": r.get("reply", ""), "new": r.get("check", {}).get("new", []), "duration_s": r.get("duration_s", 0)}


def reply(cfg, v, scenario, hist, key=None, target_level=4):
    """The tutor's next line, from the configured backend, falling back to the other one if it is down."""
    conv = cfg["conversation"]
    order = list(dict.fromkeys([conv["backend"], *conv.get("fallbacks", tutor.BACKENDS)]))
    errors = []
    for b in order:
        try:
            out = tutor.turn(b, v, scenario, hist, checked=conv.get("checked", True), key=key, target_level=target_level)
            # No synthesis here: the page asks /tts at once and that streams, so sound starts ~0.5 s later
            # instead of after the whole clip (~1 s).
            return {**out, "backend": b, "fallback_errors": errors}
        except Exception as e:
            errors.append(f"{b}: {type(e).__name__}: {e}")
    raise RuntimeError("no tutor backend answered: " + "; ".join(errors))


def start(con, c, cfg, session_id, scenario, target_level=4):
    if scenario not in tutor.SCENARIOS:
        raise ValueError(f"unknown scenario {scenario!r}")
    evs = turns(con, session_id)
    if not evs:
        out = reply(cfg, vocab(con, c, target_level), scenario, [], session_id, target_level=target_level)
        with con:
            db.log_event(con, session_id, "converse", "open", {"scenario": scenario, **out}, out["ms"])
        evs = turns(con, session_id)
    return {"session_id": session_id, "scenario": scenario, **tutor.SCENARIOS[scenario], "turns": [public(e) for e in evs]}


def save_wav(rec_dir, session_id, name, b64):
    if not b64:
        return None, 0
    audio = base64.b64decode(b64)
    with wave.open(io.BytesIO(audio)) as wf:
        fmt, frames = (wf.getnchannels(), wf.getframerate(), wf.getsampwidth()), wf.getnframes()
    if fmt != (1, 16000, 2):
        raise ValueError(f"expected 16 kHz mono 16-bit WAV, got {fmt}")
    path = rec_dir / session_id / f"{name}.wav"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(audio)
    return str(path), round(frames / 16000, 3)


def turn(con, c, cfg, rec_dir, p, target_level=4):
    session_id, scenario = p["session_id"], p["scenario"]
    if not study.SESSION_ID.match(session_id) or not session_id.startswith(PREFIX) or scenario not in tutor.SCENARIOS:
        raise ValueError("bad conversation")
    evs = turns(con, session_id)
    n = sum(e["item"].startswith("turn-") for e in evs) + 1
    wav, dur = save_wav(rec_dir, session_id, f"turn-{n}", p.get("wav_b64"))
    transcript = (p.get("transcript") or "").strip()
    result = {"scenario": scenario, "transcript": transcript, "error": p.get("error"), "wav": wav, "duration_s": dur,
              **p.get("extra", {})}
    if transcript:
        result.update(reply(cfg, vocab(con, c, target_level), scenario, history(evs) + [{"role": "user", "content": transcript}],
                            session_id, target_level=target_level))
    with con:
        db.log_event(con, session_id, "converse", f"turn-{n}", result, p.get("ms"))
    return public({"item": f"turn-{n}", "result": result}) | {"backend": result.get("backend"), "ms": result.get("ms")}


def summary(con, c, session_id, target_level=4):
    """What the learner did: turns, their share of the words spoken, recasts, and HSK words worth a card."""
    evs = turns(con, session_id)
    known = study.known_set(con)
    said = [e["result"]["transcript"] for e in evs if e["result"].get("transcript")]
    replies = [e["result"]["reply"] for e in evs if e["result"].get("reply")]
    mine, theirs = sum(len(han(s)) for s in said), sum(len(han(s)) for s in replies)
    fixes = [{"said": e["result"]["transcript"], "fix": e["result"]["fix"]} for e in evs
             if e["result"].get("fix") and e["result"].get("transcript") and han(e["result"]["fix"]) != han(e["result"]["transcript"])]
    v = vocab(con, c, target_level)
    words = []
    # Words the tutor used that are new to the learner, then words a recast gave them that they did not have.
    for e in evs:
        r = e["result"]
        words += r.get("check", {}).get("new", [])
        if r.get("fix") and r.get("transcript"):
            words += [t for t in tutor.jieba.lcut(r["fix"]) if t in c.words and t not in tutor.jieba.lcut(r["transcript"])]
    words = [w for w in dict.fromkeys(words) if w in c.words and w not in known]
    return {"session_id": session_id, "turns": len(said), "seconds": round(sum(e["result"].get("duration_s", 0) for e in evs), 1),
            "my_chars": mine, "tutor_chars": theirs, "my_share": round(mine / (mine + theirs), 2) if mine + theirs else None,
            "fixes": fixes, "words": [c.lookup(w) for w in words], "targets": v.targets}


def add_cards(con, c, words):
    added = []
    with con:
        for w in words:
            if w in c.words and study.introduce(con, w):
                added.append(w)
    return {"added": added}
