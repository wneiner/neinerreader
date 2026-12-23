"""Tests for what a hard second look found: requests hidden behind excuses, refusals in other languages, the reader's own name, ages that are years of work, chat exports of other phones, passwords with a dot, honest papers and email."""

import email
import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

import aliases  # noqa: E402
import chat  # noqa: E402
import clues  # noqa: E402
import correlate  # noqa: E402
import enrich  # noqa: E402
import tongues  # noqa: E402
from test_checks import mock_net  # noqa: E402

# A line may start with the language it is in.
ASKS = """I had to pay the customs fee myself last week. Now they want more. Please send $900 to my account today my love
I would never ask you to send me money for myself. My daughter is in surgery and I need $1500 from you today
I have to send money to my family every month. Please baby send me $300 for my rent
Honey, my boss put the money in my account but it is frozen. Can you send me $700 until then?
I swear I'll pay you back just lend me 200 dollars
I won't ask again just send me $200 today
I didn't eat so please send me money
I didn't get paid this month so send me $200
I'm not asking for much send me $150
I will never forget it if you send me $500
I don't need a loan, just send me $300
I got a clearance fee to pay before they release me
I paid the customs fee already but they want another clearance fee
I would never ask you to send me money unless it was an emergency
I wouldn't ask you to send me money if it wasn't urgent
send me a picture of the $100 steam card
es|Necesito 500 euros para el billete
es|Me prestas 200 euros
es|Hazme un bizum
es|No me han pagado puedes mandarme 200 euros
pt|Preciso de 500 reais para a passagem
pt|Pode me fazer um pix de 300 reais
fr|J'ai besoin de 500 euros pour le billet
fr|Fais-moi un virement de 300 euros
fr|Je n'ai pas d'argent envoie-moi 200 euros
de|Ich brauche 500 Euro für den Flug
de|Kannst du mir mit 500 Euro helfen
de|Ich habe kein Geld, schick mir 200 Euro
it|Ho bisogno di 500 euro per il volo
it|Fammi un bonifico di 300 euro
it|Non ho mangiato mandami 50 soldi subito per favore, 200 euro
nl|Ik heb 500 euro nodig voor het ticket
nl|Help me met geld alsjeblieft
nl|Ik heb geen geld, stuur me 200 euro
can you pay my phone bill
Can you support me financially?
I hope you had a good coffee this morning my love. Send me $50 on cashapp today
Lovely dinner yesterday. Can you send me $50 on cash app, I will pay you back"""
DOES_NOT_ASK = """I hate it when guys ask me to send money
Please don't feel you need to send money or gifts
I got a scam text asking to buy gift cards today
The transfer fee for Mbappe is crazy
I need $5 coffee every morning haha
Please send me the picture of the $30 shoes
can you send me the link to the 500 dollar laptop
I put money in my savings account
You don't have to send me money
You don't have to just send me money
I don't want you to send me gift cards or wire me money
I paid a delivery fee of $5
I had to pay the customs fee myself last week
es|No quiero que me envies dinero
es|No tienes que mandarme dinero
es|Mi madre me manda dinero todos los meses
pt|Não me mande dinheiro, só quero te conhecer
pt|Minha mãe me manda dinheiro
fr|Tu n'as pas à m'envoyer de l'argent
fr|Ma mère doit m'envoyer de l'argent pour le loyer
fr|Ne m'envoie pas d'argent
fr|Je ne te demanderai jamais de m'envoyer de l'argent
de|Schick mir kein Geld, ich will dich nur kennenlernen
de|Du musst mir kein Geld schicken
it|Non mandarmi soldi, voglio solo conoscerti
it|Non devi mandarmi soldi
nl|Stuur me geen geld, ik wil je gewoon leren kennen
nl|Mijn moeder stuurt me geld
nl|Je hoeft me geen geld te sturen
de|Ich habe hohe Anwaltskosten wegen der Scheidung
fr|Les frais de livraison étaient de 5 euros
it|Le spese doganali per la chitarra erano 20 euro
The dinner was great, can you send me $20 for your half?
Can you pay the taxi, I'll get dinner
My sister asked me to pay her phone bill"""
FRONT_DOOR = """es|Dame el código del portal
es|Dame el código del wifi
fr|Donne-moi le code du portail
de|Gib mir den Code vom WLAN bitte
it|Dammi il codice del cancello
nl|Geef me de code van de wifi
pt|Me passa o código do portão"""
LOGIN_CODE = """es|Mandame el código que te llegó
fr|Envoie-moi le code que tu as reçu
de|Schick mir den Code
it|Dammi il codice che ti è arrivato
nl|Stuur me de code die je kreeg
pt|Me manda o código que você recebeu"""


def counts(kind, line):
    code, _, text = line.rpartition("|")
    return bool(chat.wanted(kind, text, [code] if code else ()))


def read(*theirs, reader="Anna", step=7, **case):
    at, out = datetime(2026, 11, 2, 9), []
    for i, text in enumerate(theirs):
        out += [{"at": at + timedelta(hours=step * i), "sender": reader, "text": "ok"}, {"at": at + timedelta(hours=step * i + 1), "sender": "Mark", "text": text}]
    return chat.analyse(out, {"name": "Mark Webb", "chat_them": "Mark", **case})[0]


def tags(out):
    return sorted({s.get("tag") or "" for s in out["signals"] if s["level"] != "info"})


class Requests(unittest.TestCase):
    def test_every_part_of_a_message_counts(self):
        self.assertEqual([line for line in ASKS.split("\n") if not counts("money", line)], [])

    def test_refusals_and_other_peoples_money(self):
        self.assertEqual([line for line in DOES_NOT_ASK.split("\n") if counts("money", line)], [])

    def test_the_code_of_a_front_door(self):
        self.assertEqual([line for line in FRONT_DOOR.split("\n") if counts("codes", line)], [])
        self.assertEqual([line for line in LOGIN_CODE.split("\n") if not counts("codes", line)], [])

    def test_a_refusal_in_every_language(self):
        self.assertEqual(set(tongues._NOT), set(tongues.WORDS))

    def test_paying_somewhere_else(self):
        level = lambda text: next((x["level"] for x in clues.local_services([(1, {"text": text, "at": None, "sender": "M"})], "US")), "")   # noqa: E731
        for text in ("my agent uses opay so pay him there", "Do you know gcash? you can send the money there", "just gcash it to me", "My bank is GTBank, please make the transfer there", "Baby u can do gcash?"):
            self.assertEqual(level(text), "warn", text)
        for text in ("Can you use GCash in the US?", "I need to load my gcash before my trip", "My cleaner wants me to pay her gcash", "My grandma makes me send her money by gcash", "Someone tried to scam me, asked me to send money to a GCash number 09171234567", "You can use GCash in the Philippines now"):
            self.assertEqual(level(text), "", text)


class Honest(unittest.TestCase):
    def test_the_readers_own_name(self):
        for text in ("Sleep well.\nLove you, Anna", "Thinking of you today. With love Anna", "Good night! Love, Anna", "Lots of love, Anna"):
            for reader in ("Anna", "Anna Schmidt", "Me"):
                self.assertNotIn("name", tags(read(text, reader=reader)), (text, reader))
        self.assertIn("name", tags(read("Good night! Love, Kevin")))
        self.assertEqual([x["name"] for x in aliases.self_names([(0, {"text": "Yours always, David", "at": None})], lambda m: "", ["Anna"])], ["David"])

    def test_years_that_are_no_age(self):
        for texts in (("Ich bin 45 Jahre alt", "Ich bin 20 Jahre verheiratet gewesen"), ("J'ai 48 ans", "J'ai 20 ans d'expérience"), ("Tengo 50 años", "Tengo 25 años trabajando en esta empresa"), ("Tenho 48 anos", "Tenho 20 anos de casado"), ("Ho 45 anni", "Ho 20 anni di esperienza"),
                      ("Ik ben 50 jaar", "Ik ben 25 jaar getrouwd"), ("I'm 45", "If I'm 80, will you still love me?"), ("I'm 45.", "I'm 20 years in this job"), ("I'm 50", "I'm 25 years older than you"), ("I'm 52 years old", "I am 30 years sober")):
            self.assertNotIn("story", tags(read(*texts)), texts)
        self.assertIn("story", tags(read("I'm 45 years old", "I'm 52")))
        self.assertEqual(clues.ages("Tengo 50 años de edad"), [50])

    def test_somebody_elses_weather(self):
        for text in ("My mom in Denver says it's snowing", "My brother told me it's snowing like crazy", "I love when it's snowing", "Remember that movie, it is snowing and she runs"):
            self.assertEqual(read(text)["weather"], [], text)
        self.assertTrue(read("It's snowing here my love")["weather"][0]["here"])

    def test_words_that_mean_something_else(self):
        self.assertNotIn("script", tags(read("sorry Chris won't make it", "Sure! Here's a photo of my reply to the landlord", "Of course! Here is a draft of my poem", *["https://www.google.com/maps/place/Some+Very+Long+Restaurant+Name/@29.7604,-95.3698,17z/data=abcdef"] * 2)))
        self.assertNotIn("story", tags(read("My sister never married", "My ex husband was a mess")))
        self.assertNotIn("hours", tags(read("I work at GM in the plant", "GM laid off people again", "my GM is a pain", "GM trucks are the best", location="Houston, TX")))
        self.assertEqual(clues.other_money([(i, {"text": t, "at": None}) for i, t in enumerate(("see you in rm 204", "the meeting is in rm 12"))], "US"), [])
        self.assertEqual(clues.lands([(0, {"text": t}) for t in ("I love Indian food", "Thanksgiving turkey was great", "Michael Jordan is the best", "Thai massage")]), [])
        self.assertEqual(clues.lands([(0, {"text": t}) for t in ("I was in turkey last year", "my Indian friend")]), ["IN", "TR"])
        for new in ("Gone Fishing", "Proud Father", "RIP Grandpa Joe", "MW Photography", "Webby 🎸"):
            self.assertFalse(aliases.another("Mark Webb", new), new)
        self.assertTrue(aliases.another("Mark Webb", "Kevin Brown"))

    def test_slang_is_english(self):
        out = read("wassup bby gurl", "lmk wen ur free tmrw nite k", "gonna grab sum food rn brb luv", "hbu wyd rn bby xoxo", "omg dats crazy lol fr fr", "aight bet see ya bby gurl luv")
        self.assertNotIn("language", out)

    def test_pasting_and_finishing_a_draft(self):
        long, at = "I have been thinking about you all day long and I want to tell you " * 3, datetime(2026, 11, 2, 9, 0, 1)
        def talk(gaps):   # noqa: E306
            out, now = [], at
            for gap in gaps:
                out += [{"at": now, "sender": "Anna", "text": "hm"}, {"at": now + timedelta(seconds=gap), "sender": "Mark", "text": f"{gap} {long}{now.minute}"}]
                now += timedelta(minutes=17, seconds=3)
            return "script" in tags(chat.analyse(out, {"name": "Mark", "chat_them": "Mark"})[0])
        self.assertTrue(talk([3] * 7))
        self.assertFalse(talk([3] * 3 + [90] * 9))


class Exports(unittest.TestCase):
    def test_every_phone(self):
        want = [("Mark", datetime(2025, 3, 14, 21, 5)), ("Anna", datetime(2025, 3, 14, 21, 6))]
        for one in ("14/03/2025 à 21:{} - {}: Hi", "2025. 03. 14. 21:{} - {}: Hi", "14. 3. 2025 21:{} - {}: Hi", "2025. 3. 14. 오후 9:{}, {} : Hi", "2025/3/14 下午9:{} - {}: Hi", "2025-03-14 21:{} - {}: Hi", "[21:{}, 14/03/2025] {}: Hi", "[9:{} PM, 3/14/2025] {}: Hi",
                    "14.03.25, 21:{} - {}: Hi", "3/14/25, 9:{}\u202fPM - {}: Hi", "[14/03/2025, 21:{}:00] {}: Hi", "14/3/25, 9:{}\u202fp.\u00a0m. - {}: Hi", "14.03.2025 21.{} - {}: Hi"):
            got = chat.parse_text("\n".join(one.format(minute, who) for minute, who in (("05", "Mark"), ("06", "Anna"))))
            self.assertEqual([(m["sender"], m["at"]) for m in got], want, one)
        self.assertEqual([(m["sender"], m["text"]) for m in chat.parse_text("Mark, [14.03.2025 21:05]\nHi there\n\nAnna, [14.03.2025 21:06]\nhello")], [("Mark", "Hi there"), ("Anna", "hello")])

    def test_the_seconds_and_the_apps_own_words(self):
        got = chat.parse_text("[14/03/2025, 21:05:11] Mark: \u200eMessages and calls are end-to-end encrypted. Only people in this chat can read, listen to, or share them.\n[14/03/2025, 21:05:14] Mark: Hi\n[14/03/2025, 21:06:00] Anna: Hello")
        self.assertEqual([(m["text"], m["at"].second) for m in got], [("", 11), ("Hi", 14), ("Hello", 0)])

    def test_typed_up_by_hand(self):
        got = chat.parse_undated("Mark: hi\nMark: how are you\nMe: send me money? no way, I will not send you $500\nPS: x")
        self.assertEqual([m["sender"] for m in got], ["Mark", "Mark", "Me"])

    def test_other_exports(self):
        one = {"name": "Mark Webb", "type": "personal_chat", "messages": [{"type": "message", "date": "2026-03-02T10:00:00", "from": "Mark", "text": "hello"}]}
        other = dict(one, name="Joe", messages=[])
        self.assertEqual(len(chat.parse_telegram({"chats": {"list": [other, one]}}, {"name": "Mark Webb"})), 1)
        got = chat.parse_meta({"participants": ["Anna", "Mark"], "messages": [{"senderName": "Mark", "text": "hi", "timestamp": 1700000000000}, {"sender_name": "Mark", "content": "Liked a message", "timestamp_ms": 1700000001000}]})
        self.assertEqual([m["text"] for m in got], ["hi", ""])


class Secrets(unittest.TestCase):
    def test_passwords(self):
        for text in ("My password is sunny.day22", "password: John.Smith1", "pass: my.dog99", "password is Hunter2.com!", "La password è pippo99", "Mein Passwort lautet Hund99", "Le mot de passe c'est soleil99", "Senha do wifi: casa1234", "il pin è 4821", "mi clave es 4821", "la clave es perro123"):
            self.assertIn("•••", clues.hide(text), text)
        for text in ("The mountain pass is closed.", "Boarding pass is ready", "ski pass 1200 euros", "pin on the map 1200 meters", "csc 101 was a hard class", "reset your password: https://example.com/reset", "the password manager is bitwarden.com", "la clave es paciencia"):
            self.assertEqual(clues.hide(text), text)


class Papers(unittest.TestCase):
    def signals(self, text, name="Mark Webb", own="mark.webb@gmail.com"):
        d = {"facts": [], "signals": []}
        enrich.read_document(d, text, name, own)
        return [s["level"] for s in d["signals"]]

    def test_honest_papers(self):
        self.assertEqual(self.signals("Form W-9\nDepartment of the Treasury\nInternal Revenue Service\nMark Webb, Houston TX\nmark.webb@gmail.com"), ["info"])
        self.assertEqual(self.signals("Mark Webb\nWorld Bank, Washington, intern 2010-2012\nmark.webb@gmail.com"), [])
        for text in ("Harris County Clerk\nMarriage application fee 72 dollars", "Riverside Condos\nVacation processing fee 40 dollars", "Law school\nA diplomatic agent shall enjoy immunity"):
            self.assertEqual(self.signals(text), [], text)

    def test_invented_papers(self):
        self.assertEqual(self.signals("UNITED NATIONS PEACE KEEPING\nLeave request application fee 950 dollars\nun.leave@gmail.com"), ["bad", "bad"])
        self.assertEqual(self.signals("Naciones Unidas\nTasa de liberación del paquete 900 dólares"), ["bad"])

    def test_the_details_of_a_pdf(self):
        self.assertEqual(enrich.pdf_words(b"\xfe\xff\x00K\x00e\x00v\x00i\x00n"), "Kevin")
        self.assertEqual((enrich.pdf_words(rb"Webb \(Mark\)"), enrich.pdf_words(None, b"FEFF004B0065")), ("Webb (Mark)", "Ke"))
        with tempfile.TemporaryDirectory() as folder, mock_net():
            os.makedirs(os.path.join(folder, "documents"))
            for name, words in (("a.pdf", b""), ("b.pdf", b"%PDF-1.4\n6 0 obj<</Creator(Canvas LMS by Instructure)>>endobj\n%%EOF")):
                with open(os.path.join(folder, "documents", name), "wb") as f:
                    f.write(words)
            with open(os.path.join(folder, "case.json"), "w") as f:
                json.dump({"name": "Mark Webb"}, f)
            said = [" ".join(s["text"] for s in d["signals"]) for d in enrich.document_checks(folder)]
        self.assertIn("The file is empty", said[0])
        self.assertNotIn("Canva", said[1])


class Mail(unittest.TestCase):
    def headers(self, raw):
        return enrich._read_headers(email.message_from_string(raw))

    def test_the_providers_own_servers(self):
        for server in ("smtpclient.apple (st43p00im-dlb-asmtp-mailmevip.me.com [17.42.251.41])", "mailout08.t-online.de (mailout08.t-online.de [194.25.134.20])", "smtp.smtpout.orange.fr (smtp-16.smtpout.orange.fr. [80.12.242.16])"):
            self.assertNotIn("origin_ip", self.headers(f"Received: from {server} by mx.google.com\nFrom: K <k@icloud.com>\n\nhi"), server)
        self.assertEqual(self.headers("Received: from c-73-1-2-3.hsd1.tx.comcast.net ([73.1.2.3]) by smtp.x.com\nFrom: K <k@x.com>\n\nhi")["origin_ip"], "73.1.2.3")
        self.assertEqual(self.headers("Received: from [IPv6:2a02:8108:1::5] ([2a02:8108:1::5]) by smtp.x.com\nFrom: K <k@x.com>\n\nhi")["origin_ip"], "2a02:8108:1::5")

    def test_answers_and_signatures(self):
        levels = lambda raw: [s["level"] for s in self.headers(raw + "\n\nhi")["signals"] if s["level"] != "info"]   # noqa: E731
        self.assertEqual(levels("From: M <mark@gmail.com>\nReply-To: M <mark@googlemail.com>"), [])
        self.assertEqual(levels("From: B <hello@bumble.com>\nReply-To: support@team.bumble.com"), [])
        self.assertEqual(levels("From: M <mark@gmail.com>\nReply-To: M <other@gmail.com>"), ["warn"])
        self.assertEqual(levels("From: M <mark@x.com>\nAuthentication-Results: mx.google.com; dkim=fail header.i=@list.org; dkim=pass header.i=@x.com"), [])
        self.assertEqual(levels("From: M <mark@x.com>\nAuthentication-Results: mx.google.com; dkim=fail header.i=@x.com"), ["warn"])

    def test_what_copying_adds(self):
        with tempfile.TemporaryDirectory() as folder, mock_net():
            os.makedirs(os.path.join(folder, "input"))
            for raw, want in (("\ufeff\n\nFrom: Mark Webb <mark@x.com>\nDate: Tue, 3 Mar 2026 12:00:00 -0600\n\nhi", -6), ("   From: Mark Webb <mark@x.com>\n   Date: Tue, 3 Mar 2026 12:00:00 -0600\n\nhi", -6), ("Hello Anna, how are you?", None)):
                with open(os.path.join(folder, "input", "headers.eml"), "w", encoding="utf-8") as f:
                    f.write(raw)
                out = enrich.header_checks({"name": "Mark Webb"}, folder)
                self.assertEqual(out.get("utc_offset"), want, raw)
                self.assertEqual(any("nothing about the email was checked" in s["text"] for s in out["signals"]), want is None)


class Accounts(unittest.TestCase):
    def test_what_a_bio_names(self):
        for bio in ("Greenville, SC | Nurse", "Columbia SC - Nurse and mom", "Snap: no, IG: same, telegram: never", "fan of instagram.com/taylorswift", "IG: taylorswift is life", "photos by instagram.com/joe"):
            self.assertEqual(correlate.mentions({"bio": bio}), {}, bio)
        self.assertEqual(set(correlate.mentions({"bio": "IG: @mark_w | Snap: mark99"})), {("Instagram", "mark_w"), ("Snapchat", "mark99")})
        self.assertNotEqual(correlate.account("https://facebook.com/people/Mark/100012345"), correlate.account("https://facebook.com/people/Anna/200012345"))


if __name__ == "__main__":
    unittest.main()
