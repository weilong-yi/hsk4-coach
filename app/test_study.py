"""Unit tests for the pure functions in app/study.py. Plain asserts, no database, no network.

    .venv/bin/python -m app.test_study
"""
from datetime import timedelta

from .study import R, beijing_syllables, interval, match, session_tally


def marks(target, transcript):
    return match(target, transcript)["marks"]


def score(target, transcript):
    return match(target, transcript)["score"]


def test_erhua_suffix_is_r():
    assert beijing_syllables("玩儿") == ["wan2", R]
    assert beijing_syllables("一点儿") == ["yi4", "dian3", R]
    assert beijing_syllables("一点") == ["yi4", "dian3"]
    assert beijing_syllables("这儿") == beijing_syllables("这里") == ["zhe4", R]


def test_place_words_li_becomes_r():
    for li, er in (("这里", "这儿"), ("那里", "那儿"), ("哪里", "哪儿")):
        assert beijing_syllables(li) == beijing_syllables(er), li
        assert beijing_syllables(li)[-1] == R, li
    assert beijing_syllables("哪里") == ["na3", R]
    assert beijing_syllables("里") == ["li3"] and beijing_syllables("公里")[-1] == "li3"  # only the place words lose 里


def test_real_syllable_er_keeps_er2():
    for word in ("儿子", "女儿", "儿童", "婴儿", "幼儿", "健儿"):
        syl = beijing_syllables(word)
        assert "er2" in syl and R not in syl, (word, syl)
    assert beijing_syllables("我有一个儿子")[-2:] == ["er2", "zi5"]
    assert beijing_syllables("儿") == ["er2"]  # nothing before it to attach to
    for word in ("孤儿", "胎儿", "酷儿"):  # real 儿 words beyond the original four
        assert beijing_syllables(word)[-1] == "er2", word
    assert beijing_syllables("婴幼儿")[-1] == "er2" and beijing_syllables("幼儿园")[1] == "er2"
    assert beijing_syllables("小儿子")[1] == "er2" and beijing_syllables("托儿所")[1] == "er2"


def test_erhua_anywhere_in_a_word_or_split_off():
    assert beijing_syllables("今儿个") == ["jin1", R, "ge4"]  # 儿 inside a word, not at its end
    assert beijing_syllables("门铃儿响了")[2] == R  # jieba splits off 儿响; that 儿 still belongs to 铃
    assert beijing_syllables("照了很多照片儿")[-1] == R  # jieba splits off a lone 儿
    assert match("今儿个很冷", "今个很冷")["score"] == 1.0  # a dropped erhua 儿 inside a word is forgiven too


def test_one_token_per_character():
    for s in ("你在哪里", "我要一点儿水", "他女儿很好玩儿", "我有一个儿子"):
        assert len(beijing_syllables(s)) == len(s), s


def test_exact_and_scored():
    r = match("你好吗", "你好吗")
    assert r == {"chars": "你好吗", "marks": [True, True, True], "score": 1.0}
    assert match("你好吗", "你好") == {"chars": "你好吗", "marks": [True, True, False], "score": 0.667}
    assert score("你好", "再见") == 0.0


def test_chars_are_han_of_target():
    r = match("你好，世界！", "你好世界")
    assert r["chars"] == "你好世界" and r["marks"] == [True] * 4
    assert match("我有3个", "我有三个")["chars"] == "我有三个" and score("我有3个", "我有三个") == 1.0
    assert score("你好", "hello, 你好!") == 1.0  # non-Han in the transcript is ignored


def test_empty_target():
    assert match("", "你好") == {"chars": "", "marks": [], "score": None}
    assert match("hello", "你好") == {"chars": "", "marks": [], "score": None}


def test_empty_transcript_misses_everything():
    assert match("你好", "") == {"chars": "你好", "marks": [False, False], "score": 0.0}


def test_homophones_count_as_understood():
    assert marks("她很好", "他很好") == [True, True, True]
    assert marks("在家", "再家") == [True, True]  # zai4 / zai4


def test_different_tone_is_not_a_match():
    assert marks("我想买", "我想卖") == [True, True, False]  # mai3 vs mai4


def test_alignment_skips_inserted_and_missing():
    assert marks("我今天很高兴", "我很高兴") == [True, False, False, True, True, True]
    assert marks("我很高兴", "嗯我真的很高兴啊") == [True, True, True, True]
    assert marks("我很高兴", "我很不高兴") == [True, True, True, True]
    # Out-of-order words: LCS keeps the longest in-order run, not a greedy first hit.
    assert sum(marks("你好我是", "我是你好我是")) == 4


def test_erhua_place_words_align():
    assert score("你在哪里", "你在哪儿") == 1.0
    assert score("你在哪儿", "你在哪里") == 1.0
    assert score("我在这里等你", "我在这儿等你") == 1.0
    assert marks("你在那里", "你在哪儿") == [True, True, False, True]  # na4 is not na3; the R still aligns


def test_extra_er_in_transcript_is_skipped():
    assert marks("我要一点水", "我要一点儿水") == [True] * 5
    assert marks("我们去玩", "我们去玩儿") == [True] * 4


def test_dropped_er_never_counted_missed():
    assert marks("我们去玩儿", "我们去玩") == [True] * 5
    assert marks("你在哪儿", "你在哪") == [True] * 4
    assert marks("你在这里", "你在这") == [True] * 4
    # The R is forgiven, but the syllable it hangs on is not.
    assert marks("我们去玩儿", "我们去") == [True, True, True, False, True]


def test_dropped_real_er_is_missed():
    assert marks("我有一个儿子", "我有一个") == [True, True, True, True, False, False]
    assert marks("她是我女儿", "她是我女") == [True, True, True, True, False]


def test_marks_one_per_target_char():
    for target, heard in (("我今天很高兴", "我很高兴"), ("你在哪里", "你在哪儿"), ("我要一点水", "我要一点儿水"),
                          ("我有一个儿子", "儿子"), ("我们去玩儿", "")):
        r = match(target, heard)
        assert len(r["marks"]) == len(r["chars"]) == len(target), target
        assert r["score"] == round(sum(r["marks"]) / len(target), 3)


def test_interval():
    assert interval(timedelta(0)) == "<1m"
    assert interval(timedelta(seconds=-30)) == "<1m"
    assert interval(timedelta(seconds=59)) == "<1m"
    assert interval(timedelta(minutes=1)) == "1m"
    assert interval(timedelta(minutes=10)) == "10m"
    assert interval(timedelta(hours=1)) == "1h"
    assert interval(timedelta(hours=5)) == "5h"
    assert interval(timedelta(days=1)) == "1d"
    assert interval(timedelta(days=12)) == "12d"
    assert interval(timedelta(days=29)) == "29d"
    assert interval(timedelta(days=30)) == "1mo"
    assert interval(timedelta(days=90)) == "3mo"


def ev(activity, item="1", **result):
    return {"activity": activity, "item": item, "result": result}


def test_session_tally():
    evs = [ev("card", "学", rating=3), ev("card", "好", rating=1), ev("card", "block_end", block="cards"),
           ev("listen", "7", understood=True), ev("listen", "8", understood=False), ev("listen", "9"),
           ev("listen", "block_end", understood=True),
           ev("read_lookup", "猫", added=True),
           ev("shadow", "7", score=0.5), ev("shadow", "7", score=None), ev("shadow", "8", score=1.0),
           ev("shadow", "9", score=0.0), ev("shadow", "9"), ev("shadow", "block_end", score=0.9),
           ev("placement_listen", "3", understood=True)]
    assert session_tally(evs) == {"cards": 2, "listened": 3, "understood": 1, "lookups": 1, "attempts": 5,
                                  "scores": [0.5, 1.0, 0.0]}  # 0.0 is a score; None or absent is not
    assert session_tally([]) == {"cards": 0, "listened": 0, "understood": 0, "lookups": 0, "attempts": 0, "scores": []}


if __name__ == "__main__":
    tests = [(name, fn) for name, fn in sorted(globals().items()) if name.startswith("test_")]
    for name, fn in tests:
        fn()
        print("ok", name)
    print(f"{len(tests)} tests passed")
