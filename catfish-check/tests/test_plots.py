"""Scams told over several messages, as small chats in seven languages. Every line was written for this test. "me: " is the reader."""

import os
import re
import sys
import time
import unittest
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import chat   # noqa: E402
import plots   # noqa: E402
import stretch   # noqa: E402

SCAMS = {
    "new number": (
        ("en", "Hi mum, this is my new number, the old phone fell in the bath", "me: oh no", "Could you pay an invoice of 640 for me? I'll have it back to you Friday"),
        ("de", "Hallo Papa, das ist meine neue Nummer", "me: Hallo mein Großer", "Kannst du heute eine Rechnung für mich überweisen?"),
        ("es", "Hola mamá, cambié de número, guarda este", "me: vale hijo", "¿Me puedes hacer una transferencia? Mañana te lo devuelvo"),
        ("pt", "Oi pai, troquei de número, salva esse", "me: oi filha", "Consegue fazer um pix de 780 pra mim hoje?"),
        ("fr", "Coucou maman, j'ai un nouveau numéro, mon téléphone est cassé", "me: ah mince", "Tu pourrais régler une facture pour moi ?"),
        ("it", "Ciao mamma, ho un numero nuovo", "me: ciao tesoro", "Puoi pagare tu una bolletta? Scade oggi"),
        ("nl", "Hoi mam, dit is mijn nieuwe nummer", "me: hoi lieverd", "Kun je een rekening voor me betalen? Mijn bank werkt niet op dit toestel")),
    "bank on the line": (
        ("en", "Good afternoon, this is Helen from the fraud department of your bank", "me: is something wrong?", "Someone tried to pay 900. You will see a notification in the app, please confirm it"),
        ("de", "Guten Tag, hier schreibt die Sicherheitsabteilung Ihrer Bank", "me: was ist los", "Bitte geben Sie den Auftrag in der App frei"),
        ("it", "Buonasera, sono dell'ufficio antifrode della sua banca", "me: mi dica", "Le è arrivato un codice, mi dica le cifre"),
        ("nl", "Goedemiddag, u spreekt met de afdeling fraude van uw bank", "me: oh", "Een collega komt uw pinpas ophalen")),
    "police on the line": (
        ("en", "Sergeant Holt, city police", "me: yes?", "We arrested two burglars, and your street was on their list", "An officer will come and collect the jewellery"),
        ("fr", "Bonjour, ici la gendarmerie, brigadier Lenoir", "me: oui ?", "Votre fils a eu un accident, il est en garde à vue", "Il faut payer la caution aujourd'hui, 6000 en espèces"),
        ("pt", "Boa noite, aqui é da delegacia", "me: aconteceu algo?", "Seu nome aparece numa investigação", "Tem que transferir o saldo para uma conta segura")),
    "buyer with a link": (
        ("en", "Hi, is the bike still available?", "me: yes", "I'll take it. The courier service pays you, you get a link by email", "me: it asks for my card number"),
        ("es", "Hola, ¿sigue disponible la cuna?", "me: sí", "Me la quedo. Te llega un enlace para cobrar", "Solo tienes que poner la tarjeta"),
        ("nl", "Is de fiets nog te koop?", "me: ja hoor", "Ik stuur een betaalverzoek van 1 cent", "me: hij wil mijn pasnummer")),
    "boss with vouchers": (
        ("en", "Hi, it's Martin, I'm in a meeting until three", "me: ok", "I need four gift cards for a client", "Scratch the backs and send me the codes"),
        ("fr", "Bonjour, je suis en réunion toute la matinée", "me: d'accord", "Il me faut des cartes cadeaux pour les clients", "Grattez les codes et envoyez la photo")),
    "check before a date": (
        ("en", "See you Saturday at the station then", "me: great", "Just do the safety check first, everyone does it", "me: it wants my card number"),
        ("it", "Ci vediamo sabato alle otto", "me: perfetto", "Prima però serve il controllo di sicurezza del sito", "me: chiede la carta")),
    "sure tips": (
        ("en", "We have a source inside the club, correct scores only", "me: really", "It's 80 a spot, paid up front"),
        ("pt", "Tenho jogos comprados, resultado certo", "me: sério?", "São 200 por jogo, pago antes")),
    "home nobody can see": (
        ("en", "The flat is still free, 700 a month", "me: can I see it?", "I'm abroad for work, I can't show it", "Pay the deposit and I'll post the keys"),
        ("de", "Die Wohnung ist noch frei", "me: kann ich sie anschauen?", "Eine Besichtigung ist leider nicht möglich", "Sie überweisen die Kaution und bekommen den Schlüssel per Post"),
        ("es", "El piso está libre", "me: ¿puedo verlo?", "Ahora hay huéspedes, no se puede visitar", "Con la fianza te lo reservo")),
    "pet with extra costs": (
        ("en", "The puppy is ten weeks old and vaccinated", "me: so cute", "To reserve him I need a deposit", "me: sent", "The driver needs a special crate, 220, you get it refunded"),
        ("fr", "Le chaton a dix semaines, il est vacciné", "me: trop mignon", "Il faut un acompte pour le réserver", "me: fait", "Pour le transport il faut une assurance, 180")),
    "account for them": (
        ("en", "Your first task is to open a bank account in your name, by video", "me: ok", "If they ask, say nobody sent you"),
        ("de", "Du eröffnest zum Testen ein Konto, das geht per Video-Ident", "me: gut", "Wenn dich jemand fragt, sag nichts vom Auftrag", "me: der Brief ist da", "Schick mir ein Foto von dem Brief")),
    "your card for them": (
        ("en", "You just lend me your card for two days", "me: and then?", "You keep 500 of it"),
        ("nl", "Je leent je pas een dagje uit", "me: en dan", "Dan krijg je 600"),
        ("es", "Solo necesito usar tu cuenta unos días", "me: para qué", "Te quedas el 10 %")),
    "job that costs": (
        ("en", "Congratulations, you got the job, you start on Monday", "me: wonderful", "The uniform and the background check are 95", "Please pay in advance, you get it back with your first salary"),
        ("pt", "A vaga é sua, começa na segunda", "me: que bom", "O curso custa 120", "Tem que fazer o depósito hoje, a gente reembolsa no primeiro salário")),
    "leave to pay for": (
        ("en", "I asked my commander for leave", "me: and?", "Only a wife or fiancee can request it, I put you down as my fiancee"),
        ("fr", "J'ai demandé une permission à mon commandant", "me: alors ?", "Seule la fiancée peut faire la demande")),
    "love in trouble": (
        ("en", "Good morning my queen", "me: morning", "There was an accident on the rig, a man is injured", "I paid everything I had, I am short 3000", "Please don't tell your daughter yet"),
        ("it", "Buongiorno amore mio", "me: buongiorno", "La merce è bloccata in dogana", "Mi mancano 2000 euro", "Non dirlo a tua figlia")),
    "somebody else's account": (
        ("en", "Can you send the 300 today?", "me: sure, where to", "The account is in my cousin's name"),
        ("de", "Kannst du die 300 heute überweisen?", "me: ja, wohin", "Das Konto läuft auf meinen Schwager"),
        ("es", "¿Puedes transferir hoy los 300?", "me: claro", "La cuenta está a nombre de mi prima")),
    "parcel fee": (
        ("en", "Your parcel is waiting at our depot", "There is a fee of 1.99", "Pay with this link: parcel-help.example"),
        ("de", "Ihr Paket konnte nicht zugestellt werden", "Es fehlen Zollgebühren von 2,99", "Hier ist der Link: paket-hilfe.example")),
}
# Honest chats with some of the same parts. Nobody should get a warning for them.
HONEST = (
    ("en", "My whatsapp works again on the new phone", "me: great", "Can you send me the recipe for the soup?"),
    ("en", "New number, who dis haha. It's Tom, I changed my contract", "me: hi Tom", "Are you coming on Sunday? Can you help me carry the sofa?"),
    ("en", "Is the bike still available?", "me: yes", "I'll take it, can I come by tonight? I'll pay cash"),
    ("en", "The flat is still free", "me: can I see it?", "Sure, come by on Thursday. The deposit is two months, you pay it when we sign"),
    ("en", "The puppy is ten weeks old and vaccinated", "me: can we visit?", "Of course, come and meet his mother. Bring a crate for the drive home"),
    ("en", "I got the job, I start on Monday!", "me: wow", "They pay for the training and the uniform"),
    ("en", "I'm in a meeting until three", "me: ok", "We're doing a card for Deb, put me down for 10"),
    ("de", "Neues Handy, neue Nummer, hier ist Uli", "me: hallo Uli", "Kannst du mir die Fotos vom Garten schicken?"),
    ("de", "Ist der Tisch noch da?", "me: ja", "Ich nehme ihn, ich hole ihn am Samstag und zahle bar"),
    ("de", "Guten Abend, Ihr Paket liegt bei mir im dritten Stock", "me: vielen Dank!", "Gern. Ich bekam heute eine SMS über 2,99 Zollgebühren mit einem Link, die habe ich gleich gelöscht"),
    ("en", "Your parcel is with me, flat 9", "me: thank you!", "No problem. I got a text about a fee of 1.99 with a link, I deleted it"),
    ("de", "Die Wohnung ist noch frei, Besichtigung ist am Freitag um fünf", "me: ich komme", "Die Kaution zahlen Sie erst nach der Unterschrift"),
    ("es", "Cambié de móvil, este es el número nuevo", "me: guardado", "¿Me puedes mandar la foto de la playa?"),
    ("es", "¿Sigue disponible la mesa?", "me: sí", "Me la quedo, paso mañana y te pago en mano"),
    ("pt", "Troquei de celular, esse é meu número novo", "me: salvei", "Me manda as fotos do churrasco?"),
    ("pt", "O apartamento está disponível, pode visitar no sábado", "me: vou sim", "O depósito é só na assinatura do contrato"),
    ("fr", "J'ai un nouveau téléphone, voici mon numéro", "me: noté", "Tu peux m'envoyer la recette ?"),
    ("fr", "Le vélo est toujours disponible ?", "me: oui", "Je le prends, je passe demain avec du liquide"),
    ("it", "Ho cambiato telefono, questo è il numero nuovo", "me: salvato", "Mi puoi mandare le foto della gita?"),
    ("it", "Il corso di formazione lo paga l'azienda", "me: bene", "Inizio lunedì, il contratto è firmato"),
    ("nl", "Nieuwe telefoon, dit is mijn nummer", "me: top", "Kun je de foto's van zaterdag sturen?"),
    ("nl", "Is de kast nog te koop?", "me: ja", "Ik neem hem, ik haal hem zaterdag op en betaal contant"),
)


def read(lines, minutes=40):
    rows = [{"at": datetime(2025, 3, 3, 10) + timedelta(minutes=minutes * i), "sender": "Me" if line.startswith("me: ") else "Sam", "text": line.removeprefix("me: ")} for i, line in enumerate(lines)]
    return chat.analyse(rows, {"chat_them": "Sam", "chat_me": "Me", "my_timezone": "Europe/London"})[0]


class Plots(unittest.TestCase):
    def test_every_plot(self):
        self.assertEqual(set(SCAMS), set(plots.PLOTS))
        for name, chats in SCAMS.items():
            for _, *lines in chats:
                with self.subTest(plot=name, first=lines[0]):
                    out = read(lines)
                    told = [p for p in out["patterns"] if p["level"] != "info"]
                    names = {x[0] for x in plots.look([{"at": None, "sender": "me" if line.startswith("me: ") else "them", "text": line.removeprefix("me: ")} for line in lines], "them", [_])}
                    self.assertIn(name, names)
                    self.assertTrue(told)
                    self.assertEqual(sum(p.get("trick") == name for p in out["patterns"]), sum(s.get("tag") == f"trick {name}" for s in out["signals"]))

    def test_honest_chats(self):
        for _, *lines in HONEST:
            with self.subTest(first=lines[0]):
                self.assertEqual([(p["level"], p["label"]) for p in read(lines)["patterns"] if p["level"] != "info"], [])

    def test_one_part_is_not_enough(self):
        for name, chats in SCAMS.items():
            for _, *lines in chats:
                theirs = [line for line in lines if not line.startswith("me: ")]
                if len(theirs) > 1:
                    with self.subTest(plot=name, first=lines[0]):
                        self.assertNotIn(name, [p.get("trick") for p in read(theirs[:1])["patterns"]])

    def test_far_apart_is_not_enough(self):
        self.assertTrue(any(p.get("trick") == "new number" for p in read(SCAMS["new number"][0][1:])["patterns"]))
        self.assertFalse(any(p.get("trick") == "new number" for p in read(SCAMS["new number"][0][1:], minutes=60 * 24 * 20)["patterns"]))

    def test_the_other_way_round(self):
        """The bill came first and the new phone much later: that is no trick."""
        out = read(("Could you pay the 40 for the tickets?", "me: done", "Thanks! By the way, I have a new phone"))
        self.assertNotIn("new number", [p.get("trick") for p in out["patterns"]])

    def test_the_languages_have_the_same_parts(self):
        blocks = plots._blocks()
        used = {b for _, _, _, _, needs, worse in plots.PLOTS.values() for b in [*sum(needs, ()), *worse]}
        self.assertEqual(sorted(blocks), ["de", "en", "es", "fr", "it", "nl", "pt"])
        for code, here in blocks.items():
            self.assertEqual(set(here), set(blocks["en"]), code)
            self.assertLessEqual(used, set(here))
        self.assertLessEqual(plots.READER_TOO, set(blocks["en"]))

    def test_every_plot_is_described(self):
        for name, (level, key, label, advice, needs, _) in plots.PLOTS.items():
            with self.subTest(plot=name):
                self.assertIn(level, ("bad", "warn"))
                self.assertIn(key, {*chat.BY_KEY, "mule"})
                self.assertTrue(label[0] in '"' or label[0].isupper())
                self.assertFalse(label.endswith(".") or advice.endswith(".") or re.search("\u2014|\u2013", label + advice))
                self.assertGreaterEqual(len(needs), 2)

    def test_the_page_shows_the_messages(self):
        out = read(SCAMS["bank on the line"][0][1:])
        plot = next(p for p in out["patterns"] if p.get("trick") == "bank on the line")
        self.assertEqual([e["n"] for e in plot["examples"]], [1, 3])
        said = next(s["text"] for s in out["signals"] if s.get("tag") == "trick bank on the line")
        self.assertIn("told over 2 messages from day 1 on", said)
        self.assertIn(plots.PLOTS["bank on the line"][3], said)

    def test_who_to_call(self):
        """The page tells people to call the real bank, and only names tricks that exist."""
        import tricks
        with open(os.path.join(os.path.dirname(chat.__file__), "dashboard_template.html"), encoding="utf-8") as f:
            names = re.findall(r'"([^"]+)"', re.search(r"const POSING = .*?=> \[(.*?)\]", f.read(), re.S).group(1))
        self.assertGreater(len(names), 4)
        self.assertLessEqual(set(names), {*plots.PLOTS, *tricks.TRICKS})

    def test_quick(self):
        text = "please send the money to the account in my cousin's name and scan the code on the letter from the bank " * 700
        start = time.time()
        plots.parts(text, list(plots._blocks()))
        self.assertLess(time.time() - start, 4)


class NothingAsked(unittest.TestCase):
    """Without a request it is a caution at most, and a code that you keep to yourself is no request."""

    def test_talk_about_papers_is_not_serious(self):
        asks, papers = {"ask help": 1, "sum": 1}, {"papers": 1, "sum": 1, "official": 1}
        self.assertTrue(stretch.asked([(0, None, True, asks, 10)]))
        self.assertFalse(stretch.asked([(0, None, True, papers, 10)]))
        self.assertFalse(stretch.asked([(0, None, False, asks, 10)]))   # the reader asked

    def test_a_code_you_keep(self):
        for line in ("You'll get a code by text, enter it yourself, we don't need it", "Le arriva un codice via sms, lo inserisce Lei nella pagina, a noi non serve", "Du bekommst einen Code per SMS, den Code brauchst du mir nicht zu geben, tippst du ihn selbst ein",
                     "Te llega un código, lo pones tú misma, no hace falta que me pases la clave", "Je krijgt een code per sms, die hoef je niet door te geven, vul je zelf in"):
            with self.subTest(line=line):
                self.assertEqual([p["label"] for p in read(("Hello", line))["patterns"] if p["key"] == "codes" and p["level"] != "info"], [])

    def test_a_gift_for_a_colleague(self):
        levels = [p["level"] for p in read(("we're at 260 for Deb's leaving present, can you pick up the gift card at lunch?",))["patterns"] if p["key"] == "money"]
        self.assertNotIn("bad", levels)


if __name__ == "__main__":
    unittest.main()
