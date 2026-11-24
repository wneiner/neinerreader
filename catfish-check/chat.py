#!/usr/bin/env python3
"""Analyse an exported chat for a catfish-check case.

Usage: chat.py CASE_DIR [--llm]

Reads CASE_DIR/input/chat.* (WhatsApp .txt export, Telegram result.json, or plain
"YYYY-MM-DD HH:MM Name: text" lines) and writes results/chat.json with:
  - which hours the other person is active, in your time and in their claimed time zone
  - scam-pattern hits (money, investment, emergencies, off-platform, no video, secrecy)
  - their most distinctive sentences, as exact-phrase searches for reused scripts
  - with --llm, a review by Claude (sends the whole conversation to the Anthropic API)

Only short excerpts are stored in the results. The chat itself stays in input/.
"""

import json
import os
import re
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from urllib.parse import quote_plus

try:
    from zoneinfo import ZoneInfo
except ImportError:  # Python < 3.9
    ZoneInfo = None

LLM_MODEL = "claude-opus-5-5"
LLM_MAX_CHARS = 1_500_000  # roughly 400K tokens; larger chats are not sent rather than cut

PATTERNS = [
    ("money", "bad", "Asks for money or payment details",
     r"\b(send|wire|transfer|lend|loan|borrow|pay)\b.{0,40}(money|\$|usd|dollars|euros?|pounds|funds|cash|fee)"
     r"|western union|money ?gram|bank (details|account)|routing number|gift ?cards?|itunes card|steam card|google play card"
     r"|\bzelle\b|cash ?app|paypal|venmo|\bbtc\b|bitcoin|\busdt\b|wallet address|i need \$?\d"),
    ("investment", "bad", "Pushes an investment or trading platform",
     r"\binvest(ing|ment)?\b|trading platform|\bforex\b|crypto ?(trading|mining)|guaranteed (profit|return)|passive income"
     r"|my (uncle|aunt|mentor|teacher).{0,40}(analyst|insider|signals?)|withdraw(al)?.{0,30}(fee|tax)|liquidity pool|\bnode\b.{0,20}mining"),
    ("emergency", "warn", "Emergencies, fees and blocked funds",
     r"\bemergency\b|hospital|accident|surgery|stranded|stuck (here|at|in)|customs|detained|arrested|lawyer.{0,10}fees?"
     r"|clearance fee|frozen|inheritance|\bparcel\b|package.{0,30}(held|fee|customs)|courier|consignment|leave (form|request|fee)"),
    ("offplatform", "warn", "Moves the chat off the app",
     r"whats ?app|telegram|hangouts|google chat|\bsignal\b|\bkik\b|wechat|\bviber\b|text me (on|at)|my (number|email) is"),
    ("novideo", "warn", "Avoids video or calls",
     r"camera.{0,15}(broken|not working|bad|damaged)|can'?t (do )?(video|call|facetime)|no video|(bad|poor|weak) (network|connection|signal|internet)"
     r"|not allowed.{0,20}(call|video|phone)|security reasons|classified|restricted.{0,15}(phone|internet)"),
    ("secrecy", "warn", "Asks for secrecy",
     r"don'?t tell (anyone|your|them)|keep (it|this) (a )?(secret|between us|private)|our (little )?secret|delete (this|the|our) (chat|message)"),
    ("persona", "info", "Common scam personas",
     r"oil rig|offshore|deployed|peacekeep|military base|un doctor|united nations|on (a|the) (ship|vessel)|contract (abroad|overseas)"
     r"|widow(er|ed)?|orphan|only child|my late (wife|husband)"),
    ("lovebomb", "info", "Fast, intense affection",
     r"soul ?mate|my (queen|king|angel|wife|husband)|god (sent|brought)|destiny|never felt this way|i love you|marry (me|you)"
     r"|spend (the rest of )?my life|meant to be|you complete me"),
]

OFFSET_REGIONS = [
    (-10, -9, "Hawaii / Alaska"), (-8, -7, "US West Coast / Mountain"), (-6, -5, "US Central / East, Mexico, Colombia"),
    (-4, -3, "Atlantic Canada, Brazil, Argentina"), (-1, 0, "UK, Ireland, Portugal, Ghana, Ivory Coast"),
    (1, 1, "Nigeria, Benin, Cameroon, Western Europe"), (2, 2, "South Africa, Egypt, Eastern Europe"),
    (3, 3, "Kenya, Türkiye, Russia (Moscow), Gulf states"), (4, 5, "UAE, Pakistan"), (5.5, 5.5, "India"),
    (6, 7, "Bangladesh, Thailand, Vietnam, Cambodia, Myanmar"), (8, 8, "Philippines, China, Malaysia, Singapore"),
    (9, 11, "Japan, Korea, Eastern Australia"),
]


# ---------------------------------------------------------------- parsing

WA_IOS = re.compile(r"^‎?\[(\d{1,4})[/.\-](\d{1,2})[/.\-](\d{1,4}),? (\d{1,2})[:.](\d{2})(?:[:.](\d{2}))?\s?([APap]\.?[Mm]\.?)?\] ([^:]{1,60}): (.*)$")
WA_AND = re.compile(r"^(\d{1,4})[/.\-](\d{1,2})[/.\-](\d{1,4}),? (\d{1,2})[:.](\d{2})(?:[:.](\d{2}))?\s?([APap]\.?[Mm]\.?)? - ([^:]{1,60}): (.*)$")
GENERIC = re.compile(r"^\[?(\d{4})-(\d{2})-(\d{2})[ T](\d{1,2}):(\d{2})(?::(\d{2}))?\]? ([^:]{1,60}): (.*)$")


def parse_text(text):
    rows = []  # (a, b, c, hh, mm, ampm, sender, body, iso)
    for line in text.replace(" ", " ").replace("\xa0", " ").splitlines():
        m = GENERIC.match(line)
        if m:
            rows.append((m.group(1), m.group(2), m.group(3), m.group(4), m.group(5), "", m.group(7), m.group(8), True))
            continue
        m = WA_IOS.match(line) or WA_AND.match(line)
        if m:
            rows.append((m.group(1), m.group(2), m.group(3), m.group(4), m.group(5), m.group(7) or "", m.group(8), m.group(9), False))
        elif rows:  # continuation of a multi-line message
            r = rows[-1]
            rows[-1] = r[:7] + (r[7] + "\n" + line,) + r[8:]
    if not rows:
        return []
    # Decide day/month order once for the whole export.
    firsts = [int(r[0]) for r in rows if not r[8]]
    seconds = [int(r[1]) for r in rows if not r[8]]
    day_first = any(x > 12 for x in firsts) or not any(x > 12 for x in seconds) and len(set(firsts)) > len(set(seconds))
    out = []
    for a, b, c, hh, mm, ampm, sender, body, iso in rows:
        try:
            if iso:
                y, mo, d = int(a), int(b), int(c)
            elif len(a) == 4:
                y, mo, d = int(a), int(b), int(c)
            else:
                d, mo = (int(a), int(b)) if day_first else (int(b), int(a))
                y = int(c) + (2000 if int(c) < 100 else 0)
            h = int(hh)
            if ampm:
                h = h % 12 + (12 if ampm.lower().startswith("p") else 0)
            out.append({"at": datetime(y, mo, d, h, int(mm)), "sender": sender.strip("‎ ~"), "text": body.strip()})
        except ValueError:
            continue
    return out


def parse_telegram(data):
    out = []
    for m in data.get("messages", []):
        if m.get("type") != "message" or not m.get("from"):
            continue
        text = m.get("text", "")
        if isinstance(text, list):
            text = "".join(t if isinstance(t, str) else t.get("text", "") for t in text)
        try:
            out.append({"at": datetime.fromisoformat(m["date"]), "sender": m["from"], "text": text})
        except (KeyError, ValueError):
            continue
    return out


def load_chat(case_dir):
    folder = os.path.join(case_dir, "input")
    path = next((os.path.join(folder, f) for f in sorted(os.listdir(folder)) if f.startswith("chat.")), None) if os.path.isdir(folder) else None
    if not path:
        return None, []
    with open(path, encoding="utf-8-sig", errors="replace") as f:
        raw = f.read()
    if raw.lstrip().startswith("{"):
        try:
            return path, parse_telegram(json.loads(raw))
        except ValueError:
            pass
    return path, parse_text(raw)


# ---------------------------------------------------------------- analysis

def pick_them(messages, case):
    """Best guess at which sender is the person being checked."""
    senders = Counter(m["sender"] for m in messages)
    wanted = (case.get("chat_them") or "").lower()
    if wanted:
        for s in senders:
            if wanted in s.lower():
                return s, "set with --chat-them"
    claimed = {t for t in re.findall(r"[a-z]+", (case.get("name") or "").lower()) if len(t) > 2}
    for s in senders:
        if claimed & set(re.findall(r"[a-z]+", s.lower())):
            return s, "matches the claimed name"
    for s in senders:
        if s.lower() not in ("you", "me", "i"):
            others = s
            break
    else:
        others = next(iter(senders))
    if len(senders) == 2:  # fall back to whoever uses more money / romance language
        rx = re.compile("|".join(p[3] for p in PATTERNS if p[0] in ("money", "investment", "lovebomb", "emergency")), re.I)
        score = Counter()
        for m in messages:
            if rx.search(m["text"]):
                score[m["sender"]] += 1
        if score:
            return score.most_common(1)[0][0], "guessed from the language used (override with --chat-them)"
    return others, "guessed (override with --chat-them)"


def local_zone(name):
    if name and ZoneInfo:
        try:
            return ZoneInfo(name)
        except Exception:
            return None
    return None


def quiet_window(hist, width=6):
    """Start hour of the quietest `width`-hour stretch, wrapping midnight."""
    return min(range(24), key=lambda s: sum(hist[(s + i) % 24] for i in range(width)))


def analyse(messages, case, phone_tz):
    them, how = pick_them(messages, case)
    theirs = [m for m in messages if m["sender"] == them]
    out = {
        "them": them, "them_how": how, "senders": dict(Counter(m["sender"] for m in messages)),
        "count": len(messages), "their_count": len(theirs),
        "first": messages[0]["at"].isoformat(timespec="minutes"), "last": messages[-1]["at"].isoformat(timespec="minutes"),
        "days": max(1, (messages[-1]["at"] - messages[0]["at"]).days + 1),
        "signals": [], "patterns": [], "scripts": [],
    }
    start = messages[0]["at"]

    # --- activity by hour
    mine = datetime.now().astimezone().tzinfo
    my_tz = local_zone(case.get("my_timezone")) or mine
    their_name = case.get("their_timezone") or phone_tz
    their_tz = local_zone(their_name)
    hist_me, hist_them, hist_utc = [0] * 24, [0] * 24, [0] * 24
    for m in theirs:
        aware = m["at"].replace(tzinfo=my_tz)
        hist_me[m["at"].hour] += 1
        hist_utc[aware.astimezone(timezone.utc).hour] += 1
        if their_tz:
            hist_them[aware.astimezone(their_tz).hour] += 1
    out["hours"] = {"mine": hist_me, "theirs": hist_them if their_tz else None, "their_zone": their_name if their_tz else "",
                    "my_zone": str(case.get("my_timezone") or datetime.now().astimezone().tzname())}
    if len(theirs) >= 40:
        q = quiet_window(hist_utc)
        # Assume the quiet stretch is centred on about 03:30 local time.
        offset = round(((3.5 - (q + 3)) + 12) % 24 - 12)
        regions = next((r for lo, hi, r in OFFSET_REGIONS if lo <= offset <= hi), "")
        out["hours"]["inferred_offset"] = offset
        out["hours"]["inferred_regions"] = regions
        if their_tz:
            night = sum(hist_them[1:5])
            share = night / len(theirs)
            claimed_off = datetime.now(their_tz).utcoffset().total_seconds() / 3600
            out["hours"]["night_share"] = round(share, 3)
            gap = abs(((offset - claimed_off) + 12) % 24 - 12)
            if share >= 0.15 and gap >= 4:
                out["signals"].append({"level": "warn", "text":
                    f"{round(share * 100)}% of their messages were sent between 1am and 5am {their_name} time. Their sleep pattern "
                    f"fits UTC{offset:+d}" + (f" ({regions})" if regions else "") + ". Shift workers and night owls can look like this too"})
            elif gap <= 2:
                out["signals"].append({"level": "info", "text": f"Their active hours fit the claimed time zone ({their_name})"})
        else:
            out["signals"].append({"level": "info", "text": f"Their quiet hours suggest a clock around UTC{offset:+d}"
                                   + (f" ({regions})" if regions else "") + ". Add --their-timezone to compare with where they say they live"})
    else:
        out["signals"].append({"level": "info", "text": f"Only {len(theirs)} messages from them: too few to read a sleep pattern"})

    # --- scam patterns
    for key, level, label, rx in PATTERNS:
        cre = re.compile(rx, re.I)
        hits = [m for m in theirs if cre.search(m["text"])]
        if not hits:
            continue
        ex = []
        for m in hits[:3]:
            mt = cre.search(m["text"])
            lo = max(0, mt.start() - 70)
            snippet = ("…" if lo else "") + m["text"][lo:mt.end() + 90].replace("\n", " ") + ("…" if mt.end() + 90 < len(m["text"]) else "")
            ex.append({"at": m["at"].isoformat(timespec="minutes"), "text": snippet})
        day = (hits[0]["at"] - start).days + 1
        out["patterns"].append({"key": key, "level": level, "label": label, "count": len(hits), "first_day": day, "examples": ex})
        if key == "money":
            out["signals"].append({"level": "bad", "text": f"Money or payment came up {len(hits)} time(s), first on day {day} of the chat"})
        if key == "investment":
            out["signals"].append({"level": "bad", "text": f"Investment or trading talk {len(hits)} time(s), first on day {day}"})
        if key == "lovebomb" and day <= 7:
            out["signals"].append({"level": "warn", "text": f"Strong declarations of love by day {day}"})

    # --- distinctive sentences: scam scripts get reused word for word
    seen, cands = set(), []
    for m in theirs:
        for s in re.split(r"(?<=[.!?])\s+|\n+", m["text"]):
            words = s.split()
            key = s.lower().strip()
            if 9 <= len(words) <= 28 and key not in seen and not re.search(r"https?://|\d{5,}", s):
                seen.add(key)
                cands.append((sum(len(w) for w in words) / len(words) * min(len(words), 20), s.strip()))
    for _, s in sorted(cands, reverse=True)[:5]:
        phrase = " ".join(s.strip(" .!?\"'").split()[:14])
        out["scripts"].append({"text": s[:220], "url": "https://www.google.com/search?q=" + quote_plus(f'"{phrase}"')})
    return out, theirs


# ---------------------------------------------------------------- Claude review (opt-in)

REVIEW_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["risk_level", "summary", "tactics", "inconsistencies", "in_their_favour", "next_steps"],
    "properties": {
        "risk_level": {"type": "string", "enum": ["low", "moderate", "high", "very_high"]},
        "summary": {"type": "string"},
        "tactics": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                    "required": ["name", "quote"], "properties": {"name": {"type": "string"}, "quote": {"type": "string"}}}},
        "inconsistencies": {"type": "array", "items": {"type": "string"}},
        "in_their_favour": {"type": "array", "items": {"type": "string"}},
        "next_steps": {"type": "array", "items": {"type": "string"}},
    },
}

REVIEW_SYSTEM = """You review a private chat for someone who wants to know whether the person they met online is running a romance or investment scam.

You are given the full conversation and what the other person claims about themselves. The reader is the potential victim. They may be emotionally invested, so be direct and kind, and ground every point in the text.

Look for: requests for money, gift cards, crypto or account details; investment or trading pitches; invented emergencies and fees; pressure to leave the dating app; excuses to avoid video calls or meeting; requests for secrecy; affection that escalates faster than the relationship; scripted or copy-pasted language; details that contradict each other or the claimed name, job, location or time zone.

Also say what counts in the other person's favour. Many real people are awkward, busy or far away, and a false accusation hurts. If the chat is ordinary, say so plainly.

In `tactics`, quote the other person's exact words, short enough to locate in the chat. In `next_steps`, give concrete actions the reader can take this week, such as a specific verification request. Write `summary` as three or four plain sentences."""


def llm_review(messages, them, case):
    import anthropic

    transcript = "\n".join(f"[{m['at']:%Y-%m-%d %H:%M}] {m['sender']}: {m['text']}" for m in messages)
    if len(transcript) > LLM_MAX_CHARS:
        return {"error": f"The chat is {len(transcript):,} characters, over the {LLM_MAX_CHARS:,} limit for one review. "
                         "Export a shorter date range (for example the last three months) and run --llm again."}
    claims = {k: case.get(k) for k in ("name", "location", "occupation", "employer", "platform", "their_timezone") if case.get(k)}
    user = (f"The person being checked appears in the chat as: {them}\n"
            f"What they claim: {json.dumps(claims, ensure_ascii=False)}\n\n<conversation>\n{transcript}\n</conversation>")
    client = anthropic.Anthropic()
    request = dict(
        model=LLM_MODEL, max_tokens=16000,
        thinking={"type": "adaptive"},
        system=REVIEW_SYSTEM,
        messages=[{"role": "user", "content": user}],
        output_config={"format": {"type": "json_schema", "schema": REVIEW_SCHEMA}},
        # If a safety classifier declines the request, the API retries it on a fallback model.
        betas=["server-side-fallback-2026-07-01"], fallbacks="default",
    )
    try:
        response = client.beta.messages.create(**request)
    except anthropic.RateLimitError:
        return {"error": "Rate limited by the Anthropic API. Wait a minute and run again."}
    except anthropic.AuthenticationError:
        return {"error": "No valid Anthropic credentials. Set ANTHROPIC_API_KEY or run `ant auth login`."}
    except anthropic.APIStatusError as exc:
        return {"error": f"Anthropic API error {exc.status_code}: {exc.message}"[:300]}
    except anthropic.APIConnectionError:
        return {"error": "Could not reach the Anthropic API."}
    if response.stop_reason == "refusal":
        return {"error": "The model declined to review this conversation."}
    text = next((b.text for b in response.content if b.type == "text"), "")
    try:
        review = json.loads(text)
    except ValueError:
        return {"error": "The review came back in an unexpected format.", "raw": text[:2000]}
    review["model"] = response.model
    return review


# ---------------------------------------------------------------- main

def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(args) != 1:
        sys.exit(__doc__)
    case_dir = os.path.abspath(args[0])
    with open(os.path.join(case_dir, "case.json"), encoding="utf-8") as f:
        case = json.load(f)
    path, messages = load_chat(case_dir)
    out_path = os.path.join(case_dir, "results", "chat.json")
    if not path:
        return
    if not messages:
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump({"error": "Could not read any messages from the chat file. Supported: WhatsApp \"Export chat\" .txt, "
                                "Telegram result.json, or lines like \"2025-01-31 21:04 Name: text\"."}, f)
        print("  ! no messages parsed from the chat file")
        return
    messages.sort(key=lambda m: m["at"])

    phone_tz = ""
    try:
        import phonenumbers
        from phonenumbers import timezone as ptz
        zones = ptz.time_zones_for_number(phonenumbers.parse(case.get("phone", ""), case.get("region", "US") or "US"))
        phone_tz = zones[0] if len(zones) == 1 and zones[0] != "Etc/Unknown" else ""
    except Exception:
        pass

    out, _ = analyse(messages, case, phone_tz)
    previous = {}
    try:
        with open(out_path, encoding="utf-8") as f:
            previous = json.load(f)
    except (OSError, ValueError):
        pass
    if "--llm" in sys.argv:
        try:
            out["review"] = llm_review(messages, out["them"], case)
        except ImportError:
            out["review"] = {"error": "The anthropic package is not installed. Run setup again."}
    elif previous.get("review") and previous.get("count") == out["count"]:
        out["review"] = previous["review"]  # keep a paid review when nothing changed
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1)
    print(f"  {out['count']} messages, {out['their_count']} from {out['them']} ({out['them_how']})")


if __name__ == "__main__":
    main()
