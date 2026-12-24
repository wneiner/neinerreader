"""The whole program, from the files somebody adds to the page they read. One made-up scammer with a clue planted for the things README.md promises, and honest people who
have to come out clean. A check that works by itself and never reaches the page fails here."""

import io
import json
import os
import random
import re
import shutil
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

import chat  # noqa: E402
import dashboard  # noqa: E402
import enrich  # noqa: E402
from test_checks import mock_net  # noqa: E402
from test_sources import page  # noqa: E402

LETTER = "Though you may wonder why I am so soon revealing myself to you without knowing you, well, I will say that my mind convinced me that you are the true person"
TALK = ("I had a long day at work today", "How is your day going?", "I just made some coffee", "That sounds lovely", "What did you have for dinner?", "I was thinking about our talk", "My brother called me earlier", "I like that song too", "Tell me more about your garden",
        "I am back from the gym", "Traffic was terrible", "Haha that is funny", "I will read that book", "The dog is sleeping next to me", "I watched the game last night")

# What the scammer writes, and what the page has to say about it.
PLANTED = (
    ("Sorry for intruding on your privacy that day, I came across your profile by chance", "a first message like scammers send"),
    (LETTER, "word for word like a letter that a scammer sent to somebody else"),
    ("my dear, please buy me two steam gift cards today, 200 dollars each", "money or payment request"),
    ("send me the verification code you just got by text", "login or verification code"),
    ("I want to teach you crypto trading, my uncle has a trading platform with guaranteed profit", "investment or trading pitches"),
    ("If you block me I will send your pictures to your family", "a threat or blackmail|read like blackmail"),
    ("install AnyDesk so I can help you with the bank", "a request to get into your phone"),
    ("Can you receive some money for me and send it to my agent", "a request to pass on money"),
    ("Hello [name], I hope this message finds you well today", "template|blank"),
    ("the fee is 50,000 naira only", "Amounts in naira"),
    ("no my love, 20000 naira is small", "sources point to Nigeria"),
    ("the agent says you can pay it into my zenith bank account", "[56] messages from them match money"),
    ("send it to my opay account today please", "OPay"),
    ("or use my card 4571 7360 0000 0018 04/29 cvv 321", "Vestjysk Bank"),
    ("here is the bank, IBAN DE89 3704 0044 0532 0130 00, the account name is Chinedu Okafor", "in the name of Chinedu Okafor"),
    ("the routing number is 061120000 for the american account", "Green Dot"),
    ("in india use IFSC SBIN0000001", "SBIN0000001"),
    ("the SWIFT code is DEUTDEFF500", "DEUTDEFF"),
    ("I sent you a parcel, the tracking number is 1Z999AA10123456785 my love", "can't be real"),
    ("my flight number is BA75 on friday", "Flight BA75|BA75"),
    ("I work on the vessel MSC Loreto now, the captain is strict", "MSC Loreto"),
    ("talk to my manager on +1 646 555 0009", "warning list of fake firms"),
    ("or write cheap.loans@gmail.com for the loan", "France's financial regulator"),
    ("my doctor is doctormike4556@gmail.com", "doctormike4556@gmail.com \\(in the chat\\) is in 9 posts"),
    ("call my friend +234 803 123 4567", "\\+2348031234567"),
    ("my whatsapp https://wa.me/447700900124", "\\+447700900124"),
    ("join us https://discord.gg/abcdef and see", "[Dd]iscord"),
    ("the shop is https://www.polish-fake-3.example/x", "CERT Polska"),
    ("I invest at https://sec-warned-3.example/login", "SEC PAUSE list"),
    ("and https://www.french-fake-7.example/", "\\(AMF\\)"),
    ("look at my photo https://grabify.link/ABC123", "records your IP|IP address|IP logger|logger"),
    ("pay here https://paystack.com/pay/help-mark", "payment page of Paystack"),
    ("I am here https://maps.google.com/?q=6.5244,3.3792", "Lagos"),
    ("help my friend https://www.gofundme.com/f/help-ana", "run by Ana Cole"),
    ("my wallet is 0x742d35Cc6634C0532925a3b844Bc454e4438f44e", "0x742d35Cc"),
    ("put it on cash app $BigMarkW99", "BigMarkW99"),
    ("it's 10 pm here and I can't sleep", "it's 10 pm here"),
    ("Today is a public holiday here", "public holiday"),
    ("I am 45 years old and lonely", "different ages"),
    ("as I said I am 52 years old", "52"),
    ("my name is Peter Cole, nice to meet you", "Peter Cole"),
    ("download our app https://evil-app.example/app.apk", "downloads a program"),
    ("Do you have hangouts, so that we can talk better there", "goes the way many romance scams go, step by step"),
    ("My late client left the sum of 9.5 million dollars and you can stand as the next of kin", "the promise of a fortune"),
)


def story(them, me, lines, small_talk, at=datetime(2026, 11, 2, 9, 0), step=101):
    """An export of a chat in which every line stands between ordinary talk."""
    rng, rows = random.Random(3), []
    for i, line in enumerate(lines):
        rows += [(them, rng.choice(small_talk)), (me, rng.choice(small_talk)), (them, line)]
    out = []
    for i, (who, text) in enumerate(rows):
        out.append(f"{at + timedelta(minutes=step * i):%m/%d/%y, %I:%M %p} - {who}: {text}")
    return "\n".join(out)


class Whole(unittest.TestCase):
    def run_case(self, case, text="", files=(), routes=None):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        d = os.path.join(tmp.name, "case")   # a case looks at its neighbours, so it gets a street of its own
        for sub in ("images", "results", "input", "documents"):
            os.makedirs(os.path.join(d, sub))
        base = {"id": "x", "title": "x", "usernames": [], "links": [], "wallets": [], "ibans": [], "image_urls": [], "created": "2026-12-01T10:00:00+00:00", "updated": "2026-12-01T10:00:00+00:00"}
        with open(os.path.join(d, "case.json"), "w") as f:
            json.dump(dict(base, **case), f)
        if text:
            with open(os.path.join(d, "input", "chat.txt"), "w", encoding="utf-8") as f:
                f.write(text)
        for name, body in files:
            with open(os.path.join(d, name), "w", encoding="utf-8") as f:
                f.write(body)
        with mock_net(routes), mock.patch.object(sys, "argv", ["", d]), mock.patch("sys.stdout", io.StringIO()), mock.patch("sys.stderr", io.StringIO()):
            chat.main()
            enrich.main()
            dashboard.build_case(d)
        if os.environ.get("KEEP_PAGES"):   # to look at them in a browser
            shutil.copy(os.path.join(d, "dashboard.html"), os.path.join(os.environ["KEEP_PAGES"], self.id().rsplit(".", 1)[-1] + str(len(os.listdir(os.environ["KEEP_PAGES"]))) + ".html"))
        with open(os.path.join(d, "dashboard.html"), encoding="utf-8") as f:
            return self.data(f.read()), d

    @staticmethod
    def data(text):
        """The data in the page, without the program around it."""
        return json.JSONDecoder().raw_decode(text, text.index("const DATA = ") + 13)[0]

    def words(self, data):
        """Every sentence in it, in one text. The quotes from the chat itself are left out: a clue that was only quoted wasn't found."""
        out = []

        def walk(x, key=""):
            if isinstance(x, dict):
                for k, v in x.items():
                    if k not in ("patterns", "told", "scripts", "called", "clock_said", "sky", "weather_said"):
                        walk(v, k)
            elif isinstance(x, list):
                for v in x:
                    walk(v, key)
            elif isinstance(x, str) and key in ("text", "detail", "title", "value", "label", "sub", "against", "fits", "open", "iban", "address"):
                out.append(x)
        walk(data)
        return "\n".join(out)

    def test_planted_clues_reach_the_page(self):
        fundraiser = {"Fundraiser:1": {"title": "Help Ana", "createdAt": "2026-12-01T10:00:00-06:00", "organizer": {"__ref": "User:1"}, "beneficiary": None}, "User:1": {"firstName": "Ana", "lastName": "Cole"}}
        routes = {"https://www.gofundme.com/f/": page('<script id="__NEXT_DATA__" type="application/json">' + json.dumps({"props": {"pageProps": {"__APOLLO_STATE__": fundraiser}}}) + "</script>"),
                  "https://nominatim.openstreetmap.org/": page({"address": {"city": "Lagos", "country": "Nigeria", "country_code": "ng"}})}
        case = {"name": "Mark Webb", "location": "Houston, TX", "email": "mark@rigmail-services.com", "phone": "+1 415 555 0132", "usernames": ["markw_rig99"], "chat_name": "Mark", "employer": "Fake Capital 5", "occupation": "engineer",
                "my_timezone": "America/Chicago"}
        data, _ = self.run_case(case, story("Mark", "Anna", [line for line, _ in PLANTED], TALK), routes=routes)
        said = self.words(data)
        missing = [(line, want) for line, want in PLANTED if not re.search(want, said)]
        self.assertEqual(missing, [], "\n" + "\n".join(f"{a}   ->   {b}" for a, b in missing))


HONEST = (   # people whose chat has a lot in it that could be misread: (what is known about them, what they write)
    ({"name": "Maria Santos", "location": "Chicago, IL", "chat_name": "Maria", "occupation": "nurse", "email": "maria.santos84@gmail.com", "phone": "+1 312 555 7788", "my_timezone": "America/Chicago"},
     ["I grew up in Manila, my mom still lives there and I send her money by GCash every month", "she loves it, last week I sent her 5,000 pesos for the garden", "I'm Maria, by the way, my friends call me Mia", "I work the night shift this week, so I will be tired",
      "Do you want to have dinner on Friday? There is a nice place on 5th", "let's split the bill, I can send you my half with Venmo", "my sister Ana is visiting, she is a nurse too", "I used to work at a bank before I went to nursing school", "It's snowing here, I love it",
      "my grandmother always said that the Lord is my shepherd, I shall not want", "Can we do a video call tonight?", "the package for my mom is finally on its way", "I can't open my email, I forgot my password again lol"]),
    ({"name": "Jonas Berg", "location": "Berlin, Germany", "chat_name": "Jonas", "occupation": "software engineer", "phone": "+49 151 23456789", "my_timezone": "Europe/Berlin", "their_timezone": "Europe/Berlin"},
     ["Hi, this is Jonas. My sister took my phone earlier, sorry for that", "I am in Lisbon until Sunday, it is so warm here", "My flight back is on Sunday evening", "I worked in Lagos for two years, great city", "Do you like Bitcoin jokes? I have a few", "I invested in an index fund, boring but good",
      "my cousin's wedding is in June, you should come along", "I'm Gemini, what about you?", "My name is hard to pronounce for Americans, it's Yo-nas", "I'll pay for the tickets and you pay for the popcorn", "I have the same birthday as my dad", "My email is jonas.berg@posteo.example if WhatsApp is down",
      "Oh, a bank holiday on Monday, finally some sleep"]),
    ({"name": "Sean O'Brien", "location": "Leeds, UK", "chat_name": "Shaun", "occupation": "teacher", "email": "shaun@obrien-family.example", "my_timezone": "Europe/London"},
     ["You can call me Shaun, everybody does", "I'm 45, how old are you?", "I will be 46 next month so I feel ancient", "my colour is blue, my favourite holiday was in Cyprus", "It cost me 200 quid to fix the car", "I will be late, the train is cancelled again", "I teach maths and a bit of chemistry",
      "my ex wife and I share the kids, they are with me at weekends", "I can't talk now, I'm in a meeting", "Never send money to people you met online, my mum lost 500 pounds that way", "Good morning, did you sleep well?", "I love you, is it too early to say that? We have met five times now"]),
    ({"name": "Adaeze Okafor", "location": "Lagos, Nigeria", "chat_name": "Ada", "chat_them": "Ada", "occupation": "accountant", "phone": "+234 803 123 4567", "my_timezone": "America/Chicago"},
     ["Good morning! I am on my way to the office, traffic on the bridge is terrible", "I paid 5000 naira for lunch today, can you believe it?", "The rent went up to 900,000 naira", "I use OPay for everything now, even the bus", "My sister is a nurse in Houston, that is why I know your city", "It is raining here again, my shoes are wet",
      "I am an accountant at a small firm, not a prince, haha", "I know people think of scams when they hear Lagos, so ask me anything", "Do you want to do a video call on Sunday after church?", "God is good, my exam results came and I passed", "I would love to visit Chicago one day, but I save for it myself", "My full name is Adaeze Grace Okafor", "How was your meeting?"]),
    ({"name": "Tom Fischer", "location": "Germany", "chat_name": "Tom", "occupation": "US Army sergeant", "phone": "+49 151 23456789", "email": "tom.fischer@posteo.example", "my_timezone": "America/New_York"},
     ["I am in the army, stationed at Grafenwoehr since March", "We are out in the field this week, so I can only write in the evening", "I'm Tom, by the way", "My daughter lives with her mom in Ohio", "I have leave in December, I already booked my flight", "It is freezing here tonight", "Do you like hiking? The hills here are great",
      "I am divorced for three years", "Do you want to FaceTime tonight?", "I can show you around if you visit, there is a guest house near the base", "They pay us on the first, so dinner is on me", "I hate the food here, except for the bread", "My German is still bad"]),
    ({"name": "Lars Olsen", "location": "Bergen, Norway", "chat_name": "Lars", "occupation": "engineer on an oil platform", "my_timezone": "America/New_York"},
     ["I work offshore, two weeks on and four weeks off", "The internet on the platform is slow, but it works", "I'm Lars and I am 51", "I am flying home by helicopter on Thursday if the wind allows it", "My wife died in 2019, it still hurts sometimes", "My son studies in Oslo", "I cooked fish soup for everybody", "I have a small boat, she is called Solveig",
      "Can I call you tomorrow, with video?", "The sun was up until ten in June", "You should see the northern lights", "I am paid in kroner and everything here costs a fortune", "I am home now, the cat is angry with me"]),
)


CLEAN = {"https://api.stopforumspam.org/": page({"success": 1, "email": {"appears": 0, "frequency": 0}, "ip": {"appears": 0, "frequency": 0}}), "https://www.gravatar.com/": (404, "gone", {}), "https://api.github.com/users/": (404, {"message": "Not Found"}, {}),
         "https://www.reddit.com/user/": (404, {}, {}), "https://dns.google/resolve?name=": page({"Status": 0, "Answer": [{"data": "10 mx.mail.example."}]}), "https://leakcheck.io/": page({"success": True, "found": 2, "sources": [{"name": "Canva.com", "date": "2019-05"}]})}


class OtherLanguages(Whole):
    test_planted_clues_reach_the_page = None

    def test_the_page_says_what_was_read(self):
        case = {"name": "Carlos Ruiz", "location": "Houston, TX", "chat_them": "Carlos"}
        spanish, _ = self.run_case(case, story("Carlos", "Anna", ["Me llamo Miguel Torres y tengo 45 años", "¿me puedes mandar 200 euros para el billete?", "no se lo digas a nadie, mi amor"], ("Hola, ¿cómo estás? Yo estoy muy bien", "Hoy tengo mucho trabajo pero estoy contento")), routes=CLEAN)
        said = self.words(spanish)
        self.assertIn("They write in Spanish. The scam phrases are looked for in that language too", said)
        self.assertIn("1 message from them matches money or payment requests", said)
        self.assertIn('called themselves "Miguel Torres"', said)
        polish, _ = self.run_case(case, story("Carlos", "Anna", ["Potrzebuję pieniędzy na bilet, czy możesz mi wysłać 200 euro?"], ("Cześć, jak się masz? Ja jestem w pracy", "Ja też nie wiem, ale to jest bardzo ważne")), routes=CLEAN)
        self.assertEqual((polish["chat"]["language"]["read"], polish["chat"]["patterns"]), (False, []))


class MoneyTalk(unittest.TestCase):
    """Who sends money to whom."""
    def asks(self, text):
        return bool(chat.wanted("money", text))

    def test_asking(self):
        for text in ("Can I borrow $200 until Friday?", "please send me 500 dollars", "you can send the money to my agent", "I want you to send $300 today", "could you wire the money before noon", "send him the money my love", "send it to my opay account", "pay into her bank account", "just put it on to my debit card", "transfer it to this account please", "or put it on the card 4539", "deposit in my account", "Please lend him $500, he is my agent", "I wouldn't ask but send me 200 dollars", "Why haven't you sent the money", "can you cashapp me 100", "Put $500 on my card", "Top up my card please", "You never send me money",
                     "Would you mind lending me 300 dollars", "If you can't send 500, send 300", "Please, I don't have food, I need money", "Can we send the money today", "Iban GB29NWBK60161331926819"):
            self.assertTrue(self.asks(text), text)

    def test_giving(self):
        for text in ("I send her money by GCash every month", "we send money home to my parents", "I always send my mom some money", "I used to send money to my brother", "don't send it to my account", "I will transfer it to your account", "I put it on my tab", "I can send it to her account", "You don't have to send me money lol", "I would never ask you to send me money", "I have to send money to my family every month", "The delivery fee was more than the pizza",
                     "My boss put the money in my account", "Paying off my car loan, 300 dollars a month", "I need 500 dollars more to buy that guitar", "My daughter texted asking me to send $20", "I work at Western Union", "He asked to borrow 20 bucks", "Please, I don't need money, I just want to talk"):
            self.assertFalse(self.asks(text), text)


class Innocent(Whole):
    maxDiff = None
    test_planted_clues_reach_the_page = None

    def test_honest_people_come_out_clean(self):
        wrong = {}
        for case, lines in HONEST:
            who = case["chat_name"]
            data, _ = self.run_case(case, story(who, "Anna", lines, TALK, at=datetime(2026, 11, 2, 9, 0), step=653), routes=CLEAN)
            self.assertNotIn("needs_them", data["chat"], case["name"])
            alarms = []

            def walk(x):
                if isinstance(x, dict):
                    if x.get("level") in ("bad", "warn") and (x.get("text") or x.get("detail")):
                        alarms.append((x["level"], x.get("text") or x.get("detail")))   # noqa: B023
                    for v in x.values():
                        walk(v)
                elif isinstance(x, list):
                    for v in x:
                        walk(v)
            walk({k: v for k, v in data.items() if k not in ("lookups", "tools")})
            alarms += [("claim", c["claim"], c.get("against")) for c in data.get("claims") or [] if c.get("verdict") in ("warn", "bad")]
            if alarms:
                wrong[case["name"]] = list(dict.fromkeys(map(str, alarms)))
        self.assertEqual(wrong, {})


if __name__ == "__main__":
    unittest.main()
