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

    def test_all_there_only_tests(self):
        self.assertEqual(self.run_it(0).returncode, 0)
        self.assertEqual(self.read("log"), "try\n")

    def test_a_bad_test_is_no_success(self):
        got = self.run_it(0, judged=1)
        self.assertEqual(got.returncode, 1)
        self.assertNotIn("It works", got.stdout)
        self.assertFalse(os.path.exists(os.path.join(self.dir, "tools", "reader-on")))


class WindowsAround(InAFolder):
    def look(self, mode, gateway="0100A8C0"):   # 192.168.0.1, written backwards as Linux does
        self.stub("wslinfo", f"echo {mode}")
        routes = os.path.join(self.dir, "route")
        with open(routes, "w") as f:
            f.write(f"Iface\tDestination\tGateway\neth0\t0000A8C0\t00000000\neth0\t00000000\t{gateway}\n")
        with mock.patch.dict(os.environ, {"PATH": f"{self.bin}:/usr/bin:/bin"}):
            return reader.windows_host(routes)

    def test_only_where_the_way_out_is_this_pc(self):
        self.assertEqual(self.look("nat"), "http://192.168.0.1:11434")
        self.assertEqual(self.look("mirrored"), "")   # there the way out is the router
        self.assertEqual(self.look("nat", "nonsense"), "")

    def test_no_wsl(self):
        with mock.patch.dict(os.environ, {"PATH": self.bin}):
            self.assertEqual(reader.windows_host(), "")

    def test_an_address_on_the_internet_is_never_used(self):
        with mock.patch.object(reader, "_found", "http://8.8.8.8:11434"), mock.patch.dict(os.environ, {"CATFISH_READER_URL": ""}):
            self.assertEqual(reader.address(), "")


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


if __name__ == "__main__":
    unittest.main()
