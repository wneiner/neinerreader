"""Run with:  python3 -m unittest discover -s tests   (from the catfish-check folder)"""

import os
import re
import sys
import tempfile
import unittest
from datetime import datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

import chat  # noqa: E402
import common  # noqa: E402
import dashboard  # noqa: E402
import enrich  # noqa: E402
import mock_services  # noqa: E402

PASSPORT = "P<UTOERIKSSON<<ANNA<MARIA<<<<<<<<<<<<<<<<<<<|L898902C36UTO7408122F1204159ZE184226B<<<<<10"  # ICAO 9303 specimen


def levels(obj):
    return [s["level"] for s in obj["signals"]]


def text_of(obj):
    return " ".join(s["text"] for s in obj["signals"])


class Names(unittest.TestCase):
    def test_first_name_alone_is_not_a_match(self):
        self.assertIs(common.names_match("DOE JOHN", "John Carter"), False)
        self.assertIs(common.names_match("John A. Smith", "John Smith"), True)

    def test_accents_and_transliteration(self):
        self.assertIs(common.names_match("GARCIA JOSE", "José García"), True)
        self.assertIs(common.names_match("Juergen Mueller", "Jürgen Müller"), True)

    def test_non_names_are_not_compared(self):
        for junk in ("WIRELESS CALLER", "DALLAS TX", "mk_runner", "user1234", ""):
            self.assertIsNone(common.names_match(junk, "Mark Williams"), junk)

    def test_titles_and_suffixes(self):
        self.assertEqual(common.clean_person_name("Dr. John Smith Jr."), ("John", "Smith"))

    def test_places(self):
        self.assertEqual(common.us_state("Houston, TX"), "TX")
        self.assertEqual(common.us_state("Paris, FR"), "")
        self.assertEqual(common.country_of("London, UK"), "GB")
        self.assertEqual(common.country_of("Lagos"), "NG")
        self.assertEqual(common.country_of("Springfield"), "")


class Offline(unittest.TestCase):
    def test_iban(self):
        out = enrich.iban_checks({"ibans": ["GB82 WEST 1234 5698 7654 32", "DE89370400440532013001", "US12345", "GB82WEST123456987654"]})
        self.assertTrue(out[0]["valid"])
        self.assertEqual(out[0]["country"], "United Kingdom")
        self.assertFalse(out[1]["valid"])
        self.assertIn("mistyped or invalid", text_of(out[1]))
        self.assertNotIn("bad", levels(out[1]))          # a typo is not an accusation
        self.assertIn("isn't a country code", text_of(out[2]))
        self.assertIn("Wrong length", text_of(out[3]))

    def test_iban_country_only_flagged_against_a_real_country(self):
        gb = "GB82 WEST 1234 5698 7654 32"
        self.assertNotIn("warn", levels(enrich.iban_checks({"ibans": [gb], "location": "London, UK"})[0]))
        self.assertNotIn("warn", levels(enrich.iban_checks({"ibans": [gb], "location": "Springfield"})[0]))
        self.assertIn("warn", levels(enrich.iban_checks({"ibans": [gb], "location": "Houston, TX"})[0]))

    def test_mrz_specimen_passes(self):
        out = enrich.mrz_checks({"mrz": PASSPORT, "name": "Anna Eriksson"})
        self.assertTrue(out["valid"])
        self.assertEqual(out["type"], "Passport")
        self.assertEqual(out["holder"], "Anna Maria Eriksson")
        self.assertEqual(levels(out).count("warn"), 0)
        self.assertIn("expired", text_of(out))

    def test_mrz_typed_with_spaces_and_lowercase(self):
        self.assertTrue(enrich.mrz_checks({"mrz": PASSPORT.lower().replace("|", "  \n ")})["valid"])

    def test_mrz_tampered_is_a_warning_not_a_verdict(self):
        out = enrich.mrz_checks({"mrz": PASSPORT.replace("7408122", "7508122"), "name": "Mark Williams"})
        self.assertFalse(out["valid"])
        self.assertIn("date of birth", text_of(out))
        self.assertIn("not the name they gave", text_of(out))
        self.assertNotIn("bad", levels(out))

    def test_mrz_accented_name_matches(self):
        mrz = "P<ESPGARCIA<<JOSE<<<<<<<<<<<<<<<<<<<<<<<<<<<<|" + PASSPORT.split("|")[1]
        self.assertNotIn("not the name", text_of(enrich.mrz_checks({"mrz": mrz, "name": "José García"})))

    def test_mrz_wrong_length(self):
        self.assertIn("characters", text_of(enrich.mrz_checks({"mrz": "P<UTOERIKSSON"})))

    def test_registrable(self):
        self.assertEqual(enrich.registrable("www.login.quantum-fx-pro.com"), "quantum-fx-pro.com")
        self.assertEqual(enrich.registrable("shop.example.co.uk"), "example.co.uk")
        self.assertEqual(enrich.registrable("shop.example.co.th"), "example.co.th")
        self.assertEqual(enrich.registrable("scam.blogspot.com"), "scam.blogspot.com")
        self.assertNotEqual(enrich.registrable("a.blogspot.com"), enrich.registrable("b.blogspot.com"))

    def test_watchlist_ignores_page_furniture(self):
        html = ('<nav><a href="https://instagram.com/regulator">Follow us on instagram.com</a></nav>'
                '<table><tr><td>Quantum FX</td><td>www.quantum-fx-pro.com</td></tr></table>'
                '<footer>Visit facebook.com/regulator or example.gov</footer>')
        self.assertEqual(enrich.listed_domains(html), {"quantum-fx-pro.com"})

    def test_job_claims_do_not_misfire(self):
        for job in ("General Manager", "Marine biologist", "Old Navy store manager", "Internship coordinator", "Leadership coach",
                    "Data analyst", "Real estate broker", "Trader Joe's cashier", "Important accounts manager", "Data pipeline engineer"):
            out = enrich.story_checks({"name": "Pat Lee", "occupation": job})
            self.assertEqual(out["kinds"], [], job)
        self.assertEqual(enrich.story_checks({"name": "Pat Lee", "occupation": "Army sergeant"})["kinds"], ["military"])
        self.assertEqual(enrich.story_checks({"name": "Pat Lee", "occupation": "petroleum engineer on an oil rig"})["kinds"], ["oil", "engineer"])

    def test_headers(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "input"))
            with open(os.path.join(d, "input", "headers.eml"), "w") as f:
                f.write("Received: from mail-sor-f41.google.com (mail-sor-f41.google.com [209.85.220.41]) by mx.me.com; Mon, 2 Nov 2026 10:00:00 -0600\n"
                        "Received: from [192.168.1.5] (unknown [102.89.34.17]) by smtp.rigmail-services.com; Mon, 2 Nov 2026 17:00:00 +0100\n"
                        "Authentication-Results: mx.me.com; spf=fail smtp.mailfrom=other.com; dkim=none\n"
                        "From: Mark Williams <mark@rigmail-services.com>\nReply-To: markw.private@gmail.com\n"
                        "Return-Path: <bounce@other.com>\nDate: Mon, 2 Nov 2026 17:00:00 +0100\nSubject: hi\n\nbody\n")
            out = enrich.header_checks({}, d)
        self.assertEqual(out["origin_ip"], "102.89.34.17")   # the Google relay is skipped
        self.assertEqual(out["utc_offset"], 1.0)
        self.assertEqual(out["reply_to"], "markw.private@gmail.com")
        self.assertIn("different address", text_of(out))
        self.assertIn("SPF did not pass", text_of(out))

    def test_softfail_with_dmarc_pass_is_quiet(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "input"))
            with open(os.path.join(d, "input", "headers.eml"), "w") as f:
                f.write("Authentication-Results: mx; spf=softfail; dkim=pass; dmarc=pass\nFrom: a@b.com\nDate: Mon, 2 Nov 2026 17:00:00 +0000\n\nx\n")
            out = enrich.header_checks({}, d)
        self.assertNotIn("warn", levels(out))
        self.assertNotIn("bad", levels(out))

    def test_document_dates_across_zones(self):
        c, cz = enrich._doc_time("2026-10-20 10:15:00+02:00")
        m, mz = enrich._doc_time("2026-10-20 08:15:00Z")
        self.assertTrue(cz and mz)
        self.assertEqual(c, m)   # the same instant, so no "modified later" warning


class Chat(unittest.TestCase):
    def make(self, fmt, offset=1):
        # "Mark" is awake 08:00-23:00 at UTC+offset; the exporter's clock is UTC.
        lines, t = [], datetime(2026, 9, 1, 8, 5) - timedelta(hours=offset)
        for i in range(150):
            t += timedelta(hours=1, minutes=7)
            local = t + timedelta(hours=offset)
            if local.hour >= 23 or local.hour < 8:
                t += timedelta(hours=(8 - local.hour) % 24)
            who = "Mark Williams" if i % 3 else "Wade"
            body = "Good morning my queen, I never felt this way about anyone before in my whole life." if i == 2 else \
                   "My camera is broken on the rig and we are not allowed video calls." if i == 20 else \
                   "I need you to send $2,000 by gift cards for the customs clearance fee." if i == 40 else "How was your day dear"
            lines.append(fmt(t, who, body))
        return "\n".join(lines)

    def test_whatsapp_ios_and_android(self):
        ios = chat.parse_text(self.make(lambda t, w, b: f"[{t.month}/{t.day}/{t:%y}, {t:%I:%M:%S %p}] {w}: {b}"))
        droid = chat.parse_text(self.make(lambda t, w, b: f"{t.day}/{t.month}/{t.year}, {t:%H:%M} - {w}: {b}"))
        self.assertEqual(len(ios), 150)
        self.assertEqual([m["at"].replace(second=0) for m in ios], [m["at"] for m in droid])
        self.assertEqual(ios[0]["at"].month, 9)

    def test_european_dots_spanish_ampm_and_system_lines(self):
        msgs = chat.parse_text("[03.04.25, 21:15:00] A: hola\n3/4/25, 9:16 p. m. - B: que tal\n"
                               "3/4/25, 9:17 p. m. - Messages and calls are end-to-end encrypted.\n3/4/25, 9:18 p. m. - A: bien")
        self.assertEqual(len(msgs), 3)
        self.assertEqual((msgs[0]["at"].day, msgs[0]["at"].month), (3, 4))
        self.assertEqual(msgs[1]["at"].hour, 21)
        self.assertEqual(msgs[1]["text"], "que tal")   # the system line was not glued on

    def test_multiline_and_telegram(self):
        msgs = chat.parse_text("2026-01-05 10:00 A: line one\nline two\n2026-01-05 10:01 B: ok")
        self.assertEqual(msgs[0]["text"], "line one\nline two")
        tg = chat.parse_telegram({"messages": [
            {"type": "message", "from": "A", "date": "2026-01-05T10:00:00", "text": ["hi ", {"type": "bold", "text": "there"}]},
            {"type": "message", "from": None, "date": "2026-01-05T10:01:00", "text": "gone"}]})
        self.assertEqual(tg[0]["text"], "hi there")
        self.assertEqual(tg[1]["sender"], "Deleted Account")

    def test_innocent_messages_are_not_flagged(self):
        innocent = ["I love your dog", "I need 5 minutes", "I'll pay for the coffee", "stuck in traffic, signal is bad",
                    "I want to invest time in getting to know you", "I'll venmo you my half", "got a gift card for my birthday",
                    "my uncle is an analyst", "great hospitality", "that was accidentally funny", "frozen pizza tonight",
                    "local customs are fun", "my wife's sister is visiting", "it was meant to be a joke", "Do you use WhatsApp?",
                    "the package arrived today", "paypal is annoying"]
        for text in innocent:
            hits = [k for k, _, _, rx in chat.PATTERNS if re.search(rx, text, re.I)]
            self.assertEqual(hits, [], text)

    def test_scam_phrasing_is_caught(self):
        scam = ["help me with 500 dollars", "buy me a Razer Gold card", "Deposit ETH to this address",
                "it returns 30% a week on this trading platform", "send me your IBAN and sort code",
                "I need you to send $2,000 by gift cards", "My camera is broken", "let's talk on WhatsApp instead",
                "please don't tell your family", "pay the clearance fee", "I need $500 urgently"]
        for text in scam:
            self.assertTrue(any(re.search(rx, text, re.I) for _, _, _, rx in chat.PATTERNS), text)

    def test_never_guesses_who_they_are(self):
        m = [{"at": datetime(2026, 1, 1, 10), "sender": "Sarah", "text": "I won't send money or pay any fee"},
             {"at": datetime(2026, 1, 1, 11), "sender": "Dan", "text": "ok"}]
        self.assertIsNone(chat.pick_them(m, {"name": "Daniel Reyes"})[0])      # no clear match: ask
        self.assertEqual(chat.pick_them(m, {"name": "Dan Reyes"})[0], "Dan")
        self.assertEqual(chat.pick_them(m, {"chat_me": "sarah"})[0], "Dan")
        both = [dict(m[0], sender="Sarah Reyes"), dict(m[1], sender="Dan Reyes")]
        self.assertIsNone(chat.pick_them(both, {"name": "Dan Reyes"})[0] if False else chat.pick_them(both, {"name": "Reyes"})[0])
        out, theirs = chat.analyse(m, {"name": "Daniel Reyes"})
        self.assertTrue(out["needs_them"])
        self.assertEqual(theirs, [])

    def test_analysis(self):
        msgs = chat.parse_text(self.make(lambda t, w, b: f"{t:%Y-%m-%d %H:%M} {w}: {b}"))
        out, theirs = chat.analyse(msgs, {"name": "Mark Williams", "their_timezone": "America/Chicago", "my_timezone": "UTC"})
        self.assertEqual(out["them"], "Mark Williams")
        self.assertTrue({"money", "novideo", "lovebomb"} <= {p["key"] for p in out["patterns"]})
        self.assertEqual(sum(out["hours"]["mine"]), len(theirs))
        self.assertTrue(any(s.get("tag") == "hours" and s["level"] == "warn" for s in out["signals"]))
        self.assertTrue(out["scripts"])
        self.assertTrue(all("n" in e for p in out["patterns"] for e in p["examples"]))

    def test_inferred_offset_across_zones(self):
        for offset in (-6, -5, 0, 1, 3, 5.5, 8):
            msgs = chat.parse_text(self.make(lambda t, w, b: f"{t:%Y-%m-%d %H:%M} {w}: {b}", offset))
            out, _ = chat.analyse(msgs, {"chat_them": "Mark", "my_timezone": "UTC"})
            self.assertLessEqual(abs(out["hours"]["inferred_offset"] - offset), 1.5, offset)

    def test_matching_timezone_is_not_flagged(self):
        msgs = chat.parse_text(self.make(lambda t, w, b: f"{t:%Y-%m-%d %H:%M} {w}: {b}"))
        out, _ = chat.analyse(msgs, {"name": "Mark Williams", "their_timezone": "Africa/Lagos", "my_timezone": "UTC"})
        self.assertFalse(any(s["level"] == "warn" for s in out["signals"] if s.get("tag") == "hours"))

    def test_exporter_zone_is_respected(self):
        # An honest Los Angeles contact, exported on a Los Angeles phone, must not look foreign.
        msgs = chat.parse_text(self.make(lambda t, w, b: f"{(t - timedelta(hours=7)):%Y-%m-%d %H:%M} {w}: {b}", offset=-7))
        out, _ = chat.analyse(msgs, {"chat_them": "Mark", "their_timezone": "America/Los_Angeles", "my_timezone": "America/Los_Angeles"})
        self.assertFalse(any(s["level"] == "warn" for s in out["signals"] if s.get("tag") == "hours"))
        self.assertLessEqual(out["hours"]["gap"], 2)

    def test_finds_links_and_wallets_in_their_messages(self):
        m = [{"at": datetime(2026, 1, 1, 10), "sender": "Mark W", "text": "join at https://bit.ly/3xyz or quantum-fx-pro.com/join, wallet TQn9Y2khEsLJW1ChVWFMSMeRDow5KcbLSE, mail me at m@x.org"},
             {"at": datetime(2026, 1, 1, 11), "sender": "Me", "text": "my site is example.com"}]
        out, _ = chat.analyse(m, {"chat_them": "Mark"})
        self.assertEqual([x["value"] for x in out["found"]["links"]], ["https://bit.ly/3xyz", "quantum-fx-pro.com/join"])
        self.assertEqual(out["found"]["wallets"][0]["value"], "TQn9Y2khEsLJW1ChVWFMSMeRDow5KcbLSE")
        self.assertEqual(out["found"]["emails"][0]["value"], "m@x.org")


class Online(unittest.TestCase):
    """Parsing of each service's response, against canned data."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name
        os.makedirs(os.path.join(self.dir, "images"))
        enrich.CACHE = os.path.join(self.dir, "cache")
        mock_services.install(enrich)

    def tearDown(self):
        self.tmp.cleanup()

    def test_email(self):
        out = enrich.email_checks({"email": "mark@rigmail-services.com", "name": "Mark Williams"}, self.dir)
        self.assertIn("named \"Emeka O.\", not Mark Williams", text_of(out))
        self.assertIn("registered 21 days ago", text_of(out))
        self.assertIn("StopForumSpam (12 reports", text_of(out))
        self.assertEqual(out["names"], [{"source": "Gravatar", "name": "Emeka O."}])
        self.assertEqual(out["places"][0]["country"], "NG")
        self.assertTrue(os.path.exists(os.path.join(self.dir, "images", out["found_image"])))

    def test_disposable_and_no_mx(self):
        out = enrich.email_checks({"email": "x@mailinator.com"}, self.dir)
        self.assertIn("Disposable", text_of(out))
        self.assertIn("no mail servers", text_of(out))

    def test_unknown_domain_ending_is_not_an_accusation(self):
        out = enrich.email_checks({"email": "x@some-company.co.th"}, self.dir)
        self.assertNotIn("not registered", text_of(out))
        self.assertIn("doesn't cover every domain ending", text_of(out))

    def test_profiles(self):
        out = enrich.profile_checks({"usernames": ["markw_rig99"], "name": "Mark Williams"}, self.dir)
        by = {p["platform"]: p for p in out}
        self.assertEqual(set(by), {"GitHub", "Reddit", "Telegram"})
        self.assertIn("warn", levels(by["GitHub"]))
        self.assertEqual(by["GitHub"]["name"], "Emeka Obi")
        self.assertEqual(by["GitHub"]["country"], "NG")
        self.assertEqual(by["Telegram"]["facts"][0]["value"], "Engr Mark W.")

    def test_links_shortener_watchlist_and_logger(self):
        site, logger, major = enrich.link_checks({"links": ["https://bit.ly/3xyz", "grabify.link/ABC123", "https://instagram.com/someone"]})
        self.assertEqual(site["domain"], "quantum-fx-pro.com")
        self.assertIn("Listed on the California DFPI", text_of(site))
        self.assertNotIn("CFTC", text_of(site))
        self.assertIn("only 1 month old", text_of(site))
        self.assertIn("IP-logger", text_of(logger))
        self.assertEqual(logger["facts"], [])            # never looked up, never opened
        self.assertEqual(levels(major), ["info"])        # a big site is not judged by its name

    def test_chat_links_are_checked_too(self):
        out = enrich.link_checks({"links": []}, ["https://bit.ly/3xyz"])
        self.assertEqual((out[0]["source"], out[0]["domain"]), ("chat", "quantum-fx-pro.com"))

    def test_wallets(self):
        out = enrich.wallet_checks({"wallets": ["BC1QXY2KGDYGJRSQTZQ2N0YRF2493P83KKFJHX0WLH", "TQn9Y2khEsLJW1ChVWFMSMeRDow5KcbLSE",
                                                "LcHKx7oEb2GbiMZPGmbgt4D1VnZRZHwkbh", "nonsense"]})
        self.assertEqual([w["chain"] for w in out], ["Bitcoin", "Tron", "Litecoin", ""])
        self.assertIn("so do exchange and everyday wallets", text_of(out[0]))
        self.assertNotIn("bad", levels(out[0]))

    def test_medical_lookup_only_for_us_locations(self):
        us = enrich.story_checks({"name": "Dr. Mark Williams Jr.", "occupation": "Doctor", "location": "Houston, TX"})
        self.assertEqual(us["items"][0]["title"], "US medical registry (NPI)")
        self.assertIn("\"Mark Williams\"", us["items"][0]["detail"])           # title and suffix stripped
        self.assertEqual(us["items"][0]["level"], "info")
        fr = enrich.story_checks({"name": "Pierre Dupont", "occupation": "Doctor", "location": "Paris, France"})
        self.assertNotIn("US medical registry (NPI)", [i["title"] for i in fr["items"]])

    def test_finra_only_for_broker_claims(self):
        titles = lambda job: [i["title"] for i in enrich.story_checks({"name": "Mark Williams", "occupation": job, "location": "Austin, TX"})["items"]]
        self.assertIn("US broker / adviser registry (FINRA)", titles("financial advisor"))
        self.assertNotIn("US broker / adviser registry (FINRA)", titles("crypto trader"))

    def test_network_failure_is_recorded_not_raised(self):
        def boom(*a, **k):
            raise OSError("no route")
        enrich.http = boom
        out = enrich.email_checks({"email": "a@b.co"}, self.dir)
        self.assertEqual(out["signals"], [])
        self.assertTrue(all(c["status"] == "error" for c in enrich.CHECKS))


class CrossChecks(unittest.TestCase):
    def index(self, **over):
        base = {"id": "x", "title": "x", "usernames": [], "email": "", "phone": "", "profile_url": "", "images": [], "account_urls": []}
        base.update(over)
        return base

    def test_big_sites_and_short_links_do_not_link_cases(self):
        e = {"links": [{"domain": "instagram.com", "input": "instagram.com/a", "expanded": True},
                       {"domain": "bit.ly", "input": "https://bit.ly/abc", "expanded": False},
                       {"domain": "quantum-fx-pro.com", "input": "quantum-fx-pro.com", "expanded": True}]}
        idx = dashboard.build_index({"id": "a"}, [], None, {"rows": []}, e)
        self.assertEqual(idx["domains"], ["quantum-fx-pro.com"])
        self.assertEqual(idx["short_links"], ["bit.ly/abc"])
        other = dashboard.build_index({"id": "b"}, [], None, {"rows": []}, {"links": [{"domain": "bit.ly", "input": "https://bit.ly/zzz", "expanded": False}]})
        self.assertEqual(dashboard.compare_index(idx, other), [])

    def test_flat_images_never_match(self):
        flat = "0" * 64
        self.assertFalse(dashboard.usable_hash(flat))
        a = self.index(images=[{"file": "a.png", "sha256": "1", "dhash": flat, "dhash_mirror": flat}])
        b = self.index(images=[{"file": "b.png", "sha256": "2", "dhash": flat, "dhash_mirror": flat}])
        self.assertEqual(dashboard.compare_index(a, b), [])

    def test_shared_wallet_document_and_script(self):
        a = self.index(wallets=["TQn9Y2khEsLJW1ChVWFMSMeRDow5KcbLSE"], doc_hashes=["abc"], scripts=["my dear i have an emergency the customs office is holding my equipment"])
        b = self.index(wallets=["tqn9y2khesljw1chvwfmsmerdow5kcblse"], doc_hashes=["abc"], scripts=["my dear i have an emergency the customs office is holding my equipment"])
        kinds = sorted(m["kind"] for m in dashboard.compare_index(a, b))
        self.assertEqual(kinds, ["document", "script", "wallet"])

    def test_names_from_two_sources_are_joined(self):
        enr = {"email": {"names": [{"source": "Gravatar", "name": "Emeka O."}], "places": [{"source": "Gravatar", "text": "Lagos", "country": "NG"}]},
               "profiles": [{"platform": "GitHub", "handle": "m", "name": "Emeka Obi", "place": "Lagos, Nigeria", "country": "NG"}],
               "documents": [{"file": "letter.pdf", "author": "Emeka Obi"}], "headers": {"ip_country": "NG", "utc_offset": 1.0}}
        chat_out = {"hours": {"inferred_offset": 0.5, "claimed_offset": -5.0}}
        out = dashboard.cross_checks({"name": "Mark Williams", "location": "Houston, TX"}, enr, chat_out, None, [])
        tags = [(c["tag"], c["level"]) for c in out if c.get("tag")]
        self.assertIn(("name", "bad"), tags)
        self.assertIn(("place", "bad"), tags)
        self.assertIn(("hours", "bad"), tags)
        self.assertIn("Emeka", next(c["text"] for c in out if c.get("tag") == "name"))

    def test_nothing_invented_when_the_story_holds(self):
        enr = {"email": {"names": [{"source": "Gravatar", "name": "Mark W."}], "places": [{"source": "Gravatar", "text": "Texas", "country": "US"}]},
               "profiles": [{"platform": "GitHub", "handle": "m", "name": "Mark Williams", "place": "Houston", "country": ""}]}
        self.assertEqual(dashboard.cross_checks({"name": "Mark Williams", "location": "Houston, TX"}, enr, None, None, []), [])


class Phone(unittest.TestCase):
    def setUp(self):
        try:
            import phonenumbers  # noqa: F401
        except ImportError:
            self.skipTest("phonenumbers not installed")
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def test_international_prefix_and_foreign_numbers(self):
        p = dashboard.build_phone({"phone": "0044 7400 123456"}, self.tmp.name)
        self.assertEqual((p["valid"], p["region"]), (True, "GB"))
        local = dashboard.build_phone({"phone": "07400 123456"}, self.tmp.name)
        self.assertIn("add the country code", " ".join(f["text"] for f in local["flags"]))
        self.assertNotIn("bad", [f["level"] for f in local["flags"]])

    def test_french_home_line_is_not_called_a_scammer_number(self):
        p = dashboard.build_phone({"phone": "+33 9 72 12 34 56"}, self.tmp.name)
        self.assertNotIn("bad", [f["level"] for f in p["flags"]])
        self.assertFalse(p["voip"])


if __name__ == "__main__":
    unittest.main()
