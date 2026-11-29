"""UI checks over the screens app/e2e.py saves (each <name>.png has a <name>.json with the visible text, the count
of controls, and where the primary action sits), plus a contrast check of the colour tokens in style.css.

    .venv/bin/python tools/ui_check.py app/screenshots                     # one set
    .venv/bin/python tools/ui_check.py docs/design/baseline app/screenshots  # old vs new

Copy rules flag what reads as machine-written or as the app's internals leaking into the UI.
Exit code 1 if the newest set has any copy or contrast finding.
"""
import json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CSS = ROOT / "app" / "static" / "style.css"

COPY_RULES = {
    "dash": re.compile(r"[—–]"),
    "plural": re.compile(r"\b1 (minutes|days|words|sentences|reviews|cards|turns|recordings)\b"),
    "iso-date": re.compile(r"\b20\d\d-\d\d-\d\d\b"),
    "long-decimal": re.compile(r"\b\d+\.\d{2,}\b"),
    "jargon": re.compile(r"\b(FSRS|retrievability|stability|binned|calibration|learning-step|Review state|timescale)\b", re.I),
    "ai-word": re.compile(r"\b(additionally|crucial|delve|enhance|foster|landscape|pivotal|showcase|testament|underscore|vibrant|seamless|effortless|empower)\b", re.I),
    "aside": re.compile(r"\([^)]{18,}\)"),  # long parenthetical explanations
    "middot": re.compile(r" · "),  # meta strings joined with middle dots: template chrome
    "arrow": re.compile(r"\S ?→|→ ?\S"),  # an arrow appended to link or button text
}


def facts(folder):
    return {p.stem: json.loads(p.read_text()) for p in sorted(Path(folder).glob("*.json"))}


def copy_findings(text):
    return [(rule, m.group(0)) for rule, rx in COPY_RULES.items() for m in rx.finditer(text)]


def luminance(hex_):
    rgb = [int(hex_[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    lin = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def contrast(a, b):
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def tokens():
    css = CSS.read_text()
    light = dict(re.findall(r"(--[\w-]+):\s*(#[0-9a-fA-F]{6})", css.split("@media")[0]))
    dark_block = re.search(r':root\[data-theme="dark"\]\s*\{(.*?)\}', css, re.S)
    dark = {**light, **dict(re.findall(r"(--[\w-]+):\s*(#[0-9a-fA-F]{6})", dark_block.group(1)))} if dark_block else {}
    return {"light": light, "dark": dark}


# Text token on background token, minimum ratio (WCAG 2.2 AA: 4.5 for text, 3 for large text and controls).
PAIRS = [("--ink", "--bg", 4.5), ("--ink", "--surface", 4.5), ("--muted", "--surface", 4.5), ("--muted", "--bg", 4.5),
         ("--muted", "--soft", 4.5), ("--accent", "--surface", 4.5), ("--accent-ink", "--accent", 4.5),
         ("--right", "--surface", 4.5), ("--wrong", "--surface", 4.5), ("--record", "--surface", 3.0)]


def contrast_findings():
    out = []
    for mode, t in tokens().items():
        for fg, bg, need in PAIRS:
            if fg in t and bg in t:
                r = contrast(t[fg], t[bg])
                if r < need:
                    out.append(f"{mode} {fg} on {bg}: {r:.2f} < {need}")
    return out


def summary(folder):
    f = facts(folder)
    rows, total = {}, 0
    for name, d in f.items():
        found = copy_findings(d["text"])
        total += len(found)
        rows[name] = {"controls": d["controls"], "primary_top": d["primary"] and d["primary"]["top"],
                      "primary_rank": d["primary"] and d["primary"]["rank"], "page_h": d["page_h"],
                      "overflow_x": d["overflow_x"], "copy": found}
    return rows, total


def main():
    sets = sys.argv[1:] or ["app/screenshots"]
    results = [summary(s) for s in sets]
    names = sorted(set().union(*(r[0] for r in results)))
    head = "screen".ljust(34) + "".join(f"{'controls':>9}{'primary@y':>10}{'rank':>5}{'copy':>5}  " for _ in sets)
    print(head)
    for n in names:
        line = n.ljust(34)
        for rows, _ in results:
            r = rows.get(n)
            line += (f"{r['controls']:>9}{str(r['primary_top']):>10}{str(r['primary_rank']):>5}{len(r['copy']):>5}  " if r else " " * 31)
        print(line)
    for s, (rows, total) in zip(sets, results):
        print(f"\n{s}: {total} copy findings")
        for n, r in rows.items():
            for rule, hit in r["copy"]:
                print(f"  {n}: {rule}: {hit!r}")
            if r["overflow_x"]:
                print(f"  {n}: horizontal overflow")
    # Layout gates on the newest set: Home's main action comes first and above the fold (y < 300 at 1100x900).
    rows, _ = results[-1]
    layout = [f"{n}: primary action is control {r['primary_rank']} at y {r['primary_top']}" for n, r in rows.items()
              if "home" in n and "first-run" not in n and (r["primary_rank"] != 0 or (r["primary_top"] or 9999) >= 300)]
    if not rows:
        layout.append(f"no screen facts (*.json) in {sets[-1]}: nothing was checked")
    print(f"\nlayout: {len(layout)} findings")
    for l in layout:
        print("  " + l)
    bad = contrast_findings()
    print(f"\ncontrast (style.css now): {len(bad)} findings")
    for b in bad:
        print("  " + b)
    sys.exit(1 if results[-1][1] or bad or layout else 0)


if __name__ == "__main__":
    main()
