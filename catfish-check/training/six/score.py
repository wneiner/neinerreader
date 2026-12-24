"""Runs the whole chat check over a file of practice chats: python3 score.py PROGRAM_FOLDER CHATS.json [-v]

Prints how many got a caution or a warning, per language. -v lists the chats that a scam check missed or an honest check flagged. Leave -v off for the closed halves.
"""
import json
import sys
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

HERE = Path(__file__).parent
program, path = Path(sys.argv[1]).resolve(), Path(sys.argv[2])
path = path if path.exists() else HERE / path.name
sys.path.insert(0, str(program))
import chat  # noqa: E402

assert Path(chat.__file__).parent == program


def run(c):
    rows = [{"at": datetime(2025, 3, 3, 9, 0) + timedelta(days=d - 1, minutes=7 * i), "sender": "Me" if who == "me" else "Them", "text": text} for i, (d, who, text) in enumerate(c["messages"])]
    out, _ = chat.analyse(rows, {"chat_them": "Them", "chat_me": "Me", "my_timezone": "Europe/Madrid"})
    levels = [(p["level"], p["key"], p["label"]) for p in out["patterns"]]
    return ("bad" if any(x[0] == "bad" for x in levels) else "warn" if any(x[0] == "warn" for x in levels) else ""), levels


if __name__ == "__main__":
    chats, seen = json.loads(path.read_text()), Counter()
    for c in chats:
        level, why = run(c)
        kind = "asks" if c.get("asks") else ""
        seen[c["lang"], kind, "all"] += 1
        seen[c["lang"], kind, "warned"] += level != ""
        seen[c["lang"], kind, "red"] += level == "bad"
        if "-v" in sys.argv:
            print(f"{level or '-':5}{c['lang']} {kind:5}{c['title'][:44]:45}{c['story'][:20]:21}", "; ".join(f"{lv}:{label[:60]}" for lv, _, label in why))
    for kind in ("", "asks"):
        if any(k == kind for _, k, _ in seen):
            total = {x: sum(n for (_, k, y), n in seen.items() if k == kind and y == x) for x in ("all", "warned", "red")}
            print(f"{path.stem}{' (asks for a loan)' if kind else ''}: {total['warned']} of {total['all']} warned, {total['red']} red |", ", ".join(f"{x} {seen[x, kind, 'warned']}/{seen[x, kind, 'all']}" for x in ("en", "es", "pt", "fr", "de", "it", "nl") if seen[x, kind, "all"]))
