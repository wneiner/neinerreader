"""Tests for the seventeenth round: the report kit, the words on a site, Telegram channels, voice messages and the clock times that no single person keeps up."""

import io
import json
import os
import re
import sys
import tempfile
import time
import unittest
import zipfile
from contextlib import redirect_stdout
from datetime import datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

import chat  # noqa: E402
import dashboard  # noqa: E402
import enrich  # noqa: E402
import kit  # noqa: E402
import onpage  # noqa: E402
import sources  # noqa: E402
import tempo  # noqa: E402
import voices  # noqa: E402
from test_checks import levels, mock_net, text_of  # noqa: E402

CASE = {"id": "x", "name": "Mark Webb", "platform": "Hinge", "usernames": ["markw"], "email": "mark.webb.rig@gmail.com", "phone": "+1 415 555 0132", "location": "Houston, TX"}
WALLET = "TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t"


def talk(lines, start=datetime(2026, 11, 2, 10), gap=7, me="Jamie", them="Mark"):
    """[(who, text)] as messages. who: "M" or "J"."""
    out, at = [], start
    for who, text in lines:
        out.append({"at": at, "sender": them if who == "M" else me, "text": text})
        at += timedelta(minutes=gap)
    return out


def read(lines, **more):
    return chat.analyse(talk(lines, **more), {"chat_them": "Mark", "name": "Mark Webb"})[0]


SCAM = [("M", "Good morning my dear"), ("J", "Morning"), ("M", "The customs office is holding my equipment, I need you to send $900 in gift cards today"), ("J", "I sent the gift cards for $900 this morning"),
        ("M", "Thank you my love. You can also send it to my wallet " + WALLET)]
FINE = [("M", "Morning! Did you sleep well?"), ("J", "Yes, thanks. Coffee on Saturday?"), ("M", "Great idea, the place at the station at ten?"), ("J", "See you there")]


class Kit(unittest.TestCase):
    def build(self, lines, enriched=None, **case):
        return kit.build({**CASE, **case}, read(lines), enriched or {})

    def text(self, k, key):
        return next((r["text"] for r in k["reports"] if r["id"] == key), "")

    def test_an_ordinary_chat_gives_no_reason_to_report(self):
        self.assertEqual(self.build(FINE)["why"], "")
        self.assertEqual(kit.build(CASE, None, {})["why"], "")

    def test_the_fbi_text_says_what_happened_and_what_was_sent(self):
        k = self.build(SCAM)
        text = self.text(k, "fbi")
        self.assertIn("sent money", k["why"])
        for part in ("on Hinge", "uses the name Mark Webb", "2 November 2026", "asked me for money", "customs office", "Where the money was to go", WALLET, "Total amount"):
            self.assertIn(part, text)
        self.assertNotIn("—", text)

    def test_the_payment_carries_the_amount_to_check(self):
        text = self.text(self.build(SCAM), "fbi-money")
        self.assertIn("2 November 2026 [check the date and add the time]", text)
        self.assertIn("$900 [check]", text)
        self.assertIn("[transaction hash", text.replace("and the transaction hash", "[transaction hash"))

    def test_never_longer_than_the_form_takes(self):
        words = "Please send me the dollars today, the hospital needs it before they operate on my daughter, and I have nobody else in this whole world to turn to but you, my dear. "
        long = {"patterns": [{"key": "money", "level": "bad", "n": 1, "examples": [{"at": f"2026-11-{i + 1:02}T10:00", "text": f"{i}: " + words, "n": i + 1} for i in range(20)]}]}
        enriched = {"links": [{"input": f"https://bad{i}.example/", "domain": f"bad{i}.example", "source": "chat", "registered": "2026-10-01", "signals": [enrich.sig("bad", "On 3 separate scam lists (one, two and three) " * 3, "reports")]} for i in range(30)]}
        k = kit.build(CASE, long, enriched)
        self.assertLessEqual(len(self.text(k, "fbi")), 3500)
        self.assertGreater(len(self.text(k, "fbi")), 2500)
        self.assertIn("What I know them by", self.text(k, "fbi"))   # what matters most stays
        self.assertLessEqual(len(self.text(k, "app")), 500)
        self.assertGreater(len(self.text(k, "police")), 3500)

    def test_it_calls_nobody_a_criminal(self):
        k = self.build(SCAM)
        for r in k["reports"]:
            self.assertNotRegex(r["text"].lower(), r"\bis a (?:scammer|criminal|fraudster|thief)\b")
        self.assertIn("may belong to somebody who has nothing to do with this", self.text(k, "fbi"))

    def test_the_company_behind_a_site_only_when_a_list_names_it(self):
        site = {"input": "https://quick-gain.example/", "domain": "quick-gain.example", "source": "chat", "registered": "2026-10-01", "rank": None, "abuse": {"email": "abuse@registrar.example", "phone": "+1 555 0100", "name": "Registrar Ltd"}, "facts": []}
        listed = {**site, "signals": [enrich.sig("bad", "On 3 separate scam lists (a, b and c)", "reports")]}
        k = self.build(SCAM, {"links": [listed]})
        r = next(r for r in k["reports"] if r["id"] == "site-quick-gain.example")
        self.assertEqual(r["mail"], "abuse@registrar.example")
        self.assertIn("On 3 separate scam lists", r["text"])
        self.assertIn("Registrar Ltd", r["who"])
        self.assertNotIn("Mark", r["text"])   # complaints can reach the owner of the site
        for quiet in ({**site, "signals": [enrich.sig("warn", "Site is only 1 month old")]}, {**listed, "rank": 500}):
            self.assertFalse([r for r in self.build(SCAM, {"links": [quiet]})["reports"] if r["id"].startswith("site-")])

    def test_blackmail_and_the_email_company(self):
        k = self.build([("M", "Hello"), ("J", "Hi"), ("M", "Send me 500 dollars or I will send your nude pictures to all your friends and family"), ("J", "please don't")])
        self.assertEqual(k["why"], "They threatened you")
        self.assertIn("threatened me", self.text(k, "app"))
        self.assertTrue([r for r in k["reports"] if r["id"] == "mail-mark.webb.rig@gmail.com" and "Google" in r["title"]])

    def test_words_of_somebody_who_was_not_told_who_is_who(self):
        self.assertEqual(kit.build(CASE, {"error": "x"}, {})["why"], "")
        self.assertEqual(kit.build(CASE, {"needs_them": "x", "patterns": [{"key": "money", "level": "bad", "examples": []}]}, {})["why"], "")

    def test_dates_and_quotes(self):
        self.assertEqual(kit.day("2026-12-04T10:00"), "4 December 2026")
        self.assertEqual(kit.day("nonsense"), "")
        self.assertEqual(kit.quote('…he said "pay"'), "\"…he said 'pay'\"")

    def test_who_takes_complaints_at_the_registrar(self):
        def rdap(mail, tel="tel:+1.5555550100"):
            return {"https://rdap.verisign.com/com/v1/domain/quick-gain.com": (200, {"events": [], "entities": [{"roles": ["registrar"], "vcardArray": ["vcard", [["fn", {}, "text", "Registrar Ltd"]]], "entities": [
                {"roles": ["abuse"], "vcardArray": ["vcard", [["email", {}, "text", mail], ["tel", {}, "uri", tel]]]}]}]}, {})}
        with mock_net(rdap("abuse@registrar.example")):
            self.assertEqual(enrich.rdap_domain("quick-gain.com")["abuse"], {"email": "abuse@registrar.example", "phone": "+1.5555550100"})
        with mock_net(rdap("a@b.example?bcc=x@y.example", "javascript:1")):
            self.assertNotIn("abuse", enrich.rdap_domain("quick-gain.com"))


class OnPage(unittest.TestCase):
    def read(self, text, routes=None, what="site", ours=(), **r):
        r = {"facts": [], "signals": [], "links": [], "domain": "quick-gain.example", "registered": "2026-10-01", **r}
        with mock_net(routes):
            onpage.read(text, r, {}, what, ours)
        return r

    def test_promises_that_nobody_can_keep(self):
        for text, what in (("Starter plan: 3% daily for 20 days, minimum deposit $50", "a fixed profit every day"), ("We offer guaranteed daily profits to every investor", "guaranteed profit"), ("Double your bitcoin in 24 hours", "doubling your money"),
                           ("Invest 100 USDT, 150% after 24 hours", "a fixed profit"), ("You must pay the withdrawal fee before you can withdraw", "a fee before")):
            r = self.read(text)
            self.assertEqual(levels(r)[:1], ["bad"], text)
            self.assertIn(what, text_of(r), text)

    def test_honest_pages_are_left_alone(self):
        for text in ("Beware of anyone who promises guaranteed returns", "No investment has guaranteed returns", "Returns are not guaranteed", "Save 20% per day on car hire this week", "Our savings account pays 4% interest a year", "Get 50% off for 7 days",
                     "If a site offers 2% daily profit, it is a scam", "We never ask you to pay a fee before you withdraw", "Interest is charged at 0.05% per day on the loan", "Battery life improves 10% every day of the trial",
                     "Scammers claim you can double your money", "Buy and sell bitcoin. Your capital is at risk. Refer a friend with your referral link"):
            self.assertFalse([s for s in self.read(text)["signals"] if s["level"] != "info"], text)

    def test_the_wording_of_ready_made_investment_sites(self):
        kit_site = "Investment plans\nSilver, 7 days\nReferral commission 5%\nWe accept Perfect Money\nInstant withdrawals\nTotal deposited: $812,000\nLatest payouts"
        self.assertIn("ready-made investment sites", text_of(self.read(kit_site)))
        self.assertNotIn("ready-made", text_of(self.read("Trade shares and funds. Referral bonus of 20 pounds. Your capital is at risk. Passive income from dividends is taxed")))

    def test_since_a_year_before_the_address_existed(self):
        self.assertIn("only registered on 2026-10-01", text_of(self.read("Trusted by traders since 2009")))
        self.assertNotIn("only registered", text_of(self.read("Trusted by traders since 2009", registered="2008-01-05")))
        self.assertNotIn("only registered", text_of(self.read("The best summer since 2009")))
        self.assertNotIn("only registered", text_of(self.read("Our company was founded in 2025")))

    def test_a_licence_is_only_a_claim(self):
        r = self.read("Fully regulated by the Financial Conduct Authority (FCA) and CySEC")
        self.assertEqual(levels(r), ["info"])
        self.assertIn("the UK's FCA", text_of(r))
        self.assertTrue([x for x in r["links"] if x["url"] == "https://register.fca.org.uk/"])
        self.assertEqual(self.read("We are not regulated by the FCA")["signals"], [])
        self.assertEqual(self.read("Registered with us in under 30 sec")["signals"], [])

    COMPANY = "<h1>{}</h1><p>Company number <strong>{}</strong></p><dl><dt>Company status</dt><dd>{}</dd></dl><dt>Incorporated on</dt><dd>3 May 2011</dd>"

    def company(self, name, state="Active", text="Quick Gain Ltd, registered in England, company number 07654321", status=200):
        return self.read(text, {"https://find-and-update.company-information.service.gov.uk/company/07654321": (status, self.COMPANY.format(name, "07654321", state) if status == 200 else "", {})})

    def test_the_company_number_on_the_page(self):
        good = self.company("QUICK GAIN LTD")
        self.assertFalse([s for s in good["signals"] if s["level"] != "info"])
        self.assertIn("07654321: QUICK GAIN LTD, active, since 2011", str(good["facts"]))
        self.assertIn("belongs to OLD MILL BAKERY LIMITED", text_of(self.company("OLD MILL BAKERY LIMITED")))
        self.assertIn('listed as "dissolved"', text_of(self.company("QUICK GAIN LTD", "Dissolved")))
        self.assertIn("isn't in the British company register", text_of(self.company("", status=404)))

    def test_a_register_that_breaks_accuses_nobody(self):
        r = self.company("", status=500)
        self.assertEqual(r["signals"], [])

    def test_ways_to_reach_them_and_the_person_in_the_case(self):
        text = onpage.plain(f'<script>var a="x@tracker.example"</script><p>Write to us</p><a href="mailto:mark.webb.rig@gmail.com">mail</a> <a href="https://wa.me/14155550132">chat</a> <p>{WALLET}</p><img src="a@2x.png"><p>1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNb</p>')
        r = self.read(text, ours=onpage.known_about(CASE))
        self.assertEqual(r["on_it"]["email"], ["mark.webb.rig@gmail.com"])
        self.assertEqual(r["on_it"]["wallet"], [WALLET])   # the other one has a wrong checksum
        self.assertIn("same email address on it as the person", text_of(r))
        self.assertIn("same phone number", text_of(r))

    def test_a_copy_from_before_the_address_was_registered_is_not_theirs(self):
        cdx = "https://web.archive.org/cdx/search/cdx"
        routes = {cdx: (200, [["timestamp", "original"], ["20240105101500", "http://quick-gain.example/"]], {}), "https://web.archive.org/web/20240105101500id_/": (200, "<p>Bakery, open since 1990</p>", {})}
        with mock_net(routes):
            self.assertEqual(onpage.from_archive("quick-gain.example", "2026-10-01"), ("", ""))
            self.assertEqual(onpage.from_archive("quick-gain.example", ""), ("Bakery, open since 1990", "the copy that the Wayback Machine made on 2024-01-05"))

    def test_a_page_made_to_keep_the_reader_busy(self):
        for part in ("<script>", "<p ", "<", "<!--", " ", "\u2003", "</script ", "<svg><style>", "\n ", "href='mailto:"):
            begin = time.time()
            onpage.plain(part * (1_500_000 // len(part)))
            self.assertLess(time.time() - begin, 5, part)
        self.assertEqual(onpage.plain("<style>p{}</style>One<script>var a = '<p>no</p>'</script ><!-- no --><p class='x'>Two</p><script>left open"), "One\n Two\nleft open".replace("\n ", "\n"))

    def test_the_second_archive_when_the_first_is_down(self):
        lines = "\n".join(json.dumps({"timestamp": t, "url": "http://quick-gain.example/", "status": s, "mime": "text/html"}) for t, s in (("20261101000000", "200"), ("20261002000000", "200")))
        routes = {"https://web.archive.org/cdx/": (503, "", {}), "https://arquivo.pt/wayback/cdx": (200, lines, {}), "https://arquivo.pt/wayback/20261101000000id_/": (200, "<p>Double your crypto</p>", {})}
        r = {"facts": [], "signals": [], "links": [], "domain": "quick-gain.example", "registered": "2026-10-01"}
        with mock_net(routes):
            onpage.site(r, [], "", {})
        self.assertIn("doubling your money", text_of(r))
        self.assertIn("Portugal's web archive made on 2026-11-01", str(r["facts"]))

    def test_a_page_that_blocks_says_nothing(self):
        routes = {"https://web.archive.org/cdx/": (200, [["timestamp", "original"], ["20261105101500", "http://quick-gain.example/"]], {}), "https://web.archive.org/web/": (200, "<h1>Account suspended</h1><p>Write to host@billing.example</p>", {})}
        r = {"facts": [], "signals": [], "links": [], "domain": "quick-gain.example", "registered": ""}
        with mock_net(routes):
            onpage.site(r, [], "", {})
        self.assertEqual((r["facts"], r["signals"]), ([], []))

    def test_both_archives_down_is_a_failed_check(self):
        with mock_net({"https://web.archive.org/cdx/": (503, "", {}), "https://arquivo.pt/": (500, "", {})}):
            enrich.check("Words on x", onpage.site, {"facts": [], "signals": [], "links": [], "domain": "x.example", "registered": ""}, [], "", {})
            self.assertEqual(enrich.CHECKS[-1]["status"], "error")

    def test_the_list_of_researchers(self):
        self.assertGreater(len(sources.checked_sites()), 1000)
        self.assertNotIn("metamask.io", sources.checked_sites())
        self.assertNotIn("marksandspencer.com", sources.checked_sites())
        some = sorted(sources.checked_sites())[5]
        with mock_net():
            self.assertIn("ScamWeb", sources.scam_lists([some])[0][some])
        self.assertEqual(sources.scam_list_signal(["ScamWeb"])["level"], "warn")


class Quotes(unittest.TestCase):
    def test_no_half_words_and_no_cut_for_a_few_letters(self):
        text = "Good morning, my dear. The customs office is holding my equipment. I need you to send $2,000 in gift cards today."
        self.assertEqual([x["text"] for p in read([("M", text), ("J", "No")])["patterns"] if p["key"] == "money" for x in p["examples"]], [text])
        long = "The garden was lovely and the neighbours came over for tea and cake in the afternoon. " * 3 + text + " We talked about the weather and the football and the children for a long while." * 3
        for p in read([("M", long), ("J", "No")])["patterns"]:
            for x in p["examples"]:
                inside = x["text"].strip("…")
                self.assertRegex(long, r"(?:^|\s)" + re.escape(inside) + r"(?:\s|$)")


class X(unittest.TestCase):
    def ask(self, name, answers):
        """answers: what the service says one after another, True for a real answer and False for its "not found"."""
        asked, real, left = [], sources.E.http, list(answers)

        def http(url, *a, **k):
            asked.append(url.rsplit("/", 1)[1])
            who = {"code": 200, "user": {"name": asked[-1].title(), "joined": "Wed Dec 19 20:20:32 +0000 2007"}}
            return (200, who, {}) if left.pop(0) else (404, {"code": 404, "message": "User not found"}, {})
        with mock_net():
            sources.E.http = http
            try:
                return sources.x_twitter(name), asked
            finally:
                sources.E.http = real

    def test_a_service_that_says_not_found_at_random_hides_nobody(self):
        self.assertEqual(self.ask("markwebb", [False, True, True])[0]["name"], "Markwebb")   # a bad moment for them, a good one for the known account
        self.assertEqual(self.ask("markwebb", [False, True, False, True]), (None, ["markwebb", "nasa", "markwebb", "nasa"]))
        for bad in ([False, False], [False, True, False, False]):
            with self.assertRaises(RuntimeError):
                self.ask("markwebb", bad)

    def test_names_that_x_does_not_allow_are_not_asked(self):
        for name in ("mark.w.drilling", "a_name_that_is_far_too_long", "märk"):
            self.assertEqual(self.ask(name, []), (None, []))


def posts(*rows, made=False):
    return "".join(f'<div data-post="quickgain/{n}"><div class="tgme_widget_message_text">{t}</div><time datetime="{d}T10:00:00+00:00"></time></div>' for n, d, t in rows) + ("<div>Channel created</div>" if made else "")


class Channel(unittest.TestCase):
    def look(self, new, first="", front='<meta property="og:title" content="Quick Gain"><div class="tgme_page_extra">4 210 subscribers</div>'):
        r, enriched = {"facts": [], "signals": [], "links": [], "domain": ""}, {"https://t.me/quickgain": (200, front, {}), "https://t.me/s/quickgain": (200, new, {}), "https://t.me/s/quickgain?before=20": (200, first or new, {})}
        import traces
        with mock_net(enriched):
            traces.telegram_group(["quickgain"], r, CASE)
        return r

    def test_a_new_channel_that_promises_profit(self):
        young = (datetime.now() - timedelta(days=20)).strftime("%Y-%m-%d")
        r = self.look(posts((80, datetime.now().strftime("%Y-%m-%d"), "Earn 5% daily profit, write to @markw")), posts((1, young, ""), made=True))
        self.assertIn(f"{young}", str(r["facts"]))
        self.assertIn("The channel is only 20 days old", text_of(r))
        self.assertIn("The channel promises a fixed profit", text_of(r))
        self.assertIn("same Telegram name on it as the person", text_of(r))

    def test_an_old_channel_about_birds(self):
        r = self.look(posts((900, "2026-12-01", "A robin in the garden today")), posts((1, "2017-03-04", "Hello"), made=True))
        self.assertIn("2017-03-04", str(r["facts"]))
        self.assertEqual([s for s in r["signals"] if s["level"] != "info"], [])

    def test_a_group_shows_no_posts(self):
        r = self.look("", front='<meta property="og:title" content="Quick Gain"><div class="tgme_page_extra">210 members, 5 online</div>')
        self.assertNotIn("Newest post", str(r["facts"]))


class Voices(unittest.TestCase):
    EXPORT = ("12/4/26, 9:05 AM - Mark: Hello there\n12/4/26, 9:07 AM - Jamie: Hi\n12/4/26, 9:10 AM - Mark: PTT-20261204-WA0003.opus (file attached)\n"
              "12/5/26, 9:12 AM - Mark: AUD-20261205-WA0001.opus (file attached)\n12/5/26, 9:15 AM - Jamie: PTT-20261205-WA0004.opus (file attached)\n")

    def case(self, files, export=EXPORT, model=None, name="_chat.txt"):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        d = os.path.join(self.tmp.name, "case")
        os.makedirs(os.path.join(d, "input"))
        with open(os.path.join(d, "case.json"), "w") as f:
            json.dump({"id": "case", "name": "Mark", "chat_them": "Mark"}, f)
        with zipfile.ZipFile(os.path.join(d, "input", "chat.zip"), "w") as z:
            z.writestr(name, export)
            for n, data in files.items():
                z.writestr(n, data)
        with redirect_stdout(io.StringIO()):
            self.found = voices.listen(d, model_of=lambda: model)
            chat.main.__globals__["sys"].argv = ["chat.py", d]
            chat.main()
        with open(os.path.join(d, "results", "chat.json"), encoding="utf-8") as f:
            return d, json.load(f)

    FILES = {"PTT-20261204-WA0003.opus": b"a" * 4000, "AUD-20261205-WA0001.opus": b"b" * 4000, "PTT-20261205-WA0004.opus": b"c" * 4000, "IMG-1.jpg": b"x", "VID-2.mp4": b"y"}

    def spoken(self, words):
        """A stand-in for the model. words: what is said in a file, by its first letter."""
        real = voices.write_down
        self.addCleanup(setattr, voices, "write_down", real)

        def fake(model, path):
            with open(path, "rb") as f:
                key = f.read(1).decode()
            if isinstance(words[key], Exception):
                raise words[key]
            return {"text": words[key], "language": "en", "seconds": 4.0}
        voices.write_down = fake
        return object()

    def test_what_is_said_counts_like_what_is_written(self):
        model = self.spoken({"a": "I need you to send me two thousand dollars in gift cards today", "b": "", "c": "No"})
        d, c = self.case(self.FILES, model=model)
        money = next(p for p in c["patterns"] if p["key"] == "money")
        self.assertTrue(money["examples"][0]["spoken"])
        self.assertEqual(money["examples"][0]["n"], 3)
        self.assertEqual((c["voices"]["all"], c["voices"]["theirs"], c["voices"]["heard"]), (3, 2, 3))
        self.assertIn("in a voice message, \"", kit.build(CASE, c, {})["reports"][1]["text"])

    def test_without_the_model_they_are_counted_and_the_gap_is_named(self):
        d, c = self.case(self.FILES)
        self.assertEqual((c["voices"]["all"], c["voices"]["heard"], c["voices"]["files"]), (3, 0, 3))
        gaps = " ".join(g["text"] for g in dashboard.unchecked(None, None, {}, c))
        self.assertIn("3 voice messages in the chat were not listened to", gaps)
        self.assertIn("setup --with-voice", gaps)

    def test_one_broken_file_does_not_cost_the_others(self):
        model = self.spoken({"a": ValueError("x"), "b": "Hello my dear", "c": "Hi"})
        d, c = self.case(self.FILES, model=model)
        self.assertEqual(c["voices"]["heard"], 2)
        self.assertEqual(self.found["files"]["PTT-20261204-WA0003.opus"]["error"], "ValueError")

    def test_a_damaged_zip(self):
        d, _ = self.case(self.FILES)
        path = os.path.join(d, "input", "chat.zip")
        with open(path, "rb") as f:
            data = f.read().replace(b"a" * 4000, b"a" * 3999 + b"!")
        with open(path, "wb") as f:
            f.write(data)
        model = self.spoken({"a": "one", "b": "two", "c": "three"})
        with redirect_stdout(io.StringIO()):
            got = voices.listen(d, model_of=lambda: model)["files"]
            chat.main()
        self.assertEqual([got[n].get("text") for n in sorted(got)], ["two", None, "three"])
        with open(os.path.join(d, "results", "chat.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["voices"]["heard"], 2)

    def test_heard_once_is_enough(self):
        model = self.spoken({"a": "one", "b": "two", "c": "three"})
        d, _ = self.case(self.FILES, model=model)
        with redirect_stdout(io.StringIO()):
            again = voices.listen(d, model_of=lambda: self.fail("asked for the model again"))
        self.assertEqual(again["files"]["PTT-20261204-WA0003.opus"]["text"], "one")

    def test_an_iphone_writes_the_name_differently(self):
        export = "[04.12.26, 09:05:01] Mark: Hello\n[04.12.26, 09:06:01] Jamie: Hi\n\u200e[04.12.26, 09:10:11] Mark: \u200e<attached: 00000012-AUDIO-2026-12-04-09-10-11.opus>\n"
        model = self.spoken({"a": "Send me the code you get by text"})
        _, c = self.case({"00000012-AUDIO-2026-12-04-09-10-11.opus": b"a" * 4000}, export, model)
        self.assertEqual((c["voices"]["all"], c["voices"]["heard"]), (1, 1))

    def test_telegram_for_the_computer(self):
        export = json.dumps({"name": "Mark", "messages": [{"type": "message", "date": "2026-12-04T09:05:00", "from": "Mark", "text": "Hello"}, {"type": "message", "date": "2026-12-04T09:06:00", "from": "Jamie", "text": "Hi"},
                                                          {"type": "message", "date": "2026-12-04T09:07:00", "from": "Mark", "text": "", "media_type": "voice_message", "file": "voice_messages/audio_1@04-12-2026.ogg"}]})
        model = self.spoken({"a": "Hello Jamie"})
        _, c = self.case({"voice_messages/audio_1@04-12-2026.ogg": b"a" * 4000}, export, model, "result.json")
        self.assertEqual(c["voices"]["heard"], 1)

    def test_what_the_file_itself_says(self):
        files = dict(self.FILES, **{"PTT-20261204-WA0003.opus": b"a" * 4000 + b"...ElevenLabs c2pa..."})
        _, c = self.case(files)
        self.assertIn("carries the name of ElevenLabs", text_of(c))
        self.assertIn("1 of their 2 voice messages came as an audio file", text_of(c))
        _, c = self.case(self.FILES)
        self.assertNotIn("carries", text_of(c))

    def test_the_same_recording_in_two_cases(self):
        _, c = self.case(self.FILES)
        a = dashboard.build_index({"id": "a", "usernames": []}, [], None, {"rows": []}, {}, c)
        self.assertEqual(len(a["voices"]), 2)   # theirs, not the reader's own

    def test_what_the_model_makes_up_in_silence(self):
        for text in ("Thank you for watching!", "Subtitles by the Amara.org community", "you", "...", "Untertitel der Amara.org-Community"):
            self.assertTrue(voices.SILENCE.match(text), text)
        for text in ("Thank you for the flowers", "Send the money to me", "I love you"):
            self.assertFalse(voices.SILENCE.match(text), text)

    def test_a_folder_is_packed_without_the_photos(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "ChatExport", "voice_messages"))
            for name, data in (("result.json", b"{}"), ("photos.txt", b"x"), ("photo_1.jpg", b"x"), ("voice_messages/audio_1.ogg", b"abc")):
                with open(os.path.join(d, "ChatExport", name), "wb") as f:
                    f.write(data)
            target = os.path.join(d, "out.zip")
            with redirect_stdout(io.StringIO()):
                voices.pack(os.path.join(d, "ChatExport"), target)
            self.assertEqual(sorted(zipfile.ZipFile(target).namelist()), ["result.json", "voice_messages/audio_1.ogg"])
            os.makedirs(os.path.join(d, "empty"))
            with self.assertRaises(SystemExit):
                voices.pack(os.path.join(d, "empty"), target)

    def test_a_message_that_only_mentions_a_file(self):
        rows = chat.parse_text("12/4/26, 9:05 AM - Mark: I sent you song.mp3 yesterday, did you hear it?\n12/4/26, 9:06 AM - Jamie: no\n")
        self.assertNotIn("voice", rows[0])


class Tempo(unittest.TestCase):
    LONG = "I was thinking about what you told me and I believe that we have so much in common, because you care about your family the way I care about mine. " * 7

    def pairs(self, n, wait, text=None, seconds=0):
        out, at = [], datetime(2026, 11, 2, 9)
        for i in range(n):
            out.append({"at": at, "sender": "Jamie", "text": "And you?"})
            out.append({"at": at + timedelta(minutes=wait, seconds=seconds), "sender": "Mark", "text": text or self.LONG})
            at += timedelta(hours=5)
        return out

    def signs(self, messages):
        return tempo.signs(messages, [(i, m) for i, m in enumerate(messages) if m["sender"] == "Mark"], "Mark")

    def test_answers_that_nobody_can_type(self):
        s = self.signs(self.pairs(6, 0))
        self.assertEqual([x["level"] for x in s], ["warn"])
        self.assertIn("6 of their 6 long answers", s[0]["text"])

    def test_ordinary_answers(self):
        self.assertEqual(self.signs(self.pairs(6, 6)), [])         # six minutes for a thousand letters
        self.assertEqual(self.signs(self.pairs(2, 0)), [])         # twice is no habit
        self.assertEqual(self.signs(self.pairs(20, 0, "Fine, thank you! Just back from work")), [])

    def test_somebody_who_dictates_is_not_accused(self):
        s = self.signs(self.pairs(6, 0, "word " * 110))
        self.assertEqual([x["level"] for x in s], ["info"])
        self.assertIn("dictates", s[0]["text"])

    def test_nobody_goes_without_sleep(self):
        always = [{"at": datetime(2026, 11, 2) + timedelta(hours=h), "sender": "Mark" if h % 2 else "Jamie", "text": "Hello"} for h in range(24 * 9)]
        self.assertIn("never stopped writing for four hours", self.signs(always)[0]["text"])
        sleeps = [m for m in always if 7 <= m["at"].hour <= 23]
        self.assertEqual(self.signs(sleeps), [])
        nights = [m for m in always if not 8 <= m["at"].hour <= 14]   # works nights, sleeps by day
        self.assertEqual(self.signs(nights), [])

    def test_a_chat_that_runs_backwards(self):
        rows = [{"at": datetime(2026 - i, 5, 1), "sender": "Mark", "text": "Good morning my dear"} for i in range(6)]
        self.assertNotIn("error", chat.analyse(rows, {"chat_them": "Mark", "name": "Mark"})[0])

    def test_a_chat_without_dates(self):
        self.assertEqual(tempo.signs([{"at": None, "sender": "Mark", "text": "x"}], [], "Mark"), [])


if __name__ == "__main__":
    unittest.main()
