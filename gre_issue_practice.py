#!/usr/bin/env python3
"""GRE "Analyze an Issue" typing-practice engine.

Subcommands:
    build            Parse the official ETS Issue Topic Pool PDF into JSONL.
    next [FLAG]      Draw a topic and load its default essay for typing.
    preview KEY      Load another stance of the current topic (1/2/3).
    menu             Print the stance menu for the current topic.
    list             One-line summary of every topic.
    check            Verify every paragraph fits one screen at the typing size.
    help             Show help.

Each topic carries up to three model essays, keyed by stance:
    for        commits to the statement
    against    commits against it
    balanced   concedes both halves, lands on a qualified position

The flag is the 3-digit topic number (001-159) in ETS pool order.
"""

from __future__ import annotations

import json
import os
import random
import re
import subprocess
import sys
import textwrap
from pathlib import Path

APP = "gre-issue-practice"

# When running from a clone, this file sits next to the data/ directory.
REPO_DIR = Path(__file__).resolve().parent


def _data_dir() -> Path:
    """Where the two JSONL files live.

    Order: $GRE_PRACTICE_DATA, then the clone's data/ dir, then the XDG data dir.
    """
    env = os.environ.get("GRE_PRACTICE_DATA")
    if env:
        return Path(env).expanduser()
    local = REPO_DIR / "data"
    if local.is_dir():
        return local
    base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    return base / APP


def _state_dir() -> Path:
    """Deck queue and session. Disposable, but worth keeping between runs."""
    base = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state")
    return base / APP


def _cache_dir() -> Path:
    """The scratch file tt reads. Safe to delete at any time."""
    base = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
    return base / APP


def _ensure(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


DATA_DIR = _data_dir()
TOPICS_PATH = DATA_DIR / "gre_issue_pool.jsonl"
ESSAYS_PATH = DATA_DIR / "gre_issue_essays.jsonl"
# Optional local copy of ETS's PDF, used by `build` when no path is given.
PDF_PATH = DATA_DIR / "issue-pool.pdf"
STATE_PATH = _ensure(_state_dir() / "deck.json")
SESSION_PATH = _ensure(_state_dir() / "session.json")
CACHE_PATH = _ensure(_cache_dir() / "typetest_gre.txt")

STANCES = ("for", "against", "balanced")
DEFAULT_STANCE = "balanced"

END_RE = re.compile(r"(position\.|based\.|presented\.)$")

# Smart punctuation -> ASCII so it is actually typeable, matching digest-practice.
PUNCT = str.maketrans({
    "\u2018": "'", "\u2019": "'",
    "\u201c": '"', "\u201d": '"',
    "\u2014": "--", "\u2013": "-", "\u2026": "...",
    "\u00a0": " ", "\u2002": " ", "\u2003": " ", "\u2009": " ",
    "\u00ad": "", "\u200b": "",
})

# At the default 18 pt the kitty window shows about 75 columns and 20 lines, so a
# paragraph longer than this would scroll off screen mid-paragraph. 75 x 20 = 1500.
WRAP_COLS = 75
MAX_LINES = 20
MAX_PARAGRAPH_CHARS = WRAP_COLS * MAX_LINES


def sanitize(text: str) -> str:
    """Make text typeable: ASCII punctuation, single spaces, no trailing blanks."""
    text = text.translate(PUNCT)
    text = re.sub(r"[ \t]+", " ", text)
    return "\n\n".join(p.strip() for p in text.split("\n\n") if p.strip())


def paragraph_lines(para: str, cols: int = WRAP_COLS) -> int:
    """Number of screen lines a paragraph occupies when wrapped at `cols`."""
    return len(textwrap.wrap(" ".join(para.split()), width=cols))


# --------------------------------------------------------------------------
# building the topic pool
# --------------------------------------------------------------------------

def parse_topics(text: str) -> list[tuple[str, str]]:
    """Return (statement, instruction) pairs from the pool PDF text."""
    text = text.replace("\f", "\n")
    lines = [ln.strip() for ln in text.splitlines()]

    keep: list[str] = []
    for ln in lines:
        if not ln:
            keep.append("")
            continue
        if re.fullmatch(r"\d{1,3}", ln):
            continue  # page number
        if "ets.org" in ln.lower():
            continue  # URL
        if "copyright" in ln.lower():
            break  # footer: drop it and everything after
        keep.append(ln)

    start = 0
    for i, ln in enumerate(keep):
        if ln.endswith("actual test."):
            start = i + 1
            break
    body = keep[start:]

    topics: list[tuple[str, str]] = []
    i, n = 0, len(body)
    while i < n:
        while i < n and not body[i]:
            i += 1
        if i >= n:
            break
        stmt: list[str] = []
        while i < n and body[i] and not body[i].startswith("Write a response"):
            stmt.append(body[i])
            i += 1
        while i < n and not body[i]:
            i += 1
        if i >= n:
            break
        instr: list[str] = []
        while i < n and body[i]:
            instr.append(body[i])
            if END_RE.search(body[i]):
                i += 1
                break
            i += 1
        topics.append((" ".join(stmt).strip(), " ".join(instr).strip()))
    return topics


def classify(instruction: str) -> str:
    if "agree or disagree with the statement" in instruction:
        return "statement"
    if "agree or disagree with the recommendation" in instruction:
        return "recommendation"
    if "claim and the reason" in instruction:
        return "claim-reason"
    if "agree or disagree with the claim." in instruction:
        return "claim"
    if "which view more closely aligns" in instruction:
        return "views"
    if "views on the policy" in instruction:
        return "policy"
    return "other"


def pdf_text(pdf: Path) -> str:
    cp = subprocess.run(
        ["pdftotext", "-enc", "UTF-8", "-q", str(pdf), "-"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if cp.returncode != 0:
        raise RuntimeError(cp.stderr.strip() or f"pdftotext failed: {pdf.name}")
    return cp.stdout


ETS_POOL_URL = "https://www.ets.org/pdfs/gre/issue-pool.pdf"


def cmd_build(pdf_arg: str | None = None) -> int:
    pdf = Path(pdf_arg).expanduser() if pdf_arg else PDF_PATH
    if not pdf.exists():
        print(f"No topic-pool PDF found at {pdf}", file=sys.stderr)
        print()
        print("Download ETS's public pool first:", file=sys.stderr)
        print(f"  curl -L -o {pdf} {ETS_POOL_URL}", file=sys.stderr)
        print()
        print("Or point at an existing copy:", file=sys.stderr)
        print("  gre-issue-practice --build /path/to/issue-pool.pdf", file=sys.stderr)
        print()
        print("Note: the shipped data/gre_issue_pool.jsonl is already built,", file=sys.stderr)
        print("so you only need this if you want to rebuild it.", file=sys.stderr)
        return 1

    topics = parse_topics(pdf_text(pdf))
    with TOPICS_PATH.open("w", encoding="utf-8") as f:
        for i, (stmt, instr) in enumerate(topics, 1):
            f.write(json.dumps({
                "flag": f"{i:03d}",
                "statement": stmt,
                "instruction": instr,
                "type": classify(instr),
            }, ensure_ascii=False) + "\n")
    STATE_PATH.unlink(missing_ok=True)
    print(f"Topics parsed: {len(topics)}")
    print(f"Database: {TOPICS_PATH}")
    return 0


def load_topics() -> list[dict]:
    if not TOPICS_PATH.exists():
        return []
    return [json.loads(ln) for ln in TOPICS_PATH.read_text(encoding="utf-8").splitlines() if ln.strip()]


def load_essays() -> dict[str, dict[str, dict]]:
    """Return {flag: {stance: entry}}. Lines without a stance are 'balanced'."""
    if not ESSAYS_PATH.exists():
        return {}
    out: dict[str, dict[str, dict]] = {}
    for ln in ESSAYS_PATH.read_text(encoding="utf-8").splitlines():
        if not ln.strip():
            continue
        e = json.loads(ln)
        stance = e.get("stance") or DEFAULT_STANCE
        out.setdefault(e["flag"], {})[stance] = e
    return out


def ordered_stances(by_stance: dict[str, dict]) -> list[str]:
    return [s for s in STANCES if s in by_stance]


# --------------------------------------------------------------------------
# session: which topic is loaded, and which stance is in the cache
# --------------------------------------------------------------------------

def write_session(flag: str, avail: list[str], loaded: str) -> None:
    SESSION_PATH.write_text(json.dumps({
        "flag": flag, "available": avail, "loaded": loaded,
    }), encoding="utf-8")


def read_session() -> dict | None:
    if not SESSION_PATH.exists():
        return None
    try:
        s = json.loads(SESSION_PATH.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, ValueError):
        return None
    if not isinstance(s, dict) or "flag" not in s:
        return None
    return s


def load_state() -> dict:
    """Deck state. Tolerates the old bare-list format."""
    if not STATE_PATH.exists():
        return {"queue": [], "last_default": "against"}
    try:
        raw = json.loads(STATE_PATH.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, ValueError):
        return {"queue": [], "last_default": "against"}
    if isinstance(raw, list):          # legacy: bare queue
        return {"queue": raw, "last_default": "against"}
    if not isinstance(raw, dict):
        return {"queue": [], "last_default": "against"}
    raw.setdefault("queue", [])
    raw.setdefault("last_default", "against")
    return raw


def save_state(state: dict) -> None:
    STATE_PATH.write_text(json.dumps(state), encoding="utf-8")


def pick_default(avail: list[str], state: dict) -> str:
    """Alternate for/against so hitting Enter does not always give one pole."""
    if "for" in avail and "against" in avail:
        nxt = "for" if state.get("last_default") == "against" else "against"
        state["last_default"] = nxt
        return nxt
    return avail[0]


def show(e: dict, stance: str, remaining: str | None = None) -> None:
    print()
    print(f"GRE Issue #{e['flag']}  [{e.get('type', '')}]  ({stance})")
    print()
    print(e["statement"])
    print()
    print(e["instruction"])
    if e.get("note"):
        print()
        print(f"Note ({stance}): {e['note']}")
    if remaining is not None:
        print()
        print(remaining)


def cmd_next(flag: str | None = None) -> int:
    essays = load_essays()
    if not essays:
        print("No essays yet. Add them to gre_issue_essays.jsonl.", file=sys.stderr)
        return 1

    state = load_state()
    remaining = None

    if flag is not None:
        if flag not in essays:
            print(f"No essay for flag '{flag}'. Run 'gre-issue-practice -l' to list flags.",
                  file=sys.stderr)
            return 1
    else:
        queue: list[str] = [k for k in state["queue"] if k in essays]
        if not queue:
            queue = sorted(essays)
            random.shuffle(queue)
        flag = queue.pop(0)
        state["queue"] = queue
        remaining = f"Remaining: {len(queue)} / {len(essays)}"
        if not queue:
            remaining += "\nDeck finished - next draw reshuffles."

    by_stance = essays[flag]
    avail = ordered_stances(by_stance)
    default = pick_default(avail, state)
    save_state(state)

    CACHE_PATH.write_text(sanitize(by_stance[default]["essay"]) + "\n", encoding="utf-8")
    write_session(flag, avail, default)
    show(by_stance[default], default, remaining)
    return 0


def cmd_menu() -> int:
    """Print the stance menu for the loaded topic."""
    s = read_session()
    if not s:
        return 1
    avail = s.get("available") or []
    loaded = s.get("loaded", "")
    parts = [f"[{i}] {st}" for i, st in enumerate(avail, 1)]
    print("Which essay?  " + "   ".join(parts) +
          f"   Enter: start typing   (loaded: {loaded})")
    return 0


def cmd_preview(key: str) -> int:
    """Load stance `key` (1-based index into the session's available list)."""
    s = read_session()
    if not s:
        print("No topic loaded. Run: gre-issue-practice", file=sys.stderr)
        return 1
    avail = s.get("available") or []
    try:
        idx = int(key) - 1
    except ValueError:
        print(f"Unknown choice '{key}'.", file=sys.stderr)
        return 1
    if not 0 <= idx < len(avail):
        print(f"Unknown choice '{key}'.", file=sys.stderr)
        return 1

    stance = avail[idx]
    essays = load_essays()
    e = essays.get(s["flag"], {}).get(stance)
    if not e:
        print(f"No {stance} essay for flag {s['flag']}.", file=sys.stderr)
        return 1

    CACHE_PATH.write_text(sanitize(e["essay"]) + "\n", encoding="utf-8")
    write_session(s["flag"], avail, stance)
    print(f"--- {stance} ---")
    if e.get("note"):
        print(f"Note: {e['note']}")
    print()
    return 0


def cmd_list() -> int:
    topics = load_topics()
    if not topics:
        print("No topics. Run: python3 gre_issue_practice.py build", file=sys.stderr)
        return 1
    essays = load_essays()
    marks = {"for": "F", "against": "A", "balanced": "B"}
    for t in topics:
        have = ordered_stances(essays.get(t["flag"], {}))
        tag = "".join(marks[s] for s in have) or "-"
        print(f"{t['flag']} [{t['type']:14}] {tag:3}  {t['statement']}")
    return 0


def cmd_check() -> int:
    """Verify every paragraph fits one screen at the enlarged typing font."""
    essays = load_essays()
    if not essays:
        print("No essays to check.", file=sys.stderr)
        return 1
    over: list[tuple[str, int]] = []
    dirty: list[str] = []
    worst = ("", 0)
    paragraphs = 0
    count = 0
    for flag in sorted(essays):
        for stance, e in essays[flag].items():
            count += 1
            if sanitize(e["essay"]) != e["essay"].strip():
                dirty.append(f"{flag}/{stance}")
            for para in e["essay"].split("\n\n"):
                if not para.strip():
                    continue
                paragraphs += 1
                n = paragraph_lines(para)
                if n > worst[1]:
                    worst = (f"{flag}/{stance}", n)
                if n > MAX_LINES:
                    over.append((f"{flag}/{stance}", n))
    print(f"topics: {len(essays)}   essays: {count}   paragraphs: {paragraphs}")
    font = os.environ.get("GRE_PRACTICE_FONT", "18")
    print(f"limit: {MAX_LINES} lines x {WRAP_COLS} cols at {font} pt")
    print(f"longest paragraph: {worst[1]} lines ({worst[0]})")
    print(f"over the limit  : {len(over)}" + (f"  -> {over}" if over else ""))
    print(f"needs sanitizing: {len(dirty)}" + (f"  -> {dirty}" if dirty else ""))
    return 0 if not over and not dirty else 1


def cmd_stats() -> int:
    """How many topics have which stances."""
    essays = load_essays()
    both = sum(1 for f in essays if {"for", "against"} <= set(essays[f]))
    only_bal = sum(1 for f in essays if set(essays[f]) == {"balanced"})
    total = sum(len(v) for v in essays.values())
    print(f"topics: {len(essays)}   essays: {total}")
    print(f"for+against ready: {both}")
    print(f"balanced only    : {only_bal}")
    return 0


HELP = """GRE "Analyze an Issue" typing practice.

Usage:
  gre-issue-practice [FLAG]   draw a topic (random if FLAG omitted)
  gre-issue-practice -l       list all topics (F=for A=against B=balanced)
  gre-issue-practice -c       check every paragraph fits one 18 pt screen
  gre-issue-practice -s       show how many topics have for/against pairs
  gre-issue-practice -h       show this help

  gre-issue-practice --build [PDF]   rebuild the topic list from ETS's pool PDF

The flag is the 3-digit topic number (001-159) from the official ETS pool.

After the topic is shown you get a menu:

  1  preview the FOR essay        (commits to the statement)
  2  preview the AGAINST essay    (commits against it)
  3  preview the BALANCED essay   (concedes both, lands qualified)

Previewing writes that essay to the typing cache, so you can look at one,
then the other, then press Enter. Enter at any point starts typing whatever
is currently loaded. Only the stances that exist for this topic are offered.

Environment:
  GRE_PRACTICE_DATA   directory holding the two .jsonl files
  GRE_PRACTICE_FONT   type size used during practice (kitty only, default 18)
"""


def main() -> int:
    args = sys.argv[1:]
    if not args or args[0] in ("-h", "--help", "help"):
        print(HELP)
        return 0 if args else 2
    cmd = args[0]
    if cmd in ("build", "--build"):
        return cmd_build(args[1] if len(args) > 1 else None)
    if cmd in ("-l", "--list", "list"):
        return cmd_list()
    if cmd in ("-c", "--check", "check"):
        return cmd_check()
    if cmd in ("-s", "--stats", "stats"):
        return cmd_stats()
    if cmd == "next":
        return cmd_next(args[1] if len(args) > 1 else None)
    if cmd == "menu":
        return cmd_menu()
    if cmd == "preview":
        if len(args) < 2:
            print("preview needs a choice (1/2/3).", file=sys.stderr)
            return 1
        return cmd_preview(args[1])
    print(HELP)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
