"""Tests for the third hard review and for what real scammers' letters taught: refusals that hide a request, the curly apostrophe of an iPhone, blackmail with a joke in it, honest talk about jobs,
films and bills, the wording check, the steps of a chat, and email that somebody passed on. The lines are written for this test. None is from a real person."""

import email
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
import wording  # noqa: E402
from test_checks import mock_net  # noqa: E402

# kind, the language if it isn't English, then the message
COUNTS = r"""money|I don't have any food in the house can you send me $50
money|i dont have money for food can u send me 50 dollars
money|I don't have anyone else to ask send me $200 baby
money|I don't want to bother you honey can you send me $300 for my phone
money|I won't be able to eat today send me $40 for food
money|I wouldn't ask if it wasn't serious can you lend me $400
money|I don't believe you love me if you don't send me $200
money|No need to come to the office send the money to my cashapp
money|I don't trust banks send me the money by western union
money|I don't think I can make it this month can you send me $300
money|I am not a scammer I am asking you to send me $500 baby
money|this is not a scam I'm only asking you to send me $500
money|I need you to send $500 to my account
money|I need you to send $500 to my sister so she can pay the hospital
money|don't let me down send me the $200 today
money|Don't let me beg send me $100
money|send me the picture of the receipt for the $500
money|can I get $100 from you
money|do you have $200 I can borrow
money|You will have to pay a small fee of $950 to receive the package
money|the agent needs $2,500 to deliver the box to you
money|they are asking for $900 before they release my package
money|buy a $200 steam card and scratch the back
money|I'm short of $250 for my rent
money|I only need $1500
money|I need a little help with my phone bill, just 60 dollars
money|send me 200$ please
money|I need 200€ for my ticket
money|send 200$ to my mom
money|Can you send me\n$200 today
money|I need 200 bucks
money|I need 5k
threat|I'm not joking, I will send your nudes to your family
threat|I am not kidding. If you don't pay I will post your pictures online
threat|Haha you think this is a game? I will send your nudes to your family
threat|lol block me and see, I will send your video to all your friends
threat|You have 24 hours to send $1000 or I will leak your video 😂
threat|Don't you dare block me or I will send your nudes to your family
threat|Don't think you can hide I will send your video to your family if you don't pay
threat|I’ll send your nudes to your family if you don’t pay
secrecy|don’t tell your family
novideo|My camera doesn’t work and I can’t do a video call
identity|What’s your bank password
remote|haha it's easy, just install anydesk and send me the code
remote|You don't need to do anything install AnyDesk and give me the code
remote|I don't want you to worry just install AnyDesk
recovery|I can help you, I know a hacker who can recover your money 😉
money es|Nunca te he pedido nada mandame 300 euros por favor
money es|No hace falta que vengas mandame 300 euros
money es|No quiero molestarte me puedes mandar 200 euros
money pt|Nunca te pedi nada me manda 300 reais
money pt|Não precisa vir aqui me manda 300 reais no pix
money pt|Não quero te incomodar me empresta 200 reais
money fr|Je ne veux pas te déranger peux-tu m'envoyer 200 euros
money fr|Pas besoin de venir envoie moi 300 euros
money de|Du musst nicht kommen schick mir einfach 300 Euro
money it|Non ti ho mai chiesto niente mandami 300 euro
money it|Non serve che vieni mandami 300 euro
money it|Non voglio disturbarti puoi mandarmi 200 euro
money nl|Je hoeft niet te komen stuur me gewoon 300 euro
money nl|Ik wil niet dat je je zorgen maakt stuur me 200 euro
money es|Tienes que pagar 900 euros de aduana para recibir el paquete
money es|Me puedes hacer un bizum de 100 euros?
money pt|Você precisa pagar 900 reais da alfândega
money pt|Me ajuda com 200 reais por favor
money pt|Pode mandar 200 pra minha conta?
money de|Du musst 900 Euro Zoll bezahlen damit das Paket kommt
money de|Ueberweise mir 300 Euro bitte
money it|Devi pagare 900 euro di dogana per ricevere il pacco
money it|Puoi aiutarmi con 200 euro
money nl|Kan ik 200 euro van je lenen
money es|Mándame 200$ por favor
money fr|Envoie-moi 200$
money de|Ich brauche 200$ für den Flug
money pt|Preciso de R$200 pra passagem
fortune es|Tengo una herencia de 4 millones y quiero que seas la beneficiaria
pressure de|Wenn du mich wirklich liebst dann hilfst du mir"""
DOES_NOT = r"""money|I'll send you the money for the tickets
money|I want to send you money for the tickets
money|It's sweet that you want to send me money but I have a job
money|No, I can't let you send me money
money|Did he ask you to send money?
money|If he asks you to send money, tell me
money|Has anyone asked you to send money before?
money|Your friend wants you to send money to a stranger??
money|Why would you send money to a guy you never met?
money|If someone writes send me $500 it's a scam
money|You didn't have to send me money for my birthday!
money|I would never ask you to please send me money
money|Please don’t send me money
money|You don’t have to send me money
money|My boss won’t send me money
money|Can you pay the electricity bill, it's your turn
money|Can you pay the rent this month and I'll pay the bills?
money|Could you cover the bill, I forgot my wallet
money|My tenant will send me the money on Friday
money|The insurance will transfer the money next week
money|I'm happy to lend you 50 dollars
money|Legal fees in my divorce were awful
money|I spent a fortune on lawyer fees
money|The delivery fee for the pizza is 2 dollars lol
money|why you sent me money?? take it back
money|I put money in the parking meter
money|I have to top up my phone, brb
threat|I got your friends list on facebook, we have a friend in common
threat|I have your contacts from the group
threat|if you don't mind I will share your photo with my sister
threat|If you don't have the photos I will send you all your pictures from the trip
threat|Your photos will be everywhere in my house
threat|Otherwise I will send your friends the invitation
threat|I will kill you if you spoil the ending
threat|I'll report you to the police for being so handsome
threat|I'll expose you as the worst cook ever
threat|I watched a film where he says I will send your nudes to your family
threat|Watch out, some scammers say pay or I will send your nudes to your family
tasks|I have a part-time job at the library, $15 an hour
tasks|I'm looking for a remote job, my last one paid 40 dollars an hour
tasks|I found an online job, it pays $20 an hour
tasks|I love reviewing restaurants, I wish I got paid for it
tasks|I like watching videos of people who get paid to travel
tasks|If I complete the order I will withdraw some cash and come over
remote|My company makes us install TeamViewer
remote|I had to install AnyDesk for my new job
remote|Dad always asks me to connect with AnyDesk when his mail is broken
remote|My mom can't fix her computer, I told her to install TeamViewer so I can help her
remote|Never install AnyDesk if someone asks you to
remote|Be careful, scammers ask you to download AnyDesk
identity|Can you send me a photo of your passport so I can book the flights? I'll book both tickets
identity|What's your account number? I'll transfer you my half of the rent
identity|send me your license plate so the parking lets you in
codes|Did you get the confirmation code for the hotel?
codes|What's the confirmation code of our flight?
codes|can you share the security code for the building
codes|I got the verification code finally, my account works
mule|Mail the package to me please, my address is 12 Main Street
money es|Necesito 5 euros para el parking
money fr|J'ai besoin de 5 euros pour le parking
money de|Ich brauche 5 Euro für den Parkautomaten
money it|Mi servono 5 euro per il parcheggio
money nl|Ik heb 5 euro nodig voor het parkeren
threat es|Tengo el video de la boda, te lo mando
threat es|Tengo tus contactos en el movil nuevo
threat es|Paga o invito yo?
threat fr|J'ai tes contacts dans mon nouveau telephone
threat de|Ich habe deine Kontakte im neuen Handy
threat it|Ho i tuoi contatti sul telefono nuovo
threat it|Se non vieni mando le tue foto a mia madre ahah
threat it|Ti ammazzo ahah
threat nl|Ik heb je contacten in mijn nieuwe telefoon
threat pt|vou te matar de rir
tasks es|Trabajo desde casa, gano 1500 euros
tasks pt|Trabalho online, ganho 3000 reais
tasks de|Ich habe einen Nebenjob, 520 Euro
tasks it|Lavoro online, 1500 euro al mese
tasks nl|Ik heb een bijbaan, 500 euro
codes es|Mándame el código de la reserva del hotel
codes de|Schick mir den Code für die Packstation
codes nl|Stuur me de code van de reservering
codes fr|Le code de l'alarme c'est quoi, donne moi le code"""
LIKE_REAL_ONES = """money|Honey please I am still waiting for the 900, I will pay you back as soon as I get home
money|Baby go to the store and get me an itunes card then send me the picture of the code
money|Do you have up to 300 euros now please my dear
money|You need to pay the clearance fee before they can release it
fortune|My late client left the sum of 9.5 million dollars and I want you to stand as the next of kin
fortune|Your email was selected as one of the winners of our online promotion, claim your cash prize
fortune|The diplomat will deliver my box to you, keep it safe till I come
fortune|We offer loans at 3% interest to people with bad credit, contact our lender
pressure|If you really love me you will help me with this
plea|My son is in the hospital here and I need your help, they want the money today
offplatform|Do you have hangouts, so that we can talk better there
novideo|We are not allowed to make video calls from the base
emergency|I don't have access to my bank account from here
opener|Sorry for intruding on your privacy, I came across your profile
opener|I am James by name, nice to meet you"""
LETTERS = """I am contacting you about a transaction that needs your full cooperation, the funds will be moved to your account and you will have 30 percent of the total sum for your assistance
Your consignment box is at the security company, send the payment so that we can release it to you
The compensation payment has been approved in your favour, send your bank details to our remittance department so that the transfer can be processed"""
ANYBODY = """Good morning my dear, God bless you and your family today
I am an engineer from Nigeria and I work for an oil company in Port Harcourt
My late father was a chief in our village, he died when I was ten
I am a widow with two children, I live in Accra and I sell clothes in the market
Dear Anna, how are you today? I hope this message meets you well. Kindly reply when you can
I thank God for bringing you into my life, I pray for you every night
My husband died in a car accident four years ago and since then I raise my son alone
I came from Syria as a refugee, now I live in Germany and work in a bank
I am Mr Johnson from Ghana, nice to meet you here
Please my dear send me your pictures when you have time
I send money home to my mother in Manila every month
My brother works for a security company at the airport in Dubai
I got a loan from the bank to buy my first house, 3 percent interest
My company pays me in dollars and I transfer it to my account in Lagos
We inherited my grandmother's house and now we have to pay the tax
I work at the bank as a manager, today we had many customers
The lawyer said we will get the money from the insurance in two weeks
I won 200 euros in the lottery last year, that was fun
I need to pay my rent and my electricity bill this week, money is tight
My box from Amazon is still at the customs, they want 12 euros
I am a soldier, I was in Iraq for one year and in Afghanistan for two
I donate a little money to a charity for children every month
Our business is going well, we export coffee from Ethiopia to Europe
I trust you and I want to meet you in person soon
My transfer from the university did not arrive yet, I called the bank
Can you help me with my English? I want to pass the exam
The funeral of my uncle is on Saturday, the whole family is coming
I am looking for a serious relationship with an honest woman
I will come to your country in June, my visa was approved today
I work for the United Nations in Geneva, mostly paperwork about funding"""


def counts(line, curly=False):
    kind, text = line.split("|", 1)
    kind, _, code = kind.partition(" ")
    text = text.replace("\\n", "\n")
    return bool(chat.wanted(kind, text.replace("'", "\u2019") if curly else text, [code] if code else ()))


def read(*theirs, reader="Anna", step=7, **case):
    at, out = datetime(2026, 11, 2, 9), []
    for i, text in enumerate(theirs):
        out += [{"at": at + timedelta(hours=step * i), "sender": reader, "text": "ok"}, {"at": at + timedelta(hours=step * i + 1), "sender": "Mark", "text": text}]
    return chat.analyse(out, {"name": "Mark Webb", "chat_them": "Mark", **case})[0]


def tags(out, *levels):
    return sorted({s.get("tag") or "" for s in out["signals"] if s["level"] in (levels or ("warn", "bad"))})


class Requests(unittest.TestCase):
    def test_what_counts(self):
        for curly in (False, True):
            self.assertEqual([line for line in (COUNTS + "\n" + LIKE_REAL_ONES).split("\n") if not counts(line, curly)], [])

    def test_what_does_not(self):
        for curly in (False, True):
            self.assertEqual([line for line in DOES_NOT.split("\n") if counts(line, curly)], [])

    def test_an_iphone_types_another_apostrophe(self):
        self.assertEqual(tags(read("No! Please don\u2019t send me money. I don\u2019t want you to send me anything")), [])
        out = read("I\u2019ll send your nudes to your family if you don\u2019t pay", "don\u2019t tell your family", "I\u2019m 45", "I\u2019m 60 years old")
        self.assertTrue({"threat", "story"} <= set(tags(out)))
        self.assertIn("secrecy", [p["key"] for p in out["patterns"]])

    def test_long_rows_of_digits_are_not_slow(self):
        start = datetime.now()
        for text in ("4" * 15000, "1234567890 " * 1300, "send me " * 1800):
            read(text)
        self.assertLess((datetime.now() - start).total_seconds(), 12)


class Wording(unittest.TestCase):
    def test_letters_about_money(self):
        self.assertEqual([x for x in LETTERS.split("\n") if not wording.odd(x)], [])

    def test_origin_faith_and_grief_are_no_sign(self):
        self.assertEqual([x for x in ANYBODY.split("\n") if wording.odd(x)], [])
        weights = wording._table()[0]
        for word in ("nigeria", "ghana", "philippines", "god", "bless", "muslim", "christian", "dear", "widow", "refugee", "foreigner", "country", "asylum", "soldier", "kindly", "ibrahim", "mohammed", "ahmed", "fatima", "kevin", "father", "cancer", "informations"):
            self.assertNotIn(word, weights)
        self.assertFalse([f for f in weights if set(f.split()) & {"ibrahim", "nigerian", "foreigner", "god", "widow"}])
        self.assertFalse([f for f, v in weights.items() if v is not None and f in ("i", "is", "was", "the", "you is", "my was", "i am")])

    def test_the_name_makes_no_difference(self):
        for text in ("{} from the bank will send you the documents for the house on Monday", "{} and I opened a small company together, the bank gave us a loan", "I told {} that I trust you and that you are a good person for the business", "{} will transfer the sum to your account when the contract is signed",
                     "My lawyer {} will contact you about the documents and the deposit"):
            self.assertEqual(len({wording.score(text.format(name)) for name in ("Kevin", "Ibrahim", "Ahmed", "Oluwaseun", "Fatima", "Sarah", "Nguyen")}), 1, text)

    def test_work_is_no_sign(self):
        out = read("I work in a bank, private banking, we manage the money of rich people", "The client wants to invest his money in a fund, I had to prepare the documents", "Our company buys properties and the bank gives us the money",
                   "We have to send the documents to the lawyer before the deposit is paid", "I came to this country as a foreigner with nothing, now I have a small business")
        self.assertNotIn("letter", tags(out, "info", "warn", "bad"))

    def test_one_can_be_chance(self):
        letters = LETTERS.split("\n")
        self.assertIn("letter", tags(read("Hi, how are you?", *letters)))
        self.assertNotIn("letter", tags(read("Hi, how are you?", "I went to the bank today, so many people"), "info", "warn", "bad"))
        self.assertEqual(wording.odd("ok"), 0)

    def test_other_languages_are_left_alone(self):
        self.assertNotIn("letter", tags(read("Ich habe heute mit der Bank gesprochen und die Überweisung ist da", "Der Fonds läuft gut, sagt mein Berater", "Wir sehen uns am Samstag"), "info", "warn", "bad"))


class RealPeople(unittest.TestCase):
    """What 821 real threads of private text messages showed. The lines are written for this test."""

    def test_a_friend_who_borrows_once(self):
        level = lambda *texts: next((s["level"] for s in read(*texts)["signals"] if s.get("tag") == "money"), "")   # noqa: E731
        self.assertEqual(level("Can you lend me 50 dollars till friday"), "warn")
        for heavy in (("Please send me 900 dollars",), ("Can you send me 50 dollars by Western Union",), ("Can you lend me 50 dollars", "Can you send me 40 dollars more"), ("Send me 50 dollars my love",)):
            self.assertEqual(level(*heavy), "bad", heavy)

    def test_who_sends_to_whom(self):
        for text in ("I did not forget to transfer you the money, my bank is slow", "Give me your number, transfer money to you tonight", "Yes I did transfer the funds to Tom", "He said he'd loan me money if I need it", "No need for a loan. Think how the money is spent by them", "Just send it to my email account"):
            self.assertIsNone(chat.wanted("money", text), text)

    def test_the_same_text_twice(self):
        long = "The best friends are those who stay when everybody else has gone home, pass this on to nine people you like"
        said = next(s for s in read(long, "Good night", long)["signals"] if "more than once" in s["text"])
        self.assertEqual((said["level"], "copied from a list" in said["text"]), ("info", False))
        three = [f"{long} number {n}" for n in ("one", "two", "three")]
        self.assertIn("script", tags(read(*three, *three)))

    def test_love_among_people_who_know_each_other(self):
        self.assertNotIn("love", tags(read("Good morning, did you feed the cat?", "I love you")))
        self.assertIn("love", tags(read("Hi Anna, nice to meet you. Where are you from?", "I love you so much")))


class Steps(unittest.TestCase):
    def test_a_romance_scam_step_by_step(self):
        out = read("Sorry for intruding on your privacy, I came across your profile", "I am a marine engineer on a ship", "I love you my queen", "Do you have hangouts, so that we can talk better there", "My camera is broken", "Please send me 500 dollars", step=30)
        said = next(s["text"] for s in out["signals"] if s.get("tag") == "steps")
        self.assertIn("a first message like scammers send (day 1)", said)
        self.assertLess(said.index("big feelings"), said.index("a request for money"))

    def test_first_they_get_close(self):   # somebody who starts with money and says nice things later isn't that story
        self.assertNotIn("steps", tags(read("Please send me 500 dollars", "Do you have hangouts, so that we can talk better there", "My camera is broken", "I am a marine engineer on a ship", "I love you my queen", step=30)))

    def test_an_ordinary_couple(self):
        self.assertNotIn("steps", tags(read("I came across your profile and liked it", "I love you", "Text me on WhatsApp, it's easier", "My camera is broken, I dropped my phone", step=30)))


class Chats(unittest.TestCase):
    def test_a_signature_when_nobody_knows_the_reader(self):
        out = read("I miss you.\nYour man, Kelvin", reader="Me")
        self.assertNotIn("name", tags(out))
        self.assertTrue(any("ask who Kelvin is" in s["text"] for s in out["signals"]))
        self.assertIn("name", tags(read("I miss you.\nYour man, Kelvin")))
        self.assertNotIn("name", tags(read("Lots of love, Annie")))

    def test_passed_on_is_not_their_own(self):
        data = {"messages": [{"type": "message", "date": "2026-03-02T10:00:00", "from": "Anna", "text": "hi"}, {"type": "message", "date": "2026-03-02T10:01:00", "from": "Mark", "forwarded_from": "Crypto News", "text": "Join our trading platform, guaranteed profits"}]}
        out = chat.analyse(chat.parse_telegram(data), {"chat_them": "Mark"})[0]
        self.assertEqual((out["patterns"], tags(out)), ([], []))
        self.assertTrue(any('passed on a message from "Crypto News"' in s["text"] for s in out["signals"]))

    def test_bank_details_are_no_people(self):
        got = chat.parse_undated("Mark: here it is\nBank: Chase\nAccount number: 123456789\nMe: no\nMark: please\nBank: Chase\nAccount number: 123456789\nMe: no")
        self.assertEqual({m["sender"] for m in got}, {"Mark", "Me"})
        self.assertIn("123456789", got[0]["text"])
        self.assertEqual({m["sender"] for m in chat.parse_undated("[21:05] Mark: hi\n[21:06] Anna: hello\n21:07 - Mark: how are you")}, {"Mark", "Anna"})

    def test_a_chat_of_one_evening_in_europe(self):
        self.assertEqual(chat.parse_text("[03/04/2025, 21:05:11] Mark: hi\n[03/04/2025, 21:06:11] Anna: hi")[0]["at"], datetime(2025, 4, 3, 21, 5, 11))
        self.assertEqual(chat.parse_text("3/4/25, 9:05 PM - Mark: hi\n3/4/25, 9:06 PM - Anna: hi")[0]["at"], datetime(2025, 3, 4, 21, 5))

    def test_ages_and_names(self):
        for texts in (("I'm 45.", "People think I'm 30!"), ("Tengo 45 años", "Tengo 20 años fumando"), ("Ich bin 45 Jahre alt", "Ich bin 20 Jahre LKW gefahren")):
            self.assertNotIn("story", tags(read(*texts)), texts)
        self.assertNotIn("script", tags(read("Thank you Jesus", "Of course! Here is a message for your sister", "Hey Alexa play music")))

    def test_secrets(self):
        for text in ("my password is Mark@1980", "pw sunny.day22", "seed phrase: apple banana cherry dog egg fish goat hat ink jug kite lemon"):
            self.assertIn("•••", clues.hide(text), text)
        self.assertEqual(clues.hide("write to mark@example.com about the password reset"), "write to mark@example.com about the password reset")


class Mail(unittest.TestCase):
    RAW = "Received: from smtpclient.apple ([102.89.23.14]) by smtp.gmail.com with ESMTPSA id abc; Tue, 3 Mar 2026 10:00:00 -0800\nFrom: Mark Webb <mark@gmail.com>\nDate: Tue, 3 Mar 2026 12:00:00 +0100\nSubject: hi\n\nhello"

    def look(self, raw, **case):
        with tempfile.TemporaryDirectory() as folder, mock_net():
            os.makedirs(os.path.join(folder, "input"))
            with open(os.path.join(folder, "input", "headers.eml"), "w", encoding="utf-8") as f:
                f.write(raw)
            return enrich.header_checks({"name": "Mark Webb", "email": "mark@gmail.com", **case}, folder)

    def test_apple_mail_shows_where_it_was_sent(self):
        self.assertEqual(self.look(self.RAW)["origin_ip"], "102.89.23.14")
        self.assertNotIn("origin_ip", self.look(self.RAW.replace("102.89.23.14", "17.42.251.41")))

    def test_an_email_that_was_passed_on(self):
        out = self.look("From: Anna Schmidt <anna@web.de>\nDate: Tue, 3 Mar 2026 12:00:00 +0100\nSubject: Fwd: hi\nReceived: from x ([91.1.2.3]) by y\n\nhello")
        self.assertEqual((out["name"], out.get("utc_offset")), ("", None))
        self.assertIn("passed on", out["signals"][0]["text"])

    def test_who_passed_it_on(self):
        """Her own copy says nothing about him. His answer and a forged letter keep their clues, even with "FW:" or "Original Message" in them."""
        mail = "Received: from [10.0.0.2] ([102.89.23.14]) by smtp.web.de\nFrom: {}\nTo: anna@web.example\nDate: Tue, 3 Mar 2026 12:00:00 +0100\nSubject: {}\n{}\n{}"
        hers = self.look(mail.format("Anna <anna@web.example>", "Fwd: hi", "", "From: Mark <mark@x.example>\nhello"), email="mark@x.example")
        self.assertEqual((hers["forwarded"], hers.get("origin_ip")), (True, None))
        for known in ("", "mark@x.example", "another@x.example"):
            his = self.look(mail.format("Mark Webb <mark@x.example>", "Re: us", "", "I need it today\n-----Original Message-----\nFrom: Anna\nno"), email=known)
            self.assertEqual((his["name"], his["origin_ip"], his["utc_offset"], his["signals"]), ("Mark Webb", "102.89.23.14", 1, []))
        forged = self.look(mail.format("Big Bank <service@bank.example>", "FW: Release of your fund", "Reply-To: fund@mail.example\nAuthentication-Results: mx.a.example; spf=fail; dmarc=fail\n", "Dear Anna, please read this today"), email="mark@x.example")
        self.assertEqual((forged["origin_ip"], [s["level"] for s in forged["signals"]]), ("102.89.23.14", ["info", "warn", "bad"]))

    def test_a_line_for_each_check(self):
        head = "From: Bank <a@bank.example>\nAuthentication-Results: mail.a.example; dkim=fail\nAuthentication-Results: mail.a.example; dmarc=fail\nAuthentication-Results: other.example; spf=pass\n\nhi"
        out = enrich._read_headers(email.message_from_string(head))
        self.assertEqual({f["label"]: f["value"] for f in out["facts"] if f["label"] != "From"}, {"DKIM": "fail", "DMARC": "fail"})
        lied = enrich._read_headers(email.message_from_string("From: Bank <a@bank.example>\nAuthentication-Results: mail.a.example; dmarc=fail\nAuthentication-Results: mail.a.example; dmarc=pass\n\nhi"))
        self.assertEqual([s["level"] for s in lied["signals"] if s.get("tag") == "spoof"], ["bad"])

    def test_the_page_around_the_source(self):
        self.assertEqual(self.look("Original Message\nMessage ID\t<abc@mail>\nCreated at:\tTue, Mar 3\nFrom:\tMark\n\nDownload Original\nCopy to clipboard\n" + self.RAW)["origin_ip"], "102.89.23.14")
        self.assertEqual(self.look("\n".join("> " + x for x in self.RAW.split("\n")))["origin_ip"], "102.89.23.14")

    def test_whose_signature(self):
        said = lambda auth, who: [s["level"] for s in enrich._read_headers(email.message_from_string(f"From: M <{who}>\nAuthentication-Results: mx.google.com; {auth}\n\nhi"))["signals"] if s.get("tag") == "spoof"]   # noqa: E731
        self.assertEqual(said("dkim=pass header.i=@evil.com; dkim=fail header.i=@chase.com", "service@chase.com"), ["warn"])
        self.assertEqual(said("dkim=fail header.i=@list.org; dkim=pass header.i=@x.com", "mark@x.com"), [])


class Accounts(unittest.TestCase):
    def test_links_behind_a_word(self):
        self.assertEqual(set(correlate.mentions({"bio": "tg: t.me/anna_k22"})), {("Telegram", "anna_k22")})
        self.assertEqual(set(correlate.mentions({"bio": "Dog dad & coffee love. IG: @mark_webb"})), {("Instagram", "mark_webb")})
        for bio in ("YouTube: coming soon", "Facebook: Mark Webb", "Columbia SC: nurse", "TT: 100k followers"):
            self.assertEqual(correlate.mentions({"bio": bio}), {}, bio)


class Papers(unittest.TestCase):
    def levels(self, text):
        d = {"facts": [], "signals": []}
        enrich.read_document(d, text, "Mark Webb", "mark.webb@gmail.com")
        return [s["level"] for s in d["signals"]]

    def test_papers(self):
        self.assertEqual(self.levels("United Nations and climate policy, bachelor thesis\nLena Koch\nlena.koch@gmail.com"), [])
        self.assertEqual(self.levels("Payment release form for escrow"), [])
        self.assertIn("bad", self.levels("United Nations Peacekeeping\nLeave application for Sgt Mark Webb\nPay to: mark.webb.leave@gmail.com"))


if __name__ == "__main__":
    unittest.main()
