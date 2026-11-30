"""Placement: build the test items, then turn the logged answers into a profile and the starting known/cards sets.

Everything after `build` is a function of the session's events, so a profile can be recomputed from the log.
"""
from collections import Counter

from . import db, levels
from .corpus import han

VOCAB_PER_LEVEL = {1: 20, 2: 20, 3: 20, 4: 20, 5: 16, 6: 14, 7: 12}
PSEUDO_N = 15
LISTEN_PER_LEVEL = {
    1: {1: 10},
    2: {1: 5, 2: 5},
    3: {1: 3, 2: 4, 3: 3},
    4: {1: 2, 2: 3, 3: 3, 4: 2},
    5: {1: 2, 2: 2, 3: 2, 4: 2, 5: 2},
    6: {1: 1, 2: 2, 3: 2, 4: 2, 5: 2, 6: 1},
    7: {1: 1, 2: 1, 3: 2, 4: 2, 5: 2, 6: 1, 7: 1},
}
TONE_N = 12
FULL_LEVEL = 0.9
READ_CHARS = 150


def tones(num):
    return [int(s[-1]) if s[-1].isdigit() else 5 for s in num.split()]


def _tone_pool(words, combo):
    return [w for w in words if len(w["w"]) == 2 and tuple(tones(w["num"])) == combo
            and not set(w["w"]) & set("一不") and not w.get("alt") and w["rank"] < 10000]


def build(c, rng, target_level=4):
    target_level = levels.parse_level(target_level)
    active = levels.active_levels(target_level)
    per_level = VOCAB_PER_LEVEL[target_level]
    vocab = []
    for lvl in active:
        ws = sorted((w for w in c.words.values() if w["lvl"] == lvl), key=lambda w: w["rank"])
        n = min(per_level, len(ws))
        for i in range(n):
            w = rng.choice(ws[i * len(ws) // n:(i + 1) * len(ws) // n])
            options, answer = c.meaning_options(w["w"], rng)
            vocab.append({"w": w["w"], "lvl": lvl, "pseudo": False, "options": options, "answer": answer})
    vocab += [{"w": p, "lvl": 0, "pseudo": True} for p in rng.sample(c.pseudo, min(PSEUDO_N, len(c.pseudo)))]
    rng.shuffle(vocab)

    listen = []
    for lvl, n in LISTEN_PER_LEVEL[target_level].items():
        pool = [s for s in c.by_level.get(lvl, []) if 5 <= len(han(s["zh"])) <= 16]
        native = [s for s in pool if s["audio"]]
        candidates = native if len(native) >= n else pool
        for s in rng.sample(candidates, min(n, len(candidates))):
            options, answer = c.translation_options(s, rng)
            listen.append({"id": s["id"], "zh": s["zh"], "lvl": lvl, "audio": s["audio"], "options": options, "answer": answer})

    combos = [(a, b) for a in (1, 2, 3, 4) for b in (1, 2, 3, 4) if (a, b) != (3, 3)]
    rng.shuffle(combos)
    scoped = [w for w in c.words.values() if w["lvl"] <= target_level]
    tone = []
    for combo in combos[:TONE_N]:
        pool = _tone_pool(scoped, combo) or _tone_pool(c.words.values(), combo)
        if pool:
            w = rng.choice(pool)
            tone.append({"w": w["w"], "num": w["num"], "tones": list(combo)})
    return {"target_level": target_level, "levels": list(active), "vocab": vocab, "listen": listen, "tone": tone}


def vocab_estimate(c, evs, target_level=4):
    target_level = levels.parse_level(target_level)
    answers = [e for e in evs if e["activity"] == "placement_vocab" and e["result"].get("phase") == "yesno"]
    pseudo = [e for e in answers if e["item"] not in c.words]
    fa = sum(e["result"]["claimed"] for e in pseudo) / len(pseudo) if pseudo else 0.0
    by_level = {}
    for lvl in levels.active_levels(target_level):
        es = [e for e in answers if e["item"] in c.words and c.words[e["item"]]["lvl"] == lvl]
        hit = sum(e["result"]["claimed"] for e in es) / len(es) if es else 0.0
        by_level[lvl] = {"n": len(es), "hit": round(hit, 3), "corrected": round(max(0.0, hit - fa), 3)}
    spot = [e for e in evs if e["activity"] == "placement_vocab" and e["result"].get("phase") == "spot"]
    return {
        "levels": by_level,
        "false_alarm": {"n": len(pseudo), "claimed": sum(e["result"]["claimed"] for e in pseudo), "rate": round(fa, 3)},
        "said_no": sorted(e["item"] for e in answers if e["item"] in c.words and not e["result"]["claimed"]),
        "spot": {"n": len(spot), "correct": sum(e["result"]["correct"] for e in spot),
                 "missed": sorted(e["item"] for e in spot if not e["result"]["correct"])},
    }


def known_words(c, est):
    """{word: source}. Levels at >= FULL_LEVEL are fully known; partial levels keep their most frequent share.
    Direct evidence wins: words answered "no" and missed spot checks stay unknown."""
    out = {}
    for lvl, score in est["levels"].items():
        ws = sorted((w["w"] for w in c.words.values() if w["lvl"] == int(lvl)), key=lambda w: c.words[w]["rank"])
        full = score["corrected"] >= FULL_LEVEL
        for w in ws if full else ws[:round(score["corrected"] * len(ws))]:
            out[w] = f"placement:{'level' if full else 'freq'}{lvl}"
    for w in est["said_no"] + est["spot"]["missed"]:
        out.pop(w, None)
    return out


def reading(c, known, rng, avoid=(), target_level=4):
    target_level = levels.parse_level(target_level)
    avoid_set = set(avoid)
    sents = c.bundle(known, rng, max_chars=READ_CHARS, exclude=avoid_set, max_level=target_level)
    if not sents:
        sents, chars = [], 0
        fallback = [s for s in c.sents if s["lvl"] <= target_level and s["id"] not in avoid_set]
        for s in sorted(fallback, key=lambda s: (sum(t not in known for t in s["tok"]) / len(s["tok"]), s["lvl"])):
            if chars >= READ_CHARS:
                break
            sents.append(s)
            chars += len(han(s["zh"]))
    ids = {s["id"] for s in sents}
    questions = []
    for s in rng.sample(sorted(sents, key=lambda s: -len(s["zh"]))[:6], min(3, len(sents))):
        options, answer = c.translation_options(s, rng, avoid=ids)
        questions.append({"id": s["id"], "options": options, "answer": answer})
    return {"sentences": [{"id": s["id"], "zh": s["zh"]} for s in sents],
            "chars": sum(len(han(s["zh"])) for s in sents), "questions": questions}


def summarize(c, evs, target_level=4):
    target_level = levels.parse_level(target_level)
    est = vocab_estimate(c, evs, target_level)
    listen = [e for e in evs if e["activity"] == "placement_listen"]
    by_lvl = {}
    for e in listen:
        b = by_lvl.setdefault(str(e["result"]["lvl"]), [0, 0])
        b[0] += e["result"]["correct"]
        b[1] += 1
    sylls = [(exp, ans) for e in evs if e["activity"] == "placement_tone"
             for exp, ans in zip(tones(c.words[e["item"]]["num"]), e["result"]["answer"])]
    confusion = Counter(f"{exp}>{ans}" for exp, ans in sylls)
    timed = [e for e in evs if e["activity"] == "placement_read" and e["result"].get("phase") == "timed"]
    qs = [e for e in evs if e["activity"] == "placement_read" and e["result"].get("phase") == "question"]
    return {
        "target_level": target_level,
        **est,
        "listen": {"n": len(listen), "correct": sum(e["result"]["correct"] for e in listen), "by_level": by_lvl},
        "tone": {"n": len(sylls), "correct": sum(a == b for a, b in sylls),
                 "by_tone": {str(t): [sum(a == b for a, b in sylls if a == t), sum(a == t for a, _ in sylls)] for t in (1, 2, 3, 4)},
                 "confusion": dict(confusion)},
        "read": {"chars": timed[-1]["result"]["chars"] if timed else 0, "cpm": timed[-1]["result"]["cpm"] if timed else None,
                 "n_questions": len(qs), "correct": sum(e["result"]["correct"] for e in qs)},
    }


def finish(con, c, session_id, target_level=4):
    target_level = levels.parse_level(target_level)
    evs = db.events(con, session_id)
    profile = summarize(c, evs, target_level)
    known = known_words(c, profile)
    introduced = {r[0] for r in con.execute("SELECT word FROM cards WHERE introduced_at IS NOT NULL")}
    with con:
        con.execute("DELETE FROM known WHERE source LIKE 'placement%'")
        con.executemany("INSERT OR REPLACE INTO known(word, source) VALUES (?,?)",
                        [(w, src) for w, src in known.items() if w not in introduced])
        con.executemany("DELETE FROM cards WHERE word=? AND introduced_at IS NULL", [(w,) for w in known])
        levels.sync_goal_cards(con, c, target_level)
        profile.update(session_id=session_id, date=db.now().isoformat(timespec="seconds"),
                       target_level=target_level,
                       known_count=con.execute("SELECT COUNT(*) FROM known").fetchone()[0],
                       queued_count=con.execute("SELECT COUNT(*) FROM cards WHERE introduced_at IS NULL").fetchone()[0])
        db.set_profile(con, "placement", profile)
    return profile
