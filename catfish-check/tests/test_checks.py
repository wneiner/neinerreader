"""Run with:  python3 -m unittest discover -s tests -v   (from the catfish-check folder)"""

import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

import chat  # noqa: E402
import enrich  # noqa: E402
import mock_services  # noqa: E402

PASSPORT = "P<UTOERIKSSON<<ANNA<MARIA<<<<<<<<<<<<<<<<<<<|L898902C36UTO7408122F1204159ZE184226B<<<<<10"  # ICAO 9303 specimen


def levels(obj):
    return [s["level"] for s in obj["signals"]]


class Offline(unittest.TestCase):
    def test_iban(self):
        out = enrich.iban_checks({"ibans": ["GB82 WEST 1234 5698 7654 32", "DE89370400440532013001", "US12345", "GB82WEST123456987654"]})
        self.assertTrue(out[0]["valid"])
        self.assertEqual(out[0]["country"], "United Kingdom")
        self.assertFalse(out[1]["valid"])
        self.assertIn("bad", levels(out[1]))
        self.assertIn("warn", levels(out[2]))
        self.assertIn("Wrong length", out[3]["signals"][0]["text"])

    def test_mrz_specimen_passes(self):
        out = enrich.mrz_checks({"mrz": PASSPORT, "name": "Anna Eriksson"})
        self.assertTrue(out["valid"])
        self.assertEqual(out["type"], "Passport (TD3)")
        self.assertEqual(out["fields"][0]["value"], "Anna Maria Eriksson")
        self.assertNotIn("bad", levels(out))
        self.assertTrue(any("expired" in s["text"] for s in out["signals"]))

    def test_mrz_tampered_and_wrong_name(self):
        out = enrich.mrz_checks({"mrz": PASSPORT.replace("7408122", "7508122"), "name": "Mark Williams"})
        self.assertFalse(out["valid"])
        self.assertTrue(any("Date of birth" in s["text"] for s in out["signals"]))
        self.assertTrue(any("doesn't match" in s["text"] for s in out["signals"]))

    def test_mrz_wrong_length(self):
        self.assertIn("warn", levels(enrich.mrz_checks({"mrz": "P<UTOERIKSSON"})))

    def test_registrable(self):
        self.assertEqual(enrich.registrable("www.login.quantum-fx-pro.com"), "quantum-fx-pro.com")
        self.assertEqual(enrich.registrable("shop.example.co.uk"), "example.co.uk")

    def test_headers(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "input"))
            with open(os.path.join(d, "input", "headers.eml"), "w") as f:
                f.write("Received: from mx.google.com (mx.google.com [10.0.0.1]) by me; Mon, 2 Nov 2026 10:00:00 -0600\n"
                        "Received: from [192.168.1.5] (unknown [102.89.34.17]) by smtp.rigmail-services.com; Mon, 2 Nov 2026 17:00:00 +0100\n"
                        "Authentication-Results: mx.google.com; spf=fail smtp.mailfrom=other.com; dkim=none\n"
                        "From: Mark Williams <mark@rigmail-services.com>\nReply-To: markw.private@gmail.com\n"
                        "Return-Path: <bounce@other.com>\nDate: Mon, 2 Nov 2026 17:00:00 +0100\nSubject: hi\n\nbody\n")
            out = enrich.header_checks({}, d)
        self.assertEqual(out["origin_ip"], "102.89.34.17")
        self.assertEqual(out["utc_offset"], 1.0)
        text = " ".join(s["text"] for s in out["signals"])
        self.assertIn("different address", text)
        self.assertIn("SPF check failed", text)
        self.assertIn("Envelope sender", text)


class Chat(unittest.TestCase):
    def make(self, fmt):
        # "Mark" is awake 08:00-23:00 in Lagos (UTC+1); the exporter's clock is UTC.
        lines, t = [], datetime(2026, 9, 1, 7, 5)
        for i in range(120):
            t += timedelta(hours=5 if t.hour >= 21 else 1, minutes=7)
            if t.hour < 7:
                t = t.replace(hour=7)
            who = "Mark Williams" if i % 3 else "Wade"
            body = "Good morning my queen, I never felt this way about anyone before in my whole life." if i == 2 else \
                   "My camera is broken on the rig, bad network here." if i == 20 else \
                   "I need you to send $2,000 by gift cards for the customs clearance fee." if i == 40 else "How was your day dear"
            lines.append(fmt(t, who, body))
        return "\n".join(lines)

    def test_whatsapp_ios_and_android(self):
        ios = chat.parse_text(self.make(lambda t, w, b: f"[{t.month}/{t.day}/{t:%y}, {t:%I:%M:%S %p}] {w}: {b}"))
        droid = chat.parse_text(self.make(lambda t, w, b: f"{t.day}/{t.month}/{t.year}, {t:%H:%M} - {w}: {b}"))
        self.assertEqual(len(ios), 120)
        self.assertEqual([m["at"].replace(second=0) for m in ios], [m["at"] for m in droid])
        self.assertEqual(ios[0]["at"].month, 9)

    def test_multiline_and_telegram(self):
        msgs = chat.parse_text("2026-01-05 10:00 A: line one\nline two\n2026-01-05 10:01 B: ok")
        self.assertEqual(msgs[0]["text"], "line one\nline two")
        tg = chat.parse_telegram({"messages": [{"type": "message", "from": "A", "date": "2026-01-05T10:00:00",
                                                "text": ["hi ", {"type": "bold", "text": "there"}]}]})
        self.assertEqual(tg[0]["text"], "hi there")

    def test_analysis(self):
        msgs = chat.parse_text(self.make(lambda t, w, b: f"{t:%Y-%m-%d %H:%M} {w}: {b}"))
        case = {"name": "Mark Williams", "their_timezone": "America/Chicago", "my_timezone": "UTC"}
        out, theirs = chat.analyse(msgs, case, "")
        self.assertEqual(out["them"], "Mark Williams")
        keys = {p["key"] for p in out["patterns"]}
        self.assertTrue({"money", "novideo", "lovebomb", "emergency"} <= keys)
        self.assertIn(out["hours"]["inferred_offset"], (0, 1, 2))
        self.assertEqual(sum(out["hours"]["mine"]), len(theirs))
        self.assertTrue(any("sleep pattern" in s["text"].lower() for s in out["signals"]))
        self.assertTrue(out["scripts"])

    def test_matching_timezone_is_not_flagged(self):
        msgs = chat.parse_text(self.make(lambda t, w, b: f"{t:%Y-%m-%d %H:%M} {w}: {b}"))
        out, _ = chat.analyse(msgs, {"name": "Mark Williams", "their_timezone": "Africa/Lagos", "my_timezone": "UTC"}, "")
        self.assertFalse(any(s["level"] == "warn" and "sleep" in s["text"] for s in out["signals"]))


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
        text = " ".join(s["text"] for s in out["signals"])
        self.assertIn("Gravatar name \"Emeka O.\" doesn't match", text)
        self.assertIn("registered 21 days ago", text)
        self.assertIn("StopForumSpam", text)
        self.assertTrue(out["found_image"].startswith("found-gravatar-"))
        self.assertTrue(os.path.exists(os.path.join(self.dir, "images", out["found_image"])))

    def test_disposable_and_no_mx(self):
        out = enrich.email_checks({"email": "x@mailinator.com"}, self.dir)
        text = " ".join(s["text"] for s in out["signals"])
        self.assertIn("Disposable", text)
        self.assertIn("no mail servers", text)

    def test_profiles(self):
        out = enrich.profile_checks({"usernames": ["markw_rig99"], "name": "Mark Williams"}, self.dir)
        by = {p["platform"]: p for p in out}
        self.assertEqual(set(by), {"GitHub", "Reddit", "Telegram"})
        self.assertIn("warn", levels(by["GitHub"]))
        self.assertTrue(any("Emeka Obi" in s["text"] for s in by["GitHub"]["signals"]))
        self.assertEqual(by["Telegram"]["facts"][0]["value"], "Engr Mark W.")

    def test_links_shortener_watchlist_and_logger(self):
        out = enrich.link_checks({"links": ["https://bit.ly/3xyz", "grabify.link/ABC123"]})
        site, logger = out
        self.assertEqual(site["domain"], "quantum-fx-pro.com")
        text = " ".join(s["text"] for s in site["signals"])
        self.assertIn("Listed on the California DFPI", text)
        self.assertNotIn("CFTC", text)
        self.assertIn("month(s) old", text)
        self.assertIn("IP-logger", logger["signals"][0]["text"])
        self.assertEqual(logger["facts"], [])  # never looked up, never opened

    def test_wallets(self):
        out = enrich.wallet_checks({"wallets": ["bc1qxy2kgdygjrsqtzq2n0yrf2493p83kkfjhx0wlh", "TQn9Y2khEsLJW1ChVWFMSMeRDow5KcbLSE", "nonsense"]})
        self.assertEqual([w["chain"] for w in out], ["Bitcoin", "Tron", ""])
        self.assertTrue(any("collection wallet" in s["text"] for s in out[0]["signals"]))
        self.assertIn("warn", levels(out[2]))

    def test_story(self):
        out = enrich.story_checks({"name": "Mark Williams", "occupation": "Doctor and crypto investment advisor", "location": "Houston, TX"})
        self.assertEqual(set(out["kinds"]), {"medical", "finance"})
        titles = {i["title"]: i for i in out["items"]}
        self.assertEqual(titles["US medical license (NPI Registry)"]["status"], "not_found")
        self.assertEqual(titles["US broker / adviser registration (FINRA)"]["status"], "not_found")

    def test_network_failure_is_recorded_not_raised(self):
        def boom(*a, **k):
            raise OSError("no route")
        enrich.http = boom
        out = enrich.email_checks({"email": "a@b.co"}, self.dir)
        self.assertEqual(out["signals"], [])
        self.assertTrue(all(c["status"] == "error" for c in enrich.CHECKS))


if __name__ == "__main__":
    unittest.main()
