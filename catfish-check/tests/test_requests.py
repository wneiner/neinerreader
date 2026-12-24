"""Tests for blackmail, requests to get into a phone, for papers, to pass on money or parcels, easy-money jobs and offers to get lost money back: what counts, what doesn't, and what the page says."""

import os
import re
import sys
import unittest
from datetime import datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

import chat  # noqa: E402
import tongues  # noqa: E402

SCAM = """threat|If you don't pay me I will send your nudes to all your friends
threat|I have all your contacts and I recorded you
threat|Send me 500 dollars or I will post your video on facebook
threat|I will send this video to your family if you block me
threat|I'll ruin your life if you don't send the money
threat|pay me or else
threat|Your video will go viral in 10 minutes
threat|I screenshot your followers, your wife will see everything
threat|we will report you to the FBI for this
threat|I know where your kids go to school and I know where your family lives
threat|I will expose you to everyone on instagram unless you pay
threat|dont block me or i will leak your pictures to your family
threat|I'm going to send your naked pictures to your boss
threat|You will be arrested if you don't pay the fee
threat|I have your naked video and I will share it with your friends
threat|I will kill you and your family
remote|Please download AnyDesk so I can help you with the account
remote|Install TeamViewer QuickSupport on your phone
remote|send me the anydesk code
remote|open your bank app and share your screen with me
remote|give me access to your phone and I will set it up
remote|can you get rustdesk from the store
identity|Send me a picture of your ID please
identity|send me your bank login so I can put the money
identity|I need your social security number for the paperwork
identity|take a selfie holding your passport
identity|What is your bank password
identity|give me your credit card details
identity|Send me the front and back of your card and your ID
identity|text me your facebook password
mule|Can you receive some money for me and send it to my agent
mule|I will transfer 5000 into your account and you send it to my client
mule|I need your account to receive the funds
mule|you can keep 10% for yourself
mule|A package will come to your house, please forward the package to my friend
mule|deposit the check and buy gift cards with it
mule|accept a parcel for me and ship it to Ghana
tasks|We have a part-time job, you can earn $200 per day from your phone
tasks|You just like youtube videos and get paid 5 usdt each
tasks|Complete the daily tasks and withdraw your commission
tasks|optimize apps and earn commission every day
tasks|earn 100-300 dollars a day, simple tasks no experience
recovery|I know a recovery expert who helped me
recovery|He can recover your lost money, contact him
recovery|contact this hacker, he got my bitcoin back
recovery|the agency will get back your stolen funds"""
HONEST = """I'll send the photos to your mom tonight
If you don't come to the party I'll be sad
I have your sweater still
I recorded the show for you
I will share the recipe with your sister
If you don't like it I can send it back to the store
Or I'll post it on Instagram tomorrow with everyone tagged
I will show your pictures to my family, they will love you
I know where you work, I drive past it every day
I will kill you if you spoil the ending lol
We use TeamViewer at work for support
I installed AnyDesk for my mom so I can fix her laptop
Can you share your screen so we can watch the movie together?
You need your passport for the ferry
Don't forget your ID for the bar
I sent my ID to the landlord yesterday
Never give your card number to strangers
What is your number?
What's your email?
Can you pick up a package for me on your way home?
I got a package from my sister and forwarded it to her new address
I will pay you back tomorrow, what's your PayPal?
I work part time in an online shop
I rate movies on Letterboxd for fun
I love your YouTube channel, I liked and subscribed
I make 20 dollars an hour at the cafe
I get paid every week for walking dogs
My nephew studies to be an ethical hacker
I recovered from the flu
My uncle lost money in crypto
The police recovered my stolen bike
I hope you can recover your account
Do your tasks first and then we can play
Your video made my day
Your photos will be ready on Monday
Your life will be great
I will report the bug to the office
If you block the driveway the neighbour will post a note online
I have your number from Anna
I have all your letters in a box
You will be arrested by my beauty haha
If you don't pay your parking ticket they send it to your house
My company deposits my salary in my account every month
Send me your address so I can mail the birthday card
Give me your hand
I will show your pictures to my mom if you don't mind
If you don't want them I will send your books back
I'm going to share your post with my friends
Or I send your jacket by mail
Unless you object I will post your drawing on my blog"""
ABROAD = """es|threat|Si no me pagas voy a publicar tus fotos en Facebook
es|threat|Tengo todos tus contactos y grabé todo
es|threat|Te voy a arruinar la vida
es|threat|Págame o le mando el video a tu familia
es|remote|Descarga AnyDesk para que te ayude
es|identity|Mándame una foto de tu DNI
es|mule|¿Puedes recibir un dinero en tu cuenta y luego enviarlo a mi socio?
es|tasks|Trabajo online desde casa, ganas 200 euros al día
es|recovery|Puedes recuperar tu dinero, contacta a este hacker
pt|threat|Se você não pagar eu vou postar suas fotos
pt|threat|tenho todos os seus contatos
pt|threat|Vou acabar com a sua vida
pt|remote|Baixa o AnyDesk no seu celular
pt|identity|Me manda uma foto do seu RG
pt|mule|Você pode receber um dinheiro e depois transferir para o meu amigo?
pt|tasks|Trabalho online, ganhe 300 reais por dia
pt|recovery|esse hacker me ajudou a recuperar tudo
fr|threat|Si tu ne paies pas je vais publier tes photos
fr|threat|J'ai tous tes contacts
fr|threat|sinon j'envoie la vidéo à ta famille
fr|threat|Je vais ruiner ta vie
fr|remote|Installe AnyDesk sur ton téléphone
fr|identity|Envoie-moi une photo de ta carte d'identité
fr|mule|Tu peux recevoir de l'argent sur ton compte et ensuite le transférer à mon associé ?
fr|tasks|Travail à domicile, gagnez 200 euros par jour
fr|recovery|un hacker m'a aidé à récupérer mon argent
de|threat|Wenn du nicht zahlst, schicke ich deine Bilder an deine Familie
de|threat|Ich habe alle deine Kontakte
de|threat|sonst poste ich das Video und deine Freunde sehen es
de|threat|Ich werde dein Leben zerstören
de|remote|Installiere bitte AnyDesk, dann helfe ich dir
de|identity|Schick mir ein Foto von deinem Ausweis
de|mule|Kannst du Geld für mich empfangen und dann weiterleiten?
de|tasks|Nebenjob von zu Hause, 200 Euro am Tag
de|recovery|Ein Hacker hat mir geholfen, das Geld zurückzubekommen
it|threat|Se non paghi pubblico le tue foto
it|threat|Ho tutti i tuoi contatti
it|threat|altrimenti mando il video alla tua famiglia
it|threat|Ti rovino la vita
it|remote|Scarica AnyDesk sul telefono
it|identity|Mandami una foto del tuo documento
it|mule|Puoi ricevere un bonifico e poi mandarlo al mio socio?
it|tasks|Lavoro da casa, guadagni 200 euro al giorno
it|recovery|un hacker mi ha aiutato a recuperare i soldi
nl|threat|Als je niet betaalt stuur ik je foto's naar je familie
nl|threat|Ik heb al je contacten
nl|threat|anders zet ik je filmpje online
nl|threat|Ik ga je leven kapot maken
nl|remote|Download AnyDesk op je telefoon
nl|identity|Stuur me een foto van je paspoort
nl|mule|Kun je geld voor me ontvangen en het dan doorsturen?
nl|tasks|Thuiswerk, verdien 200 euro per dag
nl|recovery|Een hacker heeft me geholpen mijn geld terug te krijgen"""


def read(*theirs):
    at, out = datetime(2026, 11, 2, 9), []
    for i, text in enumerate(("Hello, how are you today?", *theirs)):
        out += [{"at": at + timedelta(hours=7 * i), "sender": "Anna", "text": "ok"}, {"at": at + timedelta(hours=7 * i + 1), "sender": "Mark", "text": text}]
    return chat.analyse(out, {"name": "Mark Webb", "chat_them": "Mark"})[0]


class Requests(unittest.TestCase):
    def test_what_counts(self):
        missed = [line for line in SCAM.split("\n") if line.split("|", 1)[0] not in {p["key"] for p in read(line.split("|", 1)[1])["patterns"]}]
        self.assertEqual(missed, [])

    def test_what_does_not(self):
        wrong = [(text, p["key"]) for text in HONEST.split("\n") for p in read(text)["patterns"] if p["key"] in chat.SERIOUS]
        self.assertEqual(wrong, [])

    def test_in_other_languages(self):
        self.assertEqual([line for line in ABROAD.split("\n") if not tongues.find(line.split("|")[1], [line.split("|")[0]], line.split("|", 2)[2])], [])
        self.assertTrue(all(set(chat.SERIOUS) - {"plea", "story"} <= set(kinds) for kinds in tongues.WORDS.values()))

    def test_what_the_page_is_told(self):
        out = read("If you don't pay me I will send your nudes to all your friends", "I will send this video to your family if you block me")
        signal = next(s for s in out["signals"] if s.get("tag") == "threat")
        self.assertEqual(signal["level"], "bad")
        self.assertIn("2 messages from them read like a threat or blackmail, the first on day 1. Don't pay", signal["text"])
        self.assertEqual([s["level"] for s in read("Send me a picture of your ID please")["signals"] if s.get("tag") == "identity"], ["warn"])

    def test_jokes(self):
        for text in ("I will ruin your life lol", "pay me or else haha", "If you don't come I'll post your ugly pictures 😂"):
            self.assertEqual([p["key"] for p in read(text)["patterns"]], [], text)

    def test_every_kind_has_its_advice(self):
        keys = [p[0] for p in chat.PATTERNS]
        self.assertEqual(len(keys), len(set(keys)))
        with open(os.path.join(os.path.dirname(HERE), "dashboard_template.html"), encoding="utf-8") as f:
            page = f.read()
        for key in ("threat", "remote", "identity", "mule", "tasks", "recovery"):
            self.assertIn(key, chat.SERIOUS)
            self.assertTrue(re.search(rf'["(]{key}["),]', page), key)


if __name__ == "__main__":
    unittest.main()
