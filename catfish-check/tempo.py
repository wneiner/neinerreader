"""Signs in the clock times of a chat that a program, a script or several people write for them.

Nobody types faster than a thumb can move, and everybody sleeps. Both say nothing about honest people who paste, dictate or work
nights, so only a habit counts, never a single message, and the page says what else looks like this.
"""

import re
from datetime import timedelta

from common import plural

TYPED = 450      # letters a minute. The quickest phone typists manage about that much, most people 200
SPOKEN = 900     # letters a minute when somebody dictates
LONG = 300       # letters from which a reply is worth timing


def fast_replies(messages, them):
    """([(place, letters, minutes at most)], how many long replies there were, how many of them beat dictation too)."""
    exact = any(m["at"].second for m in messages)
    fast, long, beyond = [], 0, 0
    for i in range(1, len(messages)):
        m, before = messages[i], messages[i - 1]
        if m["sender"] != them or before["sender"] == them or m.get("voice") or m.get("passed"):
            continue
        letters = len(re.sub(r"https?://\S+|\s+", " ", m["text"]).strip())
        took = (m["at"] - before["at"]).total_seconds()
        if letters < LONG or not 0 <= took <= 600:
            continue
        long += 1
        minutes = (took + (1 if exact else 60)) / 60   # "9:05" can be anything up to 9:05:59
        if letters / minutes >= TYPED:
            fast.append((i, letters, minutes))
            beyond += letters / minutes >= SPOKEN
    return fast, long, beyond


def sleepless_days(theirs):
    """(days from noon to noon without four quiet hours, days with enough messages to tell)."""
    days = {}
    for _, m in theirs:
        days.setdefault((m["at"] - timedelta(hours=12)).date(), []).append(m["at"])
    without = enough = 0
    for day, times in days.items():
        if len(times) < 12:
            continue
        enough += 1
        noon = times[0].replace(hour=12, minute=0, second=0, microsecond=0)
        noon = noon.replace(year=day.year, month=day.month, day=day.day)
        points = [noon] + sorted(times) + [noon + timedelta(hours=24)]
        without += max(b - a for a, b in zip(points, points[1:])) < timedelta(hours=4)
    return without, enough


def signs(messages, theirs, them):
    if not messages[0]["at"]:
        return []
    out = []
    fast, long, beyond = fast_replies(messages, them)
    if len(fast) >= 3 and len(fast) >= long * 0.4:
        i, letters, minutes = max(fast, key=lambda f: f[1] / f[2])
        time = "within a minute" if minutes <= 1 else f"within {plural(round(minutes + 0.49), 'minute')}"
        serious = beyond >= 3
        out.append({"level": "warn" if serious else "info", "tag": "tempo", "n": i + 1, **({"short": "Long answers, quicker than anyone types"} if serious else {}),
                    "text": f"{len(fast)} of their {long} long answers came quicker than anyone can type them, for example {letters:,} letters {time} (message {i + 1:,}). "
                    + ("Texts copied from a script look like this, and so do answers written by a program" if serious else "Copied texts and programs that write answers look like this, and so does somebody who dictates")})
    without, enough = sleepless_days(theirs)
    if without >= 5 and without >= enough * 0.3:
        out.append({"level": "warn", "tag": "tempo", "text": f"On {without} of {plural(enough, 'busy day')} they never stopped writing for four hours, day or night. One person has to sleep. Several people who share an account look like this, and so does a program"})
    return out
