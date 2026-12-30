#!/usr/bin/env python3
"""Faults an audit found: names a phone company makes up, notes behind a phone number, halves of emoji. Run: python3 tests/test_audit.py"""

import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), HERE]

import app  # noqa: E402
import chat  # noqa: E402
import claims  # noqa: E402
import common  # noqa: E402
import dashboard  # noqa: E402
import enrich  # noqa: E402
import scamlist  # noqa: E402
import sources  # noqa: E402


ZONES = {   # where honest people live, and what their clocks show
    "Denver, CO": "America/Denver", "El Paso, TX": "America/Denver", "Boise, ID": "America/Boise", "Pensacola, FL": "America/Chicago", "Knoxville, TN": "America/New_York",
    "Honolulu, HI": "Pacific/Honolulu", "Anchorage, AK": "America/Anchorage", "Phoenix, AZ": "America/Phoenix", "London, UK": "Europe/London", "Madrid, Spain": "Europe/Madrid",
    "Las Palmas, Spain": "Atlantic/Canary", "Lisbon, Portugal": "Europe/Lisbon", "Ponta Delgada, Azores, Portugal": "Atlantic/Azores", "Perth, Australia": "Australia/Perth",
    "Sydney, Australia": "Australia/Sydney", "Adelaide, Australia": "Australia/Adelaide", "Darwin, Australia": "Australia/Darwin", "Brisbane, Australia": "Australia/Brisbane",
    "Vancouver, BC": "America/Vancouver", "Toronto, Canada": "America/Toronto", "St. John's, Newfoundland, Canada": "America/St_Johns", "Halifax, Canada": "America/Halifax",
    "Winnipeg, Canada": "America/Winnipeg", "Manaus, Brazil": "America/Manaus", "Rio de Janeiro, Brazil": "America/Sao_Paulo", "Fernando de Noronha, Brazil": "America/Noronha",
    "Tijuana, Mexico": "America/Tijuana", "Cancun, Mexico": "America/Cancun", "Mexico City": "America/Mexico_City", "Mumbai, India": "Asia/Kolkata",
    "Kathmandu, Nepal": "Asia/Kathmandu", "Tehran, Iran": "Asia/Tehran", "Auckland, New Zealand": "Pacific/Auckland", "Santiago, Chile": "America/Santiago",
    "Punta Arenas, Chile": "America/Punta_Arenas", "Easter Island, Chile": "Pacific/Easter", "Vladivostok, Russia": "Asia/Vladivostok",
    "Kaliningrad, Russia": "Europe/Kaliningrad", "Moscow, Russia": "Europe/Moscow", "Jakarta, Indonesia": "Asia/Jakarta", "Jayapura, Indonesia": "Asia/Jayapura",
    "Almaty, Kazakhstan": "Asia/Almaty", "Paris, France": "Europe/Paris", "Reunion, France": "Indian/Reunion", "Papeete, Tahiti, French Polynesia": "Pacific/Tahiti",
    "Guadeloupe, France": "America/Guadeloupe", "Nuuk, Greenland": "America/Nuuk", "Copenhagen, Denmark": "Europe/Copenhagen", "Quito, Ecuador": "America/Guayaquil",
    "Galapagos, Ecuador": "Pacific/Galapagos", "Buenos Aires, Argentina": "America/Argentina/Buenos_Aires", "Cairo, Egypt": "Africa/Cairo",
    "Casablanca, Morocco": "Africa/Casablanca", "Lagos, Nigeria": "Africa/Lagos", "Kinshasa, Congo": "Africa/Kinshasa", "Seoul, South Korea": "Asia/Seoul",
    "Curacao, Netherlands": "America/Curacao",}
WHERE = {   # what people write, and the country that means ("" is: can't tell)
    "living in Spain, from Colombia": "ES", "Spain (originally from Colombia)": "ES", "Born in Ghana, living in London, UK": "GB", "from Texas but living in Berlin": "DE",
    "Madrid, but born in Peru": "ES", "offshore, Gulf of Mexico": "", "Black Sea": "", "North Sea, Norway": "NO", "London / Lagos": "", "Paris and New York": "",
    "Ontario, CA": "", "Ontario, California": "US", "Ontario, CA 91761": "US", "Ontario, OR": "US", "Ontario, Oregon": "US", "London, Ontario": "CA",
    "Toronto, Ontario, Canada": "CA", "Toronto, CA": "CA", "Ontario": "CA", "British Columbia": "CA", "Alberta, VA": "US", "Trinidad and Tobago": "TT",
    "Bosnia and Herzegovina": "BA", "New Mexico": "US", "Mexico": "MX", "Dallas/Fort Worth, TX": "US", "from Colombia": "CO", "From Spain": "ES", "originally from Peru": "PE",
    "Germany, from work": "DE", "Seattle by the sea, WA": "US", "Texas": "US", "Moved to Italy": "IT", "Netherlands / Holland": "NL", "Kingston, Jamaica": "JM",
    "Staten Island and Brooklyn, NY": "US", "Based in Dubai": "AE", "Los Angeles, CA": "US", "Red Sea, Egypt": "EG", "Chelsea, London, UK": "GB", "Winter Haven, Florida": "US",}


TELEGRAM = """<!DOCTYPE html>
<html><head><title>Exported Data</title></head><body>
<div class="message service" id="message-1"><div class="body details">3 February 2024</div></div>
<div class="message default clearfix" id="message1"><div class="pull_left userpic_wrap"><div class="userpic userpic1"><div class="initials">M</div></div></div>
<div class="body"><div class="pull_right date details" title="03.02.2024 22:58:07 UTC+01:00">22:58</div>
<div class="from_name">
Mark &amp; Co
       </div>
<div class="text">
hi <strong>beautiful</strong><br>see <a href="https://x.com/a">x.com/a</a> or <a href="https://evil.example/pay">here</a>
       </div></div></div>
<div class="message default clearfix joined" id="message2"><div class="body"><div class="pull_right date details" title="03.02.2024 22:59:07 UTC+01:00">22:59</div>
<div class="media_wrap clearfix"><a class="media clearfix pull_left block_link media_voice_message" href="voice_messages/audio_1@03-02-2024_22-59-07.ogg"><div class="fill pull_left"></div><div class="body"><div class="title bold">Voice message</div><div class="status details">00:05</div></div></a></div></div></div>
<div class="message default clearfix" id="message3"><div class="body"><div class="pull_right date details" title="04.02.2024 08:00:00 UTC+01:00">08:00</div>
<div class="from_name">Anna</div><div class="reply_to details">In reply to <a href="#go_to_message1">this message</a></div><div class="text">who is this?</div></div></div>
<div class="message default clearfix" id="message4"><div class="body"><div class="pull_right date details" title="04.02.2024 08:01:00 UTC+01:00">08:01</div>
<div class="from_name">Mark &amp; Co</div><div class="pull_left forwarded userpic_wrap"><div class="userpic"></div></div><div class="forwarded body"><div class="from_name">Agent Lee <span class="date details" title="01.02.2024 10:00:00"> 01.02.2024 10:00:00</span></div><div class="text">pay the fee</div></div></div></div>
</body></html>"""
BACKUP = """<?xml version='1.0' encoding='UTF-8' standalone='yes' ?>
<!--File Created By SMS Backup & Restore-->
<smses count="4"><sms protocol="0" address="+15055550123" date="1707000000000" type="1" subject="null" body="hi &quot;dear&quot; &#55357;&#56832;&#10;line two &amp; more" read="1" contact_name="Mark Webb" />
<sms address="5055550123" date="1707000100000" type="2" body="who is this" contact_name="Mark Webb" />
<sms address="+12125550199" date="1707000200000" type="1" body="your parcel" contact_name="(Unknown)" />
<mms address="+15055550123" date="1707000300000" msg_box="1" contact_name="Mark Webb"><parts><part ct="image/jpeg" text="null" data="AAAA"/><part ct="text/plain" text="look at this"/></parts></mms></smses>"""


class ChatFiles(unittest.TestCase):
    """The same few messages in every way that people get a chat out of an app."""
    TALK = (("Mark", "hi beautiful"), ("Me", "who is this?"), ("Mark", "line one\nline two: with a colon\n12 noon ok"), ("Me", "ok 5/5/2024 works"), ("Mark", "https://x.com/a:b"), ("Mark", "[laughs] fine"))

    def test_every_way_of_writing_the_head(self):
        half = lambda t: f"{t.hour % 12 or 12}:{t:%M} {'PM' if t.hour >= 12 else 'AM'}"   # noqa: E731
        ways = {
            "month first": lambda t, w, x: f"{t:%b} {t.day}, {t.year} {half(t)} - {w}: {x}", "day first": lambda t, w, x: f"{t.day} {t:%B %Y %H:%M} - {w}: {x}",
            "weekday": lambda t, w, x: f"{t:%a, %b} {t.day}, {t.year}, {half(t)} - {w}: {x}", "Telegram": lambda t, w, x: f"{w}, [{t:%b} {t.day}, {t.year} at {half(t)}]:\n{x}",
            "dashes": lambda t, w, x: f"[{t:%d-%b-%y} {half(t)}] {w}: {x}", "columns": lambda t, w, x: f"{t:%Y-%m-%d %H:%M:%S}\t{w}\t{x}", "year first": lambda t, w, x: f"{t:%Y-%m-%d} {half(t)} - {w}: {x}",
            "year first in brackets": lambda t, w, x: f"[{t:%Y-%m-%d} {half(t)}] {w}: {x}", "on its own line": lambda t, w, x: f"{w}  {t.month}/{t.day}/{t.year} {half(t)}\n{x}", "Discord": lambda t, w, x: f"{w} \u2014 {t:%m/%d/%Y} {half(t)}\n{x}",
            "iMessage": lambda t, w, x: f"{t:%b %d, %Y} {t.hour % 12 or 12:2d}:{t:%M:%S %p} (Read by them after 3 seconds)\n{w}\n{x}\n", "Spanish": lambda t, w, x: f"{t.day} de febrero de {t.year}, {t:%H:%M} - {w}: {x}",
            "German": lambda t, w, x: f"{t.day}. Februar {t.year} um {t:%H:%M} - {w}: {x}", "Android": lambda t, w, x: f"{t.month}/{t.day}/{t:%y}, {half(t)} - {w}: {x}"}
        want = [(datetime(2024, 2, 3, 22, 58) + i * timedelta(hours=7, minutes=13), w, x) for i, (w, x) in enumerate(self.TALK)]
        for way, line in ways.items():
            for end in ("\n", "\r\n"):
                got = chat.parse_text(end.join(line(*m).replace("\n", end) for m in want))
                self.assertEqual([(m["at"].replace(second=0), m["sender"], m["text"].strip()) for m in got], want, way)

    def test_a_date_in_a_sentence_starts_no_message(self):
        got = chat.parse_text("Mark: see you\nMark 2/3/2024 10:58 PM\nMe: ok\nFeb 4, 2024 is my birthday: come\nMark: fine")
        self.assertEqual([m["sender"] for m in got], ["Mark", "Me", "Mark"])

    def load(self, text, **case):
        with tempfile.TemporaryDirectory() as t:
            os.mkdir(os.path.join(t, "input"))
            for name, data in (("input/chat.txt", text), ("case.json", json.dumps({"id": "x", **case}))):
                with open(os.path.join(t, name), "w", encoding="utf-8") as f:
                    f.write(data)
            rows = [[(m["sender"], m["text"], m.get("passed"), m.get("voice")) for m in chat.load_chat(t)[1]] for _ in range(2)]
            self.assertEqual(rows[0], rows[1])   # also from the copy that was kept
            with open(os.path.join(t, "input", "chat.txt"), encoding="utf-8") as f:
                self.assertNotIn("your parcel", f.read())
            return rows[0]

    def test_telegram_page(self):
        self.assertEqual(self.load(TELEGRAM), [("Mark & Co", "hi beautiful\nsee x.com/a or here (https://evil.example/pay)", None, None), ("Mark & Co", "", None, "audio_1@03-02-2024_22-59-07.ogg"),
                                               ("Anna", "who is this?", None, None), ("Mark & Co", "pay the fee", "Agent Lee", None)])

    def test_android_backup_only_has_this_person(self):
        want = [("Mark Webb", 'hi "dear" \U0001f600\nline two & more', None, None), ("Me", "who is this", None, None), ("Mark Webb", "look at this", None, None)]
        self.assertEqual(self.load(BACKUP, phone="(505) 555-0123"), want)
        self.assertEqual(self.load(BACKUP, name="Mark Webb"), want)
        with self.assertRaises(chat.SeveralPeople):
            self.load(BACKUP)


class Emails(unittest.TestCase):
    TAIL = "From: Mark Webb <mark@{}>\nTo: anna@example.net\nSubject: hello\nDate: Mon, 2 Nov 2026 17:00:00 +0100\n\nhi\n"
    HOME = "Received: from {0} ({0} [{1}]) by mx.example.net; Mon, 2 Nov 2026 16:00:05 +0000\n"
    SENT = HOME.format("mout.gmx.net", "212.227.17.21") + "Received: from [102.89.34.17] ([102.89.34.17]) by web-mail.gmx.net (via HTTP); Mon, 2 Nov 2026 17:00:00 +0100\n" + TAIL.format("gmx.de")

    def read(self, raw):
        with tempfile.TemporaryDirectory() as t:
            os.mkdir(os.path.join(t, "input"))
            with open(os.path.join(t, "input", "headers.eml"), "wb") as f:
                f.write(raw if isinstance(raw, bytes) else raw.encode())
            return enrich.header_checks({}, t)

    def test_a_mail_companys_server_is_not_where_they_are(self):
        for host, ip, domain in (("w1.tutanota.de", "81.3.6.162", "tuta.io"), ("fr-int-smtpout1.hostinger.io", "148.222.54.10", "webbdrilling.example"), ("mta-10.privateemail.com", "198.54.127.62", "webbdrilling.example"),
                                 ("smtpout1.mo528.mail-out.ovh.net", "46.105.34.251", "webbdrilling.example"), ("omta040.useast.a.cloudfilter.net", "44.202.169.39", "cox.net"), ("libero.it", "213.209.10.11", "libero.it")):
            self.assertNotIn("origin_ip", self.read(self.HOME.format(host, ip) + self.TAIL.format(domain)), host)

    def test_where_they_signed_in_counts(self):
        self.assertEqual(self.read(self.SENT)["origin_ip"], "102.89.34.17")
        own = self.HOME.format("server204.web-hosting.com", "162.213.253.70") + "Received: from [102.89.34.17] (port=51234 helo=DESKTOP) by server204.web-hosting.com with esmtpsa (TLS1.2); Mon, 2 Nov 2026 11:00:00 -0500\n"
        self.assertEqual(self.read(own + self.TAIL.format("webbdrilling.example"))["origin_ip"], "102.89.34.17")

    def test_however_it_was_saved(self):
        """Notepad, a saved web page, an empty line after each line, broken long lines."""
        page = "<html><body><pre>" + self.SENT.replace("<", "&lt;").replace(">", "&gt;") + "</pre></body></html>"
        for raw in (self.SENT.encode("utf-16"), b"\xfe\xff" + self.SENT.encode("utf-16-be"), self.SENT.replace("\n", "\r"), self.SENT.replace("\n", "\r\n"), self.SENT.replace("\n", "\n\n"), self.SENT.replace(": ", ":\u00a0"), page,
                    self.SENT.replace("Subject: hello", "Subject: hello\nworld")):
            out = self.read(raw)
            self.assertEqual((out.get("origin_ip"), out.get("from"), out["name"], out.get("utc_offset")), ("102.89.34.17", "mark@gmx.de", "Mark Webb", 1.0), raw[:40])
        self.assertEqual(self.read(self.SENT.replace("Mark", "M\u00e1rk").encode("cp1252"))["name"], "M\u00e1rk Webb")

    def test_the_name_of_the_sender(self):
        said = lambda sender: self.read("From: " + sender + "\nDate: Mon, 2 Nov 2026 17:00:00 +0100\n\nhi")   # noqa: E731
        self.assertEqual(said("Mark Webb via LinkedIn <x@linkedin.com>")["name"], "Mark Webb")
        self.assertEqual(said("Mark, Webb <m@example.com>")["from"], "m@example.com")
        self.assertIn("written as another address", str(said('"mark@army.example" <qq77@gmail.com>')["signals"]))
        for fine in ('"m.webb@gmail.com" <mwebb@gmail.com>', "\"'mark@example.com' via Team\" <team@googlegroups.com>"):
            self.assertNotIn("written as another address", str(said(fine)["signals"]), fine)


class Papers(unittest.TestCase):
    SCAM = ["UNITED NATIONS", "Fund Release Order", "Pay the clearance fee of 2500 USD to un.office@gmail.com"]

    def read(self, name, data, **case):
        with tempfile.TemporaryDirectory() as t:
            os.mkdir(os.path.join(t, "documents"))
            with open(os.path.join(t, "case.json"), "w") as f:
                json.dump({"id": "x", "name": "Mark Webb", **case}, f)
            with open(os.path.join(t, "documents", name), "wb") as f:
                f.write(data)
            return enrich.document_checks(t)[0]

    def word(self, lines):
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w") as z:
            z.writestr("word/document.xml", "<w:document><w:body>" + "".join(f"<w:p><w:r><w:t>{x[:6]}</w:t></w:r><w:r><w:t>{x[6:]}</w:t></w:r></w:p>" for x in lines) + "</w:body></w:document>")
        return out.getvalue()

    def test_the_words_in_every_kind(self):
        text = "\n".join(self.SCAM)
        for name, data in (("a.docx", self.word(self.SCAM)), ("a.rtf", ("{\\rtf1{\\fonttbl{\\f0 Arial;}}" + " \\par ".join(self.SCAM) + "}").encode()), ("a.txt", text.encode()), ("no ending", self.word(self.SCAM))):
            said = str(self.read(name, data)["signals"])
            self.assertIn("un.office@gmail.com", said, name)
            self.assertIn("fund release order", said, name)
        self.assertEqual([s for s in self.read("cv.docx", self.word(["Mark Webb", "Engineer in Houston"]))["signals"] if s["level"] != "info"], [])

    def test_an_impossible_time_zone_stops_nothing(self):
        for zone in ("+99'99'", "+24'00'", "-15'00'"):
            d = self.read("a.pdf", f"%PDF-1.4 /CreationDate (D:20260101100000{zone}) /ModDate (D:20260301100000+02'00')".encode())
            self.assertEqual((d["created"], [s for s in d["signals"] if "Saved again" in s["text"]]), ("2026-01-01", []), zone)
        self.assertEqual(enrich._doc_time("0001:01:01 00:00:00+05:00"), (None, False))
        self.assertEqual(enrich._doc_time("2026:01:01 10:00:00+05:30"), (datetime(2026, 1, 1, 4, 30), True))

    def test_a_locked_pdf_says_so(self):
        real, enrich.document_text = enrich.document_text, lambda path: (_ for _ in ()).throw(enrich.Locked())
        try:
            d = self.read("a.pdf", b"%PDF-1.7 /Encrypt 5 0 R /Author (\xe3\x5b\xbb\x06\xbe) /Producer (\xcd\xf6\x19)")
        finally:
            enrich.document_text = real
        self.assertEqual([x for x in d["facts"] if x["label"] in ("Author", "PDF producer")], [])
        self.assertIn("locked with a password", d["signals"][0]["text"])

    def lines(self, first, second, name="Mark Webb"):
        return enrich.mrz_checks({"mrz": first + "\n" + second, "name": name})

    def test_real_papers_of_other_kinds_add_up(self):
        digit = enrich.mrz_digit
        number, born, ends = "123456789", "850314", "310101"
        body = number + digit(number) + "USA" + born + digit(born) + "M" + ends + digit(ends)
        for size in (44, 36):   # a visa has no check over everything, and its last characters are free
            out = self.lines("VNUSAWEBB<<MARK".ljust(size, "<"), (body + "B3XYZ12").ljust(size, "<"))
            self.assertEqual((out["type"], out["valid"], out["holder"]), ("Visa", True, "Mark Webb"))
            self.assertFalse(self.lines("VNUSAWEBB<<MARK".ljust(size, "<"), body.replace("850314", "850315").ljust(size, "<"))["valid"])
        french = self.lines("IDFRABERTHIER".ljust(36, "<"), "8806923102858CORINNE<<<<<<<6512068F6", "Corinne Berthier")   # the sample card
        self.assertEqual((french["valid"], french["holder"], [s for s in french["signals"] if s["level"] != "info"]), (True, "Corinne Berthier", []))
        one, two = "ID" + "D<<" + "L01X00T47" + digit("L01X00T47") + "<" * 15, born + digit(born) + "M<<<<<<<D<<" + "<" * 11
        card = self.lines(one + two + digit(one[5:] + two[:7] + two[8:15] + two[18:29]), "WEBB<<MARK".ljust(30, "<"))
        self.assertEqual((card["valid"], [f["label"] for f in card["fields"] if f["label"] == "Expires"]), (True, []))   # no end date

    def test_pictures_that_cannot_be_read_say_so(self):
        with tempfile.TemporaryDirectory() as t:
            os.makedirs(os.path.join(t, "images"))
            os.makedirs(os.path.join(t, "results"))
            with open(os.path.join(t, "images", "a.jpg"), "wb") as f:
                f.write(b"\xff\xd8\xff\xe0 cut off")
            with contextlib.redirect_stderr(io.StringIO()):
                flags = dashboard.build_images(t, {"id": "x"})[0][0]["flags"]
        self.assertEqual(["damaged" in f["text"] for f in flags], [True])

    def test_one_corner_filled_in_is_no_invented_person(self):
        marks = {"composite": True, "c2pa": True, "generators": ["Adobe Firefly"]}
        self.assertEqual(dashboard.ai_signals(marks, None, [], "", None)[1], "warn")
        self.assertEqual(dashboard.ai_signals({**marks, "composite": False}, None, [], "", None)[1], "bad")


class Typed(unittest.TestCase):
    """Phone numbers and usernames the way people type and paste them."""
    NUMBERS = (   # what was typed, the country it is taken for, and the number
        ("505-555-0123", "US", "+15055550123"), ("(505) 555-0123", "US", "+15055550123"), ("5055550123", "US", "+15055550123"), ("1 505 555 0123", "US", "+15055550123"),
        ("+1 (505) 555-0123", "US", "+15055550123"), ("505.555.0123", "US", "+15055550123"), ("tel:+15055550123", "US", "+15055550123"), ("tel:505-555-0123", "US", "+15055550123"),
        ("+1-505-555-0123 (mobile)", "US", "+15055550123"), ("Cell: 505-555-0123", "US", "+15055550123"), ("my number is 505-555-0123", "US", "+15055550123"),
        ("505-555-0123 ext. 4", "US", "+15055550123"), ("505-555-0123 x4", "US", "+15055550123"), ("00 1 505 555 0123", "US", "+15055550123"),
        ("011 1 505 555 0123", "US", "+15055550123"), ("wa.me/15055550123", "US", "+15055550123"), ("https://wa.me/15055550123", "US", "+15055550123"),
        ("https://api.whatsapp.com/send?phone=15055550123", "US", "+15055550123"), ("https://wa.me/15055550123?text=hi", "US", "+15055550123"),
        ("\uff0b\uff11 \uff15\uff10\uff15 \uff15\uff15\uff15 \uff10\uff11\uff12\uff13", "US", "+15055550123"), ("+1 505 555 0123", "US", "+15055550123"),
        ("\u202a+1 505 555 0123\u202c", "US", "+15055550123"), ("505\u2013555\u20130123", "US", "+15055550123"), ("2348031234567", "US", "+2348031234567"),
        ("08031234567", "NG", "+2348031234567"), ("+234 803 123 4567 whatsapp", "US", "+2348031234567"), ("whatsapp +234 803 123 4567", "US", "+2348031234567"),
        ("+234-803-123-4567 or +1 505 555 0123", "US", "+2348031234567"), ("505-555-0123 / 505-555-0199", "US", "+15055550123"), ("+1505555O123", "US", "+15055550123"),
        ("(+1) 505 555 0123", "US", "+15055550123"), ("+ 1 505 555 0123", "US", "+15055550123"), ("0049 151 23456789", "DE", "+4915123456789"),
        ("+49 (0) 151 23456789", "US", "+4915123456789"), ("\u0660\u0665\u0660\u0661\u0662\u0663\u0664\u0665\u0666\u0667", "AE", "+971501234567"),
        ("505 555 0123 (Verizon)", "US", "+15055550123"), ("505-555-0123 - google voice", "US", "+15055550123"), ("1-505-555-0123.", "US", "+15055550123"),
        ("#505-555-0123", "US", "+15055550123"), ("505 5550123;", "US", "+15055550123"), ("+15055550123, +15055550199", "US", "+15055550123"), ("33612345678", "US", "+33612345678"),
        ("5215512345678", "US", "+525512345678"), ("+52 1 55 1234 5678", "US", "+525512345678"), ("+54 9 11 2345-6789", "US", "+5491123456789"),
        ("+39 02 1234 5678", "US", "+390212345678"), ("+225 07 12 34 56 78", "US", "+2250712345678"),)
    HANDLES = (   # what was typed or pasted, and the username in it
        ("@bob", "bob"), (" bob ", "bob"), ("bob.", "bob."), ("@bob,", "bob"), ("https://instagram.com/bob/", "bob"), ("https://www.instagram.com/bob?igsh=abc", "bob"),
        ("instagram.com/bob", "bob"), ("www.instagram.com/bob", "bob"), ("https://www.facebook.com/profile.php?id=100012345678901", ""),
        ("https://www.facebook.com/people/Mark-Webb/100012345678901/", ""), ("https://www.facebook.com/mark.webb.5", "mark.webb.5"),
        ("https://m.facebook.com/mark.webb.5", "mark.webb.5"), ("fb.com/mark.webb.5", "mark.webb.5"), ("https://www.tiktok.com/@bob", "bob"),
        ("https://www.tiktok.com/@bob/video/123", "bob"), ("https://t.me/bob_x", "bob_x"), ("https://t.me/s/bob_x", "bob_x"), ("https://www.youtube.com/@bobtube", "bobtube"),
        ("https://www.youtube.com/channel/UCabc", ""), ("https://twitter.com/bob/status/123", "bob"), ("https://x.com/bob", "bob"), ("https://x.com/i/user/123", ""),
        ("https://www.linkedin.com/in/mark-webb-123/", "mark-webb-123"), ("https://uk.linkedin.com/in/mark-webb-123", "mark-webb-123"), ("https://www.reddit.com/user/bob/", "bob"),
        ("https://www.reddit.com/u/bob", "bob"), ("https://www.snapchat.com/add/bob", "bob"), ("https://www.snapchat.com/@bob", "bob"), ("https://open.spotify.com/user/bob", "bob"),
        ("https://bob.tumblr.com", "bob"), ("https://bob.tumblr.com/", "bob"), ("https://www.tumblr.com/bob", "bob"), ("https://bob.wordpress.com/", "bob"),
        ("https://bob.substack.com", "bob"), ("https://onlyfans.com/bob", "bob"), ("https://linktr.ee/bob", "bob"), ("https://cash.app/$bob", "bob"), ("$bob", "bob"),
        ("https://www.paypal.me/bob", "bob"), ("https://account.venmo.com/u/bob", "bob"), ("https://steamcommunity.com/id/bob", "bob"), ("https://github.com/bob", "bob"),
        ("https://www.pinterest.com/bob/", "bob"), ("https://discord.gg/abc", ""), ("https://chat.whatsapp.com/AbC123", ""), ("https://wa.me/15055550123", ""),
        ("https://t.me/joinchat/abc", ""), ("https://t.me/+abc", ""), ("..", ""), ("$", ""), ("*", ""), ("-rf", ""), ("https://example.com", ""), ("bob: ", ""), ("bob#1234", "bob"),
        ("bob (instagram)", "bob"), ("IG: bob", "bob"), ("instagram: @bob", "bob"), ("@@bob", "bob"), ("Bob Smith", ""), ("bob@gmail.com", ""), ("_bob_", "_bob_"),
        ("https://www.instagram.com/stories/bob/123/", "bob"), ("https://www.threads.net/@bob", "bob"), ("https://bsky.app/profile/bob.bsky.social", "bob.bsky.social"),
        ("https://mastodon.social/@bob", "bob"), ("https://www.threads.com/@bob/post/xyz", "bob"), ("https://vk.com/id12345", "id12345"), ("https://tinder.com/@bob", "bob"),)

    def test_phone_numbers(self):
        for typed, region, number in self.NUMBERS:
            self.assertEqual(dashboard.build_phone({"phone": typed, "region": region}, "/nowhere").get("e164"), number, typed)
        self.assertEqual([len(common.numbers_in(x)) for x in ("5055550123 5055550199", "+1 505 555 0123 x44", "505-555-0123 (after 18:00)", "1-800-FLOWERS")], [2, 1, 1, 0])

    def test_it_says_what_was_done(self):
        said = lambda x: " ".join(f["text"] for f in dashboard.build_phone({"phone": x}, "/nowhere")["flags"])   # noqa: E731
        self.assertIn("More than one number", said("+15055550123, +15055550199"))
        self.assertIn("read as +2348031234567", said("2348031234567"))
        for plain in ("+15055550123", "505-555-0123", "0044 20 7946 0123", "https://wa.me/15055550123"):
            self.assertNotIn("typed", said(plain), plain)

    @unittest.skipUnless(shutil.which("bash"), "needs bash")
    def test_usernames(self):
        with open(os.path.join(os.path.dirname(HERE), "catfish-check.sh"), encoding="utf-8") as f:
            script = f.read()
        part = script[script.index("clean_username() {"):script.index("valid_email() {")]
        run = subprocess.run(["bash", "-c", part + '\nfor x in "$@"; do clean_username "$x"; echo; done', "_", *(a for a, _ in self.HANDLES)], capture_output=True, text=True, timeout=60)
        self.assertEqual(list(zip([a for a, _ in self.HANDLES], run.stdout.split("\n"))), list(self.HANDLES))


class HonestPeople(unittest.TestCase):
    def test_where_they_live_now(self):
        for text, country in WHERE.items():
            self.assertEqual(common.country_of(text), country, text)
        self.assertEqual([common.us_state(x) for x in ("from Texas but living in Berlin", "Ontario, Oregon", "Ontario, CA", "living in Denver, CO")], ["", "OR", "", "CO"])
        self.assertEqual([common.home_zone(x) for x in ("Bonaire, GA", "Curaçao", "Guam, USA", "living in Spain, from Colombia")], ["America/New_York", "America/Curacao", "Pacific/Guam", "Europe/Madrid"])

    def test_their_clocks_never_count_against_them(self):
        """Photos, an email and a page, all with the clock of the place they really live in, in every season."""
        rules, tied = {"independent": dashboard.independent, "rare": dashboard.rare_handle}, ["Linktree @mwebb_unusual88"]
        for place, zone in ZONES.items():
            for back in (3, 95, 190, 300):
                at = datetime.now().replace(microsecond=0) - timedelta(days=back)
                clock = at.replace(tzinfo=ZoneInfo(zone)).utcoffset().total_seconds() / 3600
                case = {"id": "h", "name": "Mark Webb", "location": place, "usernames": ["mwebb_unusual88"]}
                photos = [{"file": f"{i}.jpg", "origin": "provided", "clock": clock, "taken": at.isoformat(), "sha256": str(i)} for i in range(2)]
                e = {"headers": {"date": at.isoformat(), "utc_offset": clock}, "profiles": [{"platform": "Linktree", "handle": "mwebb_unusual88", "zone": zone, "name": "Mark Webb"}]}
                against = [x["text"] for x in dashboard.cross_checks(case, e, None, None, photos, tied) if x["level"] in ("warn", "bad")]
                rows = claims.build(case, e, None, None, None, photos, {"tied": tied}, [], dashboard.collect_names(case, e, None), dashboard.collect_places(case, e, None, None, photos), rules)
                self.assertEqual(against + [r["against"] for r in rows if r["verdict"] in ("warn", "bad")], [], (place, back))

    def test_letters_of_the_north(self):
        self.assertIs(common.names_match("Bjørn Åse", "Bjorn Aase"), True)


class Strangers(unittest.TestCase):
    """What two people who have nothing to do with each other can have in common."""
    def ties(self, case=None, found=None, enrich=None):
        make = lambda: dashboard.build_index({"id": "x", **(case or {})}, [], None, {"rows": []}, enrich or {}, {"found": {k: [{"value": x} for x in v] for k, v in (found or {}).items()}})   # noqa: E731
        return [(m["kind"], m["strength"]) for m in dashboard.compare_index(make(), make())]

    def test_ordinary_things_prove_nothing(self):
        for employer in ("Self-employed", "retired", "US Army", "Shell", "United Nations", "Walmart"):
            self.assertEqual(self.ties({"employer": employer}), [], employer)
        for wallet in ("0x" + "0" * 40, "0xdAC17F958D2ee523a2206206994597C13D831ec7"):
            self.assertEqual(self.ties({"wallets": [wallet]}), [], wallet)
        for address, strength in (("0x" + "ab" * 20, "medium"), ("bc1q" + "x" * 38, "strong")):   # a Bitcoin address at an exchange is one customer's own
            exchange = {"address": address, "signals": [{"level": "info", "text": "This address belongs to Binance, an exchange or payment service."}]}
            self.assertEqual(self.ties(enrich={"wallets": [exchange]}), [("wallet", strength)])

    def test_weak_ones_are_called_weak(self):
        for found in ({"phones": ["+18002255288"]}, {"payees": ["John Smith"]}, {"accounts": ["123456"]}, {"accounts": ["20240101"]}, {"accounts": ["12345678"]}):
            self.assertEqual([s for _, s in self.ties(found=found)], ["medium"], found)

    def test_real_ties_stay_strong(self):
        for found in ({"phones": ["+15055550123"]}, {"payees": ["Gloria Hensley"]}, {"accounts": ["7000100200"]}):
            self.assertEqual([s for _, s in self.ties(found=found)], ["strong"], found)
        self.assertEqual(self.ties({"employer": "Gulf Deepwater Services"}), [("name", "medium")])
        self.assertEqual(self.ties({"wallets": ["0x" + "ab" * 20]}), [("wallet", "strong")])


class CallerName(unittest.TestCase):
    def look(self, caller, name="John Smith", listed="CONSUMER", **more):
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "twilio.json"), "w") as f:
                json.dump({"phone_number": "", "caller_name": {"caller_name": caller, "caller_type": listed, **more}, "line_type_intelligence": {"type": "mobile"}}, f)
            out = {"flags": [], "region": "US", "location": "Los Lunas, NM"}
            dashboard.apply_twilio(out, {"name": name}, tmp)
        return out

    def names(self, caller, **kw):
        return [n["name"] for n in dashboard.collect_names({}, {}, self.look(caller, **kw))]

    def test_what_is_not_a_person_is_no_other_name(self):
        for caller, kind in (("UNKNOWN NAME", "none"), ("PREPAID CALLER", "none"), ("TOLL FREE CALL", "none"), ("WIRELESS CALLER", "none"), ("", "none"), ("SPAM RISK", "spam"), ("SCAM LIKELY", "spam"), ("T-MOBILE USA", "company"),
                             ("GOOGLE VOICE", "company"), ("BANDWIDTH COM", "company"), ("GARCIA AUTO", "company"), ("NEW MEXICO", "place"), ("LOS LUNAS", "place"), ("SANTA ROSA", "place"), ("DALLAS  TX", "place")):
            self.assertEqual(self.look(caller)["twilio"]["caller_kind"], kind, caller)
            self.assertNotIn("name", [f.get("tag") for f in self.look(caller)["flags"]], caller)
            self.assertEqual(self.names(caller), [], caller)

    def test_people_are_still_people(self):
        for caller, name in (("LINDQVIST,PETER", "Peter Lindqvist"), ("CHURCH,MARY", "Mary Church"), ("BANK,TOM", "Tom Bank"), ("CHURCH MARY", "Church Mary")):
            out = self.look(caller)
            self.assertEqual([f["level"] for f in out["flags"] if f.get("tag") == "name"], ["warn"], caller)
            self.assertEqual(self.names(caller), [name])

    def test_without_a_name_to_compare_the_name_is_shown(self):
        text = " ".join(f["text"] for f in self.look("SMITH,JOHN", name="")["flags"])
        self.assertIn('is "SMITH,JOHN"', text)
        self.assertNotIn("isn't a personal name", text)

    def test_a_relative(self):
        out = self.look("SMITH,MARY")
        self.assertIn("a relative who pays", " ".join(f["text"] for f in out["flags"]))
        self.assertNotIn("warn", [f["level"] for f in out["flags"]])

    def test_a_failed_lookup_is_not_an_empty_one(self):
        text = " ".join(f["text"] for f in self.look(None, error_code=60600)["flags"])
        self.assertIn("couldn't be looked up", text)
        self.assertNotIn("No caller name", text)


class Placeholders(unittest.TestCase):
    def test_what_programs_write_for_a_name(self):
        for junk in ("Private Account", "Deleted User", "Instagram User", "Page not found", "MacBook Pro", "PC", "python-docx", "DocuSign", "Google Docs", "Student", "Preferred Customer", "First Name", "Undefined", "iPhone", "Apache POI", "Null"):
            self.assertFalse(common.looks_like_name(junk), junk)
            self.assertIsNone(common.names_match(junk, "John Smith"), junk)

    def test_real_names_stay(self):
        for name in ("Mary Jones", "Christopher Null", "Jennifer Null", "Guest Edgar", "Paige Turner", "Nan Goldin", "Mac Miller", "Page Smith", "Student Mbeki", "Li Na", "Al Pacino", "Bo", "User Friendly Bob"):
            self.assertTrue(common.looks_like_name(name), name)


class PhoneText(unittest.TestCase):
    def test_notes_are_no_digits(self):
        for raw in ("505-555-0123 (cell)", "505-555-0123 cell", "(505) 555-0123 - Home", "505 555 0123, WhatsApp", "0015055550123", "+1 505 555 0123 (work)"):
            self.assertEqual(sources.e164({"phone": raw}), "+15055550123", raw)
            self.assertEqual(dashboard.build_phone({"phone": raw}, "/nowhere").get("e164"), "+15055550123", raw)
        self.assertEqual(scamlist.contact_key("212-736-5000 (office)"), ("tel", "+12127365000"))
        self.assertEqual(common.phone_text("1-800-FLOWERS"), "1-800-FLOWERS")
        self.assertEqual(common.phone_text(None), "")


class Form(unittest.TestCase):
    def test_half_an_emoji(self):
        form = app.whole({"title": "Mark \ud83d", "chat_text": "Mark: hi \ud83d\nMe: 😀", "links": ["a\udc00"], "quick": True})
        self.assertEqual(form, {"title": "Mark ", "chat_text": "Mark: hi \nMe: 😀", "links": ["a"], "quick": True})
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIn("--chat", app.build_args(form, tmp))

    def test_photos_of_the_same_name_at_once(self):
        class Fake:
            def __init__(self, body):
                self.rfile, self.app = io.BytesIO(body), box
            def send(self, status, body=b""):
                return status, body
        with tempfile.TemporaryDirectory() as tmp:
            box = type("Box", (), {"batch": lambda self, b: tmp})()
            with ThreadPoolExecutor(12) as pool:
                got = list(pool.map(lambda i: app.Handler.upload(Fake(bytes([i]) * 50000), {"kind": ["images"], "name": ["image.jpg"], "batch": ["a"]}, 50000), range(1, 13)))
            self.assertEqual([s for s, _ in got], [200] * 12)
            kept = []
            for name in os.listdir(os.path.join(tmp, "images")):
                with open(os.path.join(tmp, "images", name), "rb") as f:
                    kept.append(f.read())
            self.assertEqual(sorted(kept), [bytes([i]) * 50000 for i in range(1, 13)])


if __name__ == "__main__":
    unittest.main()
