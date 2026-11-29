"""Experiment: how long from "Send" to the tutor's voice, in the real page (headless Chrome).

Starts a server on a copy of a study DB, opens a conversation, and answers N turns by press-to-talk with a
scripted recognizer. Measures, per turn, Send -> first sound of the reply (an <audio> 'playing' event).
The scripted recognizer fires `onend` FINALIZE_MS after stop(): real Chrome's delay is not known here, so
the number is a stated assumption, not a measurement.

    .venv/bin/python tools/exp_tutor/latency.py --db <copy of study.db> [--root <checkout>] [--turns 6]
"""
import argparse, json, shutil, statistics, subprocess, sys, tempfile, time, urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

FINALIZE_MS = 800
LINES = ["我们两个人", "有没有菜单", "我要一个宫保鸡丁，还有米饭", "不要太辣，我不能吃辣的", "我们喝茶吧", "这个菜多少钱",
         "还要一个汤", "好的，就要这个", "我们吃完了，买单", "可以用手机付钱吗"]
HOOK = """
window.__played = [];
const orig = HTMLMediaElement.prototype.play;
HTMLMediaElement.prototype.play = function () {
  this.addEventListener('playing', () => window.__played.push(performance.now()), { once: true });
  return orig.call(this);
};
"""
RECOGNIZER = """([text, delay]) => {
  class Scripted {
    start() { setTimeout(() => this.onresult && this.onresult({ resultIndex: 0, results: [Object.assign([{ transcript: text }], { isFinal: true })] }), 200); }
    stop() { setTimeout(() => this.onend && this.onend(), delay); }
    abort() { this.onend && this.onend(); }
  }
  window.SpeechRecognition = window.webkitSpeechRecognition = Scripted;
}"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True)
    ap.add_argument("--root", default=str(Path(__file__).resolve().parents[2]), help="checkout to serve")
    ap.add_argument("--turns", type=int, default=10)
    ap.add_argument("--port", type=int, default=8793)
    a = ap.parse_args()
    tmp = Path(tempfile.mkdtemp())
    shutil.copy(a.db, tmp / "study.db")
    srv = subprocess.Popen([sys.executable, "-m", "app.server", "--db", str(tmp / "study.db"), "--port", str(a.port),
                            "--launch-agents", str(tmp / "agents")], cwd=a.root, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    out, stages = [], []
    try:
        for _ in range(60):
            try:
                urllib.request.urlopen(f"http://localhost:{a.port}/", timeout=1)
                break
            except OSError:
                time.sleep(0.5)
        with sync_playwright() as p:
            b = p.chromium.launch(channel="chrome", headless=True, args=["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream",
                                                                         "--autoplay-policy=no-user-gesture-required"])
            ctx = b.new_context(permissions=["microphone"])
            ctx.add_init_script(HOOK)
            page = ctx.new_page()
            page.goto(f"http://localhost:{a.port}/#/talk/food")
            tutor = page.locator(".bubble.tutor")
            tutor.first.wait_for(timeout=60000)
            for i, line in enumerate(LINES[:a.turns]):
                page.wait_for_function("() => !document.querySelector('.big-record').disabled", timeout=60000)
                page.evaluate(RECOGNIZER, [line, FINALIZE_MS])
                page.keyboard.press("Space")
                page.wait_for_function(f"() => document.querySelector('.live').textContent.includes({json.dumps(line)})", timeout=10000)
                n = page.evaluate("window.__played.length")
                t_send = page.evaluate("performance.now()")
                page.keyboard.press("Space")
                page.wait_for_function(f"() => window.__played.length > {n}", timeout=60000)
                sound = page.evaluate(f"window.__played[{n}]") - t_send
                out.append(round(sound))
                print(f"turn {i + 1}: send -> first sound {sound / 1000:.2f} s", flush=True)
                page.wait_for_timeout(500)
            stages = page.evaluate("window.__talkTimings || []")  # only the new page code records stages
            b.close()
    finally:
        srv.terminate()
    print(json.dumps({"root": a.root, "finalize_ms_assumed": FINALIZE_MS, "send_to_sound_ms": out,
                      "median_ms": statistics.median(out), "p90_ms": sorted(out)[int(0.9 * len(out)) - 1],
                      "stages": stages}, ensure_ascii=False))


if __name__ == "__main__":
    main()
