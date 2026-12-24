"""The commands that set up the second reader and update the program, with stand-ins for everything they would install. Every line was written for this test."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import chat   # noqa: E402
import reader   # noqa: E402

SCRIPT = os.path.join(os.path.dirname(HERE), "catfish-check.sh")


class InAFolder(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        self.bin = os.path.join(self.dir, "bin")
        os.mkdir(self.bin)

    def stub(self, name, text):
        path = os.path.join(self.bin, name)
        with open(path, "w") as f:
            f.write("#!/bin/bash\n" + text + "\n")
        os.chmod(path, 0o755)

    def read(self, name):
        try:
            with open(os.path.join(self.dir, name)) as f:
                return f.read()
        except OSError:
            return ""


class SetUpTheReader(InAFolder):
    """state: what reader.py says: 0 ready, 3 Ollama doesn't answer, 4 the model is missing."""

    def run_it(self, state, answers="", judged=0):
        d = self.dir
        with open(os.path.join(d, "state"), "w") as f:
            f.write(str(state))
        self.stub("python3", f'case "$2" in\n  --get) echo get >>{d}/log; echo 0 >{d}/state; exit 0 ;;\n  --try) echo try >>{d}/log; exit {judged} ;;\n  *) exit "$(cat {d}/state)" ;;\nesac')
        self.stub("curl", f'echo "curl $*" >>{d}/log; while [[ $# -gt 0 ]]; do [[ "$1" == -o ]] && printf "echo installed >>{d}/log; cp {d}/ollama {self.bin}/ollama\\n" >"$2"; shift; done')
        self.stub("sudo", f'echo "sudo $*" >>{d}/log')
        with open(os.path.join(d, "ollama"), "w") as f:
            f.write(f'#!/bin/bash\necho "ollama $* no cloud: $OLLAMA_NO_CLOUD" >>{d}/log; echo 4 >{d}/state\n')
        os.chmod(os.path.join(d, "ollama"), 0o755)
        env = {k: v for k, v in os.environ.items() if k != "CATFISH_READER_URL"}
        env.update(PATH=f"{self.bin}:/usr/bin:/bin", CATFISH_TOOLS=os.path.join(d, "tools"), CATFISH_ASK_STDIN="1", HOME=d)
        return subprocess.run(["/bin/bash", SCRIPT, "reader"], input=answers, capture_output=True, text=True, timeout=60, env=env)

    def test_nothing_is_installed_without_a_yes(self):
        for answers in ("", "n\n", "\n", "what?\n"):
            with self.subTest(answers=answers):
                got = self.run_it(3, answers)
                self.assertEqual(got.returncode, 1)
                self.assertIn("Nothing was installed", got.stdout)
                self.assertEqual(self.read("log"), "")

    def test_from_nothing_to_the_test(self):
        got = self.run_it(3, "y\ny\n")
        self.assertEqual(got.returncode, 0, got.stdout + got.stderr)
        log = self.read("log")
        order = [log.index(x) for x in ("curl -fsSL --max-time 60 https://ollama.com/install.sh", "installed", "ollama serve no cloud: 1", "\nget\n", "\ntry\n")]
        self.assertEqual(order, sorted(order))
        self.assertTrue(os.path.exists(os.path.join(self.dir, "tools", "reader-on")))

    def test_the_download_of_the_model_needs_its_own_yes(self):
        got = self.run_it(4, "n\n")
        self.assertEqual((got.returncode, self.read("log")), (1, ""))
        self.assertIn("2.5 GB", got.stdout)

    def test_ollama_does_not_keep_the_case_locked(self):
        with open(SCRIPT) as f:
            body = f.read()
        start = body[body.index("start_ollama() {"):]
        with open(os.path.join(self.dir, "part.sh"), "w") as f:
            f.write(f"""TOOLS_HOME={self.dir}/tools; reader_there() {{ [[ -f {self.dir}/open ]] || return 3; }}
ollama() {{ :; }}
{start[:start.index(chr(10) + "}")]}
}}
exec 9>{self.dir}/lock
start_ollama
""")
        self.stub("ollama", f"ls -l /proc/$$/fd >{self.dir}/open; readlink /proc/$$/fd/9 >{self.dir}/nine")
        subprocess.run(["/bin/bash", os.path.join(self.dir, "part.sh")], env={**os.environ, "PATH": f"{self.bin}:/usr/bin:/bin"}, timeout=60, check=True)
        self.assertIn("/dev/null", self.read("open"))
        self.assertNotIn("lock", self.read("open"))

    def test_all_there_only_tests(self):
        self.assertEqual(self.run_it(0).returncode, 0)
        self.assertEqual(self.read("log"), "try\n")

    def test_a_bad_test_is_no_success(self):
        got = self.run_it(0, judged=1)
        self.assertEqual(got.returncode, 1)
        self.assertNotIn("It works", got.stdout)
        self.assertFalse(os.path.exists(os.path.join(self.dir, "tools", "reader-on")))


class WindowsAround(InAFolder):
    def look(self, mode, gateway="0100A8C0", before=""):   # 192.168.0.1, written backwards as Linux does
        self.stub("wslinfo", f"echo {mode}")
        routes = os.path.join(self.dir, "route")
        with open(routes, "w") as f:
            f.write("Iface\tDestination\tGateway\tFlags\tRefCnt\tUse\tMetric\tMask\n" + before + f"eth0\t0000A8C0\t00000000\t1\t0\t0\t0\t00FFFFFF\neth0\t00000000\t{gateway}\t3\t0\t0\t0\t00000000\n")
        with mock.patch.dict(os.environ, {"PATH": f"{self.bin}:/usr/bin:/bin"}):
            return reader.windows_host(routes)

    def test_only_where_the_way_out_is_this_pc(self):
        self.assertEqual(self.look("nat"), "http://192.168.0.1:11434")
        self.assertEqual(self.look("mirrored"), "")   # there the way out is the router
        self.assertEqual(self.look("nat", "nonsense"), "")
        for vpn in ("tun0\t00000000\t0100080A\t3\t0\t0\t0\t00000080\n", "tun0\t00000000\t0100080A\t3\t0\t0\t0\t00000000\n"):
            self.assertEqual(self.look("nat", before=vpn), "http://192.168.0.1:11434")

    def test_no_wsl(self):
        with mock.patch.dict(os.environ, {"PATH": self.bin}):
            self.assertEqual(reader.windows_host(), "")

    def test_an_address_on_the_internet_is_never_used(self):
        with mock.patch.object(reader, "_found", "http://8.8.8.8:11434"), mock.patch.dict(os.environ, {"CATFISH_READER_URL": ""}):
            self.assertEqual(reader.address(), "")
        for wrong in ("http://[::1", "ftp://127.0.0.1", "nonsense"):
            with self.subTest(wrong=wrong), mock.patch.dict(os.environ, {"CATFISH_READER_URL": wrong}):
                self.assertEqual(reader.ready(), reader.BAD_ADDRESS)


class Update(InAFolder):
    def git(self, *args, at="work"):
        return subprocess.run(["git", "-c", "user.name=T", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false", *args], cwd=os.path.join(self.dir, at), check=True, capture_output=True, text=True).stdout

    def setUp(self):
        super().setUp()
        if not shutil.which("git"):
            self.skipTest("no git here")
        os.mkdir(os.path.join(self.dir, "work"))
        self.git("init", "-q", "-b", "main")
        shutil.copy(SCRIPT, os.path.join(self.dir, "work", "catfish-check.sh"))
        self.git("add", "."), self.git("commit", "-qm", "First version")
        self.git("clone", "-q", "work", "mine", at=".")

    def newer(self, name, text, title):
        with open(os.path.join(self.dir, "work", name), "a") as f:
            f.write(text)
        self.git("add", "."), self.git("commit", "-qm", title)

    def update(self, at="mine"):
        return subprocess.run(["bash", os.path.join(self.dir, at, "catfish-check.sh"), "update"], capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)

    def test_newest_already(self):
        self.assertIn("newest version", self.update().stdout)

    def test_says_what_is_new(self):
        self.newer("notes.txt", "x\n", "A clearer page")
        got = self.update()
        self.assertEqual(got.returncode, 0, got.stderr)
        self.assertIn("A clearer page", got.stdout)
        self.assertNotIn("setup", got.stderr)
        self.assertTrue(os.path.exists(os.path.join(self.dir, "mine", "notes.txt")))

    def test_new_tools_need_setup(self):
        self.newer("catfish-check.sh", '\nPINNED_NEW="tool==1"\n', "A new tool")
        self.assertIn("setup", self.update().stderr)

    def test_your_changes_are_kept(self):
        self.newer("catfish-check.sh", "\n# newer\n", "Newer")
        with open(os.path.join(self.dir, "mine", "catfish-check.sh"), "a") as f:
            f.write("\n# mine\n")
        got = self.update()
        self.assertEqual(got.returncode, 1)
        self.assertIn("changed on this PC", got.stderr)
        with open(os.path.join(self.dir, "mine", "catfish-check.sh")) as f:
            self.assertIn("# mine", f.read())

    def test_a_copy_inside_somebody_elses_repository(self):
        os.mkdir(os.path.join(self.dir, "mine", "unzipped"))
        shutil.copy(SCRIPT, os.path.join(self.dir, "mine", "unzipped", "catfish-check.sh"))
        got = self.update("mine/unzipped")
        self.assertEqual(got.returncode, 1)
        self.assertNotIn("newest", got.stdout)

    def test_a_copy_without_git(self):
        os.mkdir(os.path.join(self.dir, "plain"))
        shutil.copy(SCRIPT, os.path.join(self.dir, "plain", "catfish-check.sh"))
        got = self.update("plain")
        self.assertEqual(got.returncode, 1)
        self.assertIn("didn't come with git", got.stderr)


def talk(lines, start=datetime(2025, 3, 3, 10), step=timedelta(hours=9)):
    """Lines of theirs, and of the reader with "me: " before them."""
    return [{"at": start + step * i if start else None, "sender": "Me" if x.startswith("me: ") else "Sam", "text": x.removeprefix("me: ")} for i, x in enumerate(lines)]


def analysed(lines, name="", **how):
    return chat.analyse(talk(lines, **how), {"chat_them": "Sam", "chat_me": "Me", "name": name})[0]


class HowTheChatWent(unittest.TestCase):
    def test_the_steps_fit_the_length(self):
        for step, count, unit in ((timedelta(minutes=9), 20, "ten"), (timedelta(hours=1), 20, "hour"), (timedelta(hours=20), 40, "day"), (timedelta(days=3), 40, "week"), (timedelta(days=9), 90, "month"), (timedelta(days=40), 90, "year")):
            with self.subTest(unit=unit):
                got = chat.pace(talk(["hello", "me: hi"] * (count // 2), step=step), "Sam")
                self.assertEqual(got["unit"], unit)
                self.assertEqual([sum(b[k] for b in got["bars"]) for k in (1, 2)], [count // 2, count // 2])
                self.assertLessEqual(len(got["bars"]), chat.MOST_BARS + 1)
                starts = [b[0] for b in got["bars"]]
                self.assertEqual(starts, sorted(set(starts)))

    def test_days_without_a_message_are_there_too(self):
        rows = talk(["hello"] * 8, step=timedelta(days=5))
        self.assertEqual([b[1] for b in chat.pace(rows, "Sam")["bars"]][:6], [1, 0, 0, 0, 0, 1])

    def test_no_picture_without_dates_or_with_hardly_anything(self):
        self.assertIsNone(chat.pace(talk(["hello"] * 30, start=None), "Sam"))
        self.assertIsNone(chat.pace(talk(["hello"] * 4), "Sam"))

    def test_findings_know_their_message(self):
        out = analysed(["Hi, I'm David by the way", "me: hello David", "I'm 45 years old", "me: nice", "Good morning", "I'm 52 years old, does that matter?", "Can you send me 300 dollars for the customs fee?", "me: no"], name="Mark Webb")
        placed = {s["short"]: s["n"] for s in out["signals"] if s.get("short")}
        self.assertEqual(placed.get('Calls themselves "David"'), 1)
        self.assertEqual(next(n for label, n in placed.items() if "52" in label), 6)
        money = next(p for p in out["patterns"] if p["key"] == "money")
        self.assertEqual((money["n"], money["at"]), (7, talk(["x"] * 7)[6]["at"].isoformat(timespec="minutes")))
        self.assertTrue(all(p.get("n") for p in out["patterns"]))
        json.dumps(out)

    def test_their_own_job_is_no_job_offer(self):
        own = analysed(["I just finished my shift", "me: how was it", "Long. The customs office is holding my equipment and I need to pay a clearance fee", "me: oh", "I will pay you back when I land"])
        self.assertNotIn("job that costs", [p.get("trick") for p in own["patterns"]])
        offer = analysed(["Congratulations, you got the job, you can start on Monday", "me: great", "Please pay 85 for the training and the uniform first", "me: ok"])
        self.assertIn("job that costs", [p.get("trick") for p in offer["patterns"]])

    def test_a_recruiter_says_our(self):
        for lines in (("Good news, you were chosen for our online job", "me: nice", "First you pay 60 for the training, you get it back after a week"),
                      ("Gute Nachricht, Sie wurden für unsere Stelle ausgewählt", "me: schön", "Vorher überweisen Sie bitte 60 Euro Kaution für die Schulung, die gibt es nach einer Woche zurück")):
            with self.subTest(lines=lines[0]):
                self.assertIn("job that costs", [p.get("trick") for p in analysed(lines)["patterns"]])

    def test_contradictions_stay_next_to_a_story(self):
        out = analysed(["I'm 45 years old", "me: ok", "I'm an only child", "me: ah", "I'm 52 years old", "me: hm", "my brother called me", "me: so", "You can request my leave from my commander, you have to pay 800 for the leave form", "me: no"])
        self.assertTrue(any(p["key"] == "story" for p in out["patterns"]))
        self.assertEqual(sorted(s["n"] for s in out["signals"] if s.get("tag") == "story" and s.get("short")), [5, 7])

    def test_both_in_one_message_is_no_change_of_mind(self):
        out = analysed(["My daughter is 12 and I don't have kids at home this week", "me: nice"])
        self.assertEqual([s["short"].split()[0] for s in out["signals"] if s.get("short")], ["Speaks"])
        self.assertNotIn("later", str([s["short"] for s in out["signals"] if s.get("short")]))

    def test_the_messages_of_a_stretch_stay_on_the_page(self):
        lines = ["Hello, this is Daniel from the fraud department of your bank", "me: what is wrong?", "I will help you. We need to move your savings to a safe account that I opened for you", "me: ok",
                 "It is very urgent, there are only ten minutes left", "me: ok", "Transfer 1900 now and I will send it back tomorrow", "me: ok", "Do not tell the staff at the bank"]
        with mock.patch.object(chat.stretch, "look", return_value=[{"kind": "investment", "key": "investment", "level": "warn", "first": 2, "signs": [("a sum", 2, None), ("a rush", 4, None), ("a promise", 6, None)]}]):
            out = analysed(lines)
        more = next(p for p in out["patterns"] if p["key"] == "investment")
        self.assertEqual([e["n"] for e in more["examples"]], [3, 5, 7])
        self.assertNotIn("investment", more["label"])

    def test_a_date_in_the_year_9999(self):
        self.assertIsNone(chat.pace(talk(["hello"] * 8, start=datetime(9999, 12, 3, 10), step=timedelta(days=4)), "Sam"))


PAGE = """
const { chromium } = require("playwright");
(async () => {
  const b = await chromium.launch(), p = await b.newPage({ viewport: { width: 700, height: 800 } }), wrong = [];
  p.on("pageerror", (e) => wrong.push(e.message));
  await p.goto("file://" + process.argv[2]);
  await p.evaluate(() => { location.hash = "#chat-card"; });
  await p.waitForTimeout(300);
  const rows = await p.$$eval(".story-list details", (x) => x.map((d) => ({ no: (d.querySelector(".no") || {}).textContent || "", level: ((d.querySelector(".no") || {}).className || "").replace("no ", ""), open: d.open, text: d.textContent })));
  const pins = await p.$$eval(".pin", (x) => x.map((q) => q.textContent));
  let lit = null;
  const last = (await p.$$(".pin")).pop();
  if (last) { await last.click(); lit = await p.$eval("details.lit", (x) => [x.open, x.textContent]); }
  console.log(JSON.stringify({ wrong, pins, rows, lit, high: await p.$eval(".pins", (x) => x.offsetHeight).catch(() => 0) }));
  await b.close();
})();
"""


class ThePage(InAFolder):
    def page(self, lines, **how):
        if not shutil.which("node") or subprocess.run(["node", "-e", "require('playwright')"], capture_output=True).returncode:
            self.skipTest("no browser to look with")
        case = os.path.join(self.dir, "sam")
        os.makedirs(os.path.join(case, "input"), exist_ok=True)
        with open(os.path.join(case, "case.json"), "w") as f:
            json.dump({"id": "sam", "title": "Sam", "chat_them": "Sam", "chat_me": "Me", "created": "2025-03-09T10:00:00"}, f)
        with open(os.path.join(case, "input", "chat.txt"), "w") as f:
            f.writelines(f"{m['at']:%d/%m/%Y, %H:%M} - {m['sender']}: {m['text']}\n" for m in talk(lines, **how))
        for script in ("chat.py", "dashboard.py"):
            subprocess.run([sys.executable, os.path.join(os.path.dirname(HERE), script), case], check=True, capture_output=True)
        with open(os.path.join(self.dir, "page.js"), "w") as f:
            f.write(PAGE)
        got = json.loads(subprocess.run(["node", os.path.join(self.dir, "page.js"), os.path.join(case, "dashboard.html")], check=True, capture_output=True, text=True, timeout=60).stdout)
        self.assertEqual(got["wrong"], [])
        return got

    def test_a_click_opens_the_place(self):
        got = self.page(("Good morning beautiful", "me: hi", "Text me on WhatsApp, this app is bad", "me: ok", "My camera is broken so no video calls", "me: pity", "Please send me 300 dollars in gift cards today, I need it", "me: no"))
        self.assertEqual(got["pins"], [r["no"] for r in got["rows"] if r["no"]])
        self.assertTrue(got["lit"][0])
        self.assertIn("300 dollars", got["lit"][1])

    def test_money_that_is_gone_is_said_openly(self):
        got = self.page(("Text me on WhatsApp, this app is bad", "me: ok", "It was a hard week", "me: I sent you 400 dollars yesterday, did it arrive?", "Yes thank you", "me: ok", "Good night", "me: night"))
        row = next(r for r in got["rows"] if "call your bank" in r["text"])
        self.assertTrue(row["open"] and row["no"])
        self.assertIn("You wrote this", row["text"])

    def test_early_love_stays_a_caution(self):
        got = self.page(("Nice to meet you, I saw your profile", "me: hi", "How was your day?", "me: good", "I love you, you are my queen", "me: oh", "Good night", "me: night"))
        self.assertEqual([r["level"] for r in got["rows"] if "affection" in r["text"]], ["warn"])

    def test_a_lot_at_once_stays_low(self):
        got = self.page(("Text me on WhatsApp, this app is bad", "My camera is broken so no video calls", "Don't tell your family about us", "I love you, you are my queen", "Please send me 300 dollars in gift cards today, I need it", "Read me the code you get by text",
                         "Invest in this trading platform with guaranteed profit", "Send me a photo of your passport and your card", "I will share your nudes with your family if you don't pay", "Install AnyDesk so I can help you", "I'm 45 years old", "I'm 52 years old", *["me: no"] * 30), step=timedelta(minutes=1))
        self.assertGreater(sum(bool(r["no"]) for r in got["rows"]), 5)
        self.assertLess(got["high"], 130)


if __name__ == "__main__":
    unittest.main()
