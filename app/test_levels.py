"""Tests for multi-level HSK 3.0 support (HSK 1 through HSK 7-9)."""
import json, random, socket, tempfile, threading, unittest
from pathlib import Path
from unittest import mock

from . import conversation, corpus, db, graph, levels, obsidian, placement, server, stats, study, tts, tutor

ROOT = Path(__file__).resolve().parent.parent
CFG = json.loads((ROOT / "app" / "config.json").read_text())
CORPUS = corpus.load()


def http_call(handler_cls, method, path, body=None):
    client, srv = socket.socketpair()
    payload = b"" if body is None else json.dumps(body, ensure_ascii=False).encode()
    headers = [f"{method} {path} HTTP/1.0", "Host: test"]
    if body is not None:
        headers += ["Content-Type: application/json", f"Content-Length: {len(payload)}"]
    req = ("\r\n".join(headers) + "\r\n\r\n").encode() + payload
    t = threading.Thread(target=lambda: (handler_cls(srv, ("127.0.0.1", 0), None), srv.close()), daemon=True)
    t.start()
    client.sendall(req)
    client.shutdown(socket.SHUT_WR)
    chunks = []
    while True:
        buf = client.recv(65536)
        if not buf:
            break
        chunks.append(buf)
    client.close()
    t.join(timeout=5)
    raw = b"".join(chunks)
    head, _, resp_body = raw.partition(b"\r\n\r\n")
    status = int(head.splitlines()[0].split()[1])
    return status, json.loads(resp_body.decode())


def log_placement_session(con, items, sid="P20261129-120000-test", claim_up_to=2):
    with con:
        for it in items["vocab"]:
            claimed = False if it["pseudo"] else it["lvl"] <= claim_up_to
            db.log_event(con, sid, "placement_vocab", it["w"],
                         {"phase": "yesno", "claimed": claimed, "lvl": it["lvl"], "pseudo": it["pseudo"]}, 400)
        for it in items["listen"]:
            ok = it["lvl"] <= claim_up_to
            db.log_event(con, sid, "placement_listen", it["id"],
                         {"lvl": it["lvl"], "choice": it["answer"] if ok else (it["answer"] + 1) % 4, "correct": ok}, 900)
        for it in items["tone"]:
            db.log_event(con, sid, "placement_tone", it["w"],
                         {"answer": it["tones"], "expected": it["tones"], "correct": [True, True]}, 800)
        db.log_event(con, sid, "placement_read", "timed",
                     {"phase": "timed", "chars": 150, "ms": 60000, "cpm": 150}, 60000)
        db.log_event(con, sid, "placement_read", "1", {"phase": "question", "choice": 0, "correct": True}, 1000)
    return sid


class LevelsDomainTests(unittest.TestCase):
    def test_levels_table_and_validation(self):
        self.assertEqual(levels.LEVELS, (1, 2, 3, 4, 5, 6, 7))
        self.assertEqual(levels.label(1), "HSK 1")
        self.assertEqual(levels.label(4), "HSK 4")
        self.assertEqual(levels.label(7), "HSK 7-9")
        self.assertEqual(levels.range_label(1), "HSK 1")
        self.assertEqual(levels.range_label(4), "HSK 1-4")
        self.assertEqual(levels.range_label(7), "HSK 1-9")
        self.assertEqual(levels.active_levels(3), (1, 2, 3))
        self.assertEqual(levels.active_levels(7), (1, 2, 3, 4, 5, 6, 7))
        for bad in (0, 8, 99, -1, True, False, 4.5, None, "HSK 4"):
            with self.assertRaises(ValueError):
                levels.parse_level(bad)

    def test_corpus_all_levels_and_repaired_forms(self):
        counts = {l: sum(1 for w in CORPUS.words.values() if w["lvl"] == l) for l in levels.LEVELS}
        self.assertEqual(counts, {1: 294, 2: 197, 3: 487, 4: 972, 5: 1547, 6: 1684, 7: 4876})
        self.assertEqual(len(CORPUS.words), 10057)
        raw_words = {w["w"]: w for w in json.loads((ROOT / "data" / "words.json").read_text())}
        self.assertEqual(raw_words["百"]["num"], "bai3")
        self.assertEqual(raw_words["都"]["num"], "dou1")
        self.assertEqual(raw_words["吗"]["num"], "ma5")
        self.assertEqual(raw_words["要"]["num"], "yao4")
        self.assertTrue(any(s["lvl"] == levels.NON_HSK for s in CORPUS.sents))
        for l in levels.LEVELS:
            self.assertTrue(CORPUS.by_level.get(l), f"expected sentences at level {l}")
        self.assertEqual(len(CORPUS.words_up_to(4)), 1950)

    def test_placement_build_and_finish_across_levels(self):
        rng = random.Random(123)
        expected_vocab = {1: 20 + 15, 4: 80 + 15, 7: 84 + 15}
        for lvl in (1, 4, 7):
            p = placement.build(CORPUS, rng, target_level=lvl)
            self.assertEqual(p["target_level"], lvl)
            self.assertEqual(p["levels"], list(range(1, lvl + 1)))
            self.assertEqual(len(p["vocab"]), expected_vocab[lvl])
            self.assertEqual(len(p["listen"]), 10)
            self.assertEqual(len(p["tone"]), 12)
            for it in p["vocab"]:
                if it["pseudo"]:
                    self.assertEqual(it["lvl"], 0)
                else:
                    self.assertLessEqual(it["lvl"], lvl)
                    self.assertEqual(len(it["options"]), 4)
            for it in p["listen"]:
                self.assertLessEqual(it["lvl"], lvl)
                self.assertEqual(len(it["options"]), 4)

            with tempfile.TemporaryDirectory() as d:
                con = db.connect(Path(d) / "study.db")
                sid = log_placement_session(con, p, claim_up_to=min(lvl, 2))
                prof = placement.finish(con, CORPUS, sid, target_level=lvl)
                self.assertEqual(prof["target_level"], lvl)
                self.assertEqual(sorted(prof["levels"]), list(range(1, lvl + 1)))
                queued = [r[0] for r in con.execute("SELECT word FROM cards WHERE introduced_at IS NULL")]
                known = [r[0] for r in con.execute("SELECT word FROM known")]
                self.assertTrue(all(CORPUS.words[w]["lvl"] <= lvl for w in queued))
                self.assertTrue(all(CORPUS.words[w]["lvl"] <= lvl for w in known))
                expected_total = sum(1 for w in CORPUS.words.values() if w["lvl"] <= lvl)
                self.assertEqual(len(queued) + len(known), expected_total)
                con.close()

    def test_goal_sync_idempotence_and_history_preservation(self):
        with tempfile.TemporaryDirectory() as d:
            con = db.connect(Path(d) / "study.db")
            # Default without goal profile falls back to HSK 4
            g0 = levels.goal(con, CFG, CORPUS)
            self.assertEqual(g0["target_level"], 4)
            self.assertEqual(g0["target_words"], 1950)
            self.assertEqual(g0["label"], "HSK 4")

            # Seed HSK 2 placement + known + introduced cards, then expand to HSK 5
            p2 = placement.build(CORPUS, random.Random(1), target_level=2)
            sid = log_placement_session(con, p2, claim_up_to=1)
            placement.finish(con, CORPUS, sid, target_level=2)
            hsk2_total = len(CORPUS.words_up_to(2))
            known_before = {r[0] for r in con.execute("SELECT word FROM known")}
            self.assertEqual(len(known_before) + con.execute("SELECT COUNT(*) FROM cards").fetchone()[0], hsk2_total)

            # Switch up 2 -> 5
            add_res = levels.sync_goal_cards(con, CORPUS, 5)
            self.assertGreater(add_res["added"], 0)
            self.assertEqual(add_res["removed"], 0)
            self.assertEqual(levels.sync_goal_cards(con, CORPUS, 5), {"added": 0, "removed": 0})
            queued5 = {r[0] for r in con.execute("SELECT word FROM cards WHERE introduced_at IS NULL")}
            self.assertEqual(len(queued5) + len(known_before), len(CORPUS.words_up_to(5)))

            # Review one HSK 5 word so it becomes introduced
            hsk5_word = next(w for w in queued5 if CORPUS.words[w]["lvl"] == 5)
            study.review(con, "S1", hsk5_word, 3, 500, {"block": "cards", "block_ms": 500})

            # Switch down 5 -> 2: unintroduced > 2 deleted, introduced HSK 5 card and known words preserved
            down_res = levels.sync_goal_cards(con, CORPUS, 2)
            self.assertGreater(down_res["removed"], 0)
            self.assertEqual(levels.sync_goal_cards(con, CORPUS, 2), {"added": 0, "removed": 0})
            queued_after = [r[0] for r in con.execute("SELECT word FROM cards WHERE introduced_at IS NULL")]
            self.assertTrue(all(CORPUS.words[w]["lvl"] <= 2 for w in queued_after))
            intro_after = {r[0] for r in con.execute("SELECT word FROM cards WHERE introduced_at IS NOT NULL")}
            self.assertIn(hsk5_word, intro_after)
            self.assertEqual({r[0] for r in con.execute("SELECT word FROM known")}, known_before)

            # Stats scoping counts only <= target_level
            with con:
                db.set_profile(con, "goal", {"target_level": 2, "target_date": "2027-06-01"})
            st = stats.compute(con, CFG, c=CORPUS)
            self.assertEqual(st["words"]["target_level"], 2)
            self.assertEqual(st["words"]["target_label"], "HSK 2")
            self.assertEqual(st["words"]["target"], hsk2_total)
            self.assertEqual(st["words"]["learning"] + st["words"]["mature"], 0)
            self.assertEqual(st["words"]["queued"] + st["words"]["known_placement"], hsk2_total)
            con.close()

    def test_new_words_come_lowest_level_first(self):
        by_lvl = lambda l: sorted((w for w, d in CORPUS.words.items() if d["lvl"] == l), key=lambda w: CORPUS.words[w]["rank"])
        rare2, common2, common4 = by_lvl(2)[-1], by_lvl(2)[0], by_lvl(4)[0]
        self.assertLess(CORPUS.words[common4]["rank"], CORPUS.words[rare2]["rank"])
        with tempfile.TemporaryDirectory() as d:
            con = db.connect(Path(d) / "study.db")
            with con:
                con.executemany("INSERT INTO cards(word, fsrs_json, introduced_at) VALUES (?,?,NULL)",
                                [(w, study.new_card(w).to_json()) for w in (common4, rare2, common2)])
            self.assertEqual(study.next_new_word(con, CORPUS, CFG, 4)["w"], common2)
            self.assertEqual(study.next_card(con, CORPUS, CFG, target_level=4)["w"], common2)
            study.review(con, "S1", common2, 3, 500, {"block": "cards", "block_ms": 500})
            self.assertEqual(study.next_new_word(con, CORPUS, CFG, 4)["w"], rare2)
            con.close()

    def test_bundle_tutor_and_obsidian_level_scoping(self):
        with tempfile.TemporaryDirectory() as d:
            con = db.connect(Path(d) / "study.db")
            p2 = placement.build(CORPUS, random.Random(2), target_level=2)
            sid = log_placement_session(con, p2, claim_up_to=2)
            placement.finish(con, CORPUS, sid, target_level=2)
            known = study.known_set(con)
            sents = study.listen_bundle(con, CORPUS, CFG, random.Random(3), target_level=2)
            self.assertTrue(sents)
            for s in sents:
                unknown = [t for t in s["tok"] if t not in known]
                self.assertTrue(len(unknown) <= 1)
                if unknown:
                    self.assertLessEqual(CORPUS.words[unknown[0]]["lvl"], 2)

            # Conversation vocab & system prompt scoping
            v2 = conversation.vocab(con, CORPUS, target_level=2)
            v7 = conversation.vocab(con, CORPUS, target_level=7)
            chk2 = v2.check("你去溜达了吗？")  # 溜达 is HSK 7
            chk7 = v7.check("你去溜达了吗？")
            self.assertIn("溜达", chk2["off"])
            self.assertNotIn("溜达", chk7["off"])
            prompt1 = tutor.system_prompt(v2, "weekend", target_level=1)
            prompt7 = tutor.system_prompt(v7, "weekend", target_level=7)
            self.assertIn("preparing for HSK 1", prompt1)
            self.assertIn("from HSK 1 they are learning", prompt1)
            self.assertIn("preparing for HSK 7-9", prompt7)
            self.assertIn("from HSK 1-9 they are learning", prompt7)

            # Obsidian scoping
            notes1 = obsidian.build_notes(CORPUS, obsidian.card_states(Path(d) / "study.db"), {}, target_level=1)
            word_notes1 = [k for k, n in notes1.items() if "word" in n["props"].get("roles", [])]
            self.assertEqual(len(word_notes1), 294)
            con.close()


class ServerWireTests(unittest.TestCase):
    def test_http_api_lifecycle_across_levels(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(server, "prefetch"), mock.patch.object(tts, "prefetch"):
            db_path = Path(d) / "study.db"
            app_obj = server.App(db_path, ROOT / "app" / "config.json")
            handler = server.make_handler(app_obj)

            # Initial state without goal profile defaults to HSK 4
            code, st = http_call(handler, "GET", "/api/state")
            self.assertEqual(code, 200)
            self.assertIsNone(st["placement"])
            self.assertEqual(st["goal"]["target_level"], 4)
            self.assertEqual(st["goal"]["target_words"], 1950)
            self.assertEqual(len(st["goal"]["levels"]), 7)

            # Validation rejects invalid goal inputs
            code, _ = http_call(handler, "POST", "/api/goal", {"target_level": 8})
            self.assertEqual(code, 400)
            code, _ = http_call(handler, "POST", "/api/goal", {"target_level": 3, "target_date": "not-a-date"})
            self.assertEqual(code, 400)

            # Set goal to HSK 7-9 before placement
            code, g7 = http_call(handler, "POST", "/api/goal", {"target_level": 7, "target_date": "2028-01-15"})
            self.assertEqual(code, 200)
            self.assertEqual(g7["goal"]["target_level"], 7)
            self.assertEqual(g7["goal"]["label"], "HSK 7-9")
            self.assertEqual(g7["goal"]["target_words"], 10057)

            # Start and finish placement at HSK 7-9
            code, pstart = http_call(handler, "POST", "/api/placement/start", {})
            self.assertEqual(code, 200)
            self.assertEqual(pstart["target_level"], 7)
            self.assertEqual(pstart["levels"], [1, 2, 3, 4, 5, 6, 7])
            con = app_obj.con()
            sid = log_placement_session(con, pstart, sid=pstart["session_id"], claim_up_to=2)
            con.close()
            code, pread = http_call(handler, "POST", "/api/placement/reading", {"session_id": sid})
            self.assertEqual(code, 200)
            self.assertTrue(pread["sentences"])
            code, pfin = http_call(handler, "POST", "/api/placement/finish", {"session_id": sid})
            self.assertEqual(code, 200)
            self.assertEqual(pfin["target_level"], 7)

            # Switch down to HSK 1 via POST /api/goal -> queue updates to HSK 1 scope
            code, g1 = http_call(handler, "POST", "/api/goal", {"target_level": 1})
            self.assertEqual(code, 200)
            self.assertEqual(g1["goal"]["target_level"], 1)
            self.assertLessEqual(g1["queue"]["queued"], 294)

            code, card_res = http_call(handler, "POST", "/api/cards/next", {})
            self.assertEqual(code, 200)
            if card_res["card"]:
                self.assertEqual(card_res["card"]["lvl"], 1)

            code, bundle_res = http_call(handler, "POST", "/api/bundle", {})
            self.assertEqual(code, 200)
            self.assertTrue(bundle_res["sentences"])

            code, stats_res = http_call(handler, "GET", "/api/stats")
            self.assertEqual(code, 200)
            self.assertEqual(stats_res["words"]["target_level"], 1)
            self.assertEqual(stats_res["words"]["target_label"], "HSK 1")
            self.assertEqual(stats_res["words"]["target"], 294)

            # Switch to HSK 4 and verify
            code, g4 = http_call(handler, "POST", "/api/goal", {"target_level": 4})
            self.assertEqual(code, 200)
            self.assertEqual(g4["goal"]["target_words"], 1950)

            # Graph supports HSK 7 word and uses generic error for missing node
            code, gr_ok = http_call(handler, "POST", "/api/graph", {"node": "溜达", "depth": 1})
            self.assertEqual(code, 200)
            self.assertEqual(gr_ok["center"], "溜达")
            code, gr_err = http_call(handler, "POST", "/api/graph", {"node": "zzzz", "depth": 1})
            self.assertEqual(code, 400)
            self.assertIn("not in the HSK graph", gr_err["error"])


if __name__ == "__main__":
    unittest.main()
