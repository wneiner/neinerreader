"""Splits the invented chats of one kind into a half to learn from and a half that stays closed: python3 split.py scam|honest CHATS.json

The same number of every language, and of the chats in which somebody borrows money, goes into each half. It prints counts only, so nobody has read the closed half before it is scored.
"""
import json
import random
import sys
from pathlib import Path

HERE = Path(__file__).parent
kind, path = sys.argv[1:]
chats = json.loads(Path(path).read_text())
rnd, halves = random.Random(13), ([], [])
for group in sorted({(c["lang"], bool(c.get("asks"))) for c in chats}):
    part = [c for c in chats if (c["lang"], bool(c.get("asks"))) == group]
    rnd.shuffle(part)
    for i, c in enumerate(part):
        halves[i % 2].append(c)
for name, half in zip(("learn", "closed"), halves):
    (HERE / f"{kind}_{name}.json").write_text(json.dumps(half, ensure_ascii=False, indent=0) + "\n")
    print(kind, name, len(half), {x: sum(c["lang"] == x for c in half) for x in ("es", "pt", "fr", "de", "it", "nl")})
