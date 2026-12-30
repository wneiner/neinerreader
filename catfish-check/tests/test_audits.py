"""What eight audits found in round 27: an attacker, honest people, chats that slipped through, sources that don't answer, money and links as typed, the pages, broken-off checks and linked cases."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), HERE]
import chat   # noqa: E402
import claims   # noqa: E402
import clues   # noqa: E402
import coins   # noqa: E402
import common   # noqa: E402
import correlate   # noqa: E402
import dashboard   # noqa: E402
import enrich   # noqa: E402
from test_checks import mock_net   # noqa: E402

SCRIPT = os.path.join(os.path.dirname(HERE), "catfish-check.sh")


def read(*lines, case=None, minutes=5, start=datetime(2026, 3, 2, 18, 0)):
    """What the chat checks say about these lines. A line that starts with "Me: " is the reader's."""
    rows = [{"at": start, "sender": "Robin", "text": "hi"}]
    for i, line in enumerate(lines):
        at, text = line if isinstance(line, tuple) else (start + timedelta(minutes=minutes * (i + 1)), line)
        rows.append({"at": at, "sender": "Robin" if text.startswith("Me: ") else "Sam", "text": text.removeprefix("Me: ")})
    return chat.analyse(rows, dict({"chat_them": "Sam", "my_timezone": "Europe/London"}, **(case or {})))[0]


def level(*lines, **how):
    out = read(*lines, **how)
    found = [p["level"] for p in out["patterns"]] + [s["level"] for s in out["signals"]]
    return "bad" if "bad" in found else "warn" if "warn" in found else ""


class Missed(unittest.TestCase):
    CARD = "Go to Walmart and buy me a Steam card, then send me the code"

    def test_disguised_letters_and_spaces(self):
        for name, text in {"double spaces": self.CARD.replace(" ", "  "), "no-break spaces": self.CARD.replace(" ", "\u00a0"), "zero width": "\u200b".join(self.CARD), "soft hyphens": "\u00ad".join(self.CARD),
                           "Cyrillic": self.CARD.replace("e", "\u0435").replace("a", "\u0430").replace("o", "\u043e"), "full width": "".join(chr(ord(c) + 0xfee0) if c.isalpha() else c for c in self.CARD),
                           "bold": "".join(chr(0x1d41a + ord(c) - 97) if c.islower() else c for c in self.CARD), "stars": " ".join(f"*{w}*" for w in self.CARD.split()), "a line per word": self.CARD.replace(" ", "\n").lower()}.items():
            with self.subTest(name):
                self.assertEqual(level(text), "bad")
        self.assertTrue(level("Send  me  5 0 0  dollars, s e n d it on Cash App"))

    def test_real_russian_and_family_emoji_stay_as_they_are(self):
        for text in ("Привет, как дела?", "Вася из NATO", "👨\u200d👩\u200d👧 love", "می\u200cخواهم"):
            self.assertEqual(chat.readable(text), text)
        self.assertEqual(chat.readable("J.R.R. Tolkien at 10.0.0.1"), "J.R.R. Tolkien at 10.0.0.1")

    def test_common_ways_to_ask(self):
        for text in ("I'm $640 short, could you help me out?", "I'm short $640. Can you lend it to me?", "My rent is $640. Could you cover it this month?", "Can you give me $640 until Friday?", "Can you front me $640?",
                     "Put $60 on my Cash App", "Can you lend me two hundred until payday?", "If you can spare $640, I'd be so grateful", "Drop $640 in my Zelle", "Even 150 dollars would help"):
            with self.subTest(text):
                self.assertTrue(level(text))

    def test_short_requests_in_other_languages(self):
        hello = {"fr": "Bonjour ma belle, tu as bien dormi cette nuit ?", "pt": "Bom dia, você dormiu bem essa noite?", "it": "Buongiorno, hai dormito bene stanotte?", "nl": "Goedemorgen, heb je lekker geslapen vannacht?", "de": "Guten Morgen, hast du gut geschlafen?"}
        for code, text in (("fr", "Tu peux me prêter 480 euros ?"), ("pt", "Me empresta 600 reais?"), ("pt", "Me faltam 600 pro remédio, consegue me emprestar? Te devolvo sexta"), ("it", "Mandami 480 euro"), ("nl", "Stuur me 480 euro"), ("de", "Schick mir 480 Euro")):
            with self.subTest(text):
                self.assertTrue(level(hello[code], text))

    def test_known_scams(self):
        for want, *lines in (("bad", "You owe $3,400 in back taxes and will be arrested today unless you pay"), ("bad", "Officers will come and arrest you if you don't pay $940 today"), ("bad", "You are under digital arrest. Stay on the video call"),
                             ("bad", "I kept it. Your sister Hannah has a nice profile. And your boss", "Me: what do you want", "800 and it disappears. You have until 9"),
                             ("bad", "You receive parcels at home, change the label and take them to the post office"), ("bad", "Can my salary go into your account? Keep $200 and give me the rest in cash"),
                             ("bad", "you won an iPhone 17! Just pay $4.95 postage with your card on this link"), ("bad", "Sign up on my page with your credit card to prove you are over 18")):
            with self.subTest(lines[0]):
                self.assertEqual(level(*lines), want)

    def test_ordinary_life(self):
        for text in ("My friend got a text saying \"send me $300 on Cash App\", obviously a scam", "My grandpa was told to move his savings to a safe account. Luckily the bank stopped it", "I paid $320 for the Airbnb, can you send me 160?",
                     "Can you transfer $600 to our joint account for the mortgage?", "We split the Airbnb: 240 each. My IBAN is DE89 3702 0044 0532 0130 00", "The Airbnb was 480, so please transfer 240 to my account", "Can't video call tonight, my sister is asleep in the same room. Tomorrow at 7?",
                     "Don't tell anyone, but I cried at Paddington 2", "My company makes a trading platform for farmers", "My brother needs surgery on his knee, football again", "I survived cancer. I donate blood now, do you?",
                     "My package label fell off, so I went to the post office", "Can you give me 20 minutes?", "I saved it, your sister looks great in it", "Can you send me 100 photos from the trip?"):
            with self.subTest(text):
                self.assertEqual(level(text), "")

    def test_a_real_request_next_to_a_split_is_still_one(self):
        self.assertTrue(level("I paid the hotel but I'm stuck at the airport, send me $400 for the visa"))


class Honest(unittest.TestCase):
    SOLDIER = {"name": "Tom Reed", "location": "Killeen, Texas", "my_timezone": "America/Chicago"}
    CLOCKS = ((datetime(2026, 11, 6, 16, 0), "it's 11 pm here, going to bed"), (datetime(2026, 11, 9, 0, 0), "it's 7 am here, breakfast time"))

    def test_clocks_of_a_country_they_told_about(self):
        told = read((datetime(2026, 11, 5, 10, 0), "I'm stationed in Germany until March, home is Killeen"), *self.CLOCKS, case=self.SOLDIER, start=datetime(2026, 11, 5, 9, 0))
        silent = read(*self.CLOCKS, case=self.SOLDIER, start=datetime(2026, 11, 5, 9, 0))
        self.assertNotIn("bad", [s["level"] for s in told["signals"]])
        self.assertIn("bad", [s["level"] for s in silent["signals"]])
        head = {"headers": {"utc_offset": 1.0, "date": "2026-11-20"}}
        for out, want in ((told, {"warn", "info"}), (silent, {"bad"})):
            got = {x["level"] for x in dashboard.cross_checks(self.SOLDIER, head, out, None, [], ()) if x["tag"] == "hours"}
            self.assertTrue(got and got <= want | {"info"}, got)
            self.assertEqual("bad" in got, "bad" in want)

    def test_nickname_age_and_invoice(self):
        self.assertEqual(level("I'm 45 years old", "I'm 25 in my head, haha."), "")
        self.assertEqual(clues.sender_of("INVOICE TO:\nWorld Bank\nWashington"), "")
        self.assertEqual(clues.sender_of("World Bank\nWashington"), "World Bank")
        self.assertEqual(clues.sender_of("United Nations Association\nBake sale"), "")

    def test_age_in_a_passport_counts_at_the_time_of_the_chat(self):
        mrz = {"valid": True, "fields": [{"label": "Born", "value": "1980-06-01"}]}
        self.assertEqual(claims.passport_age(mrz, {"last": "2020-07-01T10:00"}), 40)

    def test_registers_only_for_the_job_itself(self):
        for job, asked in (("financial advisor", True), ("receptionist for a financial advisor", False), ("retired financial advisor", False)):
            with mock_net({}):
                enrich.story_checks({"name": "Helen Marsh", "location": "Austin, TX", "occupation": job})
                self.assertEqual(any(c["name"] == "FINRA BrokerCheck" for c in enrich.CHECKS), asked, job)


class Links(unittest.TestCase):
    def index(self, **more):
        return dict({"title": "a", "usernames": [], "email": "", "phone": "", "wallets": [], "ibans": [], "domains": [], "profile_url": "", "images": [], "account_urls": [], "name": "", "found_names": [], "city": "", "mrz": "", "address": "", "employer": ""}, **more)

    def kinds(self, a, b):
        got = [(m["kind"], m["strength"]) for m in dashboard.compare_index(self.index(**a), self.index(**b))]
        back = [(m["kind"], m["strength"]) for m in dashboard.compare_index(self.index(**b), self.index(**a))]
        self.assertEqual(sorted(got), sorted(back))
        return got

    def test_one_mailbox_written_two_ways(self):
        self.assertEqual(self.kinds({"email": "mark.webb@gmail.com"}, {"email": "markwebb+x@googlemail.com"}), [("email", "strong")])
        self.assertEqual(self.kinds({"email": "mark.webb@example.com"}, {"email": "markwebb@example.com"}), [])

    def test_profile_links(self):
        same = lambda a, b: self.kinds({"profile_url": a}, {"profile_url": b})   # noqa: E731
        self.assertEqual(same("http://x.com/mark_w99", "https://twitter.com/mark_w99"), [("profile", "strong")])
        self.assertEqual(same("https://facebook.com/profile.php?id=100012345", "https://m.facebook.com/profile.php?id=100012345"), [("profile", "strong")])
        self.assertEqual(same("https://facebook.com/profile.php?id=100012345", "https://facebook.com/profile.php?id=100099999"), [])
        self.assertEqual(same("https://tinder.com/app/matches", "https://tinder.com/app/matches"), [])

    def test_a_common_username_is_one_tie(self):
        photo = {"file": "found-x-mike.jpg", "sha256": "1", "dhash": "0f1e2d3c4b5a6978", "origin": "found"}
        a = {"usernames": ["mike"], "images": [photo], "linked": ["X @mike"], "found_names": ["Mike Stone"], "profile_names": ["Mike Stone"], "seen": ["mike@example.com"]}
        self.assertEqual(self.kinds(a, a), [("username", "medium")])

    def test_one_shared_sentence_can_be_a_wish(self):
        self.assertEqual(self.kinds({"scripts": ["one long sentence"]}, {"scripts": ["one long sentence"]}), [("script", "medium")])
        self.assertIn(("script", "strong"), self.kinds({"scripts": ["one", "two"]}, {"scripts": ["one", "two"]}))

    def test_addresses_that_name_an_account(self):
        for url, want in (("https://uk.linkedin.com/in/bob-stone", "bob-stone"), ("https://old.reddit.com/user/bobst", "bobst"), ("https://bob.tumblr.com/post/1", "bob"), ("https://t.me/s/bobst", "bobst")):
            self.assertEqual((correlate.account(url) or ("", ""))[1], want, url)
        for url in ("https://t.me/joinchat/AAAA", "https://t.me/+AbCdEf", "https://facebook.com/plugins/like.php"):
            self.assertTrue((correlate.account(url) or ("web",))[0] == "web", url)

    def test_a_damaged_case_does_not_stop_the_others(self):
        with tempfile.TemporaryDirectory() as home:
            for name, text in (("a", '{"title": "a", "phone": "+12125550142"}'), ("b", '{"title": "b", "phone": "+12125550142"}'), ("c", '{"title": "c"}')):
                os.makedirs(os.path.join(home, name, "results"))
                with open(os.path.join(home, name, "case.json"), "w") as f:
                    f.write(text)
            with open(os.path.join(home, "c", "results", "index.json"), "w") as f:
                f.write('{"title": 5}')
            for name in ("a", "b"):
                with mock.patch.object(sys, "argv", ["dashboard.py", os.path.join(home, name)]):
                    dashboard.main()
            with open(os.path.join(home, "a", "dashboard.html"), encoding="utf-8") as f:
                self.assertIn("Same phone number", f.read())
            with open(os.path.join(home, "b", "case.json"), "w") as f:   # the number was wrong: the other side must not go on showing the tie
                f.write('{"title": "b"}')
            with mock.patch.object(sys, "argv", ["dashboard.py", os.path.join(home, "b")]):
                dashboard.main()
            with open(os.path.join(home, "a", "dashboard.html"), encoding="utf-8") as f:
                self.assertNotIn("Same phone number", f.read())


class Answers(unittest.TestCase):
    def test_what_is_no_answer(self):
        self.assertFalse(enrich.real_answer("https://x.example", (200, "<title>Just a moment...</title>", {}), as_json=False))
        for body in ({"error": "rate limit exceeded"}, {"status": "error", "message": "busy"}, {"success": False, "message": "busy"}, None):
            self.assertFalse(enrich.real_answer("https://x.example", (200, body, {})), body)
        self.assertTrue(enrich.real_answer("https://x.example", (200, {"name": "Mark"}, {})))


class Money(unittest.TestCase):
    def test_checksums(self):
        good = "0x5aAeb6053F3E94C9b9A09f33669435E7Ef1BeAed"   # the example in the standard
        self.assertEqual(coins.coin(good)[1], True)
        self.assertEqual(coins.coin(good.replace("5aA", "5AA"))[1], False)
        self.assertIsNone(coins.coin(good.lower())[1])

    def test_hosts_as_typed(self):
        for link, want in (("hxxps://evil[.]example/x", "evil.example"), ("https://evil.example\\@paypal.com/", "evil.example"), ("https://evil.example/\u201d", "evil.example")):
            self.assertEqual(common.host_of(link), want, link)


class Attacker(unittest.TestCase):
    def documents(self, **files):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for sub in ("documents", "results"):
            os.makedirs(os.path.join(tmp.name, sub))
        with open(os.path.join(tmp.name, "case.json"), "w") as f:
            f.write('{"name": "Mark Webb"}')
        for name, data in files.items():
            with open(os.path.join(tmp.name, "documents", name.replace("_", ".")), "wb") as f:
                f.write(data)
        return enrich.document_checks(tmp.name)

    def test_one_broken_file_leaves_the_others(self):
        paper = b"FUND RELEASE ORDER. Anti-terrorist certificate needed before the consignment is released to you."
        real = enrich.kind_of
        with mock.patch.object(enrich, "kind_of", side_effect=lambda path, head: 1 / 0 if path.endswith("b.txt") else real(path, head)):
            docs = {d["file"]: d for d in self.documents(a_txt=paper, b_txt=b"x")}
        self.assertTrue(any(s["level"] == "bad" or s["level"] == "warn" for s in docs["a.txt"]["signals"]))
        self.assertIn("couldn't be read", docs["b.txt"]["signals"][0]["text"])

    def test_long_messages_and_headers_take_no_time(self):
        began = time.time()
        read("1." * 9000, case={"location": "Houston, TX"})
        enrich.shorter(b"From: a@example.com\nReply-To: " + b"a " * 200_000 + b"\n\nhello")
        self.assertLess(time.time() - began, 6)
        self.assertLess(len(enrich.shorter(b"From: a@example.com\nReply-To: " + b"a " * 200_000 + b"\n\nhello")), 5000)
        self.assertEqual(enrich.shorter(b"From: a@example.com\nSubject: x\n y\n\nhello\n\nthere"), b"From: a@example.com\nSubject: x\n y\n\nhello\n\nthere")

    def test_their_addresses_are_no_links(self):
        with open(os.path.join(os.path.dirname(HERE), "shared.js"), encoding="utf-8") as f:
            self.assertNotIn("extLink(f.value)", f.read())


@unittest.skipUnless(shutil.which("jq"), "needs jq")
class BrokenOff(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        os.makedirs(os.path.join(self.dir, "tools", "venv", "bin"))
        os.symlink(sys.executable, os.path.join(self.dir, "tools", "venv", "bin", "python"))
        self.env = dict(os.environ, CATFISH_HOME=os.path.join(self.dir, "cases"), CATFISH_TOOLS=os.path.join(self.dir, "tools"))

    def file(self, name, text):
        with open(os.path.join(self.dir, name), "w", encoding="utf-8") as f:
            f.write(text)
        return f.name

    def sh(self, *args):
        return subprocess.run(["bash", SCRIPT, *args], capture_output=True, text=True, env=self.env, stdin=subprocess.DEVNULL, timeout=100)

    def run_case(self, name, *args):
        return self.sh("run", name, *args, "--no-open", "--offline")

    def test_the_earlier_chat_is_never_lost(self):
        first, second = "2026-01-31 21:04 Mark: hi\n2026-01-31 21:05 Me: hello\n", "2026-03-01 21:04 Mark: morning\n2026-03-01 21:05 Me: hi\n"
        self.run_case("m", "--chat", self.file("one.txt", first))
        folder = os.path.join(self.dir, "cases", "m", "input")
        r = self.run_case("m", "--chat", self.file("empty.txt", ""))
        self.assertIn("the earlier one was kept", r.stdout + r.stderr)
        with open(os.path.join(folder, "chat.txt")) as f:
            self.assertEqual(f.read(), first)
        self.run_case("m", "--chat", self.file("two.txt", second))
        with open(os.path.join(folder, "chat.txt")) as f:
            self.assertEqual(f.read(), second)
        self.assertEqual(len(os.listdir(os.path.join(folder, "earlier"))), 1)

    def test_names_countries_and_photos_with_a_tool_name(self):
        for name in ("Анна (Tinder)", "Ольга (Tinder)", "Анна (Tinder)"):
            self.run_case(name, "--name", "A")
        self.assertEqual(len([d for d in os.listdir(os.path.join(self.dir, "cases")) if d.startswith("tinder")]), 2)
        self.assertIn("isn't a country code", self.run_case("x", "--region", "Germany").stderr)
        photo = os.path.join(self.dir, "found-instagram-mark_w.png")
        with open(photo, "wb") as f:
            f.write(b"\x89PNG\r\n\x1a\nxx")
        self.run_case("x", "--region", "uk", "--phone", "07911 555 0100", "--images", photo)
        with open(os.path.join(self.dir, "cases", "x", "case.json")) as f:
            self.assertEqual(json.load(f)["region"], "GB")
        self.assertIn("sent-found-instagram-mark_w.png", os.listdir(os.path.join(self.dir, "cases", "x", "images")))

    def test_answers_about_a_changed_number_are_dropped(self):
        old = {"about": {"phone": "+12125550142", "email": "a@example.com"}, "phone": {"facts": [1]}, "email": {"facts": [2]}, "known": [{"text": "+1 212 555 0142 is on a list"}]}
        now, changed = dashboard.still_true(old, {"phone": "+12125550143", "email": "a@example.com"})
        self.assertEqual((now["phone"], now["email"], now["known"], changed), (None, {"facts": [2]}, [], ["phone"]))
        self.assertEqual(dashboard.still_true(old, {"phone": "+12125550142", "email": "a@example.com"})[1], [])


if __name__ == "__main__":
    unittest.main()
