"""Local HanziPace server: stdlib HTTP server for app/static/ plus a JSON API over data/study.db.

    .venv/bin/python -m app.server            # http://localhost:8766
    .venv/bin/python -m app.server --lan      # bind 0.0.0.0 and print Wi-Fi URL for phone
    .venv/bin/python -m app.server --db /tmp/x.db --port 8767 --launch-agents /tmp/agents
"""
import argparse, json, os, signal, socket, sys, mimetypes, urllib.parse, random, re, secrets, threading, time, urllib.error, urllib.request
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import conversation, corpus, db, graph, levels, momentum, obsidian, placement, reminder, stats, study, tts, tutor

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "app" / "static"
AUDIO_CACHE = ROOT / "data" / "audio_native"
CLIENT_ACTIVITIES = {"placement_vocab", "placement_listen", "placement_tone", "placement_read", "listen"}
BLOCK_ACTIVITY = {"cards": "card", "listen": "listen", "speak": "shadow"}
PLAN_TIME = re.compile(r"([01]\d|2[0-3]):[0-5]\d")


class App:
    def __init__(self, db_path, config_path, launch_agents=None):
        self.db_path = Path(db_path)
        # Only the learner's real database syncs the Obsidian vault and installs the reminder; e2e and verify runs
        # use throwaway DBs. --launch-agents points the reminder at a test folder and never calls launchctl.
        self.real_db = self.db_path.resolve() == (ROOT / "data" / "study.db").resolve()
        self.launch_agents = Path(launch_agents) if launch_agents else None
        self.reminder_dir = self.launch_agents or (reminder.AGENTS if self.real_db else None)
        self.rec_dir = self.db_path.parent / "recordings"
        self.cfg = json.loads(Path(config_path).read_text())
        self.c = corpus.load()
        self.graph = graph.Graph(self.c.words, graph.load_mmah())
        self.rng = random.Random()
        db.connect(self.db_path).close()

    def con(self):
        return db.connect(self.db_path)

    def new_session(self, prefix):
        return f"{prefix}{db.now():%Y%m%d-%H%M%S}-{secrets.token_hex(2)}"

    def _target_level(self, con):
        return levels.goal(con, self.cfg)["target_level"]

    # ---- API handlers: (app, body) -> JSON ----

    def state(self, con, _):
        g = levels.goal(con, self.cfg, self.c)
        lvl = g["target_level"]
        return {"placement": db.get_profile(con, "placement"), "config": self.cfg, "goal": g,
                "queue": study.queue_counts(con, self.cfg, self.c, lvl), "known": len(study.known_set(con)),
                "resume": study.resume_state(con, self.cfg), "momentum": self.momentum_state(con, None),
                "next_new": study.next_new_word(con, self.c, self.cfg, lvl)}

    def goal_set(self, con, body):
        lvl = levels.parse_level(body["target_level"])
        cur = levels.goal(con, self.cfg)
        raw_date = body.get("target_date")
        if raw_date:
            s = str(raw_date).strip()
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
                raise ValueError("target_date must be YYYY-MM-DD")
            date.fromisoformat(s)
            target_date = s
        else:
            target_date = cur["target_date"]
        has_placement = db.get_profile(con, "placement") is not None
        with con:
            db.set_profile(con, "goal", {"target_level": lvl, "target_date": target_date})
            if has_placement:
                levels.sync_goal_cards(con, self.c, lvl)
        if has_placement:
            self.sync_vault(lvl)
        g = levels.goal(con, self.cfg, self.c)
        return {"goal": g, "queue": study.queue_counts(con, self.cfg, self.c, lvl)}

    def momentum_state(self, con, _):
        out = momentum.summary(momentum.load(con), self.cfg["momentum"], db.now())
        return {**out, "plan": db.get_profile(con, "plan"),
                "reminder": bool(self.reminder_dir and reminder.plist_path(self.reminder_dir).exists())}

    def plan(self, con, body):
        cue, at = str(body.get("cue", "")).strip(), str(body.get("time", ""))
        if not 0 < len(cue) <= 80 or not PLAN_TIME.fullmatch(at):
            raise ValueError("a plan needs a cue of 1-80 characters and a time as HH:MM")
        plan = {"cue": cue, "time": at}
        with con:
            db.set_profile(con, "plan", plan)
        if self.reminder_dir is None:
            return {"plan": plan, "reminder": None}
        try:
            path = reminder.install(at, self.db_path, self.reminder_dir, load=self.launch_agents is None)
        except OSError as e:
            return {"plan": plan, "reminder": {"error": str(e)}}
        return {"plan": plan, "reminder": {"path": str(path)}}

    def placement_start(self, con, _):
        items = placement.build(self.c, self.rng, self._target_level(con))
        prefetch(it["audio"] for it in items["listen"])
        for rate in (-20, -10, 0):  # TONE_RATES in app/static/js/placement.js
            tts.prefetch((it["w"] for it in items["tone"]), self.cfg["tts_voice"], rate)
        return {"session_id": self.new_session("P"), **items}

    def placement_reading(self, con, body):
        lvl = self._target_level(con)
        est = placement.vocab_estimate(self.c, db.events(con, body["session_id"]), lvl)
        return placement.reading(self.c, placement.known_words(self.c, est), self.rng, target_level=lvl)

    def placement_finish(self, con, body):
        return placement.finish(con, self.c, body["session_id"], self._target_level(con))

    def reading_start(self, con, _):
        return {"session_id": self.new_session("R"),
                **placement.reading(self.c, study.known_set(con), self.rng, target_level=self._target_level(con))}

    def session_start(self, con, body):
        """A quick session is a fresh 5-minute cards block (id prefix Q, never resumed). A daily session resumes
        today's unfinished one if there is one, else starts a new one."""
        if body.get("quick"):
            resume, sid = None, self.new_session("Q")
            blocks = [{"id": "cards", "title": "Cards", "minutes": self.cfg["momentum"]["quick_minutes"]}]
        else:
            resume = study.resume_state(con, self.cfg)
            sid, blocks = resume["session_id"] if resume else self.new_session("S"), self.cfg["blocks"]
        return {"session_id": sid, "blocks": blocks,
                "queue": study.queue_counts(con, self.cfg, self.c, self._target_level(con)),
                "resume": resume, "obsidian": self.cfg.get("obsidian")}

    def session_summary(self, con, body):
        return momentum.feedback(momentum.load(con), body["session_id"], self.cfg["momentum"], db.now())

    def event(self, con, body):
        if body["activity"] not in CLIENT_ACTIVITIES:
            raise ValueError(f"activity {body['activity']!r} is not client-logged")
        with con:
            db.log_event(con, body["session_id"], body["activity"], body.get("item"), body.get("result", {}), body.get("ms"))
        return {"ok": True}

    def cards_next(self, con, body):
        lvl = self._target_level(con)
        card = study.next_card(con, self.c, self.cfg, body.get("exclude"), target_level=lvl)
        if card:
            tts.prefetch([card["w"]], self.cfg["tts_voice"], study.TTS_RATE["word"])
            if card.get("example") and not card["example"].get("audio"):
                tts.prefetch([card["example"]["zh"]], self.cfg["tts_voice"], study.TTS_RATE["sentence"])
            return {"card": card}
        q = study.queue_counts(con, self.cfg, self.c, lvl)
        return {"card": None, "capped": q["capped"], "later": q["later"]}

    def cards_review(self, con, body):
        if body["rating"] not in study.RATINGS:
            raise ValueError("rating must be 1-4")
        return study.review(con, body["session_id"], body["word"], body["rating"], body.get("ms"), body.get("extra", {}))

    def sync_vault(self, target_level=None):
        """Mirror study.db into the Obsidian vault in the background (about 0.2 s). Skipped if the vault is absent."""
        cfg = self.cfg.get("obsidian")
        if not cfg or not self.real_db:
            return

        def run():
            with VAULT_LOCK:
                try:
                    out = obsidian.export(self.db_path, obsidian.vault_path(cfg["vault"]), cfg["folder"], self.c, target_level=target_level)
                    print(f"obsidian: {out['changed']} of {out['notes']} notes updated", flush=True)
                except (SystemExit, OSError) as e:
                    print(f"obsidian: skipped ({e})", flush=True)

        threading.Thread(target=run, daemon=True).start()

    def block_end(self, con, body):
        self.sync_vault(self._target_level(con))
        with con:
            db.log_event(con, body["session_id"], BLOCK_ACTIVITY[body["block"]], stats.BLOCK_END,
                         {"block": body["block"], "block_ms": body["block_ms"], "reason": body["reason"]})
        return {"ok": True}

    def bundle(self, con, _):
        sents = study.listen_bundle(con, self.c, self.cfg, self.rng, target_level=self._target_level(con))
        prefetch(s["audio"] for s in sents)
        tts.prefetch((s["zh"] for s in sents if not s["audio"]), self.cfg["tts_voice"], study.TTS_RATE["sentence"])
        return {"sentences": sents}

    def lookup(self, con, body):
        return study.lookup(con, self.c, body["session_id"], body["word"], body.get("ms"), body.get("extra", {}))

    def shadow_items(self, con, body):
        sents = study.shadow_items(con, self.c, self.cfg, body["session_id"], self.rng, target_level=self._target_level(con))
        tts.prefetch((s["zh"] for s in sents if not s["audio"]), self.cfg["tts_voice"], study.TTS_RATE["sentence"])
        return {"sentences": sents}

    def shadow(self, con, body):
        return study.save_shadow(con, self.c, self.rec_dir, body)

    def graph_local(self, con, body):
        depth = int(body.get("depth", 1))
        if depth not in (1, 2):
            raise ValueError("depth must be 1 or 2")
        out = self.graph.local(body["node"], obsidian.card_states(self.db_path), depth)
        return {**out, "obsidian": self.cfg.get("obsidian")}

    def graph_search(self, con, body):
        states = obsidian.card_states(self.db_path)
        return {"results": [self.graph.node(n, states) for n in self.graph.search(str(body.get("q", "")))]}

    def converse_start(self, con, body):
        sid = body.get("session_id") or self.new_session(conversation.PREFIX)
        return conversation.start(con, self.c, self.cfg, sid, body["scenario"], target_level=self._target_level(con))

    def converse_turn(self, con, body):
        return conversation.turn(con, self.c, self.cfg, self.rec_dir, body, target_level=self._target_level(con))

    def converse_summary(self, con, body):
        return conversation.summary(con, self.c, body["session_id"], target_level=self._target_level(con))

    def converse_cards(self, con, body):
        return conversation.add_cards(con, self.c, body.get("words", []))

    def converse_scenarios(self, con, _):
        return {"scenarios": [{"id": k, **v} for k, v in conversation.tutor.SCENARIOS.items()], "backend": self.cfg["conversation"]["backend"]}

    def stats(self, con, _):
        return stats.compute(con, self.cfg, c=self.c)


ROUTES = {
    ("GET", "/api/state"): App.state,
    ("POST", "/api/goal"): App.goal_set,
    ("POST", "/api/placement/start"): App.placement_start,
    ("POST", "/api/placement/reading"): App.placement_reading,
    ("POST", "/api/placement/finish"): App.placement_finish,
    ("POST", "/api/reading/start"): App.reading_start,
    ("POST", "/api/session/start"): App.session_start,
    ("POST", "/api/session/summary"): App.session_summary,
    ("GET", "/api/momentum"): App.momentum_state,
    ("POST", "/api/plan"): App.plan,
    ("POST", "/api/event"): App.event,
    ("POST", "/api/cards/next"): App.cards_next,
    ("POST", "/api/cards/review"): App.cards_review,
    ("POST", "/api/block_end"): App.block_end,
    ("POST", "/api/bundle"): App.bundle,
    ("POST", "/api/lookup"): App.lookup,
    ("POST", "/api/shadow/items"): App.shadow_items,
    ("POST", "/api/shadow"): App.shadow,
    ("GET", "/api/stats"): App.stats,
    ("GET", "/api/converse/scenarios"): App.converse_scenarios,
    ("POST", "/api/converse/start"): App.converse_start,
    ("POST", "/api/converse/turn"): App.converse_turn,
    ("POST", "/api/converse/summary"): App.converse_summary,
    ("POST", "/api/converse/cards"): App.converse_cards,
    ("POST", "/api/graph"): App.graph_local,
    ("POST", "/api/graph/search"): App.graph_search,
}


FETCH_LOCK = threading.Lock()
VAULT_LOCK = threading.Lock()
cooldown_until = 0.0


# macOS ships a simplified regular-script (楷体) face as a preinstalled font asset that apps must activate before use.
# The page asks for it by URL so the study characters render in Kai without activating anything; nothing is copied.
KAI_GLOBS = ("PreinstalledAssetsV2/InstallWithOs/com_apple_MobileAsset_Font*/*/AssetData/Kai.ttf", "com_apple_MobileAsset_Font*/*/AssetData/Kai.ttf")


def kai_font():
    root = Path("/System/Library/AssetsV2")
    return next((p for g in KAI_GLOBS for p in sorted(root.glob(g))), None)


def fetch_audio(audio_id, wait=3):
    """Cached Tatoeba mp3. Tatoeba answers concurrent downloads with 429s and stalls, so fetch one at a time,
    give up after `wait` seconds in line, and back off for 30 s after a 429. The client falls back to TTS."""
    global cooldown_until
    path = AUDIO_CACHE / f"{audio_id}.mp3"
    if path.exists():
        return path.read_bytes()
    if not FETCH_LOCK.acquire(timeout=wait):
        raise OSError("another audio download is in progress")
    try:
        if not path.exists():
            if time.time() < cooldown_until:
                raise OSError("Tatoeba rate limit cooldown")
            req = urllib.request.Request(f"https://tatoeba.org/audio/download/{audio_id}", headers={"User-Agent": "hsk4-coach/0.1"})
            try:
                with urllib.request.urlopen(req, timeout=8) as r:
                    data = r.read()
            except urllib.error.HTTPError as e:
                if e.code == 429:
                    cooldown_until = time.time() + 30
                raise
            AUDIO_CACHE.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".part")
            tmp.write_bytes(data)
            tmp.replace(path)
    finally:
        FETCH_LOCK.release()
    return path.read_bytes()


def prefetch(audio_ids):
    ids = [i for i in audio_ids if i and not (AUDIO_CACHE / f"{i}.mp3").exists()]

    def run():
        for i in ids:
            try:
                fetch_audio(i, wait=60)
            except OSError:
                pass
            time.sleep(1)

    if ids:
        threading.Thread(target=run, daemon=True).start()


def make_handler(app):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            if args[1:2] != ("200",) or "/api/" in self.path and not self.path.startswith("/api/state"):
                super().log_message(fmt, *args)

        def send(self, code, body, ctype, extra_headers=None):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            for k, v in (extra_headers or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def send_stream(self, first, rest, ctype):
            """Stream a body of unknown length: no Content-Length, the connection closes at the end (HTTP/1.0)."""
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            try:
                self.wfile.write(first)
                for chunk in rest:
                    self.wfile.write(chunk)
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError):
                pass  # the page stopped this audio; nothing to send it

        def send_json(self, code, obj):
            self.send(code, json.dumps(obj, ensure_ascii=False).encode(), "application/json; charset=utf-8")

        def api(self, method):
            path = self.path.split("?")[0]
            fn = ROUTES.get((method, path))
            if fn is None:
                return self.send_json(404, {"error": f"no route {method} {path}"})
            try:
                size = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(size) or b"{}") if size else {}
                con = app.con()
                try:
                    out = fn(app, con, body)
                finally:
                    con.close()
            except (KeyError, ValueError, TypeError) as e:
                return self.send_json(400, {"error": f"{type(e).__name__}: {e}"})
            except RuntimeError as e:  # a tutor backend is down
                return self.send_json(503, {"error": str(e)})
            self.send_json(200, out)

        def do_POST(self):
            self.api("POST")

        def do_GET(self):
            path = self.path.split("?")[0]
            if path.startswith("/api/"):
                return self.api("GET")
            if path == "/tts":
                q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
                try:
                    text, rate = tts.parse(q.get("text", [""])[0], q.get("rate", ["0"])[0])
                    chunks = tts.stream(text, app.cfg["tts_voice"], rate)
                    first = next(chunks)  # fail before headers are sent, so errors still become a 502
                    return self.send_stream(first, chunks, "audio/mpeg")
                except ValueError as e:
                    return self.send_json(400, {"error": str(e)})
                except Exception as e:
                    return self.send_json(502, {"error": f"tts unavailable: {type(e).__name__}: {e}"})
            if path == "/fonts/kai.ttf":
                font = kai_font()
                if not font:
                    return self.send_json(404, {"error": "no system Kai font; the page falls back to Kaiti SC or PingFang"})
                body = font.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "font/ttf")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "max-age=31536000, immutable")
                self.end_headers()
                return self.wfile.write(body)
            m = re.fullmatch(r"/audio/(\d+)", path)
            if m:
                try:
                    return self.send(200, fetch_audio(int(m.group(1))), "audio/mpeg")
                except OSError as e:
                    return self.send_json(502, {"error": f"native audio unavailable: {e}"})
            file = (STATIC / (path.lstrip("/") or "index.html")).resolve()
            if not file.is_relative_to(STATIC) or not file.is_file():
                return self.send_json(404, {"error": "not found"})
            ctype = "application/manifest+json" if file.suffix == ".webmanifest" else (mimetypes.guess_type(file.name)[0] or "application/octet-stream")
            if ctype.startswith(("text/", "application/javascript", "application/manifest+json")):
                ctype += "; charset=utf-8"
            extra = {"Service-Worker-Allowed": "/"} if path == "/sw.js" else None
            self.send(200, file.read_bytes(), ctype, extra)

    return Handler


def lan_ip():
    for addr in (("10.255.255.255", 1), ("8.8.8.8", 80)):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.connect(addr)
                ip = s.getsockname()[0]
                if ip and not ip.startswith("127."):
                    return ip
        except OSError:
            pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if ip and not ip.startswith("127."):
                return ip
    except OSError:
        pass
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=str(ROOT / "data" / "study.db"))
    ap.add_argument("--config", default=str(ROOT / "app" / "config.json"))
    ap.add_argument("--host", default=os.environ.get("HOST", "127.0.0.1"))
    ap.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8766")))
    ap.add_argument("--lan", action="store_true", help="bind 0.0.0.0 and print the local Wi-Fi URL")
    ap.add_argument("--launch-agents", help="write the reminder LaunchAgent here without loading it (tests)")
    args = ap.parse_args()
    host = "0.0.0.0" if args.lan else args.host
    app = App(args.db, args.config, args.launch_agents)
    srv = ThreadingHTTPServer((host, args.port), make_handler(app))
    shown_host = "localhost" if host in ("127.0.0.1", "0.0.0.0") else host
    print(f"HanziPace on http://{shown_host}:{args.port}  (db {app.db_path})", flush=True)
    if args.lan or host == "0.0.0.0":
        ip = lan_ip()
        print(f"LAN URL: http://{ip or '<this-mac-ip>'}:{args.port}", flush=True)
    # SIGTERM (kill, e2e) exits through atexit, so live tutor sessions (agy processes) are closed, not orphaned.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    try:
        srv.serve_forever()
    finally:
        tutor.AGY_POOL.close_all()


if __name__ == "__main__":
    main()
