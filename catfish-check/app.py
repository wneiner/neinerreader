#!/usr/bin/env python3
"""A local web page for starting checks and browsing cases, instead of typing commands.

Usage: app.py CASES_HOME SCRIPT [PORT]

Prints the address to open. Only this computer can reach it (127.0.0.1), and only a browser that opened the printed
address: the key in it becomes a cookie that every request must carry, so other sites and other users can't use it.
"""

import errno
import glob
import importlib.util
import json
import mimetypes
import os
import re
import secrets
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlsplit

from dashboard import _partials
from problem_report import report

HERE = os.path.dirname(os.path.abspath(__file__))
MAX_FILE = 200 << 20
MAX_FORM = 12 << 20
KINDS = ("images", "documents", "chat", "screens", "headers", "videos")
ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
TEXT = {"name": "--name", "platform": "--platform", "location": "--location", "occupation": "--occupation", "employer": "--employer", "address": "--address", "phone": "--phone",
        "email": "--email", "profile_url": "--profile-url", "their_timezone": "--their-timezone", "chat_them": "--chat-them"}
LISTS = {"usernames": "--username", "links": "--link", "wallets": "--wallet", "ibans": "--iban"}
SWITCHES = {"variants": "--variants", "email_probe": "--email-probe", "quick": "--quick", "twilio": "--twilio", "image_search": "--image-search", "faces": "--faces", "records": "--records"}


def safe_name(name):
    """The file name on its own, with nothing in it that could point somewhere else."""
    name = re.sub(r"[\x00-\x1f/\\:]", "_", os.path.basename((name or "").replace("\\", "/"))).lstrip(".-")
    name = re.sub(r"[\ud800-\udfff]", "_", name)
    root, ext = os.path.splitext(name)
    return (root.encode()[:120].decode(errors="ignore") or "file") + ext.encode()[:12].decode(errors="ignore")   # a name can be 255 bytes at most


def whole(value):
    """The form without halves of emoji, which a cut-off message ends in and no file or program accepts."""
    if isinstance(value, str):
        return re.sub(r"[\ud800-\udfff]", "", value)
    return {k: whole(v) for k, v in value.items()} if isinstance(value, dict) else [whole(v) for v in value] if isinstance(value, list) else value


def build_args(form, folder):
    """The run command for a filled-in form. Raises ValueError with something the person can act on."""
    title = str(form.get("title") or form.get("name") or "").strip()
    if not title:
        raise ValueError("Give this check a name first")
    args = ["run", "--case", title]
    for key, flag in TEXT.items():
        value = str(form.get(key) or "").strip()
        if value:
            args += [flag, value]
    for key, flag in LISTS.items():
        for value in form.get(key) if isinstance(form.get(key), list) else []:
            if str(value).strip():
                args += [flag, str(value).strip()]
    for value in args[2:]:
        if len(value) > 2000 or "\x00" in value:
            raise ValueError("One of the answers is too long")
    for value in args[2::2]:   # run, then flag and value in turn
        if value.startswith("--"):
            raise ValueError(f"\"{value}\" can't start with two dashes")
    if title.startswith("-"):
        raise ValueError("The name can't start with a dash")
    pasted = str(form.get("chat_text") or "")
    if pasted.strip():
        os.makedirs(os.path.join(folder, "chat"), exist_ok=True)
        with open(os.path.join(folder, "chat", "pasted.txt"), "w", encoding="utf-8") as f:
            f.write(pasted.rstrip() + "\n")
    for kind, flag in (("images", "--images"), ("documents", "--document"), ("chat", "--chat"), ("screens", "--chat-image"), ("headers", "--email-headers"), ("videos", "--video")):
        sub = os.path.join(folder, kind)
        files = sorted(os.listdir(sub)) if os.path.isdir(sub) else []
        if kind in ("images", "screens") and files:
            args += [flag, sub]
        elif kind in ("chat", "headers") and files:
            args += [flag, os.path.join(sub, files[-1])]
        elif kind in ("documents", "videos"):
            for f in files:
                args += [flag, os.path.join(sub, f)]
    args += [flag for key, flag in SWITCHES.items() if form.get(key) is True]
    return args + ["--no-open"]


class Job:
    """One check at a time: its output, and how it ended."""

    def __init__(self, script, args, folder, home, give_back=None):
        self.lines, self.started, self.ended, self.code, self.stopped = [], time.time(), None, None, False
        self.script, self.home, self.folder, self.give_back = script, home, folder, give_back
        self.dashboard = self.case = ""
        # Through bash, so it also works from a copy that lost its permission to run, as a zip download does.
        self.proc = subprocess.Popen(["bash", script, *args], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                     encoding="utf-8", errors="replace", start_new_session=True, env=dict(os.environ, CATFISH_HOME=home))
        threading.Thread(target=self.read, daemon=True).start()

    def read(self):
        for line in self.proc.stdout:
            line = ANSI.sub("", line).rstrip()
            m = re.match(r"\s+(/.*/([^/]+)/dashboard\.html)$", line)
            if m:
                self.dashboard = m.group(2)
            if line.strip():
                self.lines.append(line)
        code = self.proc.wait()
        if self.stopped:
            self.show_what_there_is()
        if code and not self.stopped and self.give_back:
            self.give_back()   # nothing was wrong with the files, so the form can be corrected and sent again
        else:
            shutil.rmtree(self.folder, ignore_errors=True)   # the case has its own copies now
        self.code, self.ended = code, time.time()

    def show_what_there_is(self):
        """A stopped check still has photos, chat and finished scans. Build its page from those."""
        newest = max((d for d in (os.listdir(self.home) if os.path.isdir(self.home) else []) if os.path.isfile(os.path.join(self.home, d, "case.json"))),
                     key=lambda d: os.path.getmtime(os.path.join(self.home, d, "case.json")), default="")
        if not newest or os.path.getmtime(os.path.join(self.home, newest, "case.json")) < self.started - 1:
            return   # stopped before anything was saved
        try:
            done = subprocess.run(["bash", self.script, "report", newest], stdin=subprocess.DEVNULL, capture_output=True, timeout=120, env=dict(os.environ, CATFISH_HOME=self.home))
        except (OSError, subprocess.SubprocessError):
            return
        if done.returncode == 0:
            self.dashboard = newest

    def stop(self):
        self.stopped = True
        try:
            os.killpg(self.proc.pid, signal.SIGTERM)
        except OSError:
            pass

    def state(self, start=0):
        return {"lines": self.lines[start:], "next": len(self.lines), "running": self.ended is None, "code": self.code, "stopped": self.stopped,
                "seconds": int((self.ended or time.time()) - self.started), "dashboard": self.dashboard}


class App:
    def __init__(self, home, script, port):
        self.home, self.script, self.port = os.path.realpath(home), script, port
        self.key, self.cookie, self.job, self.lock = secrets.token_urlsafe(24), secrets.token_urlsafe(24), None, threading.Lock()
        for old in glob.glob(os.path.join(tempfile.gettempdir(), "catfish-upload-*")):   # photos left behind when the computer was switched off
            pid = re.match(r"catfish-upload-(\d+)-", os.path.basename(old))
            if pid and not os.path.exists("/proc/" + pid.group(1)):
                shutil.rmtree(old, ignore_errors=True)
        self.uploads = tempfile.mkdtemp(prefix=f"catfish-upload-{os.getpid()}-")
        self.batches = {}
        self.cookie_name = f"catfish-{port}"   # browsers share cookies between ports, so a second window must not replace the first one's

    def batch(self, batch):
        """The folder for one form's files, made on first use. The browser picks the id, so it's only ever a key."""
        if not re.fullmatch(r"[a-z0-9]{8,40}", batch or ""):
            raise ValueError("That upload isn't valid. Reload the page")
        with self.lock:
            if batch not in self.batches:
                self.batches[batch] = tempfile.mkdtemp(dir=self.uploads)
            return self.batches[batch]

    def cases(self):
        out = []
        for d in sorted(os.listdir(self.home)) if os.path.isdir(self.home) else []:
            try:
                with open(os.path.join(self.home, d, "case.json"), encoding="utf-8") as f:
                    c = json.load(f)
                with_page = os.path.isfile(os.path.join(self.home, d, "dashboard.html"))
                out.append({"id": d, "title": str(c.get("title") or d), "updated": str(c.get("updated") or ""), "page": with_page})
            except (OSError, ValueError, AttributeError):
                continue
        return sorted(out, key=lambda c: c["updated"], reverse=True)

    def page(self):
        with open(os.path.join(HERE, "app_template.html"), encoding="utf-8") as f:
            html = f.read()
        for key, text in _partials().items():
            html = html.replace(key, text)
        config = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "catfish-check", "twilio.env")
        paid = os.path.isfile(config) or bool(os.environ.get("TWILIO_ACCOUNT_SID") and os.environ.get("TWILIO_AUTH_TOKEN"))
        data = {"reader": os.path.isfile(os.path.join(os.environ.get("CATFISH_TOOLS") or os.path.expanduser("~/.local/share/catfish-check"), "reader-on")), "twilio": paid, "google": bool(os.environ.get("GOOGLE_VISION_KEY")), "faces": all(importlib.util.find_spec(m) for m in ("dlib", "numpy", "face_recognition_models")), "cases": self.cases(), "running": bool(self.job and self.job.ended is None), "overview": os.path.isfile(os.path.join(self.home, "overview.html"))}
        return html.replace("/*__CATFISH_DATA__*/null", json.dumps(data).replace("<", "\\u003c")).encode()


class Handler(BaseHTTPRequestHandler):
    app = None
    server_version, sys_version = "catfish-check", ""

    def log_message(self, *args):   # the address holds the key, so nothing is logged
        pass

    def send(self, status, body=b"", kind="application/json", **headers):
        if isinstance(body, (dict, list)):
            body = json.dumps(body).encode()
        self.send_response(status)
        for k, v in {"Content-Type": kind, "Content-Length": str(len(body)), "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
                     "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer", **{k.replace("_", "-"): v for k, v in headers.items()}}.items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def allowed(self):
        # The Host check stops a site that points its own name at 127.0.0.1.
        if self.headers.get("Host", "") not in (f"localhost:{self.app.port}", f"127.0.0.1:{self.app.port}"):
            self.send(403, {"error": "Wrong address"})
            return False
        try:
            cookie = SimpleCookie(self.headers.get("Cookie", "")).get(self.app.cookie_name)
        except Exception:
            cookie = None
        if cookie and secrets.compare_digest(cookie.value.encode(), self.app.cookie.encode()):
            return True
        self.send(403, b"<!doctype html><meta charset=utf-8><title>Catfish Check</title><p style='font:16px system-ui;margin:3em auto;max-width:34em'>"
                       b"This page is locked. Run <code>./catfish-check.sh app</code> again and open the address it prints.", "text/html; charset=utf-8")
        return False

    def do_GET(self):
        self.guarded(self.get)

    def do_POST(self):
        self.guarded(self.post)

    def guarded(self, answer):
        """Whatever goes wrong, the page gets an answer it can show instead of a dropped connection."""
        try:
            answer()
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True
        except Exception as exc:
            self.close_connection = True
            full = isinstance(exc, OSError) and exc.errno in (errno.ENOSPC, errno.EDQUOT)
            try:
                self.send(507 if full else 500, {"error": "The disk is full. Free some space and try again" if full else f"Something went wrong ({type(exc).__name__})"})
            except OSError:
                pass

    def get(self):
        url = urlsplit(self.path)
        query = parse_qs(url.query)
        key = (query.get("key") or [""])[0]
        if url.path == "/" and key and self.headers.get("Host", "") in (f"localhost:{self.app.port}", f"127.0.0.1:{self.app.port}") \
                and secrets.compare_digest(key.encode(), self.app.key.encode()):
            return self.send(303, Location="/", Set_Cookie=f"{self.app.cookie_name}={self.app.cookie}; HttpOnly; SameSite=Strict; Path=/")
        if not self.allowed():
            return None
        if url.path == "/":
            return self.send(200, self.app.page(), "text/html; charset=utf-8")
        if url.path == "/api/job":
            start = (query.get("from") or ["0"])[0]
            job = self.app.job
            return self.send(200, job.state(int(start) if re.fullmatch(r"[0-9]{1,9}", start) else 0) if job else {"none": True})
        if url.path == "/api/problem":
            case = (query.get("case") or [""])[0]
            if case not in [c["id"] for c in self.app.cases()]:
                return self.send(404, {"error": "Not found"})
            return self.send(200, {"text": report(os.path.join(self.app.home, case))})
        if url.path.startswith("/cases/"):
            return self.case_file(unquote(url.path[7:]))
        return self.send(404, {"error": "Not found"})

    do_HEAD = do_GET

    @staticmethod
    def listed(value):
        return value if isinstance(value, list) else []

    def case_file(self, rel):
        """Dashboards and their pictures only. The raw results, chats and documents stay on disk."""
        path = os.path.realpath(os.path.join(self.app.home, rel.replace("\0", "")))
        inside = path.startswith(self.app.home + os.sep)
        parts = os.path.relpath(path, self.app.home).split(os.sep) if inside else []
        ok = parts == ["overview.html"] or (len(parts) == 2 and parts[1] == "dashboard.html") or (len(parts) >= 3 and parts[1] in ("images", "sites"))
        kind = mimetypes.guess_type(path)[0] or "application/octet-stream"
        if not ok or not os.path.isfile(path) or (parts[-1:] != ["dashboard.html"] and parts != ["overview.html"] and (not kind.startswith("image/") or "svg" in kind)):
            return self.send(404, {"error": "Not found"})
        with open(path, "rb") as f:
            return self.send(200, f.read(), kind + ("; charset=utf-8" if kind == "text/html" else ""))

    def post(self):
        if not self.allowed():
            return None
        # A form on another site can't send this header without asking first, and nothing here says yes.
        if self.headers.get("X-Catfish") != "1":
            return self.send(403, {"error": "Not allowed"})
        url = urlsplit(self.path)
        try:
            length = int(self.headers.get("Content-Length", ""))
        except ValueError:
            return self.send(411, {"error": "Missing length"})
        try:
            if url.path == "/api/upload":
                return self.upload(parse_qs(url.query), length)
            if not 0 <= length <= MAX_FORM:
                self.close_connection = True
                return self.send(413, {"error": "That is too long"})
            body = json.loads(self.rfile.read(length) or b"{}")
            if not isinstance(body, dict):
                raise ValueError("That form isn't valid")
            if url.path == "/api/run":
                return self.start(whole(body))
            if url.path == "/api/stop":
                if self.app.job and self.app.job.ended is None:
                    self.app.job.stop()
                return self.send(200, {})
            if url.path == "/api/quit":
                self.send(200, {})
                threading.Thread(target=self.server.shutdown, daemon=True).start()
                return None
        except (ValueError, RecursionError) as exc:
            return self.send(400, {"error": "That form isn't valid" if isinstance(exc, (json.JSONDecodeError, RecursionError, UnicodeError)) else str(exc)})
        return self.send(404, {"error": "Not found"})

    def upload(self, query, length):
        kind, name = (query.get("kind") or [""])[0], safe_name((query.get("name") or [""])[0])
        if kind not in KINDS or not 0 < length <= MAX_FILE:
            self.close_connection = True   # the rest of the file is still on its way
            return self.send(400, {"error": f"{name} is empty or over {MAX_FILE >> 20} MB"})
        folder = os.path.join(self.app.batch((query.get("batch") or [""])[0]), kind)
        os.makedirs(folder, exist_ok=True)
        if kind in ("chat", "headers"):   # one of each: the last one chosen counts
            for old in os.listdir(folder):
                os.remove(os.path.join(folder, old))
        root, ext = os.path.splitext(name)
        path, n = os.path.join(folder, name), 1
        while True:   # two photos called image.jpg can arrive at the same moment
            try:
                open(path, "xb").close()
                break
            except FileExistsError:
                n += 1
                path = os.path.join(folder, f"{root}-{n}{ext}")
        left = length
        try:
            with open(path, "wb") as f:
                while left:
                    chunk = self.rfile.read(min(left, 1 << 20))
                    if not chunk:
                        break
                    f.write(chunk)
                    left -= len(chunk)
        except OSError:
            if os.path.exists(path):
                os.remove(path)   # half a photo is worse than none
            raise
        if left:
            os.remove(path)
            return self.send(400, {"error": f"{name} didn't arrive in full"})
        return self.send(200, {"name": os.path.basename(path)})

    def start(self, form):
        folder = self.app.batch(str(form.get("batch") or ""))
        keep = form.get("files") if isinstance(form.get("files"), dict) else {}
        for kind in KINDS:   # files taken off the form again before starting
            sub = os.path.join(folder, kind)
            for f in os.listdir(sub) if os.path.isdir(sub) else []:
                if f not in self.listed(keep.get(kind)):
                    os.remove(os.path.join(sub, f))
        args = build_args(form, folder)
        with self.app.lock:
            if self.app.job and self.app.job.ended is None:
                return self.send(409, {"error": "Another check is still running"})
            batch = str(form.get("batch"))
            self.app.batches.pop(batch, None)   # first, because a check can fail and give them back at once
            try:
                self.app.job = Job(self.app.script, args, folder, self.app.home, lambda: self.app.batches.update({batch: folder}))
            except OSError:
                self.app.batches[batch] = folder
                raise
        return self.send(200, {})


def main():
    if len(sys.argv) not in (3, 4):
        sys.exit(__doc__)
    os.umask(0o077)
    want = int(sys.argv[3]) if len(sys.argv) == 4 else 8765
    server = None
    for port in (want, want + 1, want + 2, 0):   # a fixed port keeps ticks and notes, which browsers store per address
        try:
            server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
            break
        except OSError:
            continue
    if server is None:
        sys.exit("could not open a local port")
    server.daemon_threads = True
    app = Handler.app = App(sys.argv[1], os.path.abspath(sys.argv[2]), server.server_address[1])
    for sig in (signal.SIGTERM, signal.SIGHUP):   # SIGHUP: the terminal window was closed
        signal.signal(sig, lambda *_: threading.Thread(target=server.shutdown, daemon=True).start())
    print(f"http://localhost:{app.port}/?key={app.key}", flush=True)
    try:
        server.serve_forever(poll_interval=0.2)
    except KeyboardInterrupt:
        pass
    finally:
        if app.job and app.job.ended is None:
            app.job.stop()
        shutil.rmtree(app.uploads, ignore_errors=True)


if __name__ == "__main__":
    main()
