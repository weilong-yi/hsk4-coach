"""Conversation mode: the vocabulary check, rewrites, the event log, history and the speak ring.

    .venv/bin/python -m app.test_conversation
"""
import base64, io, json, tempfile, wave
from pathlib import Path

from . import conversation, corpus, db, momentum, tutor

C = corpus.load()


def vocab(known=("我", "你", "去", "了", "公园", "朋友", "什么", "吃", "跟", "谁", "周末", "上", "个", "哪"), targets=()):
    return tutor.Vocab(known, {w["w"] if isinstance(w, dict) else w for w in C.words}, targets)


def test_known_and_split_words_pass():
    v = vocab()
    r = v.check("你跟谁去公园了？")
    assert r["ok"] and r["unknown_rate"] == 0, r


def test_erhua_and_interjections_pass():
    r = vocab().check("哦，你去哪儿了？")
    assert r["ok"] and not r["new"] and not r["off"], r


def test_new_and_off_list_words_are_flagged():
    r = vocab().check("你去公园散步了吗？")  # 散步 is HSK, not known; 吗 is not in this tiny list
    assert "散步" in r["new"], r


def test_learner_words_are_allowed():
    v = vocab()
    said = v.learner_words(["我要宫保鸡丁"])
    assert not {"宫保鸡丁"} & set(v.check("宫保鸡丁", said)["off"] + v.check("宫保鸡丁", said)["new"])


def test_parse_reply_tolerates_noise():
    assert tutor.parse_reply('sure {"fix": "", "reply": "你好！"} ok') == {"fix": "", "reply": "你好！"}
    assert tutor.parse_reply("你好！")["reply"] == "你好！"
    nested = json.dumps({"fix": "", "reply": '{"fix": "", "reply": "这里的鸡蛋汤很好喝。"}'}, ensure_ascii=False)
    assert tutor.parse_reply(nested)["reply"] == "这里的鸡蛋汤很好喝。"  # seen from Gemini 4 Hydrogen


def fake_backend(replies):
    it = iter(replies)
    return lambda messages: json.dumps({"fix": "", "reply": next(it)}, ensure_ascii=False)


def test_checked_turn_rewrites_until_ok():
    tutor.BACKENDS["fake"] = fake_backend(["你去公园溜达了吗？", "你去公园了吗？"])  # 溜达 is outside HSK 1-4
    t = tutor.turn("fake", vocab(("你", "去", "公园", "了", "吗")), "weekend", [{"role": "user", "content": "我去公园了"}])
    assert t["reply"] == "你去公园了吗？" and t["rewrites"] == 1, t


def wav_b64(seconds=1.0):
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(1); w.setframerate(16000); w.setsampwidth(2); w.writeframes(b"\0\0" * int(16000 * seconds))
    return base64.b64encode(b.getvalue()).decode()


def test_conversation_log_history_and_ring():
    tutor.BACKENDS["fake"] = fake_backend(["你好！你周末做什么了？", "跟谁去的？", "不会用到"])
    conversation.tts.synth = lambda *a, **k: None  # no network in tests
    with tempfile.TemporaryDirectory() as d:
        con = db.connect(Path(d) / "t.db")
        cfg = {"conversation": {"backend": "fake", "checked": False}, "tts_voice": "x"}  # an empty DB knows no words
        sid = "C20261128-120000-abcd"
        out = conversation.start(con, C, cfg, sid, "weekend")
        assert [t["item"] for t in out["turns"]] == ["open"]
        assert conversation.start(con, C, cfg, sid, "weekend")["turns"] == out["turns"]  # a reload does not re-open
        t = conversation.turn(con, C, cfg, Path(d) / "rec", {"session_id": sid, "scenario": "weekend", "transcript": "我去公园了", "wav_b64": wav_b64()})
        assert t["reply"] == "跟谁去的？" and t["duration_s"] == 1.0
        silent = conversation.turn(con, C, cfg, Path(d) / "rec", {"session_id": sid, "scenario": "weekend", "transcript": "", "error": "no-speech"})
        assert silent["reply"] == "" and silent["item"] == "turn-2"
        hist = conversation.history(conversation.turns(con, sid))
        assert [m["role"] for m in hist] == ["assistant", "user", "assistant"], hist
        assert (Path(d) / "rec" / sid / "turn-1.wav").exists()
        counts = momentum.day_counts(momentum.load(con), 4)
        assert sum(c["speak"] for c in counts.values()) == 1, counts  # only the turn with a WAV
        s = conversation.summary(con, C, sid)
        assert s["turns"] == 1 and 0 < s["my_share"] < 1, s


if __name__ == "__main__":
    tests = [(name, fn) for name, fn in sorted(globals().items()) if name.startswith("test_")]
    for name, fn in tests:
        fn()
        print("ok", name)
    print(f"{len(tests)} tests passed")
