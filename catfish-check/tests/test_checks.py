"""Run with:  python3 -m unittest discover -s tests   (from the catfish-check folder)"""

import os
import contextlib
import importlib.util
import http.client
import io
import json
import random
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import warnings
import zipfile
from datetime import datetime, timedelta
from unittest import mock
from urllib.parse import quote

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

import chat  # noqa: E402
import common  # noqa: E402
import dashboard  # noqa: E402
import enrich  # noqa: E402
import mock_services  # noqa: E402
import problem_report  # noqa: E402

PASSPORT = "P<UTOERIKSSON<<ANNA<MARIA<<<<<<<<<<<<<<<<<<<|L898902C36UTO7408122F1204159ZE184226B<<<<<10"  # ICAO 9303 specimen


HAS_PHONE = importlib.util.find_spec("phonenumbers") is not None


@contextlib.contextmanager
def mock_net(routes=None):
    """The canned services, with some answers replaced, and nothing left over from other tests."""
    before = enrich.http, enrich.CACHE, enrich.OFFLINE, enrich.fetch_list
    with tempfile.TemporaryDirectory() as tmp:
        mock_services.install(enrich, routes)
        enrich.CACHE = tmp
        try:
            yield
        finally:
            enrich.http, enrich.CACHE, enrich.OFFLINE, enrich.fetch_list = before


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

    def test_only_the_website_column_of_a_scam_list_counts(self):
        """The notes name the honest firm being imitated. Seen live: a16z.com next to a16zcrypto.cc."""
        with mock_net():
            got = enrich.load_watchlist(*enrich.WATCHLISTS[0])
        self.assertIn("quantum-fx-pro.com", got["domains"])
        self.assertNotIn("honest-firm.com", got["domains"])

    def test_a_scam_page_on_a_shared_site_does_not_condemn_the_site(self):
        """Seen live: California lists multiversx.zendesk.com and a page on gumroad.com."""
        listed = enrich.domains_in("https://fake-help.zendesk.com https://gumroad.com/l/x m.scam-site.top")
        self.assertEqual(listed, {"fake-help.zendesk.com", "scam-site.top"})
        with mock_net():
            r = enrich.link_checks({"links": ["https://zendesk.com", "https://gumroad.com/l/book"]})
        self.assertEqual([[s["level"] for s in x["signals"]] for x in r], [["info"], ["info"]])

    def test_company_names_are_a_hint_not_a_verdict(self):
        with mock_net():
            r = enrich.link_checks({"links": ["https://24optionforex.com/x"]})[0]
        hit = [s for s in r["signals"] if "24 OptionForex" in s["text"]]
        self.assertEqual([(s["level"], s.get("tag")) for s in hit], [("warn", None)])

    def test_genuine_firms_on_the_sec_list_are_left_out(self):
        with mock_net():
            got = enrich.load_watchlist(*enrich.WATCHLISTS[2])
        self.assertIn("fakecapital8", got["names"])
        self.assertNotIn("fakecapital7", got["names"])   # that entry has the name of the honest firm it imitates
        self.assertIn("sec-warned-7.example", got["domains"])

    def test_a_redesigned_list_is_an_error_not_an_all_clear(self):
        with mock_net({"https://dfpi.ca.gov/": (200, "<p>We moved</p>", {}), "https://www.cftc.gov/": (200, "<table><tr><td>1</td><td>x</td></tr></table>", {})}):
            for name, url in enrich.WATCHLISTS[:2]:
                with self.assertRaises(RuntimeError):
                    enrich.load_watchlist(name, url)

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
        self.assertIn("US medical registry (NPI)", [i["title"] for i in us["items"]])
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
        self.assertEqual([c["name"] for c in enrich.CHECKS if c["status"] != "error"], ["University addresses"])   # that one is a list on this computer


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

    def test_two_people_linking_to_the_same_shop_site_are_not_connected(self):
        e = {"links": [{"domain": "etsy.com", "input": "etsy.com/shop/a", "expanded": True}, {"domain": "patreon.com", "input": "patreon.com/b", "expanded": True}]}
        self.assertEqual(dashboard.build_index({"id": "a"}, [], None, {"rows": []}, e)["domains"], [])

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


class OneUsernameIsOneSource(unittest.TestCase):
    def cross(self, handle, sites, **extra):
        e = {"profiles": [{"platform": s, "handle": handle, "name": "Peter Lind", "place": "Lyon", "country": "FR"} for s in sites], **extra}
        return dashboard.cross_checks({"name": "Mark Webb", "location": "Houston, TX"}, e, None, None, [])

    def test_a_popular_username_accuses_nobody(self):
        out = self.cross("peter", ["Steam", "Bluesky", "Lichess", "Trello", "Minds"])
        self.assertEqual([(c["level"], c["tag"]) for c in out], [("info", "shared-name")])
        self.assertIn("accounts called @peter (Bluesky, Lichess, Minds and 2 more)", out[0]["text"].replace("Accounts", "accounts"))

    def test_an_unusual_one_is_a_caution(self):
        self.assertEqual([(c["level"], c["tag"]) for c in self.cross("peter_rig99", ["Steam", "Bluesky"])], [("warn", "name")])
        self.assertEqual(self.cross("peter_rig99", ["Steam"]), [])

    def test_something_else_has_to_agree(self):
        mail = {"names": [{"source": "Gravatar", "name": "Peter Lind"}], "places": [{"source": "Gravatar", "text": "Lyon", "country": "FR"}]}
        out = self.cross("peter", ["Steam", "Bluesky", "Lichess"], email=mail)
        self.assertEqual([(c["level"], c["tag"]) for c in out], [("bad", "name"), ("bad", "place")])
        self.assertIn("2 separate sources", out[0]["text"])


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


class Blocked(unittest.TestCase):
    """A check that was blocked must never look like a check that found nothing."""
    MAIL = "a@b.com"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.r = self.tmp.name
        for d in ("sherlock", "holehe", "maigret"):
            os.makedirs(os.path.join(self.r, d))

    def put(self, name, text):
        with open(os.path.join(self.r, name), "w") as f:
            f.write(text)

    def sherlock(self, *states):
        self.put("sherlock/bob.csv", "username,name,url_main,url_user,exists,http_status,response_time_s\n"
                 + "".join(f"bob,S{i},https://s{i},https://s{i}/bob,{x},200,1\n" for i, x in enumerate(states)))
        return dashboard.build_accounts(self.r, {"usernames": ["bob"]})

    def holehe(self, *rows, mail=MAIL):
        self.put(f"holehe/holehe_1_{mail}_results.csv", "name,domain,method,frequent_rate_limit,rateLimit,exists,emailrecovery,phoneNumber,others\n"
                 + "".join(f"s{i},s{i}.com,register,False,{lim},{ex},,,\n" for i, (lim, ex) in enumerate(rows)))
        return dashboard.build_email({"email": self.MAIL}, self.r)

    def test_sherlock(self):
        blocked = self.sherlock("Unknown", "WAF", "Unknown", "Illegal")
        self.assertEqual((blocked["reach"], blocked["coverage"]["sherlock"]), ("blocked", {"answered": 0, "total": 3}))
        self.assertEqual(self.sherlock("Available", "Unknown", "Unknown")["reach"], "partial")
        self.assertEqual(self.sherlock("Available", "Available", "WAF")["reach"], "ok")

    def test_holehe(self):
        self.assertEqual(self.holehe(*[(True, False)] * 116, *[(False, False)] * 2)["reach"], "blocked")
        good = self.holehe((False, True), (False, False), (True, False))
        self.assertEqual((good["reach"], len(good["services"])), ("ok", 1))

    def test_results_for_an_earlier_email_are_ignored(self):
        old = self.holehe((False, True), mail="old@b.com")
        self.assertEqual((old["services"], old["probe_ran"]), ([], False))

    def test_maigret_failures_come_from_its_log(self):
        self.put("maigret/report_bob_simple.json", "{}")
        self.put("maigret.log", '[!] Too many errors of type "Unexpected" (79.49%)\n[!] Too many errors of type "Connecting failure" (17.69%). Check\n'
                                "Search by username bob returned 0 accounts.\n")
        self.assertEqual(dashboard.build_accounts(self.r, {"usernames": ["bob"]})["reach"], "blocked")

    def test_socialscan_failures(self):
        row = {"platform": "X", "query": "bob", "available": "False", "valid": "False", "success": "False", "message": "err"}
        self.put("socialscan.json", json.dumps({"bob": [row]}))
        a = dashboard.build_accounts(self.r, {"usernames": ["bob"]})
        self.assertEqual((a["rows"], a["reach"]), ([], "blocked"))

    def test_gaps_are_listed(self):
        gaps = dashboard.unchecked(self.sherlock("WAF", "WAF"), None, {"checks": [{"name": "Reddit @bob", "status": "error"}, {"name": "x", "status": "ok"}]})
        self.assertEqual([g["card"] for g in gaps], ["accounts-card", "evidence-card"])
        self.assertIn("0 of 2", gaps[0]["text"])

    def test_refused_lookups_are_errors_not_empty_answers(self):
        os.makedirs(os.path.join(self.r, "images"))
        refuse = {p: (429, {}, {}) for p in ("https://api.github.com/", "https://www.reddit.com/", "https://www.gravatar.com/", "https://api.stopforumspam.org/")}
        mock_services.install(enrich, {})
        plain = enrich.http
        enrich.http = lambda url, *a, **k: next((v for p, v in refuse.items() if url.startswith(p)), None) or plain(url, *a, **k)
        enrich.profile_checks({"usernames": ["markw_rig99"]}, self.r)
        enrich.email_checks({"email": "x@rigmail-services.com"}, self.r)
        bad = {c["name"].split(" ")[0] for c in enrich.CHECKS if c["status"] == "error"}
        self.assertTrue({"GitHub", "Reddit", "Gravatar", "StopForumSpam"} <= bad, bad)

    def test_dns_trouble_is_not_reported_as_no_mail_servers(self):
        mock_services.install(enrich, {})
        enrich.http = lambda *a, **k: (200, {"Status": 2}, {})
        with self.assertRaises(RuntimeError):
            enrich.dns("example.com", "MX")

    def test_twilio_result_for_an_earlier_number_is_ignored(self):
        self.put("twilio.json", json.dumps({"phone_number": "+14155550132", "caller_name": {"caller_name": "DOE,JOHN"}}))
        out = {"e164": "+12125550100", "flags": []}
        dashboard.apply_twilio(out, {}, self.r)
        self.assertNotIn("twilio", out)


class Network(unittest.TestCase):
    REAL_HTTP = staticmethod(enrich.http)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.saved = enrich._open, enrich.http
        enrich.CACHE, enrich.http, enrich.OFFLINE = self.tmp.name, self.REAL_HTTP, False
        enrich._net.update(answered=False, failed={})
        self.calls = []

    def tearDown(self):
        enrich._open, enrich.http = self.saved
        enrich.OFFLINE = False
        enrich._net.update(answered=False, failed={})

    def world(self, up):
        def fake(req, timeout, follow=True):
            self.calls.append(req.host)
            if req.host not in up:
                raise OSError("refused")
            return b"{}", 200, {}
        enrich._open = fake

    def fetch(self, *hosts):
        for h in hosts:
            try:
                enrich.http(f"https://{h}/")
            except Exception:
                pass

    def test_a_few_blocked_sites_are_not_an_outage(self):
        self.world({"example.com", "good.test"})
        self.fetch("a.test", "b.test", "c.test", "d.test", "e.test")
        self.assertFalse(enrich.OFFLINE)
        self.assertEqual(enrich.http("https://good.test/")[0], 200)

    def test_a_dead_connection_stops_everything(self):
        self.world(set())
        self.fetch("a.test", "b.test", "c.test", "d.test", "e.test", "f.test")
        self.assertTrue(enrich.OFFLINE)
        self.assertNotIn("e.test", self.calls)

    def test_one_dead_host_is_dropped(self):
        self.world({"good.test"})
        self.fetch("good.test", "a.test", "a.test", "a.test", "a.test")
        self.assertEqual(self.calls.count("a.test"), 2)


@unittest.skipUnless(shutil.which("bash") and shutil.which("jq"), "needs bash and jq")
class Delete(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = os.path.join(self.tmp.name, "cases")
        for name in ("one", "two"):
            os.makedirs(os.path.join(self.home, name))
            with open(os.path.join(self.home, name, "case.json"), "w") as f:
                json.dump({"id": name, "title": name, "phone": "+14155550132"}, f)

    def run_it(self, *args):
        return subprocess.run([os.path.join(os.path.dirname(HERE), "catfish-check.sh"), *args], stdin=subprocess.DEVNULL, capture_output=True, text=True,
                              env=dict(os.environ, CATFISH_HOME=self.home, CATFISH_TOOLS=os.path.join(self.tmp.name, "tools")))

    def test_needs_confirmation(self):
        self.assertNotEqual(self.run_it("delete", "one").returncode, 0)
        self.assertTrue(os.path.isdir(os.path.join(self.home, "one")))

    def test_deletes_only_that_case_and_unlinks_it(self):
        self.run_it("compare", "--no-open")
        r = self.run_it("delete", "one", "--yes")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(sorted(os.listdir(self.home)), ["overview.html", "two"])
        with open(os.path.join(self.home, "two", "dashboard.html")) as f:
            self.assertNotIn("../one/", f.read())

    def test_never_leaves_the_cases_folder(self):
        with open(os.path.join(self.tmp.name, "case.json"), "w") as f:
            f.write("{}")
        for name in ("..", ".", "../cases", "/", "nope"):
            self.assertNotEqual(self.run_it("delete", name, "--yes").returncode, 0, name)
        self.assertTrue(os.path.isdir(os.path.join(self.home, "one")))


class Hostile(unittest.TestCase):
    """The data comes from someone who may want the check to fail."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.d = self.tmp.name

    def test_case_text_cannot_break_the_page(self):
        evil = "<!--<script> </script> __CATFISH_TITLE__ \u2028"
        out = os.path.join(self.d, "x.html")
        dashboard.render(dashboard.TEMPLATE, out, {"case": {"title": evil}}, evil)
        with open(out, encoding="utf-8") as f:
            line = next(x for x in f.read().split("\n") if x.startswith("const DATA = "))
        self.assertNotIn("<", line)
        self.assertNotIn("\u2028", line)
        self.assertEqual(json.loads(line[len("const DATA = "):-1])["case"]["title"], evil)

    def test_long_messages_do_not_hang(self):
        t0 = time.time()
        for text in ("a" * 60000, "a." * 30000, "a-" * 30000, "a@" * 30000, "1 " * 30000, "send " * 12000):
            m = [{"at": datetime(2026, 1, 1), "sender": s, "text": text[:chat.MAX_MESSAGE]} for s in ("Mark", "Me")]
            chat.analyse(m, {"chat_them": "Mark"})
        self.assertLess(time.time() - t0, 8)

    def test_one_bad_link_does_not_hide_the_others(self):
        enrich.CACHE = os.path.join(self.d, "cache")
        mock_services.install(enrich)
        out = enrich.link_checks({"links": ["https://[x", "//", " ", "http://xn--pypal-4ve.com", "https://quantum-fx-pro.com"]})
        self.assertIn("Listed on the California DFPI", text_of(out[-1]))
        self.assertIn("look-alike", text_of(out[3]))
        self.assertIn("isn't a complete web address", text_of(out[0]))

    def test_broken_email_headers_are_still_read(self):
        os.makedirs(os.path.join(self.d, "input"))
        with open(os.path.join(self.d, "input", "headers.eml"), "wb") as f:
            f.write(b"From: Mark <mark@a.com>\nReply-To: group: x@b.com, \"\\\n\nbody")
        self.assertIn("mark@a.com", json.dumps(enrich.header_checks({}, self.d)["facts"]))


class Exports(unittest.TestCase):
    def load(self, name, data):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        os.makedirs(os.path.join(tmp.name, "input"))
        path = os.path.join(tmp.name, "input", name)
        if name.endswith(".zip"):
            with zipfile.ZipFile(path, "w") as z:
                z.writestr("_chat.txt", data)
        else:
            with open(path, "wb") as f:
                f.write(data)
        return chat.load_chat(tmp.name)[1]

    def test_formats(self):
        self.assertEqual(len(self.load("chat.zip", "[1/5/26, 9:15:00 PM] Mark: hi\n")), 1)
        self.assertEqual(len(self.load("chat.txt", "1/5/26, 9:15 PM - Mark: hi\n".encode("utf-16"))), 1)
        arabic = self.load("chat.txt", "٥/١/٢٠٢٦، ٩:١٥ م - Mark: hi\n".encode())
        self.assertEqual((arabic[0]["at"].hour, arabic[0]["at"].day), (21, 5))
        meta = {"participants": [], "messages": [{"sender_name": "Jos\u00c3\u00a9", "timestamp_ms": 1767600060000, "content": "b"}, {"sender_name": "Me", "timestamp_ms": 1767600000000, "content": "a"}]}
        self.assertEqual([m["sender"] for m in self.load("chat.json", json.dumps(meta).encode())], ["Me", "José"])
        for junk in (b"\x00" * 500, b"[1,2]", b'{"messages":[null,5]}', b"{", b""):
            self.assertEqual(self.load("chat.json", junk), [])


    def test_ambiguous_dates(self):
        dates = lambda text: [(m["at"].day, m["at"].month) for m in chat.parse_text(text)]
        line = "{}/{}/26, 9:15 PM - Mark: hi\n"
        self.assertEqual(dates("".join(line.format(1, d) for d in (5, 6, 9))), [(5, 1), (6, 1), (9, 1)])      # US order
        self.assertEqual(dates("".join(line.format(d, 5) for d in (1, 2, 3))), [(1, 5), (2, 5), (3, 5)])      # day first


class Demo(unittest.TestCase):
    def test_example_builds_offline_and_leaves_other_folders_alone(self):
        script = os.path.join(os.path.dirname(HERE), "demo.py")
        with tempfile.TemporaryDirectory() as tmp:
            home = os.path.join(tmp, "demo")
            for _ in range(2):   # building it again replaces the old one
                r = subprocess.run([sys.executable, script, home], capture_output=True, text=True)
                self.assertEqual(r.returncode, 0, r.stderr)
            with open(os.path.join(home, "example-mark", "dashboard.html"), encoding="utf-8") as f:
                page = f.read()
            for expected in ("example-james", "Peter Lindqvist", "6 digit code", "not Mark Williams"):
                self.assertIn(expected, page)
            with open(os.path.join(home, "example-sam", "results", "index.json"), encoding="utf-8") as f:
                self.assertEqual(json.load(f)["red"], 0)   # the ordinary person has nothing serious
            mine = os.path.join(tmp, "mine")
            os.makedirs(mine)
            open(os.path.join(mine, "keep.txt"), "w").close()
            self.assertNotEqual(subprocess.run([sys.executable, script, mine], capture_output=True).returncode, 0)
            self.assertEqual(os.listdir(mine), ["keep.txt"])

    def test_one_picture_saved_twice_is_one_match(self):
        h = "0f" * 32
        def case(*files):
            return dashboard.build_index({"id": files[0]}, [{"file": f, "sha256": s, "dhash": h, "dhash_mirror": "f0" * 32, "origin": o} for f, s, o in files], None, {"rows": []})
        got = dashboard.compare_index(case(("found-gravatar-1.jpg", "1", "found"), ("sent.jpg", "2", "provided")), case(("x.jpg", "3", "provided")))
        self.assertEqual([(m["a"], m["b"]) for m in got if m["kind"] == "photo"], [("sent.jpg", "x.jpg")])

    def test_caller_name_is_turned_round(self):
        names = dashboard.collect_names({}, {}, {"twilio": {"caller_name": "LINDQVIST,PETER"}})
        self.assertEqual(names[0]["name"], "Peter Lindqvist")

    def test_pdf_details_survive_a_broken_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "documents"))
            with open(os.path.join(tmp, "case.json"), "w") as f:
                f.write("{}")
            with open(os.path.join(tmp, "documents", "a.pdf"), "w") as f:
                f.write("%PDF-1.4\n1 0 obj << /Creator (Adobe Photoshop 24.1) /Author (Peter Lindqvist) >> endobj\n%%EOF")
            self.assertEqual(enrich.document_checks(tmp)[0]["author"], "Peter Lindqvist")


@unittest.skipUnless(shutil.which("bash"), "needs bash")
class LocalPage(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = os.path.join(self.tmp.name, "cases")
        os.makedirs(os.path.join(self.home, "mark", "images"))
        os.makedirs(os.path.join(self.home, "mark", "input"))
        os.makedirs(os.path.join(self.home, "mark", "sites"))
        for rel, text in (("mark/dashboard.html", "DASH"), ("mark/case.json", '{"title": "Mark </script>"}'), ("mark/input/chat.txt", "PRIVATE"), ("mark/images/a.jpg", "PIC"),
                          ("mark/images/x.html", "<script>"), ("mark/sites/shop.example.png", "SITE"), ("mark/sites/x.html", "<script>"), ("overview.html", "ALL"), ("../outside.jpg", "OUT")):
            with open(os.path.join(self.home, rel), "w") as f:
                f.write(text)
        os.symlink(os.path.join(self.tmp.name, "outside.jpg"), os.path.join(self.home, "mark", "images", "link.jpg"))
        script = os.path.join(self.tmp.name, "fake.sh")
        with open(script, "w") as f:   # says what it was given, and shows the uploaded files
            f.write('#!/bin/bash\nprintf "ARG %s\\n" "$@"\nfor a in "$@"; do [ -d "$a" ] && ls "$a" | sed "s/^/FILE /"; [ -f "$a" ] && sed "s/^/TEXT /" "$a"; done\n'
                    '[[ "$*" == *slow* ]] && sleep 30\n[[ "$*" == *fail* ]] && { echo "error: bad username"; exit 1; }\necho "    /x/cases/mark/dashboard.html"\n')
        os.chmod(script, 0o644)   # a zip download loses the permission to run
        self.proc = subprocess.Popen([sys.executable, os.path.join(os.path.dirname(HERE), "app.py"), self.home, script, "0"], stdout=subprocess.PIPE, text=True)
        self.addCleanup(self.proc.stdout.close)
        self.addCleanup(self.proc.wait)
        self.addCleanup(self.proc.terminate)
        self.url = self.proc.stdout.readline().strip()
        self.port = int(re.search(r":(\d+)/", self.url).group(1))
        status, headers, _ = self.ask("GET", "/" + self.url.split("/", 3)[3], cookie=None)
        self.assertEqual(status, 303)
        self.cookie = headers["Set-Cookie"].split(";")[0]
        self.assertIn("HttpOnly", headers["Set-Cookie"])

    def ask(self, method, path, body=None, cookie="mine", **headers):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        if cookie:
            headers["Cookie"] = self.cookie if cookie == "mine" else cookie
        headers.setdefault("Host", f"localhost:{self.port}")
        c.request(method, path, body, headers)
        r = c.getresponse()
        out = r.status, r.headers, r.read()
        c.close()
        return out

    def post(self, path, body):
        return self.ask("POST", path, body if isinstance(body, bytes) else json.dumps(body), **{"X-Catfish": "1"})

    def finish(self):
        for _ in range(100):
            job = json.loads(self.ask("GET", "/api/job")[2])
            if not job["running"]:
                return job
            time.sleep(0.05)
        self.fail("still running")

    def test_locked_without_the_key(self):
        for path in ("/", "/api/job", "/cases/mark/dashboard.html", "/?key=wrong"):
            self.assertEqual(self.ask("GET", path, cookie=None)[0], 403, path)
            self.assertEqual(self.ask("GET", path, cookie="catfish=wrong")[0], 403, path)
        self.assertEqual(self.ask("GET", "/", Host="evil.example")[0], 403)               # DNS rebinding
        self.assertEqual(self.ask("POST", "/api/run", '{"title": "x"}')[0], 403)          # a form on another site

    def test_only_pages_and_pictures_are_served(self):
        self.assertEqual(self.ask("GET", "/cases/mark/dashboard.html")[2], b"DASH")
        self.assertEqual(self.ask("GET", "/cases/mark/images/a.jpg")[2], b"PIC")
        self.assertEqual(self.ask("GET", "/cases/mark/sites/shop.example.png")[2], b"SITE")
        self.assertEqual(self.ask("GET", "/cases/overview.html")[2], b"ALL")
        for path in ("mark/input/chat.txt", "mark/case.json", "../outside.jpg", "%2e%2e/outside.jpg", "mark/images/..%2f..%2f..%2foutside.jpg", "mark/images/link.jpg",
                     "mark/images/x.html", "mark/sites/x.html", "mark/images", "", "/etc/passwd"):
            self.assertEqual(self.ask("GET", "/cases/" + path)[0], 404, path)
        self.assertNotIn(b"Mark </script>", self.ask("GET", "/")[2])

    def test_a_filled_in_form_becomes_a_check(self):
        batch = "abcdef123456"
        for name in ("../../evil.jpg", "../../evil.jpg", "gone.jpg"):
            self.assertEqual(self.post(f"/api/upload?batch={batch}&kind=images&name={quote(name, safe='')}", b"x")[0], 200)
        form = {"batch": batch, "title": "Mark; rm -rf $(x)", "name": "Mark", "usernames": ["a", "b"], "chat_text": "Mark: hi", "quick": True, "files": {"images": ["evil.jpg", "evil-2.jpg"]}}
        self.assertEqual(self.post("/api/run", form)[0], 200)
        job = self.finish()
        self.assertEqual((job["code"], job["dashboard"]), (0, "mark"))
        out = "\n".join(job["lines"])
        for expected in ("ARG Mark; rm -rf $(x)", "ARG --quick", "ARG --no-open", "FILE evil.jpg", "FILE evil-2.jpg", "TEXT Mark: hi"):
            self.assertIn(expected, out)
        self.assertEqual(out.count("ARG --username"), 2)
        self.assertNotIn("gone.jpg", out)
        self.assertEqual([f for f in os.listdir(self.tmp.name) if "evil" in f], [])

    def test_bad_forms_are_explained(self):
        for form in ({}, {"batch": "abcdef123456"}, {"batch": "abcdef123456", "title": "--case"}, {"batch": "abcdef123456", "title": "x", "name": "--llm"}, {"batch": "../..", "title": "x"},
                     {"batch": "abcdef123456", "title": "x", "name": "y" * 3000}):
            status, _, body = self.post("/api/run", form)
            self.assertEqual(status, 400, form)
            self.assertTrue(json.loads(body)["error"])
        self.assertEqual(self.post("/api/run", b"[1")[0], 400)

    def test_a_failed_check_gives_the_files_back(self):
        batch = "abcdef123456"
        self.post(f"/api/upload?batch={batch}&kind=images&name=a.jpg", b"x")
        form = {"batch": batch, "title": "fail", "files": {"images": ["a.jpg"]}}
        self.post("/api/run", form)
        self.assertEqual(self.finish()["code"], 1)
        self.post("/api/run", dict(form, title="corrected"))
        self.assertIn("FILE a.jpg", self.finish()["lines"])

    def test_a_check_that_fails_at_once_still_gives_the_files_back(self):
        import app
        batches = {"abcdef123456": self.tmp.name}
        me = mock.Mock(app=mock.Mock(job=None, batches=batches, lock=threading.Lock(), batch=lambda b: self.tmp.name), listed=app.Handler.listed)
        with mock.patch.object(app, "Job", lambda script, args, folder, home, give_back: give_back()):
            app.Handler.start(me, {"batch": "abcdef123456", "title": "x"})
        self.assertEqual(batches, {"abcdef123456": self.tmp.name})

    def test_odd_requests_get_an_answer(self):
        batch = "abcdef123456"
        self.assertEqual(self.post(f"/api/upload?batch={batch}&kind=images&name=" + quote("\U0001f600" * 100 + ".jpg"), b"x")[0], 200)
        self.assertEqual(self.post("/api/run", b"[" * 100000)[0], 400)
        self.assertEqual(self.post("/api/run", {"batch": batch, "title": "x", "usernames": 5, "files": {"images": 5}})[0], 200)
        self.finish()
        self.assertEqual(self.ask("GET", "/api/job?from=%C2%B2")[0], 200)
        self.assertEqual(self.ask("GET", "/cases/x%00y")[0], 404)

    def test_two_windows_do_not_lock_each_other_out(self):
        self.assertTrue(self.cookie.startswith(f"catfish-{self.port}="))   # browsers share cookies between ports

    def test_closing_the_terminal_removes_uploaded_files(self):
        self.post("/api/upload?batch=abcdef123456&kind=images&name=a.jpg", b"x")
        mine = os.path.join(tempfile.gettempdir(), f"catfish-upload-{self.proc.pid}-")
        left = lambda: [d for d in os.listdir(tempfile.gettempdir()) if os.path.join(tempfile.gettempdir(), d).startswith(mine)]   # noqa: E731
        self.assertEqual(len(left()), 1)
        self.proc.send_signal(signal.SIGHUP)
        self.proc.wait(timeout=10)
        self.assertEqual(left(), [])

    def test_one_at_a_time_and_stop(self):
        self.assertEqual(self.post("/api/run", {"batch": "abcdef123456", "title": "slow"})[0], 200)
        self.assertEqual(self.post("/api/run", {"batch": "abcdef654321", "title": "x"})[0], 409)
        self.post("/api/stop", {})
        self.assertTrue(self.finish()["stopped"])


class SplittingCosts(unittest.TestCase):
    def money(self, text):
        out, _ = chat.analyse(chat.parse_text("Me: hi\nSam: " + text), {})
        return [s["level"] for s in out["signals"] if s.get("tag") == "money"]

    def test_small_shared_costs_are_not_a_scam(self):
        for text in ("I'll get dinner, you can send me $20 for the tickets", "send me £15 for the pizza", "just send me 12 euros for your half"):
            self.assertEqual(self.money(text), [], text)

    def test_need_pressure_or_real_money_still_counts(self):
        for text in ("please send me $40 for my phone bill", "send me $50 for the bus so I can visit you", "send me $400 for the tickets", "send me $20 for the tickets and wire $900"):
            self.assertEqual(self.money(text), ["bad"], text)
        for text in ("I need you to send $30 for lunch", "send me money for dinner"):
            self.assertEqual(self.money(text), ["warn"], text)


class ProblemReport(unittest.TestCase):
    def test_nothing_private_gets_in(self):
        """Every text field anywhere in the results is replaced with a marker. None may come out."""
        mark = "PRIVATEmarker"
        with tempfile.TemporaryDirectory() as tmp:
            r = os.path.join(tmp, "results")
            os.makedirs(os.path.join(r, "sherlock"))
            rows = [{"tool": "ffmpeg", "status": "ok", "seconds": 1, "detail": mark + ".mp4"}, {"tool": "sherlock", "status": "error", "seconds": 9, "detail": f"1 handle(s), 0 failed, 1 blocked {mark}"},
                    {"tool": mark, "status": mark, "seconds": mark, "detail": mark}, {"tool": "twilio", "status": mark, "seconds": mark, "detail": f"HTTP 401 {mark}"}]
            with open(os.path.join(r, "runlog.jsonl"), "w") as f:
                f.write("\n".join(json.dumps(x) for x in rows) + "\nnot json\n[1]\n")
            with open(os.path.join(r, "sherlock", mark + ".csv"), "w") as f:
                f.write(f"username,name,url_main,url_user,exists,http_status,response_time_s\n{mark},{mark},{mark},{mark},Claimed,200,1\n{mark},{mark},{mark},{mark},Unknown,0,1\n")
            with open(os.path.join(r, "enrich.json"), "w") as f:
                json.dump({"checks": [{"name": "Reddit @" + mark, "status": "error", "detail": f"URLError: timed out for {mark}"}, {"name": mark, "status": mark, "detail": mark},
                                      {"name": "GitHub @" + mark, "status": "error", "detail": f"RuntimeError: {mark} (HTTP 403)"}, {"name": "Domain age " + mark, "status": "ok"}],
                           "profiles": [{"name": mark, "signals": [{"level": "bad", "text": mark}, {"level": mark, "text": mark}]}]}, f)
            with open(os.path.join(r, "chat.json"), "w") as f:
                json.dump({"them": mark, "count": 3, "first": mark, "signals": [{"level": "warn", "text": mark}]}, f)
            text = problem_report.report(tmp)
        self.assertNotIn(mark.lower(), text.lower())
        for expected in ("Reddit: timed out", "GitHub: HTTP 403", "Domain age: ok", "answered 1 of 2", "lookups: 1 serious", "3 messages, with dates", "HTTP 401"):
            self.assertIn(expected, text)

    def test_empty_case(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIn("No run log", problem_report.report(tmp))


class Refusals(unittest.TestCase):
    def test_a_site_that_refuses_is_neither_yes_nor_no(self):
        """Seen live: GitLab said 429 (too many requests) and Sherlock reported an account."""
        for exists, code, want in (("Claimed", "429", "unknown"), ("Available", "403", "unknown"), ("Available", "503", "unknown"), ("Claimed", "404", "unknown"),
                                   ("Claimed", "200", "claimed"), ("Available", "404", "available"), ("Available", "302", "available"), ("Claimed", "", "claimed"), ("Illegal", "", "illegal")):
            self.assertEqual(dashboard.sherlock_state({"exists": exists, "http_status": code}), want, (exists, code))

    def test_rate_limited_sites_do_not_become_accounts(self):
        with tempfile.TemporaryDirectory() as r:
            os.makedirs(os.path.join(r, "sherlock"))
            with open(os.path.join(r, "sherlock", "bob.csv"), "w") as f:
                f.write("username,name,url_main,url_user,exists,http_status,response_time_s\nbob,GitLab,x,https://gitlab.com/bob,Claimed,429,1\nbob,Y,x,https://y.example/bob,Claimed,200,1\n")
            acc = dashboard.build_accounts(r, {"usernames": ["bob"]})
        self.assertEqual([x["site"] for x in acc["rows"]], ["Y"])
        self.assertEqual(acc["coverage"]["sherlock"], {"answered": 1, "total": 2})


class EmailSearch(unittest.TestCase):
    HEAD = "name,domain,method,frequent_rate_limit,rateLimit,exists,emailrecovery,phoneNumber,others\n"

    def results(self, tmp, rows, decoy=None):
        os.makedirs(os.path.join(tmp, "holehe"))
        with open(os.path.join(tmp, "holehe", "holehe_1_a@b.com_results.csv"), "w") as f:
            f.write(self.HEAD + "".join(f"{n},{n}.com,register,False,{limited},{exists},,,\n" for n, limited, exists in rows))
        if decoy is not None:
            with open(os.path.join(tmp, "holehe", "decoy.json"), "w") as f:
                json.dump({"sites": decoy}, f)
        return dashboard.build_email({"email": "a@b.com"}, tmp)

    def test_sites_that_say_yes_to_any_address_are_left_out(self):
        with tempfile.TemporaryDirectory() as tmp:
            e = self.results(tmp, [("spotify", False, True), ("bodybuilding", False, True), ("newsite", False, True)], decoy=["newsite"])
        self.assertEqual([s["name"] for s in e["services"]], ["spotify"])
        self.assertEqual(e["left_out"], ["bodybuilding.com", "newsite.com"])

    def test_a_no_that_never_changes_is_not_an_answer(self):
        with tempfile.TemporaryDirectory() as tmp:
            e = self.results(tmp, [("amazon", False, False), ("docker", False, False), ("spotify", False, False), ("strava", True, False)])
        self.assertEqual(e["coverage"]["holehe"], {"answered": 1, "total": 4})
        with tempfile.TemporaryDirectory() as tmp:   # but their yes is
            self.assertEqual([s["name"] for s in self.results(tmp, [("amazon", False, True)])["services"]], ["amazon"])

    def test_big_platforms_that_say_yes_to_nobody(self):
        def row(platform, query, available):
            return {"platform": platform, "query": query, "success": True, "valid": True, "available": available}
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "socialscan.json"), "w") as f:
                json.dump({"a@b.com": [row("Pinterest", "a@b.com", False), row("Spotify", "a@b.com", False)],
                           "zqxjkvbcd@gmail.com": [row("Pinterest", "zqxjkvbcd@gmail.com", False), row("Spotify", "zqxjkvbcd@gmail.com", True)]}, f)
            self.assertEqual([h["platform"] for h in dashboard.socialscan_hits(tmp)], ["Spotify"])
            self.assertEqual(dashboard.coverage(tmp, "socialscan", "email"), {"answered": 2, "total": 2})


class LiveSurprises(unittest.TestCase):
    """Answers seen from the real services that the made-up ones got wrong."""

    def wallet(self, address, routes):
        with mock_net(routes):
            return enrich.wallet_checks({"wallets": [address]})[0]

    def test_a_full_ethereum_wallet_is_not_called_unused(self):
        w = self.wallet("0x742d35Cc6634C0532925a3b844Bc454e4438f44e", {"https://api.blockchair.com/": (200, {"data": {"x": {"address": {
            "transaction_count": 0, "received_usd": 0, "balance_usd": 1076668380.97, "first_seen_receiving": None}}}}, {})})
        self.assertNotIn("never been used", text_of(w))
        self.assertEqual([f["label"] for f in w["facts"]], ["Balance now"])

    def test_bitcoin_backup_when_blockchair_refuses(self):
        w = self.wallet("1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa", {"https://api.blockchair.com/": (430, {"data": None}, {}), "https://mempool.space/": (200, {
            "chain_stats": {"tx_count": 1186, "funded_txo_sum": 1687951375, "spent_txo_sum": 1687000000}}, {})})
        self.assertIn("1,186", [f["value"] for f in w["facts"]])
        self.assertIn("High turnover", text_of(w))

    def test_tron(self):
        address = "TQn9Y2khEsLJW1ChVWFMSMeRDow5KcbLSE"
        self.assertIn("$1,250.00", [f["value"] for f in self.wallet(address, {})["facts"]])
        self.assertIn("no record", text_of(self.wallet(address, {"https://api.trongrid.io/": (200, {"data": []}, {})})))

    def test_a_missing_picture_does_not_lose_the_profile(self):
        def broken(url, **kw):
            if "telesco" in url:
                raise OSError("blocked")
            return real(url, **kw)
        with tempfile.TemporaryDirectory() as tmp, mock_net():
            real, enrich.http = enrich.http, broken
            got = enrich.profile_checks({"usernames": ["markw_rig99"]}, tmp)
        self.assertIn("Telegram", [p["platform"] for p in got])

    def test_a_domain_that_refuses_email(self):
        with tempfile.TemporaryDirectory() as tmp, mock_net({"https://dns.google/": (200, {"Status": 0, "Answer": [{"data": "0 ."}]}, {})}):
            self.assertIn("can't receive email", text_of(enrich.email_checks({"email": "a@example.com"}, tmp)))

    def test_proton_makes_up_recent_keys_for_missing_addresses(self):
        for days, dated in ((20, False), (450, False), (1500, True)):
            made = int(time.time()) - days * 86400
            with tempfile.TemporaryDirectory() as tmp, mock_net({"https://api.protonmail.ch/": (200, f"info:1:1\npub:abc:22::{made}::\nuid:x@proton.me <x@proton.me>:{made}::\n", {})}):
                out = enrich.email_checks({"email": "x@proton.me"}, tmp)
            self.assertEqual(any(f["label"] == "Proton address created" for f in out["facts"]), dated, days)
            self.assertNotIn("warn", [s["level"] for s in out["signals"] if "Proton" in s["text"]])


class PastedChat(unittest.TestCase):
    TEXT = "Me: hey, how was work?\nMark: Good morning my queen, I love you\nMark: listen\nPS: this is part of the same message\n" \
           "me: ok?\nMark: send me $500 now\nand hurry: please\nMark: write to mark@example.com or https://quantum-fx-pro.com/x"

    def test_reads_names_and_keeps_side_notes_in_the_message(self):
        m = chat.parse_text(self.TEXT)
        self.assertEqual([x["sender"] for x in m], ["Me", "Mark", "Mark", "Me", "Mark", "Mark"])
        self.assertIn("PS: this", m[2]["text"])
        self.assertIn("and hurry", m[4]["text"])

    def test_analysis_without_dates_claims_nothing_about_time(self):
        out, _ = chat.analyse(chat.parse_text(self.TEXT), {"location": "Houston, TX", "their_timezone": "America/Chicago"})
        self.assertEqual((out["them"], out["days"], out["first"]), ("Mark", 0, ""))
        self.assertIn("the first at message 5", text_of(out))
        self.assertNotIn("day", text_of(out).replace("days", ""))
        self.assertNotIn("hours", out)
        self.assertEqual(out["found"]["links"][0]["at"], "")
        dashboard.cross_checks({"location": "Houston, TX"}, {}, out, None, [])
        dashboard.build_timeline({}, {}, out, [])

    def test_other_text_is_not_a_chat(self):
        for text in ("just some notes\nwith no names", "https://a.com\nhttps://b.com", "", "31 Jan 21:04 Mark: hi", "Name: x\nAge: y\nCity: z\nJob: w"):
            self.assertEqual(chat.parse_text(text), [], text)

    def test_never_guesses_between_two_names(self):
        self.assertIsNone(chat.pick_them(chat.parse_text("Sam: hi\nAlex: hello\nSam: ok"), {})[0])
        self.assertEqual(chat.pick_them(chat.parse_text("Mark: hi\nMark: there"), {"chat_them": "mark"})[0], "Mark")


class MorePhrases(unittest.TestCase):
    def hits(self, text):
        return [k for k in chat.BY_KEY if chat.wanted(k, text)]

    def test_requests_that_used_to_be_missed(self):
        for text in ("send me $500 now", "can you lend me $50", "I need you to send €300", "can u help me wit 200",
                     "can you receive money for me", "can you open an account for me", "scan the QR code to pay", "my account has been frozen by the bank",
                     "my cam not working baby", "add my WhatsApp", "i make 5000 daily trading let me guide you"):
            self.assertTrue(self.hits(text), text)
        for text in ("send me the 6 digit code", "what is the verification code they sent you", "tell me the WhatsApp code"):
            self.assertIn("codes", self.hits(text), text)

    def test_everyday_messages(self):
        for text in ("we had an emergency at work but it's fine", "I can't call right now, in a meeting", "my phone camera is bad at night",
                     "my grandma's inheritance paid for college", "buy a gift card for mom's birthday", "the package was held at customs last year",
                     "marry me already, that recipe is amazing", "our secret santa", "pay me $20 for lunch lol", "the door code is on the fridge"):
            self.assertEqual(self.hits(text), [], text)


class MoreNamesAndPlaces(unittest.TestCase):
    def test_shared_surname_is_undecided(self):
        self.assertIsNone(common.names_match("Maria Smith", "Mark Smith"))
        self.assertIs(common.names_match("Mike Williams", "Michael Williams"), True)
        self.assertIs(common.names_match("M Williams", "Mark Williams"), True)
        self.assertIs(common.names_match("Li Wei", "Wei Li"), True)

    def test_ambiguous_places(self):
        for place, want in {"Georgia": "", "Tbilisi, Georgia": "GE", "Atlanta, Georgia": "US", "Toronto, CA": "CA", "London, Ontario": "CA",
                            "Los Angeles, CA": "US", "Houston TX": "US", "Paris, Texas": "US"}.items():
            self.assertEqual(common.country_of(place), want, place)


class OtherAlphabets(unittest.TestCase):
    def test_same_name_in_two_alphabets(self):
        for a, b in (("Иван Петров", "Ivan Petrov"), ("Юлия Соколова", "Julia Sokolova"), ("Елена Кузнецова", "Yelena Kuznetsova"),
                     ("Олександр Шевченко", "Oleksandr Shevchenko"), ("Νίκος Παπαδόπουλος", "Nikos Papadopoulos"), ("Михаил Волков", "Mikhail Volkov")):
            self.assertIs(common.names_match(a, b), True, a)
            self.assertIs(common.names_match(b, a), True, a)

    def test_never_calls_it_a_mismatch(self):
        for a, b in (("Иван Петров", "Mark Williams"), ("Марк", "Ivan Petrov"), ("名前", "Mark Williams"), ("", "Иван Петров")):
            self.assertIsNone(common.names_match(a, b), a)


class PhotoPlaces(unittest.TestCase):
    HOUSTON, LAGOS = (29.76, -95.37), (6.45, 3.39)

    def test_reading_coordinates(self):
        lat, lon = common.parse_gps("40 deg 42' 46.00\" N, 74 deg 0' 21.00\" W")
        self.assertAlmostEqual(lat, 40.7128, 3)
        self.assertAlmostEqual(lon, -74.0058, 3)
        self.assertEqual(common.parse_gps("-33.9, 18.4"), (-33.9, 18.4))
        for bad in ("", None, "0 deg 0' 0.00\" N, 0 deg 0' 0.00\" E", "x, y", "95.0, 10.0", "1,2,3", 5):
            self.assertIsNone(common.parse_gps(bad), bad)

    def test_every_country_has_an_outline_and_capitals_are_inside(self):
        self.assertEqual(set(common.BOXES), set(common.COUNTRY))
        for code, at in {"US": (38.9, -77.0), "GB": (51.5, -0.1), "NG": (9.06, 7.49), "RU": (55.75, 37.6), "AU": (-35.3, 149.1), "PH": (14.6, 121.0),
                         "NZ": (-41.3, 174.8), "CA": (45.4, -75.7), "GH": (5.6, -0.2), "UA": (50.45, 30.5), "BR": (-15.8, -47.9), "ZA": (-33.9, 18.4)}.items():
            self.assertEqual(common.km_outside(at, code), 0, code)
        self.assertEqual(common.km_outside((21.3, -157.8), "US"), 0)     # Honolulu
        self.assertEqual(common.km_outside((66.0, -175.0), "RU"), 0)     # across the date line
        self.assertGreater(common.km_outside(self.LAGOS, "US"), 7000)
        self.assertIsNone(common.km_outside(self.LAGOS, ""))

    def places(self, *points, origin="provided", location="Houston, TX", taken=datetime.now().date().isoformat()):
        images = [{"origin": origin, "gps": p, "taken": taken} for p in points]
        return [(c["level"], c["text"]) for c in dashboard.cross_checks({"location": location}, {}, None, None, images)]

    def test_one_trip_is_not_a_warning(self):
        self.assertEqual([lv for lv, _ in self.places(self.LAGOS)], ["info"])
        self.assertEqual([lv for lv, _ in self.places(self.LAGOS, self.LAGOS, self.HOUSTON)], ["info"])
        self.assertEqual([lv for lv, _ in self.places(self.LAGOS, self.LAGOS)], ["warn"])
        self.assertEqual([lv for lv, _ in self.places(self.LAGOS, self.LAGOS, taken="2015-05-01")], ["info"])   # they may have moved since
        self.assertEqual(self.places(self.HOUSTON), [])
        self.assertEqual(self.places((32.0, -116.6)), [])                           # just over the Mexican border
        self.assertEqual(self.places(self.LAGOS, self.LAGOS, origin="found"), [])
        self.assertEqual(self.places(self.LAGOS, self.LAGOS, location="Springfield"), [])


class Files(unittest.TestCase):
    ROOT = os.path.dirname(HERE)

    def test_linux_line_endings(self):
        with open(os.path.join(self.ROOT, "catfish-check.sh"), "rb") as f:
            self.assertNotIn(b"\r", f.read())
        with open(os.path.join(self.ROOT, ".gitattributes")) as f:
            self.assertIn("eol=lf", f.read())

    def test_python_files_compile_without_warnings(self):
        for name in os.listdir(self.ROOT):
            if name.endswith(".py"):
                with open(os.path.join(self.ROOT, name), encoding="utf-8") as f, warnings.catch_warnings():
                    warnings.simplefilter("error")
                    compile(f.read(), name, "exec")


class Wording(unittest.TestCase):
    def test_countries_read_naturally(self):
        self.assertEqual([common.the_country(c) for c in ("US", "GB", "NG", "")], ["the United States", "the United Kingdom", "Nigeria", ""])
        r = enrich.iban_checks({"ibans": ["GB82WEST12345698765432"], "location": "Houston, TX"})
        self.assertIn("in the United Kingdom, but they say they live in the United States", text_of(r[0]))


class ChatNumbers(unittest.TestCase):
    def setUp(self):
        try:
            import phonenumbers  # noqa: F401
        except ImportError:
            self.skipTest("phonenumbers not installed")

    def chat(self, *values):
        return {"found": {"phones": [{"value": v} for v in values]}}

    def test_only_full_international_numbers_count(self):
        got = dashboard.chat_phones(self.chat("+234 803 123 4567", "0803 123 4567", "+999 1234 56789", "+1 555"))
        self.assertEqual(got, [("+2348031234567", "NG")])
        self.assertEqual(dashboard.chat_phones(None), [])

    def test_a_number_alone_accuses_nobody(self):
        case, enr = {"location": "Houston, TX"}, {"profiles": [{"platform": "GitHub", "handle": "mark_w88", "place": "Lagos", "country": "NG"}]}
        chat_out = self.chat("+234 803 123 4567")
        self.assertEqual(dashboard.cross_checks(case, {}, chat_out, None, []), [])
        out = dashboard.cross_checks(case, enr, chat_out, None, [])
        self.assertEqual([c["level"] for c in out], ["warn"])
        self.assertIn("+2348031234567", out[0]["text"])
        enr["profiles"][0]["handle"] = "jack"   # and it can't vouch for a stranger's page either
        self.assertEqual(dashboard.cross_checks(case, enr, chat_out, None, []), [])


@unittest.skipUnless(shutil.which("bash") and shutil.which("jq"), "needs bash and jq")
class SecondAudit(unittest.TestCase):
    """Bugs found by trying to break it, December 2026."""

    def folder(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for sub in ("images", "results", "input", "documents"):
            os.makedirs(os.path.join(tmp.name, "home", "x", sub))
        return os.path.join(tmp.name, "home", "x")

    def put(self, d, rel, data):
        with open(os.path.join(d, rel), "wb") as f:
            f.write(data if isinstance(data, bytes) else data.encode() if isinstance(data, str) else json.dumps(data).encode())

    def quiet(self, fn, *args):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return fn(*args)

    def lookups(self, d, case, routes=None, offline=False):
        self.put(d, "case.json", dict({"id": "x"}, **case))
        before = enrich.http, enrich.CACHE, enrich.OFFLINE, sys.argv
        try:
            mock_services.install(enrich, routes)
            enrich.CACHE = os.path.join(os.path.dirname(d), ".cache")
            sys.argv = ["", d] + (["--offline"] if offline else [])
            self.quiet(enrich.main)
        finally:
            enrich.http, enrich.CACHE, enrich.OFFLINE, sys.argv = before
        with open(os.path.join(d, "results", "enrich.json"), encoding="utf-8") as f:
            return json.load(f)

    def read_chat(self, name, data, **case):
        d = self.folder()
        self.put(d, "case.json", dict({"id": "x"}, **case))
        self.put(d, "input/" + name, data)
        self.put(d, "results/chat.json", {"them": "OLD", "count": 9})
        argv, sys.argv = sys.argv, ["", d]
        try:
            self.quiet(chat.main)
        finally:
            sys.argv = argv
        with open(os.path.join(d, "results", "chat.json"), encoding="utf-8") as f:
            return json.load(f)

    CASE = {"name": "Mark Williams", "email": "mark@rigmail-services.com", "usernames": ["markw_rig99"], "links": ["https://bit.ly/3xyz"],
            "wallets": ["TQn9Y2khEsLJW1ChVWFMSMeRDow5KcbLSE"], "location": "Houston, TX", "occupation": "doctor"}

    def test_findings_survive_an_offline_run_and_say_so(self):
        d = self.folder()
        first, second = self.lookups(d, self.CASE), self.lookups(d, self.CASE, offline=True)
        for key in ("email", "profiles", "wayback", "wallets"):
            self.assertEqual(first[key], second[key], key)
        self.assertEqual([s["text"] for s in first["links"][0]["signals"]], [s["text"] for s in second["links"][0]["signals"]])
        self.assertTrue(any(c["status"] == "saved" for c in second["checks"]))
        self.assertIn("earlier answer", " ".join(u["text"] for u in dashboard.unchecked({}, {}, second)))

    def test_a_refusal_does_not_erase_a_profile(self):
        d = self.folder()
        self.lookups(d, self.CASE)
        refused = self.lookups(d, self.CASE, {"https://api.github.com/users/": (403, {"message": "rate limit"}, {}), "https://t.me/markw_rig99": (429, "", {})})
        self.assertEqual({p["platform"] for p in refused["profiles"]}, {"GitHub", "Reddit", "Telegram"})

    def test_a_removed_username_takes_its_picture_and_answers_along(self):
        d = self.folder()
        self.lookups(d, self.CASE)
        self.assertTrue(any(f.startswith("found-github") for f in os.listdir(os.path.join(d, "images"))))
        self.put(d, "images/found-github-mine.jpg", b"a photo they added themselves")
        self.lookups(d, {"name": "Mark"}, offline=True)
        self.assertEqual((os.listdir(os.path.join(d, "images")), os.listdir(os.path.join(d, "results", "answers"))), (["found-github-mine.jpg"], []))

    def test_a_robot_check_page_does_not_replace_a_scam_list(self):
        d = self.folder()
        self.lookups(d, {"links": ["quantum-fx-pro.com"]}, {"https://dfpi.ca.gov/": (200, "<html>Just a moment...</html>", {})})
        good = self.lookups(d, {"links": ["quantum-fx-pro.com"]})
        self.assertIn("Listed on the California", text_of(good["links"][0]))

    def test_an_empty_dns_answer_is_not_no_mail_servers(self):
        out = self.lookups(self.folder(), {"email": "a@some-company.co.th"}, {"https://dns.google/": (200, {}, {}), "https://dns.google/resolve?name=some-company.co.th&type=MX": (200, {}, {})})
        self.assertNotIn("can't receive email", text_of(out["email"]))

    def test_everything_typed_in_is_checked_and_limits_are_stated(self):
        d = self.folder()
        self.put(d, "results/chat.json", {"found": {"links": [{"value": f"https://chat{i}.example/", "at": ""} for i in range(20)]}})
        out = self.lookups(d, {"links": [f"https://mine{i}.example/" for i in range(14)]}, offline=True)
        self.assertEqual((len(out["links"]), len(out["limits"])), (14, 1))
        self.assertIn("20 more links", dashboard.unchecked({}, {}, out)[-1]["text"])

    def test_foreign_letters_in_addresses(self):
        for host, level in (("münchen.de", "info"), ("пример.рф", "info"), ("аpple.com", "warn"), ("раураӏ.com", "warn"), ("café.fr", "info")):
            self.assertEqual(enrich.foreign_letters(enrich.host_of("https://" + host))["level"], level, host)

    def test_a_city_abroad_is_not_a_us_state(self):
        for place, code in (("Berlin, DE", "DE"), ("Mumbai, IN", "IN"), ("Casablanca, MA", "MA"), ("Tel Aviv, IL", "IL"), ("Paris, TX", "US"),
                            ("Manchester, NH", "US"), ("Rome, GA", "US"), ("Indianapolis, IN", "US"), ("Boston, MA", "US")):
            self.assertEqual(common.country_of(place), code, place)

    def test_odd_chat_files(self):
        tg = lambda *ms: json.dumps({"messages": [dict({"type": "message", "date": "2026-01-01T10:00:00", "from": "Mark", "text": "hi"}, **m) for m in ms]})   # noqa: E731
        self.assertEqual(self.read_chat("chat.json", tg({}, {"from": "Me"}, {"date": 5}, {"text": [None, 3, {"text": None}]}))["them"], "Mark")
        self.assertEqual(self.read_chat("chat.json", tg({}, {"from": "Me", "date": "2026-01-01T10:00:00+00:00"}))["count"], 2)
        self.assertEqual(self.read_chat("chat.json", tg({"from": "A\ud83d"}, {"from": "Me"}))["them"], "A")
        self.assertIn("error", self.read_chat("chat.json", '{"messages": 5}'))
        self.assertIn("error", self.read_chat("chat.json", json.dumps({"participants": [], "messages": [{"timestamp_ms": 1e30, "sender_name": "A", "content": "x"}]})))

    def test_an_unreadable_zip_replaces_the_old_result_with_a_reason(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("_chat.txt", "[01/02/2026, 10:00:00] Mark: hi\n[01/02/2026, 10:01:00] Me: hi")
        locked, broken = bytearray(buf.getvalue()), bytearray(buf.getvalue())
        locked[locked.find(b"PK\x03\x04") + 6] |= 1
        locked[locked.find(b"PK\x01\x02") + 8] |= 1
        broken[45] ^= 0xff
        self.assertIn("password", self.read_chat("chat.zip", bytes(locked))["error"])
        self.assertIn("damaged", self.read_chat("chat.zip", bytes(broken))["error"])

    def test_the_exact_name_wins(self):
        two = "2026-01-01 10:00 Ann: hi\n2026-01-01 10:01 Joanna: hi\n"
        self.assertEqual(self.read_chat("chat.txt", two, chat_them="Ann")["them"], "Ann")
        self.assertEqual(self.read_chat("chat.txt", two, chat_me="Ann")["them"], "Joanna")
        self.assertEqual(self.read_chat("chat.txt", "2026-01-01 10:00 James: hi\n2026-01-01 10:01 Me: hi\n2026-01-01 10:02 Bob: x", chat_me="me")["them"], "")

    @unittest.skipUnless(dashboard.Image, "needs Pillow")
    def test_photo_copies_follow_the_photo(self):
        d = self.folder()
        self.put(d, "case.json", {"id": "x"})
        pictures = os.path.join(os.path.dirname(HERE), "demo")
        shutil.copy(os.path.join(pictures, "sam_hike.jpg"), os.path.join(d, "images", "a.jpg"))
        self.quiet(dashboard.build_case, d)
        old = dashboard.sha256(os.path.join(d, "images", "flipped", "a.jpg"))
        shutil.copy(os.path.join(pictures, "james_main.jpg"), os.path.join(d, "images", "a.jpg"))
        self.quiet(dashboard.build_case, d)
        self.assertNotEqual(dashboard.sha256(os.path.join(d, "images", "flipped", "a.jpg")), old)
        os.remove(os.path.join(d, "images", "a.jpg"))
        self.quiet(dashboard.build_case, d)
        self.assertEqual([f for _, _, files in os.walk(os.path.join(d, "images")) for f in files], [])

    def test_photo_days(self):
        for stamp, day in (("2019:06:14 18:22:05", "2019-06-14"), ("0000:00:00 00:00:00", ""), ("1970:01:01 00:00:00", ""), ("2026:13:45", ""), ("2999:01:01", ""), (None, "")):
            self.assertEqual(dashboard.photo_day(stamp), day, stamp)

    def test_damaged_result_files_do_not_stop_a_build(self):
        d = self.folder()
        self.put(d, "case.json", {"id": "x", "usernames": ["bob", 5], "email": None, "phone": "+14155552671", "image_urls": None, "name": ["x"]})
        for junk in (b"", b"5", b"[1]", b'"x"', b"null", b'{"results":5}', b'{"sites":5}', b"\xff\xfe\x00", b"[" * 3000):
            for rel in ("enrich.json", "chat.json", "twilio.json", "exif.json", "imgcache.json", "ai_model.json", "socialscan.json", ".last_build.json", "runlog.jsonl"):
                self.put(d, "results/" + rel, junk)
            self.quiet(dashboard.build_case, d)
            self.quiet(problem_report.report, d)

    def test_names_no_page_can_show(self):
        d = self.folder()
        self.put(d, "case.json", {"id": "x"})
        with open(os.path.join(os.fsencode(d), b"images", b"caf\xe9.jpg"), "wb") as f:
            f.write(b"x")
        self.put(d, "results/chat.json", '{"them": "A\\ud83d", "senders": {}, "signals": [], "patterns": [], "scripts": []}')
        self.quiet(dashboard.build_case, d)
        self.assertEqual([f for f in os.listdir(os.path.join(d, "images")) if f.endswith("jpg")], ["caf_.jpg"])

    def test_a_renamed_folder_keeps_working(self):
        d = self.folder()
        self.put(d, "case.json", {"id": "old-name"})
        self.quiet(dashboard.build_case, d)
        with open(os.path.join(d, "dashboard.html"), encoding="utf-8") as f:
            self.assertIn("run --case x", f.read())


class RealAnswers(unittest.TestCase):
    """Things the live registries do that made-up answers didn't show, December 2026."""

    def person(self, first, last, code, city="HOUSTON", other=()):
        return {"number": "1", "basic": {"first_name": first, "last_name": last}, "taxonomies": [{"code": code, "desc": code, "primary": True}],
                "addresses": [{"address_purpose": "LOCATION", "city": city, "state": "TX"}], "other_names": [{"first_name": f, "last_name": n} for f, n in other]}

    def story(self, answers=None, **case):
        with mock_net(answers):
            return {i["title"]: i for i in enrich.story_checks(case)["items"]}

    NPI = "https://npiregistry.cms.hhs.gov/api/"

    def test_a_state_written_out_asks_for_that_state(self):
        asked = []
        with mock_net():
            plain = enrich.http
            enrich.http = lambda url, *a, **k: asked.append(url) or plain(url, *a, **k)
            enrich.story_checks({"name": "José García", "occupation": "Doctor", "location": "Houston, Texas"})
        self.assertIn("state=TX", asked[0])
        self.assertIn("first_name=Jose&last_name=Garcia", asked[0])   # the registry refuses accents

    def test_near_names_are_not_counted_and_the_job_is_compared(self):
        rows = [self.person("MARCUS", "WILLIAMS", "163W00000X"), self.person("MARK", "WILLIAMS", "183500000X"), self.person("MARK", "WILLIAMS", "207L00000X"),
                self.person("MARK", "HILL", "207L00000X", other=[("MARK", "WILLIAMS")])]
        item = lambda job: self.story({self.NPI: (200, {"result_count": 4, "results": rows}, {})}, name="Mark Williams", occupation=job, location="Houston, TX")["US medical registry (NPI)"]   # noqa: E731
        doctor, nurse = item("doctor"), item("registered nurse")
        self.assertIn("3 providers with this name and an address in TX. 2 of them are listed as a doctor", doctor["detail"])
        self.assertIn("207L", doctor["results"][0]["sub"])
        self.assertIn("None of them is listed as a nurse. Many nurses aren't in this registry", nurse["detail"])

    def test_brokers_with_another_name_do_not_hide_a_missing_registration(self):
        api = "https://api.brokercheck.finra.org/"
        hit = lambda first, last, scope: {"_source": {"ind_firstname": first, "ind_lastname": last, "ind_bc_scope": scope, "ind_source_id": "1"}}   # noqa: E731
        ask = lambda total, *hits: self.story({api: (200, {"hits": {"total": total, "hits": list(hits)}}, {})}, name="José García", occupation="stock broker", location="Miami, FL")["US broker / adviser registry (FINRA)"]   # noqa: E731
        self.assertEqual(ask(2, hit("PAUL", "GARCEAU", "Active"))["status"], "not_found")
        found = ask(316, hit("JOSE", "GARCIA", "InActive"), hit("Jose", "Garcia", "Active"))
        self.assertIn("At least 2 people with this name have been registered, 1 of them now", found["detail"])
        self.assertIn("registered now", found["results"][0]["sub"])

    def test_places_with_the_state_written_out(self):
        for place, state in (("Houston, Texas", "TX"), ("Charleston, West Virginia", "WV"), ("Wyoming, Michigan", "MI"), ("Washington, D.C.", "DC"), ("Washington", "US"),
                             ("Seattle, Washington", "WA"), ("Kansas City", "US"), ("New York", "NY"), ("Atlanta, Georgia", "GA"), ("Georgia", ""), ("Paris, France", "")):
            self.assertEqual(common.us_state(place), state, place)

    @unittest.skipUnless(HAS_PHONE, "needs phonenumbers")
    def test_same_state_written_out_is_not_a_mismatch(self):
        for place, seen in (("San Francisco, California", False), ("Houston, Texas", True)):
            case = {"location": place, "phone": "+14155552671"}
            out = dashboard.cross_checks(case, {}, None, dashboard.build_phone(case, "/nope"), [])
            self.assertEqual(any("area code" in x["text"] for x in out), seen, place)

    def test_home_clocks(self):
        for place, zone in (("Houston, Texas", "America/Chicago"), ("London, England", "Europe/London"), ("Lagos, Nigeria", "Africa/Lagos"), ("Vancouver, Canada", "America/Vancouver"),
                            ("Kyiv", "Europe/Kyiv"), ("Canada", ""), ("Russia", ""), ("somewhere", ""), ("", "")):
            self.assertEqual(common.home_zone(place), zone, place)
        for zone in {*common.STATE_ZONES.values(), *common.COUNTRY_ZONES.values(), *(z for _, _, z in common.CITY_ZONES)}:
            self.assertIsNotNone(chat.zone(zone), zone)

    def night_owl(self, phone_zone="", **case):
        """Awake 8am to 11pm in Lagos, exported by someone in Houston."""
        rng, rows = random.Random(3), []
        for day in range(20):
            for hour in rng.sample(range(8, 23), 6):
                rows.append({"at": datetime(2026, 6, 1) + timedelta(days=day, hours=hour - 6, minutes=rng.randrange(60)), "sender": "Mark", "text": "hello"})
        rows.append({"at": datetime(2026, 6, 25), "sender": "Me", "text": "hi"})
        return chat.analyse(sorted(rows, key=lambda m: m["at"]), dict({"my_timezone": "America/Chicago"}, **case), phone_zone)[0]

    def test_a_foreign_number_does_not_vouch_for_their_hours(self):
        out = self.night_owl("Africa/Lagos", location="Houston, TX")
        self.assertIn("warn", levels(out))
        self.assertEqual((out["hours"]["their_zone"], out["hours"]["claimed_offset"]), ("America/Chicago", -5.0))
        only_phone = self.night_owl("Africa/Lagos")
        self.assertIn("fit the time zone of their phone number", text_of(only_phone))
        self.assertNotIn("claimed_offset", only_phone["hours"])
        self.assertIn("fit where they say they live", text_of(self.night_owl(location="Lagos, Nigeria")))

    def test_surnames_in_two_parts(self):
        for name, parts in (("Maria de la Cruz", ("Maria", "de la Cruz")), ("Dr. Ludwig van Beethoven", ("Ludwig", "van Beethoven")), ("Van Morrison", ("Van", "Morrison")),
                            ("Mary Ann Smith", ("Mary", "Smith"))):
            self.assertEqual(common.clean_person_name(name), parts)
        self.assertEqual([common.registry_spelling(n) for n in ("García", "O’Brien", "Иван", "山田")], ["Garcia", "O'Brien", "Ivan", ""])


class Script(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = os.path.join(self.tmp.name, "cases")
        os.makedirs(self.home)
        tools = os.path.join(self.tmp.name, "tools", "venv", "bin")   # looks installed, and uses this Python
        os.makedirs(tools)
        with open(os.path.join(tools, "python"), "w") as f:
            f.write(f'#!/bin/sh\nexec "{sys.executable}" "$@"\n')
        os.chmod(os.path.join(tools, "python"), 0o755)

    def sh(self, *args):
        return subprocess.run([os.path.join(os.path.dirname(HERE), "catfish-check.sh"), *args], stdin=subprocess.DEVNULL, capture_output=True, text=True,
                              env=dict(os.environ, HOME=self.tmp.name, CATFISH_HOME=self.home, CATFISH_TOOLS=os.path.join(self.tmp.name, "tools")))

    def case(self, name):
        with open(os.path.join(self.home, name, "case.json")) as f:
            return json.load(f)

    def test_two_photos_with_the_same_name_are_both_kept(self):
        for d, data in (("a", b"one"), ("b", b"two")):
            os.makedirs(os.path.join(self.tmp.name, d))
            with open(os.path.join(self.tmp.name, d, "IMG_1.jpg"), "wb") as f:
                f.write(data)
        args = ["run", "x", "--images", self.tmp.name + "/a", "--images", self.tmp.name + "/b", "--offline", "--no-open"]
        self.assertIn("added 2", self.sh(*args).stdout)
        self.assertNotIn("added", self.sh(*args).stdout)   # the same files again are not duplicated
        self.assertEqual(len([f for f in os.listdir(os.path.join(self.home, "x", "images")) if f.startswith("IMG")]), 2)

    def test_usernames(self):
        for bad in ("../../evil", "-h", "two words", "a/b"):
            self.assertNotEqual(self.sh("run", "x", "--username", bad, "--offline", "--quick", "--no-open").returncode, 0, bad)
        self.sh("run", "x", "--username", "https://instagram.com/some.one/?x=1", "--link", "typo.com", "--offline", "--quick", "--no-open")
        self.assertEqual(self.case("x")["usernames"], ["some.one"])
        self.sh("run", "x", "--remove", "some.one", "--remove", "typo.com", "--offline", "--quick", "--no-open")
        self.assertEqual((self.case("x")["usernames"], self.case("x")["links"]), ([], []))

    def test_damaged_case_is_reported_and_does_not_stop_the_rest(self):
        self.sh("run", "good", "--offline", "--no-open")
        os.makedirs(os.path.join(self.home, "bad"))
        with open(os.path.join(self.home, "bad", "case.json"), "w") as f:
            f.write("{oops")
        self.assertIn("damaged", self.sh("run", "bad", "--offline", "--no-open").stderr)
        self.assertEqual(self.sh("compare", "--no-open").returncode, 0)
        self.assertIn("damaged", self.sh("list").stdout)

    def test_sherlock_falls_back_to_its_own_site_list(self):
        bin_dir = os.path.join(self.tmp.name, ".local", "bin")
        os.makedirs(bin_dir)
        with open(os.path.join(bin_dir, "sherlock"), "w") as f:
            f.write('#!/bin/bash\n[[ "$*" == *--local* ]] || { echo "ERROR: Problem while attempting to access data file URL"; exit 1; }\n'
                    '[[ "$*" == *--print-all* ]] || exit 1\n'
                    'printf "username,name,url_main,url_user,exists,http_status,response_time_s\\nbob,GitLab,https://gitlab.com/,https://gitlab.com/bob,Claimed,200,1\\nbob,X,https://x.com/,https://x.com/bob,Unknown,0,1\\nbob,Y,https://y.com/,https://y.com/bob,Unknown,0,1\\n" >"$5/bob.csv"\n')
        os.chmod(os.path.join(bin_dir, "sherlock"), 0o755)
        self.sh("run", "x", "--username", "bob", "--offline", "--quick", "--no-open")
        with open(os.path.join(self.home, "x", "dashboard.html"), encoding="utf-8") as f:
            page = f.read()
        self.assertIn("https://gitlab.com/bob", page)
        self.assertIn("only 1 of 3 site checks got an answer", page)

    def test_sites_that_say_yes_to_any_name_are_left_out(self):
        bin_dir = os.path.join(self.tmp.name, ".local", "bin")
        os.makedirs(bin_dir)
        with open(os.path.join(bin_dir, "sherlock"), "w") as f:   # GitLab knows only bob, Apple Developer says yes to everyone
            f.write('#!/bin/bash\nu=$1; echo x >>"$HOME/runs"; { echo "username,name,url_main,url_user,exists,http_status,response_time_s"\n'
                    'echo "$u,Apple Developer,https://a.example/,https://a.example/$u,Claimed,200,1"\n'
                    '[[ $u == bob ]] && s=Claimed || s=Available; echo "$u,GitLab,https://gitlab.com/,https://gitlab.com/$u,$s,200,1"; } >"$5/$u.csv"\n')
        os.chmod(os.path.join(bin_dir, "sherlock"), 0o755)
        for name in ("x", "y"):   # the second case reuses what the first one learned
            self.sh("run", name, "--username", "bob", "--offline", "--quick", "--no-open")
            acc = dashboard.build_accounts(os.path.join(self.home, name, "results"), {"usernames": ["bob"]})
            self.assertEqual([r["site"] for r in acc["rows"]], ["GitLab"], name)
            self.assertEqual([d["site"] for d in acc["doubtful"]], ["Apple Developer"], name)
        with open(os.path.join(self.tmp.name, "runs")) as f:
            self.assertEqual(len(f.readlines()), 3)

    def test_a_blocked_refresh_keeps_the_good_scan(self):
        bin_dir = os.path.join(self.tmp.name, ".local", "bin")
        os.makedirs(bin_dir)
        fakes = {"sherlock": '{ echo "username,name,url_main,url_user,exists,http_status,response_time_s"; for i in 1 2 3; do echo "$1,Site$i,x,https://s$i.example/$1,$([[ -f $HOME/blocked ]] && echo Unknown || { [[ $1 == bob ]] && echo Claimed || echo Available; }),200,1"; done; } >"$5/$1.csv"',
                 "holehe": 'b=False; e=False; [[ $1 == a@b.com ]] && e=True; [[ -f $HOME/blocked ]] && { b=True; e=False; }; printf "name,domain,method,frequent_rate_limit,rateLimit,exists,emailrecovery,phoneNumber,others\\nspotify,spotify.com,r,False,$b,$e,,,\\n" >"holehe_1_$1_results.csv"',
                 "socialscan": 'ok=true; [[ -f $HOME/blocked ]] && ok=false; echo "{\\"a@b.com\\":[{\\"platform\\":\\"GitHub\\",\\"query\\":\\"a@b.com\\",\\"success\\":\\"$ok\\",\\"valid\\":\\"$ok\\",\\"available\\":\\"false\\"}]}" >"${@: -1}"'}
        for name, body in fakes.items():
            with open(os.path.join(bin_dir, name), "w") as f:
                f.write("#!/bin/bash\n" + body + "\n")
            os.chmod(os.path.join(bin_dir, name), 0o755)
        args = ["run", "x", "--username", "bob", "--email", "a@b.com", "--email-probe", "--quick", "--offline", "--no-open"]
        results = os.path.join(self.home, "x", "results")

        def found():
            return (len(dashboard.build_accounts(results, {"usernames": ["bob"]})["rows"]), sorted(s["name"].lower() for s in dashboard.build_email({"email": "a@b.com"}, results)["services"]))
        self.sh(*args)
        self.assertEqual(found(), (3, ["github", "spotify"]))
        open(os.path.join(self.tmp.name, "blocked"), "w").close()
        r = self.sh(*args, "--refresh")
        self.assertEqual(found(), (3, ["github", "spotify"]))
        self.assertEqual(r.stdout.count("the earlier result was kept"), 3)

    def test_the_email_search_also_tests_itself(self):
        bin_dir = os.path.join(self.tmp.name, ".local", "bin")
        os.makedirs(bin_dir)
        with open(os.path.join(bin_dir, "holehe"), "w") as f:   # Spotify knows a@b.com, "newsite" says yes to everyone. Real Holehe also ends with an error
            f.write('#!/bin/bash\ne=$1; echo "$e" >>"$HOME/runs"; [[ $e == a@b.com ]] && s=True || s=False\n'
                    'printf "name,domain,method,frequent_rate_limit,rateLimit,exists,emailrecovery,phoneNumber,others\\nspotify,spotify.com,r,False,False,$s,,,\\nnewsite,newsite.com,r,False,False,True,,,\\n" >"holehe_1_${e}_results.csv"\nexit 1\n')
        os.chmod(os.path.join(bin_dir, "holehe"), 0o755)
        for name in ("x", "y"):
            self.sh("run", name, "--email", "a@b.com", "--email-probe", "--offline", "--no-open")
            e = dashboard.build_email({"email": "a@b.com"}, os.path.join(self.home, name, "results"))
            self.assertEqual(([s["name"] for s in e["services"]], e["left_out"]), (["spotify"], ["newsite.com"]), name)
        with open(os.path.join(self.tmp.name, "runs")) as f:
            self.assertEqual([x.strip()[:6] for x in f], ["a@b.co", "zqxjkv", "a@b.co"])

    def test_a_tool_that_no_longer_starts_is_reported(self):
        bin_dir = os.path.join(self.tmp.name, ".local", "bin")   # first on the script's PATH
        os.makedirs(bin_dir)
        for name, code in (("holehe", 1), ("socialscan", 0)):
            with open(os.path.join(bin_dir, name), "w") as f:
                f.write(f"#!/bin/sh\nexit {code}\n")
            os.chmod(os.path.join(bin_dir, name), 0o755)
        r = self.sh("doctor")
        self.assertIn("holehe is installed but doesn't start", r.stderr)
        self.assertIn("✓ socialscan", r.stdout)

    def test_names_that_cannot_be_folders(self):
        r = self.sh("run", "!!!", "--offline", "--no-open")
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(os.listdir(self.home), [])
        self.assertEqual(self.sh("run", "a" * 300, "--offline", "--no-open").returncode, 0)
        self.assertEqual(self.sh("run", "overview.html", "--offline", "--no-open").returncode, 0)
        self.assertTrue(os.path.isfile(os.path.join(self.home, "overview.html")))

    def test_the_cases_own_chat_file_can_be_given_again(self):
        chat_file = os.path.join(self.tmp.name, "c.txt")
        with open(chat_file, "w") as f:
            f.write("Me: hi\nMark: hello\n")
        self.sh("run", "x", "--chat", chat_file, "--offline", "--no-open")
        kept = os.path.join(self.home, "x", "input", "chat.txt")
        self.sh("run", "x", "--chat", kept, "--offline", "--no-open")
        self.assertTrue(os.path.isfile(kept))

    def test_photos_by_content_and_not_by_ending(self):
        d = os.path.join(self.tmp.name, "p")
        os.makedirs(d)
        for name, data in (("a.jfif", b"\xff\xd8\xff\xe0one"), ("noending", b"\x89PNG\r\n\x1a\ntwo"), ("notes.txt", b"hello")):
            with open(os.path.join(d, name), "wb") as f:
                f.write(data)
        r = self.sh("run", "x", *(a for n in os.listdir(d) for a in ("--images", os.path.join(d, n))), "--offline", "--no-open")
        self.assertIn("not a photo", r.stdout)
        self.assertEqual(sorted(f for f in os.listdir(os.path.join(self.home, "x", "images")) if "." in f), ["a.jpg", "noending.png"])

    @unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
    def test_videos_without_a_length_and_with_the_same_name(self):
        clips = [os.path.join(self.tmp.name, *p) for p in (("raw.h264",), ("1", "clip.mp4"), ("2", "clip.mp4"))]
        for path, colour, secs in zip(clips, ("red", "green", "blue"), (2, 12, 2)):
            os.makedirs(os.path.dirname(path), exist_ok=True)
            subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", f"color={colour}:d={secs}:s=64x64", path], check=True)
        r = self.sh("run", "x", *(a for c in clips for a in ("--video", c)), "--offline", "--no-open")
        self.assertEqual(r.returncode, 0, r.stderr)
        frames = [f for f in os.listdir(os.path.join(self.home, "x", "images")) if "frame" in f]
        self.assertEqual(len({f.rsplit("-frame", 1)[0] for f in frames}), 3)

    def test_profile_links(self):
        fn = "source <(sed -n '/^clean_username()/,/^}/p' \"$0\"); for u in \"$@\"; do echo \"[$(clean_username \"$u\")]\"; done"
        links = {"https://instagram.com/": "", "https://instagram.com/bob/reels/": "bob", "https://reddit.com/user/bob/comments/": "bob", "https://www.linkedin.com/in/bob/details/": "bob",
                 "https://instagram.com/p/Cxyz/": "", "https://www.tiktok.com/@bob/video/123": "bob", "www.snapchat.com/add/bob": "bob", "t.me/bob": "bob", "@bob": "bob",
                 "https://facebook.com/profile.php?id=5": "", "https://www.youtube.com/channel/UCabc": "", "https://open.spotify.com/artist/4Z8W": "", "https://www.linkedin.com/company/acme": "", "https://x.com/i/status/1": "", "a/b": "", "../x": "", "https://x.com/bob#a": "bob"}
        r = subprocess.run(["bash", "-c", fn, os.path.join(os.path.dirname(HERE), "catfish-check.sh"), *links], capture_output=True, text=True)
        self.assertEqual(r.stdout.split(), [f"[{v}]" for v in links.values()])
        self.sh("run", "x", "--username", "bob", "--quick", "--offline", "--no-open")
        self.assertIn("nothing in this case matches", self.sh("run", "x", "--remove", "x", "--quick", "--offline", "--no-open").stdout)   # its name isn't one of the details
        self.sh("run", "x", "--remove", "https://instagram.com/bob/", "--quick", "--offline", "--no-open")
        self.assertEqual(self.case("x")["usernames"], [])

    def test_variants_never_look_like_options(self):
        fn = "source <(sed -n '/^username_variants()/,/^}/p' \"$0\"); username_variants _mark_w99"
        got = subprocess.run(["bash", "-c", fn, os.path.join(os.path.dirname(HERE), "catfish-check.sh")], capture_output=True, text=True).stdout.split()
        self.assertTrue(got)
        self.assertEqual([v for v in got if v[0] in "-."], [])

    def test_a_failed_paid_lookup_keeps_the_last_good_one(self):
        bin_dir = os.path.join(self.tmp.name, ".local", "bin")
        os.makedirs(bin_dir)
        curl = os.path.join(bin_dir, "curl")
        env = {"TWILIO_ACCOUNT_SID": "AC1", "TWILIO_AUTH_TOKEN": 'a"b\\c'}
        before = {k: os.environ.get(k) for k in env}
        os.environ.update(env)
        self.addCleanup(lambda: [os.environ.pop(k) if v is None else os.environ.update({k: v}) for k, v in before.items()])
        for body in ('cat >"$HOME/stdin"; while (($#)); do [[ $1 == -o ]] && o=$2; shift; done; echo \'{"phone_number":"+14155552671"}\' >"$o"; printf 200', "printf 000; exit 28"):
            with open(curl, "w") as f:
                f.write("#!/bin/bash\n" + body + "\n")
            os.chmod(curl, 0o755)
            number = "+14155552671" if "stdin" in body else "+14155552672"
            r = self.sh("run", "x", "--phone", number, "--twilio", "--offline", "--no-open")
        self.assertIn("couldn't be reached", r.stderr)
        self.assertTrue(os.path.isfile(os.path.join(self.home, "x", "results", "twilio.json")))
        with open(os.path.join(self.tmp.name, "stdin")) as f:
            self.assertEqual(f.read().strip(), 'user = "AC1:a\\"b\\\\c"')

    @unittest.skipUnless(shutil.which("flock"), "needs flock")
    def test_a_case_being_checked_is_not_deleted(self):
        self.sh("run", "x", "--offline", "--no-open")
        import fcntl
        with open(os.path.join(self.home, "x", ".lock"), "w") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            self.assertIn("being checked right now", self.sh("delete", "x", "--yes").stderr)
        self.assertEqual(self.sh("delete", "x", "--yes").returncode, 0)

    def test_names_in_other_alphabets(self):
        self.assertEqual(self.sh("run", "Марк", "--offline", "--no-open").returncode, 0)
        self.assertEqual(self.sh("run", "名前", "--offline", "--no-open").returncode, 0)
        self.assertEqual(sorted(self.case(d)["title"] for d in os.listdir(self.home) if d.startswith("case-")), ["Марк", "名前"])


if __name__ == "__main__":
    unittest.main()
