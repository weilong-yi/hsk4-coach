"""Experiment: which tutor backend, and does the jieba check earn its time?

20 scripted learner turns (with typical learner mistakes) against each backend, prompt-only vs checked.
Measures reply latency (end of learner turn -> reply text ready; TTS not included), unknown-word rate and
rewrites. Transcripts go to data/exp_tutor/ for the judge.

    .venv/bin/python -m tools.exp_tutor.run --db <copy of study.db> [--backends ollama,agy:gemini-4-hydrogen-low]
"""
import argparse, json, sqlite3, statistics, time
from pathlib import Path

from app import corpus, study, tutor

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data" / "exp_tutor"

LEARNER = {
    "weekend": ["你好！我很好，谢谢。", "上个周末我去了公园，跟我的朋友。", "我们在公园走路，然后吃饭了。", "我们吃了北京烤鸭，很好吃的。",
                "天气很好，不太冷。", "下个周末我想去看电影。", "我喜欢看美国电影，也看中国电影。", "因为我想学习中文。",
                "我一个人去，我朋友没有时间。", "电影院离我家不远，坐地铁十分钟。"],
    "food": ["你好，我们两个人。", "有没有菜单？", "我要一个宫保鸡丁，还有米饭。", "不要太辣，我不能吃辣的。", "我们喝茶吧。",
             "这个菜多少钱？", "还要一个汤，什么汤好喝？", "好的，就要这个。", "服务员，我们吃完了，买单。", "可以用手机付钱吗？"],
}


def vocab_from(db_path, c):
    con = sqlite3.connect(db_path)
    con.row_factory = sqlite3.Row
    known = study.known_set(con)
    targets = sorted(study.focus_words(con), key=lambda w: c.words[w]["rank"] if w in c.words else 9e9)[:4]
    return tutor.Vocab(known, c.words, targets)


def run(backend, checked, vocab):
    rows = []
    for scenario, lines in LEARNER.items():
        history = []
        for line in [None, *lines]:
            if line:
                history.append({"role": "user", "content": line})
            t = tutor.turn(backend, vocab, scenario, history, checked, key=f"{backend}-{scenario}-{checked}")
            history.append({"role": "assistant", "content": t["reply"]})
            rows.append({"scenario": scenario, "learner": line, **t})
            print(f"  {backend:6} {'chk' if checked else 'raw'} {t['ms']:6}ms r{t['rewrites']} {t['check']['unknown_rate']:.2f} {t['reply']}", flush=True)
    return rows


def summary(rows):
    ms = [r["ms"] for r in rows]
    toks = sum(r["check"]["tokens"] for r in rows)
    unk = sum(len(r["check"]["new"]) + len(r["check"]["off"]) for r in rows)
    return {"turns": len(rows), "median_ms": statistics.median(ms), "p90_ms": sorted(ms)[int(0.9 * len(ms)) - 1],
            "unknown_rate": round(unk / max(toks, 1), 3), "off_list": sum(len(r["check"]["off"]) for r in rows),
            "ok_share": round(sum(r["check"]["ok"] for r in rows) / len(rows), 2),
            "rewrites": sum(r["rewrites"] for r in rows), "mean_chars": round(statistics.mean(len(r["reply"]) for r in rows), 1),
            "ends_with_question": round(sum(r["reply"].rstrip().endswith(("？", "?")) for r in rows) / len(rows), 2)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True)
    ap.add_argument("--backends", default="ollama,agy", help="comma list; name:model picks a model, e.g. agy:gemini-3.8-flash-low")
    ap.add_argument("--checked-only", action="store_true", help="skip the prompt-only condition")
    ap.add_argument("--out", default=str(OUT))
    a = ap.parse_args()
    c = corpus.load()
    vocab = vocab_from(a.db, c)
    print(f"known {len(vocab.known)}, targets {vocab.targets}")
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    tutor.ollama_chat([{"role": "user", "content": "{}"}])  # load the model so the first turn is not a cold start
    results = {}
    for b in a.backends.split(","):
        for checked in ((True,) if a.checked_only else (False, True)):
            key = f"{b.replace(':', '-')}-{'checked' if checked else 'prompt'}"
            rows = run(b, checked, vocab)
            (out / f"{key}.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1))
            results[key] = summary(rows)
            print(key, results[key], flush=True)
    tutor.AGY_POOL.close_all()
    (out / "summary.json").write_text(json.dumps(results, indent=1))


if __name__ == "__main__":
    main()
