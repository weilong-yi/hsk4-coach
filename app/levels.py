"""HSK 3.0 level table, labels, validation, and goal resolution (single source of truth)."""
from collections import Counter

from . import db

LEVELS = (1, 2, 3, 4, 5, 6, 7)
LABELS = {1: "HSK 1", 2: "HSK 2", 3: "HSK 3", 4: "HSK 4", 5: "HSK 5", 6: "HSK 6", 7: "HSK 7-9"}
NON_HSK = 99


def parse_level(value):
    if isinstance(value, (bool, float)) or value is None:
        raise ValueError(f"target_level must be an integer in {LEVELS}, got {value!r}")
    try:
        lvl = int(value)
    except (TypeError, ValueError) as e:
        raise ValueError(f"target_level must be an integer in {LEVELS}, got {value!r}") from e
    if lvl not in LABELS:
        raise ValueError(f"target_level must be in {LEVELS}, got {lvl!r}")
    return lvl


def label(lvl):
    return LABELS[parse_level(lvl)]


def range_label(target_level):
    lvl = parse_level(target_level)
    if lvl == 1:
        return "HSK 1"
    return "HSK 1-9" if lvl == 7 else f"HSK 1-{lvl}"


def active_levels(target_level):
    lvl = parse_level(target_level)
    return tuple(l for l in LEVELS if l <= lvl)


def goal(con, cfg, c=None):
    prof = db.get_profile(con, "goal") or {}
    raw_lvl = prof.get("target_level") if prof.get("target_level") is not None else cfg.get("target_level", 4)
    lvl = parse_level(raw_lvl)
    target_date = prof.get("target_date") or cfg.get("target_date")
    levels = []
    if c is not None:
        counts = Counter(w["lvl"] for w in c.words.values())
        cum = 0
        for l in LEVELS:
            cum += counts.get(l, 0)
            levels.append({"level": l, "label": label(l), "words": cum})
        target_words = levels[lvl - 1]["words"]
    else:
        target_words = cfg["target_words"]
    return {
        "target_level": lvl,
        "target_date": target_date,
        "label": label(lvl),
        "range_label": range_label(lvl),
        "target_words": target_words,
        "levels": levels,
    }


def sync_goal_cards(con, c, target_level):
    """Idempotently align unintroduced cards with target_level without touching introduced cards or known words."""
    from .study import new_card

    lvl = parse_level(target_level)

    def _apply():
        have = {r[0] for r in con.execute("SELECT word FROM cards UNION SELECT word FROM known")}
        to_add = [(w, new_card(w).to_json()) for w, d in c.words.items() if d["lvl"] <= lvl and w not in have]
        to_del = [(w,) for (w,) in con.execute("SELECT word FROM cards WHERE introduced_at IS NULL")
                  if w in c.words and c.words[w]["lvl"] > lvl]
        if to_add:
            con.executemany("INSERT INTO cards(word, fsrs_json, introduced_at) VALUES (?,?,NULL)", to_add)
        if to_del:
            con.executemany("DELETE FROM cards WHERE word=? AND introduced_at IS NULL", to_del)
        return {"added": len(to_add), "removed": len(to_del)}

    if con.in_transaction:
        return _apply()
    with con:
        return _apply()
