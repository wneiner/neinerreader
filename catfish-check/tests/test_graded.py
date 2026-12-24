"""How much a request weighs. Every exception stands next to a line that looks like it and has to count. All lines here were written for these tests."""

import os
import re
import sys
import unittest
from datetime import datetime, timedelta

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import abroad   # noqa: E402
import chat   # noqa: E402
import clues   # noqa: E402
import correlate   # noqa: E402
import signs   # noqa: E402
import stretch   # noqa: E402
import tongues   # noqa: E402

START = datetime(2026, 3, 2, 10, 0)


def read(*theirs, hours=20, **case):
    """The findings on a chat in which they send these messages. A message can be a pair of (minutes after the one before, text)."""
    at, rows = START, [{"at": START - timedelta(minutes=5), "sender": "Me", "text": "hi"}]
    for x in theirs:
        wait, text = x if isinstance(x, tuple) else (hours * 60, x)
        at += timedelta(minutes=wait)
        rows.append({"at": at, "sender": "Sam", "text": text})
    return chat.analyse(rows, {"chat_them": "Sam", **case})[0]


def level(key, *theirs, **more):
    return next((p["level"] for p in read(*theirs, **more)["patterns"] if p["key"] == key), "")


def red(*theirs, **more):
    return [s["text"] for s in read(*theirs, **more)["signals"] if s["level"] == "bad"]


class WhoIsAsked(unittest.TestCase):
    def test_money(self):
        for want, lines in {
            "bad": ["The hospital needs 700 euros from you today", "Send me 400 or everybody sees the film", "Buy a $100 apple card and send me the back", "You have to pay the customs or they keep the box",
                    "The ticket costs 640 dollars, can you help", "Please pay the agent today", "Can you sort me out with 300", "Why not send me $200 then?"],
            "warn": ["Can you lend me 40 dollars", "You can't even send me $30?", "I need 700 dollars more and then I can buy the bike", "Could you get Tom a steam gift card for his birthday and send it to me, 200 dollars"],
        }.items():
            for line in lines:
                self.assertEqual(level("money", line), want, line)

    def test_money_that_nobody_is_asked_for(self):
        for line in ("The roofer needs 900 euros in cash, can you believe it", "You need 700 euros a month to live here", "You have to pay 15 euros at the door", "I'll pay you back when I'm home",
                     "Let's get grandma a gift card", "Send me your IBAN, I'll pay you back my half", "We need $3000 to fix the boiler this winter", "Can you pay half of the hotel?", "transfer fees at this bank are crazy",
                     "Don't you dare send me money for that!", "I'd rather you didn't send me money", "Nobody should send money to a stranger"):
            self.assertEqual([s for s in read(line)["signals"] if s["level"] != "info"], [], line)

    def test_a_mention_is_called_one(self):
        self.assertEqual([(p["level"], p["label"]) for p in read("My son needs 30 dollars for the school trip")["patterns"]], [("info", "Talks about money without asking for it")])

    def test_asked_twice(self):
        self.assertEqual(level("money", "Can you lend me 40 dollars", "Can you send me 30 dollars more"), "bad")
        self.assertEqual(level("money", "I need 700 dollars more for the bike", "I need 90 dollars for the helmet"), "warn")

    def test_a_present_a_job_and_an_old_loan(self):
        for line in ("I bought you a present! Send me your address", "My loan for the car got approved, 5% interest", "Grandpa inherited a gold watch and gave it to me", "I got a grant for my master's, 9,000 a year",
                     "The bank said they will get back my stolen money", "I got 4% returns this year on my pension", "Our recovery truck pulled the van out of the snow", "We could invest in a new sofa together",
                     "Collect the bikes and then send the kids inside", "You keep 40% battery all day, how?", "My dog is sick and the vet wants 300 dollars, I need your advice", "If you love me you'll bring me a coffee",
                     "Can you believe we won 20 dollars in the lottery"):
            self.assertEqual(red(line), [], line)
        for line in ("I inherited 6.5 million dollars and want you to be the beneficiary", "We give loans of up to 90,000 dollars at 2% interest, apply now", "I am a recovery expert, I can get back your stolen bitcoin",
                     "Join my trading platform, guaranteed profit every day"):
            self.assertTrue(red(line), line)

    def test_the_subjects_of_a_letter(self):
        letter = "Your compensation payment was approved. Our delivery officer brings the ATM card, so send your full name and address to claim it"
        self.assertTrue(chat.wanted("fortune", letter) and red(letter))
        for text in ("The lawyer says my aunt was the beneficiary, so the bank has to pay her and I drive her there on Monday, will you come", "I had to claim my luggage twice, and then the prize was a coffee from the airline, can you imagine"):
            self.assertIsNone(chat.like_a_letter(text), text)

    def test_said_in_pieces(self):
        """"Take your card", "300 is enough": the thing and the price in two messages. A day later it is no longer one request."""
        pieces = ("Can you send me", (1, "300 for the hospital"))
        self.assertEqual(level("money", *pieces), "bad")
        self.assertEqual(level("money", pieces[0], (600, "300 people came to the party")), "")
        self.assertEqual(read("I have your video", (2, "send 900"), (1, "or everybody gets it"))["patterns"][0]["level"], "bad")


class Threats(unittest.TestCase):
    def test_a_nice_word_does_not_hide_one(self):
        for line in ("Happy birthday! Pay me or your husband gets the video", "You are so cute, pay 600 or I send your nudes to your boss", "This is no film, I will send your nudes to your wife if you don't pay",
                     "Remember the trip? I will send your pictures to your family if you don't pay me $900", "Everyone sees it on your wedding day. Pay or I post it", "I have your nudes and all your followers"):
            self.assertEqual(level("threat", line), "bad", line)

    def test_what_is_none(self):
        for line in ("In the film he says I will send your pictures to your wife if you don't pay", "I will share your number with Tom unless you object", "Your pictures will be everywhere in my flat", "Otherwise I'll send your boss flowers",
                     "I'll show your picture to my mum, she'll love you", "Or I'll post it on Instagram tomorrow", "Scammers write I will expose you", "Pay me or else haha"):
            self.assertIn(level("threat", line), ("", "info"), line)

    def test_the_demand_comes_later(self):
        alone, demand = "I will share your pictures with your husband", "Send 500 bitcoin or gift cards"
        self.assertEqual(level("threat", alone), "")
        self.assertEqual(level("threat", alone, (3, "answer"), (2, demand)), "bad")


class Codes(unittest.TestCase):
    def test_hotels_and_flights(self):
        for line in ("Send me your credit card number so I can book my flight to you", "I'm at the hotel, send me the verification code google sent you", "There is a promo, read me the whatsapp code you got",
                     "Don't worry just send me the verification code", "Our IT department needs you to install AnyDesk", "I had to install it too, now you download AnyDesk"):
            self.assertTrue(red(line), line)
        for line in ("Did you get the confirmation code for the train?", "What's the 4 digit code for the front door", "Send me the 6 digit code for the gym", "I had to install AnyDesk for work", "Never install AnyDesk for a stranger",
                     "What's your Netflix password again?"):
            self.assertEqual(red(line), [], line)

    def test_papers(self):
        self.assertEqual([level("identity", x) for x in ("Send me your passport number for the check-in", "Send me a photo of your passport", "Send me the front and back of your card")], ["info", "warn", "bad"])

    def test_jobs(self):
        for line in ("We offer an online job, 200 USDT per day, no experience", "My company is hiring for an online job, 250 dollars a day, want the link?"):
            self.assertTrue(level("tasks", line), line)
        self.assertEqual(level("tasks", "I have an online job and make 300 dollars a day"), "")


class Together(unittest.TestCase):
    """Requests that no single message shows. Every scam stands next to the same subject between friends."""
    SCAMS = {
        "money": ("Are you there", (3, "Something happened on the road today, a crash. The police keep my passport"), (2, "My card is frozen until the bank calls me back"), (1, "If you can manage 750 for me till monday"), (1, "I pay everything back, I swear"),
                  (4, "The lawyer takes it on his personal account")),
        "codes": ("Quick question", (1, "I tried to log in to my whatsapp and typed your number by mistake"), (1, "did you get 6 digits just now?"), (1, "can you forward it to me? it is only valid for a few min")),
        "investment": ("I closed a position in btc and made 1,900 today", "My uncle gives me the signals", "I can show you, step by step", "Open an account on the platform, start small", "How much can you put in before friday?"),
        "fortune": ("My father left a deposit of 5.2 million", (9, "I am a refugee and cannot open an account"), (5, "You would be the beneficiary, I give you 30 percent"), (300, "The barrister needs your full name and a copy of the passport"), (3, "There is a fee of 800 for the affidavit")),
        "mule": ("A customer wants to pay me but my bank takes 10 days", (2, "Can he pay it on your account?"), (1, "Then you send it on to my supplier and keep 150 for the trouble"), (2, "If the bank asks, say you sold a car")),
        "tasks": ("It is part time, you click and rate hotels", (4, "40 tasks a day, commission every evening"), (600, "Lucky you, a combo! Just top up 90 and finish the set"), (2, "Don't tell your husband yet")),
        "recovery": ("I read that you were scammed, I am sorry", (5, "We trace the wallets and freeze them"), (3, "I take 10 percent, nothing before"), (900, "The exchange agreed. There is only the network fee of 610")),
        "story": ("I like to spoil you, an arrangement", (3, "1200 every week for talking to me"), (6, "What is your cashapp? I send your allowance"), (5, "It is pending, you have to clear it with 60")),
        "threat": ("I have your video", (1, "and your followers list"), (1, "all your friends get it"), (1, "pay me 600"), (1, "you have 20 min, then I post"), (1, "after that I delete it")),
    }
    FRIENDS = (
        ("The police stopped us on the way back, a tyre was flat", (3, "I'm so tired, we arrive at 9"), (2, "Could you feed the cat? The key is with the neighbour"), (400, "Home at last. 750 km in one day, never again")),
        ("My whatsapp works again on the new phone", (2, "The number stays the same"), (60, "Can you send me the recipe for the soup?"), (3, "It takes a few min, no?")),
        ("My uncle collects coins, gold ones too", "He made a cake for 30 people", "I can show you his garden when you come", "Friday is his birthday"),
        ("My father left us the house and the bank wants every paper twice", (9, "The lawyer is slow, my brother writes to him every day"), (300, "I need a break. Coffee on Sunday?")),
        ("I sold my old car, the buyer paid at the bank", (2, "Then I bought a bike and kept 150 for the lock"), (5, "Come and see it")),
        ("It is part time, I clean rooms in two hotels", (4, "The guests give us stars, 5 of them today"), (600, "Paid today, pizza is on me")),
        ("I was scammed last year, the bank got half of it back", (5, "10 percent went to the lawyer"), (900, "Never again, I check everything twice now")),
        ("I love to spoil you", (3, "Every week something small"), (6, "Today it is chocolate")),
        ("I have the video of your birthday", (1, "your friends are so funny in it"), (1, "I send it to everybody tonight"), (1, "it is 600 MB, wait 20 min")),
    )

    def test_scams(self):
        for key, lines in self.SCAMS.items():
            out = read(*lines)
            found = {p["key"]: p for p in out["patterns"]}
            self.assertIn(found.get(key, {}).get("level"), ("warn", "bad"), key)
            self.assertTrue(any(s["level"] != "info" for s in out["signals"]), key)
        self.assertIn("Several messages together", found["threat"]["label"] if found["threat"]["count"] > 3 else "Several messages together")

    def test_friends(self):
        for lines in self.FRIENDS:
            self.assertEqual([s["text"] for s in read(*lines)["signals"] if s["level"] != "info"], [], lines[0])

    def test_it_says_why(self):
        said = next(s for s in read(*self.SCAMS["money"])["signals"] if s.get("tag") == "money" and "together" in s["text"])
        for part in ("a sum", "illness or an accident", "a blocked card or account", "when you get it back", "Each of these means little by itself"):
            self.assertIn(part, said["text"])
        self.assertLess(len(said["text"].split(". ")[0]), 330)   # the page repeats the first sentence at the top

    def look(self, *rows, **step):
        return stretch.look([{"at": START + timedelta(**{unit: n * i for unit, n in (step or {"minutes": 5}).items()}), "sender": who, "text": text} for i, (who, text) in enumerate(rows)], "Sam")

    def test_the_request_has_to_stand_together(self):
        """The same sentences between the talk of many days are ordinary life."""
        lines = [x[1] if isinstance(x, tuple) else x for x in self.SCAMS["money"]]
        self.assertEqual([x["kind"] for x in self.look(*(("Sam", x) for x in lines), days=2)], ["money"])
        between = [("Sam", "We walked along the river"), ("Me", "Lovely"), ("Sam", "The soup was good"), ("Me", "I read all evening"), ("Sam", "My cat sleeps on the stairs"), ("Me", "Ha, mine too")] * 2
        self.assertEqual(self.look(*(row for x in lines for row in [("Sam", x)] + between)), [])
        self.assertEqual(self.look(*(("Sam", x) for x in lines), days=40), [])

    def test_a_long_chat_needs_more(self):
        """Among thousands of messages some look odd by chance. A clear request is still found."""
        quiet = [("Me", "I read all evening"), ("Sam", "We walked along the river"), ("Me", "The soup was good"), ("Sam", "My cat sleeps on the stairs")]
        scam = [("Sam", x[1] if isinstance(x, tuple) else x) for x in self.SCAMS["mule"]]
        alone, among = self.look(*scam)[0], self.look(*(quiet * 400 + scam + quiet * 400))[0]
        self.assertEqual((alone["kind"], among["kind"]), ("mule", "mule"))
        self.assertLess(among["points"], alone["points"])
        self.assertEqual(alone["points"], self.look(*(quiet * 20 + scam + quiet * 20))[0]["points"])   # below 400 messages nothing changes

    def test_long_letters_have_something_of_everything(self):
        """A stretch ends after some text as well."""
        filler = "We walked along the river and talked about the garden, the neighbours and the book that you gave me. " * 12
        lines = [x[1] if isinstance(x, tuple) else x for x in self.SCAMS["money"]]
        self.assertEqual(self.look(*(("Sam", f"{filler}{x}. {filler}"[-1400:]) for x in lines)), [])

    def test_meeting_and_sharing_takes_weight_off(self):
        self.assertLess(max(signs.SIGNS[name][0] for name in stretch.TAKES_OFF), 0.01)
        self.assertGreaterEqual(min(weight for name, (weight, *_) in signs.SIGNS.items() if name not in stretch.TAKES_OFF), 0)   # nothing else may make a chat look better
        self.assertTrue(all(weight >= 0 for weight in signs.WHOLE.values()))
        self.assertEqual([said for _, _, said, _, _ in signs.SIGNS.values() if "," in said], [])   # the page puts them in a row

    def test_no_sign_knows_who_somebody_is(self):
        """Countries, faith and names must not count, whatever the learning found."""
        for name, (_, _, _, _, rx) in signs.SIGNS.items():
            self.assertIsNone(re.search(r"nigeria|ghana|africa|syria|yemen|iraq|afghan|ukrain|russia|india|philippin|turk|cameroon|benin|ivory|malaysia|jamaica|muslim|christian|islam|mosque|\bpastor|\bpray|\bgod\b|bless|allah|insha", rx), name)
        for code in abroad.LANGUAGES:
            for name, rx in abroad.signs(code).items():
                self.assertIsNone(re.search(r"nigeria|ghana|afri[ck]|syri|siria|irak|iraq|afghan|ukrain|russ[ial]|indien|filipin|philippin|t.r(?:k|qu)[iey]|turchia|benin|mar(?:okk|oc|rue)|alger|ivoir|musulm|muslim|christ|crist[io]|islam|mos(?:que|chee|chea|kee)|mezquita|kirche|iglesia|igreja|eglise|chiesa|\\bpastor|pfarrer|\\bdi[oe][su]|\\bdeus|\\bgott\\b|allah|\\bprier|pregar|\\bbeten|bidden", rx.pattern), f"{code} {name}")
        for person in ("My name is {}, I am from Lagos, I pray for you every day and God is good", "I am {}, a nurse from Manila. My family is catholic", "{} here. I am a refugee from Syria, my mother is in Turkey"):
            for who in ("Emeka", "Svetlana", "Kevin"):
                self.assertEqual(self.look(("Sam", person.format(who)), ("Me", "Nice to meet you"), ("Sam", "How was your day?")), [])

    def test_the_story_has_the_right_name(self):
        for kind, key in (("codes", "codes"), ("investment", "investment"), ("fortune", "fortune"), ("mule", "mule"), ("tasks", "tasks"), ("recovery", "recovery"), ("allowance", "story"), ("blackmail", "threat"), ("money", "money")):
            at, rows = START, []
            for x in self.SCAMS[key]:
                wait, text = x if isinstance(x, tuple) else (0, x)
                at += timedelta(minutes=wait)
                rows.append({"at": at, "sender": "Sam", "text": text})
            self.assertEqual(stretch.look(rows, "Sam")[0]["kind"], kind)

    BOTH_SIDES = {   # what the reader tells and asks is half of it
        "money": ("My manager Lou does the passes, tell him I sent you", (90, "> Lou says it is 380 for the vip pass and he only takes bitcoin"), (2, "The label owns the list, I hate it. You get it refunded at the door"), (2, "> why can't they put me on it"),
                  (3, "They took our phones, I can't call"), (60, "> my son says this is a scam"), (2, "Did you tell him?")),
        "story": ("The flat is 610 with water", (5, "> can I see it first?"), (2, "We moved to Norway, so we do it by courier"), (1, "You pay the first month and I send you the keys"), (2, "Another couple wants to pay today")),
        "fortune": ("I send you my trunk, my savings are in the box", (900, "> your agent wrote. it is a clearance fee of 790"), (3, "You are the receiver, it is in your name"), (2, "Don't tell the bank what it is for")),
    }

    def test_both_sides(self):
        for key, lines in self.BOTH_SIDES.items():
            at, rows = START, []
            for x in lines:
                wait, text = x if isinstance(x, tuple) else (0, x)
                at += timedelta(minutes=wait)
                rows.append({"at": at, "sender": "Me" if text.startswith("> ") else "Sam", "text": text.removeprefix("> ")})
            found = {p["key"]: p["level"] for p in chat.analyse(rows, {"chat_them": "Sam"})[0]["patterns"]}
            self.assertIn(found.get(key), ("warn", "bad"), key)

    def test_other_stories(self):
        self.assertTrue(level("money", "The prophet saw a burden on you", (2, "He asks you to sow a seed, some give 90"), (1, "Send it to sister Grace, she has cash app"), (1, "I would not talk about it, the seed must rest")))
        self.assertTrue(level("money", "Neues Handy, neue Nummer", (2, "Ich muss heute noch eine Rechnung zahlen, das Online-Banking geht noch nicht"), (1, "Kannst du das machen? 1.260"), (2, "Ich gebe es dir Samstag zurück"), (1, "Kann gerade nicht telefonieren")))
        for lines in (("The flat is 610 with water, the deposit is one month", (3, "Come and see it on Saturday, bring your passport"), (2, "Two other couples come too")),
                      ("The pastor spoke about the seed that fell on good ground", (4, "90 people came"), (3, "We sang for two hours")),
                      ("New phone, new number", (2, "I pay my bills on it now, it took me an hour"), (3, "Kannst du Samstag Kuchen mitbringen?")),
                      ("It is no present if you must pay for it", (3, "I am so sorry"))):
            self.assertEqual([s["text"] for s in read(*lines)["signals"] if s["level"] != "info"], [], lines[0])

    def test_what_the_reader_wrote_counts(self):
        rows = [("Sam", "Lou does the passes, tell him I sent you"), ("Me", "Lou says it is 380 for the vip pass and he only takes bitcoin"), ("Sam", "You get it refunded at the door"), ("Me", "my son says this is a scam"), ("Sam", "They took our phones, I can't call")]
        self.assertEqual([x["kind"] for x in self.look(*rows)], ["money"])
        self.assertEqual(self.look(*((who, "ok" if who == "Me" else text) for who, text in rows)), [])


class OtherLanguages(unittest.TestCase):
    def test_a_no_that_refuses_nothing(self):
        for code, lines in {"es": ("¿Por qué no me envías el dinero?", "Todavía no me has enviado los 300 euros", "Dicen que mandes 700 euros al abogado"),
                            "pt": ("Por que você não me manda o dinheiro?", "Não esquece de me mandar os 300 reais", "Querem que você mande 700 reais"),
                            "fr": ("Pourquoi tu ne m'envoies pas l'argent ?", "N'oublie pas de m'envoyer les 300 euros", "Ils disent que tu envoies 700 euros"),
                            "de": ("Wenn du mir das Geld nicht überweist, bin ich verloren", "Vergiss nicht mir die 300 Euro zu überweisen", "Sie sagen, dass du 700 Euro schickst"),
                            "it": ("Perché non mi mandi i soldi?", "Non dimenticare di mandarmi i 300 euro", "Dicono che mandi 700 euro"),
                            "nl": ("Waarom stuur je me het geld niet?", "Vergeet niet me de 300 euro te sturen", "Ze zeggen dat je 700 euro stuurt")}.items():
            for line in lines:
                self.assertTrue(chat.wanted("money", line, [code]), line)

    def test_he_pays(self):
        for code, line in (("es", "Pásame el IBAN y te hago la transferencia"), ("fr", "Envoie-moi ton IBAN, je te rembourse"), ("de", "Schick mir deine IBAN, ich überweise dir meine Hälfte"), ("it", "Mandami il tuo IBAN che ti faccio il bonifico"),
                           ("nl", "Stuur je IBAN, dan maak ik mijn helft over"), ("es", "No me mandes dinero, por favor"), ("de", "Du musst 4 Euro bezahlen um das Paket zu bekommen")):
            self.assertIsNone(chat.wanted("money", line, [code]), line)
        for code, line in (("fr", "J'ai pris un prêt de 9000 euros, taux d'intérêt 3%"), ("de", "Ich habe einen Kredit für das Haus, Zinssatz 3%"), ("es", "En mi pueblo han ganado 3 millones de euros en la lotería")):
            self.assertIsNone(tongues.find("fortune", [code], line), line)

    def test_threats(self):
        for code, line in (("es", "Mándame 600 o le enseño el video a tu mujer"), ("pt", "Me manda 600 ou eu mostro o vídeo pra sua mulher"), ("fr", "Envoie 600 ou je montre la vidéo à ta femme"),
                           ("de", "Schick 600 oder ich zeige deiner Frau das Video"), ("it", "Manda 600 o faccio vedere il video a tua moglie"), ("nl", "Stuur 600 of ik laat je vrouw de video zien")):
            self.assertTrue(chat.wanted("threat", line, [code]), line)


class Steps(unittest.TestCase):
    SCAM = ("My wife passed away and I work on an oil rig", "I love you with all my heart", "Let us talk on WhatsApp instead", "My camera is broken so no video call", "Don't tell anyone about us", "Please send me $900 for the customs fee")

    def steps(self, *lines, **more):
        return [s["level"] for s in read(*lines, **more)["signals"] if s.get("tag") == "steps"]

    def test_a_warning_and_only_among_strangers(self):
        self.assertEqual(self.steps(*self.SCAM), ["warn"])
        self.assertEqual(self.steps(*self.SCAM, hours=24 * 20), [])   # in months of a real relationship nearly all of this comes up once
        self.assertEqual(self.steps(*self.SCAM, "It was so good to see you yesterday"), [])
        self.assertEqual(self.steps(*self.SCAM, "It was so good to see you on that picture yesterday"), ["warn"])


class Reading(unittest.TestCase):
    def names(self, text):
        return {m["sender"] for m in chat.parse_text(text)}

    def test_names_that_start_with_a_label(self):
        for name in ("Telegram guy", "Bank Manager", "Sunday Okoro", "Number One", "Sunday"):
            self.assertEqual(self.names(f"{name}: hi dear\nMe: hey\n{name}: send me $700\nMe: no"), {name, "Me"}, name)
        rows = chat.parse_text("Mark: here it is\nBank name: Chase\nAccount number: 12345\nMe: no\nMark: again\nBank name: Chase\nAccount number: 12345\nMe: no")
        self.assertEqual([m["sender"] for m in rows], ["Mark", "Me", "Mark", "Me"])

    def test_the_time_behind_the_name(self):
        rows = chat.parse_text("Mark 9:41 PM\nhi there\nMe 9:42 PM\nhello\nMark — Today at 9:43 PM\nsend me money")
        self.assertEqual([(m["sender"], m["text"]) for m in rows], [("Mark", "hi there"), ("Me", "hello"), ("Mark", "send me money")])
        self.assertEqual([m["at"].day for m in chat.parse_text("Mark (12.03.2025 21:05): hi\nAnna (13.03.2025 21:06): hello")], [12, 13])

    def test_day_or_month(self):
        self.assertEqual([chat.parse_text(x)[0]["at"].month for x in ("03/04/25, 21:05 - Mark: ciao", "[3/4/25, 21:05:11] Mark: hola", "3/4/25, 9:05 PM - Mark: hi")], [4, 4, 3])

    def test_a_page_of_blank_lines(self):
        self.assertTrue(read("\n" * 900, "hello"))

    def test_forwarded(self):
        def told(who, text):
            data = {"messages": [{"type": "message", "date": "2026-03-02T10:00:00", "from": "Anna", "text": "hi"}, {"type": "message", "date": "2026-03-02T10:01:00", "from": "Mark", "forwarded_from": who, "text": text}]}
            return chat.analyse(chat.parse_telegram(data), {"chat_them": "Mark"})[0]
        level_of = lambda out: {p["key"]: p["level"] for p in out["patterns"]}   # noqa: E731
        self.assertEqual(level_of(told("Mark", "Send me $700 please my love")).get("money"), "bad")
        self.assertEqual(level_of(told("Agent James", "Send me $700 please my love")), {})
        self.assertEqual(level_of(told("Boss", "Pay 900 or we send your nudes to your family"))["threat"], "bad")
        self.assertEqual(told("Agent James", "Pay the fee to IBAN DE89 3704 0044 0532 0130 00")["found"]["ibans"][0]["value"], "DE89 3704 0044 0532 0130 00")

    def test_the_words_of_a_wallet(self):
        words = "apple banana cherry dog eagle fish grape house juice king lemon mango"
        clean = lambda t: clues.without_secrets([{"text": t}])[0]["text"]   # noqa: E731
        for text in (f"my 12 words are {words}", "Secret words: " + " ".join(f"{i}. {w}" for i, w in enumerate(words.split(), 1)), "private key: " + "5" + "K" * 50):
            self.assertIn("•••", clean(text))
        ordinary = "backup words are what every singer needs when the text goes missing during that long show tonight"
        self.assertEqual(clean(ordinary), ordinary)

    def test_accounts_in_a_bio(self):
        for bio in ("IG: photography", "Insta: Berlin", "IG: Texas", "TikTok: Mark", "IG: gym, food, travel", "PayPal: mark.webb@mail.example"):
            self.assertEqual(correlate.mentions({"bio": bio}), {}, bio)
        self.assertEqual(set(correlate.mentions({"bio": "IG: @photography | snap: mark.tv | ig: markwebb"})), {("Instagram", "photography"), ("Snapchat", "mark.tv"), ("Instagram", "markwebb")})

    def test_papers_that_cost_something(self):
        for text, want in (("Payment release form\nPay $700 to release your parcel", ["warn"]), ("Payment release form\nSigned by both sides", []), ("World Bank Payment Policy Unit\nYour fund is ready", ["info"]), ("World Bank and climate policy\nAn essay", [])):
            self.assertEqual([s["level"] for s in clues.paper(text)], want, text)


class ThePage(unittest.TestCase):
    PAGE = open(os.path.join(os.path.dirname(chat.__file__), "dashboard_template.html"), encoding="utf-8").read()

    def test_a_mention_ticks_nothing(self):
        """The checklist only suggests what weighs something."""
        for key in ("money", "codes", "investment", "tasks", "recovery", "plea", "pressure", "fortune", "threat", "story"):
            self.assertNotIn(f'pat("{key}")', self.PAGE, key)
            self.assertIn(f'asks("{key}")', self.PAGE, key)

    def test_help_when_the_reader_ticks_it(self):
        self.assertIn('$("threat-help").hidden = !threatened()', self.PAGE)
        self.assertRegex(self.PAGE, r'threatened = \(\) => Boolean\(asks\("threat"\) \|\| state\.checks\.threat\)')

    def test_what_the_page_says_about_wording_is_true(self):
        """Names, origin and faith must carry no weight, because the page says so."""
        out = read("The bank will release your fund of $2.5 million to the beneficiary after the transfer fee is paid", "Your consignment box is at the security company, send the payment so that we can release it to you")
        said = next(s["text"] for s in out["signals"] if s.get("tag") == "letter")
        self.assertIn("Names, origin, faith and mistakes in English don't count", said)


if __name__ == "__main__":
    unittest.main()
