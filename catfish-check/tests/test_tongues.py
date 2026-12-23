"""Tests for chats that aren't in English: which language it is, the scam phrases of six of them, names and ages, and saying so when a language can't be read."""

import os
import re
import sys
import unittest
from datetime import datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

import aliases  # noqa: E402
import chat  # noqa: E402
import clues  # noqa: E402
import tongues  # noqa: E402

SCAM = """es|money|Mi amor, me puedes mandar 200 euros para el billete de avión?
es|money|necesito dinero para pagar el hospital, por favor ayúdame
es|money|Compra dos tarjetas de Steam de 100 y mándame la foto del código
es|money|envíalo a mi cuenta, te devuelvo todo la semana que viene
es|money|Tienes que pagar los gastos de aduana del paquete, son 850 dólares
es|money|préstame 300 pesos por favor, te lo juro que te los devuelvo
es|codes|Te va a llegar un código por SMS, mándamelo rápido
es|codes|dame el código de 6 dígitos que te enviaron
es|investment|Mi tío trabaja en una plataforma de inversión y gana todos los días
es|investment|Te enseño a invertir en criptomonedas, ganancias garantizadas
es|emergency|Mi hija está en el hospital y no puedo pagar la operación urgente
es|emergency|mi cuenta bancaria está bloqueada hasta que vuelva
es|offplatform|Mejor hablamos por WhatsApp, este es mi número
es|offplatform|escríbeme al telegram, aquí casi no entro
es|novideo|Mi cámara está rota, no puedo hacer videollamada
es|secrecy|No se lo digas a nadie, ni a tus hijos
es|persona|Trabajo en una plataforma petrolera en el Mar del Norte
es|persona|Soy viudo, mi difunta esposa murió de cáncer
es|lovebomb|Eres mi alma gemela, Dios te envió a mi vida
pt|money|Amor, você pode me mandar 500 reais para a passagem?
pt|money|preciso de dinheiro urgente para pagar o hospital
pt|money|compra um cartão da Google Play e me manda o código
pt|money|manda para minha conta que eu te devolvo segunda
pt|money|tem que pagar a taxa da alfândega para liberar o pacote
pt|money|me empresta 200 reais? te pago sexta
pt|codes|vai chegar um código no seu celular, me passa o código
pt|investment|Meu tio me ensinou trading, posso te ensinar a investir em cripto
pt|investment|é uma plataforma de investimento com lucro garantido
pt|emergency|Minha filha está no hospital e não consigo pagar a cirurgia
pt|emergency|minha conta foi bloqueada
pt|offplatform|vamos conversar pelo WhatsApp, é melhor
pt|offplatform|me chama no zap
pt|novideo|A câmera do meu celular está quebrada, não posso fazer chamada de vídeo
pt|secrecy|Não conta para ninguém, é o nosso segredo
pt|persona|Trabalho numa plataforma de petróleo
pt|persona|sou viúvo e tenho uma filha
pt|lovebomb|Você é minha alma gêmea, quero casar com você
fr|money|Mon amour, est-ce que tu peux m'envoyer 300 euros pour le billet ?
fr|money|J'ai besoin d'argent pour payer l'hôpital
fr|money|Achète deux recharges PCS de 150 euros et envoie-moi les codes
fr|money|il faut payer les frais de douane, 450 euros
fr|money|Peux-tu me prêter 200€ jusqu'à vendredi ?
fr|money|envoie l'argent sur mon compte
fr|codes|Tu vas recevoir un code par SMS, envoie-moi le code
fr|investment|Mon oncle gagne beaucoup sur une plateforme de trading, je peux t'apprendre à investir
fr|investment|des gains garantis chaque semaine
fr|emergency|Ma fille est à l'hôpital et je ne peux pas payer l'opération
fr|emergency|mon compte bancaire est bloqué
fr|offplatform|On peut continuer à parler sur WhatsApp ?
fr|offplatform|Voici mon numéro WhatsApp
fr|novideo|Ma caméra est cassée, je ne peux pas faire d'appel vidéo
fr|secrecy|N'en parle à personne, ça reste entre nous
fr|persona|Je travaille sur une plateforme pétrolière
fr|persona|je suis veuf depuis trois ans
fr|lovebomb|Tu es mon âme sœur, je veux passer ma vie avec toi
de|money|Schatz, kannst du mir 300 Euro für das Ticket schicken?
de|money|Ich brauche dringend Geld für das Krankenhaus
de|money|Kauf bitte zwei Steam-Karten und schick mir die Codes
de|money|Überweise es auf mein Konto, du bekommst alles zurück
de|money|Du musst die Zollgebühr bezahlen, 450 Euro
de|money|Kannst du mir 200€ leihen?
de|codes|Du bekommst gleich einen Code per SMS, schick mir den Code
de|investment|Mein Onkel arbeitet bei einer Trading-Plattform, ich kann dir zeigen wie man investiert
de|investment|garantierte Gewinne jede Woche
de|emergency|Meine Tochter liegt im Krankenhaus und ich kann die Rechnung nicht bezahlen
de|emergency|mein Konto ist gesperrt
de|offplatform|Lass uns auf WhatsApp weiterschreiben
de|offplatform|schreib mir auf Telegram
de|novideo|Meine Kamera ist kaputt, ich kann keinen Videoanruf machen
de|secrecy|Erzähl es niemandem, das bleibt unter uns
de|persona|Ich arbeite auf einer Bohrinsel in der Nordsee
de|persona|Ich bin Witwer, meine Frau ist vor drei Jahren gestorben
de|lovebomb|Du bist meine Seelenverwandte, ich will mein Leben mit dir verbringen
it|money|Amore, puoi mandarmi 300 euro per il biglietto?
it|money|Ho bisogno di soldi per pagare l'ospedale
it|money|Compra due carte Steam e mandami i codici
it|money|fammi una ricarica Postepay di 200 euro
it|money|devi pagare le spese doganali, 450 euro
it|money|mi presti 200 euro fino a venerdì?
it|codes|Ti arriva un codice via SMS, mandami il codice
it|investment|Mio zio lavora con una piattaforma di trading, ti insegno a investire
it|investment|guadagni garantiti ogni giorno
it|emergency|Mia figlia è in ospedale e non posso pagare l'operazione
it|emergency|il mio conto è bloccato
it|offplatform|Continuiamo a parlare su WhatsApp
it|offplatform|scrivimi su Telegram che qui non entro mai
it|novideo|La fotocamera è rotta, non posso fare videochiamate
it|secrecy|Non dirlo a nessuno, resta tra noi
it|persona|Lavoro su una piattaforma petrolifera
it|persona|sono vedovo da tre anni
it|lovebomb|Sei la mia anima gemella, voglio passare la mia vita con te
nl|money|Schat, kun je me 300 euro sturen voor het ticket?
nl|money|Ik heb dringend geld nodig voor het ziekenhuis
nl|money|Koop twee Steam-kaarten en stuur me de codes
nl|money|Maak het over naar mijn rekening, je krijgt alles terug
nl|money|Je moet de douanekosten betalen, 450 euro
nl|money|Kan je me 200 euro lenen?
nl|codes|Je krijgt een code per sms, stuur me die code
nl|investment|Mijn oom werkt bij een trading platform, ik kan je leren investeren
nl|investment|gegarandeerde winst elke week
nl|emergency|Mijn dochter ligt in het ziekenhuis en ik kan de rekening niet betalen
nl|emergency|mijn rekening is geblokkeerd
nl|offplatform|Laten we verder praten op WhatsApp
nl|offplatform|app me op Telegram
nl|novideo|Mijn camera is kapot, ik kan niet videobellen
nl|secrecy|Vertel het aan niemand, dit blijft tussen ons
nl|persona|Ik werk op een booreiland
nl|persona|ik ben weduwnaar met een dochter
nl|lovebomb|Je bent mijn zielsverwant, ik wil met je trouwen"""
# Things that people who mean no harm write, and that look a little like the above.
HONEST = """es|Ellos iban a la playa y yo me quedé en casa
es|Mi hermana está en el hospital, pero ya está mejor gracias a Dios
es|Le mando dinero a mi madre todos los meses
es|Me llamo Lucía y tengo 34 años
es|¿Pagamos la cena a medias? Mándame 20 euros por la cena
es|Trabajo con cámaras y hago vídeos de bodas
es|No le digas a mi hermano que perdí el partido
pt|Eles foram para a praia e eu fiquei em casa
pt|Mando dinheiro para minha mãe todo mês
pt|Meu primo investiu numa padaria
pt|Você pode pagar em dinheiro ou com cartão
pt|Adoro o código de cores do metrô
fr|J'envoie de l'argent à ma mère tous les mois
fr|Le code de la porte est 4512
fr|Mon oncle travaille à la douane depuis vingt ans
fr|Je suis allé à l'hôpital voir ma grand-mère
fr|J'ai besoin de vacances, pas d'argent
de|Ich überweise meiner Mutter jeden Monat Geld
de|Meine Kamera ist neu und macht tolle Bilder
de|Das Paket liegt beim Nachbarn
de|Mein Onkel arbeitet beim Zoll
de|Ich brauche dringend Urlaub
de|Kannst du mir das Salz geben?
it|Mando soldi a mia madre ogni mese
it|Il codice fiscale è sulla tessera
it|Mio zio lavora in dogana
it|Ho bisogno di una vacanza
it|Non posso venire stasera, sono in ospedale con mia nonna
nl|Ik stuur mijn moeder elke maand geld
nl|Mijn oom werkt bij de douane
nl|Ik heb dringend vakantie nodig
nl|De code van de voordeur is veranderd
nl|Kun je me het zout geven?"""


def rows(block):
    return [line.split("|") for line in block.split("\n")]


def talk(*theirs, name="Mark"):
    at, out = datetime(2026, 11, 2, 9), []
    for i, text in enumerate(theirs):
        out += [{"at": at + timedelta(hours=7 * i), "sender": "Anna", "text": "ok"}, {"at": at + timedelta(hours=7 * i + 1), "sender": name, "text": text}]
    return chat.analyse(out, {"name": name, "chat_them": name, "location": "Houston, TX"})[0]


class Phrases(unittest.TestCase):
    def test_scam_lines_are_found(self):
        missed = [f"{code} {kind}: {text}" for code, kind, text in rows(SCAM) if not tongues.find(kind, [code], text)]
        self.assertEqual(missed, [])

    def test_ordinary_lines_are_not(self):
        wrong = []
        for code, text in rows(HONEST):
            wrong += [f"{code} {kind}: {text}" for kind in tongues.WORDS[code] if (hit := tongues.find(kind, [code], text)) and not (kind == "money" and (chat.splitting_costs(text) or chat.harmless(text, hit)))]
            wrong += [f"English {key}: {text}" for key, _, _, rx in chat.PATTERNS if re.search(rx, text, re.I)]
        self.assertEqual(wrong, [])

    def test_the_place_fits_the_text(self):
        text = "Amor, ¿me puedes mandar 200 € para el avión?"
        hit = tongues.find("money", ["es"], text)
        self.assertEqual(text[hit.start():hit.end()], "puedes mandar 200 €")
        self.assertEqual(len(tongues.bare("Ångström İstanbul ß œ é")), len("Ångström İstanbul ß œ é"))


class Languages(unittest.TestCase):
    def test_which_one(self):
        for text, code in (("I just want to know how your day was", "en"), ("Hola, ¿cómo estás? Yo estoy muy bien, gracias", "es"), ("Olá, como você está? Eu estou muito bem", "pt"), ("Bonjour, je suis très content de te parler", "fr"), ("Hallo, ich bin gerade nach Hause gekommen und bin müde", "de"),
                           ("Ciao, come stai? Io sono molto stanco ma felice", "it"), ("Hoi, ik ben net thuis en ik heb honger", "nl"), ("Cześć, jak się masz? Ja jestem bardzo zmęczony", "pl"), ("Привет, как дела?", "ru"), ("你好,你今天怎么样", "zh"), ("今日はとても楽しかったです", "ja"), ("안녕하세요 오늘 어땠어요", "ko"), ("مرحبا كيف حالك اليوم", "ar"),
                           ("ok", ""), ("haha", ""), ("👍👍", "")):
            self.assertEqual(tongues.language(text), code, text)

    def test_a_chat_that_can_be_read(self):
        out = talk("Hola mi amor, ¿cómo estás? Yo estoy en el trabajo", "Me llamo Carlos Ruiz y tengo 45 años", "¿me puedes mandar 200 euros para el billete?", "No se lo digas a nadie, por favor", "Vivo en Houston pero soy de Sevilla")
        self.assertEqual(out["language"], {"code": "es", "name": "Spanish", "read": True})
        self.assertEqual({p["key"] for p in out["patterns"]}, {"money", "secrecy"})
        self.assertEqual([c["name"] for c in out["called"]], ["Carlos Ruiz"])
        self.assertEqual({t["label"] for t in out["told"]}, {"Age", "Where they live", "Where they are from"})

    def test_a_chat_that_can_not(self):
        out = talk("Cześć, jak się masz? Ja jestem w pracy", "Potrzebuję pieniędzy na bilet, czy możesz mi wysłać 200 euro?", "Nie mów o tym nikomu, to jest nasz sekret", "Kocham cię bardzo i chcę być z tobą")
        self.assertEqual(out["language"], {"code": "pl", "name": "Polish", "read": False})
        self.assertTrue(any("nothing in their messages was looked at for scam phrases" in s["text"] for s in out["signals"]))

    def test_a_language_nobody_told_it_about(self):
        out = talk("Habari yako mpenzi wangu, natumaini uko salama leo", "Naomba unitumie pesa kidogo kwa ajili ya hospitali", "Usimwambie mtu yeyote kuhusu jambo hili mpenzi", "Nakupenda sana na ninataka kukuona hivi karibuni")
        self.assertFalse(out["language"]["read"])

    def test_english_isnt_polish(self):
        for text in ("I want to go to Egypt an see pyramids", "Waiting to get off an go workout!", "I still like unicorns even though I am grown lol"):
            self.assertIn(tongues.language(text), ("en", ""), text)

    def test_english_says_nothing_about_it(self):
        out = talk("Hello my dear, how are you today?", "I am at work and it is very busy", "Hola!", "What did you have for dinner?")
        self.assertNotIn("language", out)

    def test_names_and_ages(self):
        for text, name in (("Me llamo María García y soy de Lima", "María García"), ("Je m'appelle Jean Dupont et j'habite à Lyon", "Jean Dupont"), ("Ich heiße Peter und komme aus Kiel", "Peter"), ("Mi chiamo Paolo Rossi", "Paolo Rossi"), ("Ik heet Jan de Vries", "Jan de Vries"), ("Meu nome é João Silva e moro em Recife", "João Silva"), ("Mam na imię Kasia", "Kasia")):
            self.assertEqual([x["name"] for x in aliases.self_names([(0, {"text": text, "at": None})], lambda m: "")], [name], text)
        for text, age in (("tengo 45 años", [45]), ("j'ai 38 ans", [38]), ("ich bin 51 Jahre alt", [51]), ("ho 29 anni", [29]), ("tenho 33 anos", [33]), ("ik ben 62 jaar", [62]), ("ich bin 45 Minuten zu spät", []), ("I am 45 years old", [45])):
            self.assertEqual(clues.ages(text), age, text)


if __name__ == "__main__":
    unittest.main()
