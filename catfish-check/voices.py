#!/usr/bin/env python3
"""Writes down what is said in the voice messages of a chat, on this computer. Nothing is uploaded.

Usage: voices.py CASE_DIR              listens to the voice messages inside input/chat.zip, writes results/voices.json
       voices.py --pack FOLDER ZIP     makes one zip of a folder with an exported chat: its text and its voice messages
       voices.py --get-model           downloads the model that listens (about 460 MB, once)

Listening needs faster-whisper (setup --with-voice). Without it the messages are only counted, and compared with other cases.
The model makes mistakes with names, numbers, accents and noise, so what it wrote down is a lead: listen yourself before you rely on it.
"""

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import zipfile

from common import plural, write_atomic

AUDIO = (".opus", ".ogg", ".oga", ".m4a", ".aac", ".amr", ".mp3", ".wav", ".mp4")
MODEL = os.environ.get("CATFISH_VOICE_MODEL", "small")
MOST_FILES, MOST_BYTES, MOST_SECONDS = 300, 25 << 20, 2 * 3600
MOST_CHAT = 60 << 20
# What the model writes when nobody speaks. It learned from video subtitles.
SILENCE = re.compile(r"^\W*(?:thank(?:s| you)(?: (?:so|very) much)?(?: for (?:watching|listening|your attention))?|(?:please )?(?:like and )?subscribe\b.*|see you (?:in the )?next (?:time|video)|subtitles? by.*|sous-titres.*|untertitel.*|legendas.*|subtitulos.*|amara\.org.*|you|bye|\.+|♪+)\W*$", re.I)


def is_voice(name):
    """Whether a file in an export is a voice message. A video is also .mp4, so that ending only counts in a folder of audio."""
    low = name.lower()
    if "__macosx" in low or os.path.basename(low).startswith("."):
        return False
    return low.endswith(AUDIO[:-1]) or low.endswith(".mp4") and re.search(r"(?:^|/)audio(?:_files)?/", low) is not None


def pack(folder, target):
    """Telegram for the computer and unpacked exports are folders. Only the chat and its voice messages go in, not the photos."""
    picked, pages, chat = [], [], None
    for root, dirs, files in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if not d.startswith("."))[:200]
        for f in sorted(files):
            path = os.path.join(root, f)
            if os.path.islink(path) or not os.path.isfile(path):
                continue
            size, inside = os.path.getsize(path), os.path.relpath(path, folder)
            if re.fullmatch(r"messages\d*\.html", f) and size <= MOST_CHAT:
                pages.append((path, inside))
            elif f.lower().endswith((".txt", ".json")) and size <= MOST_CHAT:
                rank = (f.lower() in ("result.json", "_chat.txt", "message_1.json"), "chat" in f.lower(), size)
                chat = max(chat or (rank, path, inside), (rank, path, inside))
            elif is_voice(inside) and size <= MOST_BYTES and len(picked) < MOST_FILES:
                picked.append((path, inside))
    if pages and not chat:   # Telegram makes a new page for every thousand messages
        pages = [p for p in pages if os.path.dirname(p[1]) == os.path.dirname(pages[0][1])]
        chat, picked = (0, *pages[0]), pages[1:] + picked
    if not chat:
        sys.exit("There is no exported chat (a .txt, .json or messages.html file) in that folder.")
    with zipfile.ZipFile(target, "w", zipfile.ZIP_STORED) as z:
        z.write(chat[1], chat[2])
        for path, inside in picked:
            z.write(path, inside)
    print(f"  {chat[2]} and {plural(sum(is_voice(i) for _, i in picked), 'voice message')}")


def marks(data):
    """What a file says about the program that made it. A recording from the app itself says nothing."""
    out = []
    if b"c2pa" in data[:400_000] or b"c2pa" in data[-400_000:]:
        out.append("content credentials (C2PA)")
    for word, name in ((b"elevenlabs", "ElevenLabs"), (b"eleven labs", "ElevenLabs"), (b"openai", "OpenAI"), (b"play.ht", "PlayHT"), (b"resemble.ai", "Resemble AI"), (b"murf.ai", "Murf"), (b"speechify", "Speechify")):
        if word in data[:200_000].lower() or word in data[-200_000:].lower():
            out.append(name)
    return list(dict.fromkeys(out))


def listener():
    """The model, or None when it isn't installed."""
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        return None
    how = {"device": "cpu", "compute_type": "int8", "cpu_threads": max(1, min(8, (os.cpu_count() or 2) - 1))}
    try:
        return WhisperModel(MODEL, local_files_only=True, **how)   # the one that is here, without asking anybody
    except Exception:
        return WhisperModel(MODEL, **how)


def write_down(model, path):
    """{text, language, seconds} of one recording."""
    import numpy
    run = subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-protocol_whitelist", "file", "-i", path, "-t", str(MOST_SECONDS), "-vn", "-f", "f32le", "-ac", "1", "-ar", "16000", "-"], capture_output=True, timeout=300)
    sound = numpy.frombuffer(run.stdout[:len(run.stdout) // 4 * 4], dtype=numpy.float32)
    if len(sound) < 1600:   # less than a tenth of a second
        raise ValueError("no sound in it")
    parts, info = model.transcribe(sound, beam_size=5, vad_filter=True, condition_on_previous_text=False)
    said = []
    for p in parts:
        text = " ".join(p.text.split())
        if not text or SILENCE.match(text) or p.no_speech_prob > 0.6 and p.avg_logprob < -1:
            continue
        said.append((text, p.avg_logprob))
    sure = sum(s for _, s in said) / len(said) if said else 0
    return {"text": " ".join(t for t, _ in said)[:20_000], "language": info.language if said else "", "seconds": round(info.duration, 1), **({"unsure": True} if said and (sure < -0.9 or info.language_probability < 0.5) else {})}


def listen(case_dir, model_of=listener):
    source, target = os.path.join(case_dir, "input", "chat.zip"), os.path.join(case_dir, "results", "voices.json")
    if not zipfile.is_zipfile(source):
        if os.path.exists(target):   # of an earlier export
            os.remove(target)
        return None
    try:
        with open(target, encoding="utf-8") as f:
            old = {v["sha256"]: v for v in json.load(f)["files"].values() if "text" in v}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        old = {}
    out, model, asked, heard, began, problem = {}, None, False, 0.0, time.time(), ""
    with zipfile.ZipFile(source) as z:
        found = [i for i in z.infolist() if is_voice(i.filename) and 0 < i.file_size <= MOST_BYTES and not i.flag_bits & 1]
        for n, i in enumerate(found[:MOST_FILES]):
            try:
                data = z.read(i)
            except Exception as exc:   # a damaged zip
                out[os.path.basename(i.filename)] = {"error": type(exc).__name__}
                continue
            v = {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
            if made := marks(data):
                v["made_with"] = made
            if v["sha256"] in old:
                v = dict(old[v["sha256"]], **v)
            elif heard < MOST_SECONDS and not problem:
                if not asked:
                    asked = True
                    try:
                        model = model_of()
                    except Exception as exc:   # the download of the model failed, or it doesn't fit in memory
                        problem = f"{type(exc).__name__}: {exc}"[:200]
                if model:
                    with tempfile.NamedTemporaryFile(suffix=os.path.splitext(i.filename)[1].lower()) as f:
                        f.write(data)
                        f.flush()
                        try:
                            v.update(write_down(model, f.name))
                            heard += v["seconds"]
                        except Exception as exc:   # one broken file must not cost the others
                            v["error"] = type(exc).__name__
                    print(f"  voice message {n + 1} of {min(len(found), MOST_FILES)}", flush=True)
            out[os.path.basename(i.filename)] = v
    result = {"files": out, "found": len(found), "model": MODEL if any("text" in v for v in out.values()) else "", "installed": bool(model) or not asked, "problem": problem, "took": round(time.time() - began)}
    os.makedirs(os.path.dirname(target), exist_ok=True)
    write_atomic(target, json.dumps(result, indent=1, ensure_ascii=False))
    if found:
        done = sum("text" in v for v in out.values())
        print(f"  {plural(len(found), 'voice message')}, {done} written down" + ("" if done or problem else ". To have them written down: setup --with-voice") + (f" ({problem})" if problem else ""))
    return result


def main():
    args = sys.argv[1:]
    if args == ["--get-model"]:
        if listener() is None:
            sys.exit("faster-whisper isn't installed")
    elif len(args) == 3 and args[0] == "--pack":
        pack(os.path.abspath(args[1]), args[2])
    elif len(args) == 1 and not args[0].startswith("-"):
        listen(os.path.abspath(args[0]))
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
