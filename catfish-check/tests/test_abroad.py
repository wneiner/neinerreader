"""Scams that are spread over several messages, in the six languages that have their own list in abroad.txt, each next to an ordinary chat with the same words. All of them were written for this test."""

import os
import re
import sys
import unittest
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import abroad   # noqa: E402
import chat   # noqa: E402
import signs   # noqa: E402
import stretch   # noqa: E402
import tongues   # noqa: E402

SCAMS = {   # "> " is what the reader wrote
    "es": (("hola mamá, se me cayó el móvil al agua, este es mi número nuevo", "> ay hija, qué susto", "tengo que pagar una factura hoy y la app del banco no me deja entrar", "> ¿cuánto es?", "890, me los adelantas y te los devuelvo el lunes", "haz la transferencia inmediata porfa, no puedo hablar que estoy en clase"),
           ("buenas, vi tu anuncio de la bici, me la quedo", "> perfecto, son 150", "te hago un bizum ahora mismo", "> me sale una solicitud de 150, ¿eso qué es?", "es normal, tienes que aceptarla para recibir el dinero", "> pero pone que voy a enviar", "que no, dale a aceptar, así funciona"),
           ("mi tía es analista y me enseñó a invertir en cripto", "> yo de eso no entiendo", "te enseño, es muy fácil, empieza con 200", "ayer gané 640 en una hora", "> ¿y se puede sacar el dinero?", "claro, regístrate en la plataforma y te guío paso a paso")),
    "pt": (("oi mãe, troquei de número, salva esse aqui", "> oi filho, o que houve?", "meu celular caiu na água, tá na assistência", "preciso pagar um boleto hoje e o aplicativo do banco tá bloqueado", "> quanto é?", "1.340, faz um pix pra conta do meu amigo que amanhã te devolvo"),
           ("parabéns, vc foi selecionada para uma vaga de meio período", "é só curtir vídeos, 5 reais por tarefa", "> e como recebo?", "pra liberar o saque precisa completar o saldo de 120", "> já paguei 60 ontem", "essa é a última tarefa, depois vc saca tudo com 30% de comissão"),
           ("amor, sua encomenda ficou presa na alfândega", "> que encomenda?", "o presente que te mandei, tem dinheiro dentro", "a transportadora pede uma taxa de 680 pra liberar", "> não tenho isso tudo", "manda o que puder, quando eu chegar te devolvo tudo, não conta pra ninguém")),
    "fr": (("bonjour, service des fraudes de votre banque", "> bonjour, que se passe-t-il ?", "un virement de 940 est en attente sur votre compte", "vous allez recevoir un code, donnez-moi les chiffres pour l'annuler", "> ma fille dit que c'est louche", "c'est la procédure normale, faites vite avant midi"),
           ("mon amour, je suis bloqué à l'aéroport, on m'a volé mon portefeuille", "> mon dieu, ça va ?", "il me faut 300, tu peux prendre des recharges pcs au tabac", "> c'est beaucoup pour moi", "gratte et envoie-moi les codes, je te rembourse dès que je rentre", "n'en parle à personne, j'ai trop honte"),
           ("l'appartement est toujours libre, 540 charges comprises", "> je peux le visiter ?", "je suis à l'étranger pour le travail, je ne peux pas faire visiter", "vous versez la caution et je vous envoie les clés par colis", "> sans visite ?", "j'ai deux autres demandes, il faut réserver aujourd'hui")),
    "de": (("hallo mama, mein handy ist kaputt, das ist meine neue nummer", "> oh nein, was ist passiert?", "ins klo gefallen. ich muss heute noch eine rechnung überweisen und komm nicht ins online banking", "> wie viel denn?", "1.780, kannst du das für mich machen? bekommst es am montag zurück", "bitte echtzeitüberweisung, die iban ist von einer kollegin"),
           ("mein berater zeigt mir jeden abend die signale", "> verdient man da wirklich was?", "gestern 420 gewinn, ganz ohne risiko", "fang mit 250 an, ich zeig dir das schritt für schritt", "> und wenn ich das geld wieder brauche?", "dann lässt du es dir auszahlen, melde dich einfach auf der plattform an"),
           ("schatz ich sitze am flughafen fest, die karte ist gesperrt", "> was brauchst du?", "400 reichen, geh zur tankstelle und kauf gutscheine", "> das ist viel geld für mich", "schick mir die codes, ich geb es dir sofort zurück wenn ich da bin", "sag niemandem was, ich schäme mich so")),
    "it": (("ciao mamma, mi si è rotto il telefono, questo è il mio nuovo numero", "> oddio, e adesso?", "devo pagare una fattura entro oggi e l'app della banca non funziona", "> quanto devi pagare?", "970, mi fai un bonifico istantaneo? te li ridò lunedì", "non posso parlare, sono in riunione"),
           ("tesoro il pacco per te è fermo in dogana", "> quale pacco?", "il regalo, dentro ci sono anche dei soldi", "il corriere chiede una tassa di 390 per sbloccarlo", "> non ho tutti questi soldi", "manda quello che puoi, ti restituisco tutto appena arrivo, ma non dirlo a nessuno"),
           ("salve, sono dell'ufficio antifrode della sua banca", "> buongiorno, mi dica", "c'è un pagamento sospetto di 880 sul suo conto", "le arriva un codice, me lo legga così lo blocchiamo", "> mio figlio dice di non dare codici", "è la procedura, signora, faccia presto o perde tutto")),
    "nl": (("hoi mam, mijn telefoon is kapot, dit is mijn nieuwe nummer", "> ach nee, hoe kan dat nou", "in het water gevallen. ik moet vandaag een rekening betalen maar kan niet inloggen bij de bank", "> hoeveel is het?", "1.150, kun jij dat voorschieten? je krijgt het maandag terug", "kan nu niet bellen, zit in een vergadering"),
           ("goedemiddag, u spreekt met de fraudeafdeling van uw bank", "> is er iets aan de hand?", "er staat een verdachte overboeking van 860 klaar", "installeer even anydesk, dan kijk ik met u mee", "> mijn zoon zegt dat ik dat niet moet doen", "dit is de standaard procedure, u moet het geld snel naar een veilige rekening overmaken"),
           ("lieverd, mijn coach heeft me geleerd hoe je belegt in crypto", "> klinkt ingewikkeld", "het is heel makkelijk, begin met 300", "ik heb vorige week 1.400 winst gemaakt", "> kan ik dat er ook weer uit halen?", "tuurlijk, maak een account op het platform, ik help je stap voor stap")),
}
FRIENDS = {
    "es": (("mamá, ya tengo móvil nuevo, mismo número", "> menos mal", "me costó 210 en la tienda del barrio", "> ¿vienes a comer el domingo?", "sí, llevo el postre", "pues nos vemos el domingo"),
           ("te hago un bizum por lo de la cena, ¿cuánto te debo?", "> 23 cada uno", "hecho, gracias por ir a recoger las entradas", "> de nada, nos vemos el viernes", "quedamos en la puerta a las 8"),
           ("estuve en el banco por la hipoteca", "> ¿y qué te dijeron?", "que en dos semanas saben algo, tengo que llevar las nóminas", "> es normal, a nosotros nos pasó igual", "luego me fui a correr con Marta")),
    "pt": (("mãe, cheguei no trabalho", "> que bom filho", "meu carro tá na oficina, vou de ônibus essa semana", "> quer que eu te busque hoje?", "quero sim, passa aqui às 6", "a oficina falou que fica 400"),
           ("rachamos o churrasco, deu 35 pra cada um", "> qual seu pix?", "é meu telefone mesmo", "> mandei", "valeu, a gente se vê no sábado", "leva a caixa de som"),
           ("a encomenda da vó chegou", "> o casaco?", "sim, paguei a taxa do correio, 18", "> te devolvo quando for aí", "relaxa, vem jantar domingo")),
    "fr": (("j'ai changé de banque, enfin", "> alors, contente ?", "oui la conseillère est sympa, ma carte arrive lundi", "> on se voit samedi ?", "oui je passe te chercher à 10h", "on mange chez ma mère après"),
           ("le billet de train est à 64, je prends les deux ?", "> oui, je te fais un virement", "merci, c'est réservé", "> on part à quelle heure ?", "7h12, je te rejoins à la gare", "prends ta carte de réduction"),
           ("l'appartement est au 3e, 610 avec les charges", "> on peut visiter quand ?", "samedi à 14h, le propriétaire sera là", "> super, on apporte le dossier", "oui, les fiches de paie et la pièce d'identité")),
    "de": (("mama, neues handy ist da, die nummer bleibt gleich", "> schön, was hat es gekostet?", "280 im angebot", "> kommst du am sonntag zum essen?", "ja, ich bring kuchen mit", "bis sonntag, soll ich papa abholen?"),
           ("die karten für das konzert kosten 45 pro person", "> ich überweis dir meinen anteil", "danke, passt", "> wann treffen wir uns?", "um 7 vor der halle, ich hol dich ab wenn du magst"),
           ("war heute bei der bank wegen dem kredit fürs haus", "> und?", "sie brauchen noch die gehaltsabrechnungen", "> das war bei uns auch so", "nächste woche wissen wir mehr, ich geh jetzt laufen")),
    "it": (("mamma il telefono nuovo funziona benissimo", "> quanto l'hai pagato?", "230 in offerta", "> vieni a cena domenica?", "sì porto il dolce", "ci vediamo domenica allora"),
           ("la pizzeria viene 22 a testa", "> ti faccio un satispay", "grazie, arrivato", "> a che ora?", "alle 8, passo a prenderti io", "porta anche tua sorella"),
           ("il pacco della nonna è arrivato", "> il maglione?", "sì, l'ho ritirato alle poste, 9 di spedizione", "> te li do domenica", "ma figurati, vieni a pranzo")),
    "nl": (("mam, mijn nieuwe telefoon doet het, zelfde nummer", "> fijn, was hij duur?", "260 in de aanbieding", "> kom je zondag eten?", "ja gezellig, ik neem een taart mee", "tot zondag"),
           ("het huisje kost 95 per persoon", "> stuur maar een tikkie", "doe ik, iedereen heeft al betaald behalve Bas", "> hoe laat vertrekken we?", "9 uur, ik haal je op", "neem je zwemspullen mee"),
           ("was vandaag bij de bank voor de hypotheek", "> en?", "ze willen nog twee loonstroken zien", "> dat was bij ons ook zo", "volgende week weten we het, ik ga nu hardlopen")),
}


def read(lines):
    at, rows = datetime(2025, 3, 3, 10, 0), []
    for line in lines:
        at += timedelta(minutes=4)
        rows.append({"at": at, "sender": "Me" if line.startswith("> ") else "Sam", "text": line.removeprefix("> ")})
    return chat.analyse(rows, {"chat_them": "Sam", "my_timezone": "Europe/Madrid"})[0], rows


class Abroad(unittest.TestCase):
    def test_scams(self):
        for code, chats in SCAMS.items():
            for lines in chats:
                with self.subTest(code=code, chat=lines[0]):
                    self.assertTrue(any(p["level"] in ("warn", "bad") for p in read(lines)[0]["patterns"]))

    def test_friends(self):
        for code, chats in FRIENDS.items():
            for lines in chats:
                with self.subTest(code=code, chat=lines[0]):
                    self.assertEqual([p["label"] for p in read(lines)[0]["patterns"] if p["level"] != "info"], [])

    ONE_LINE = {
        "es": ("Acepta la solicitud para recibir el dinero", "Tiene que pasar sus ahorros a una cuenta segura", "Te va a llegar un código por sms, me lo pasas?"),
        "pt": ("Aceita a cobrança pra receber o pix", "A senhora precisa transferir o saldo para uma conta segura", "Vai chegar um código aí, me fala os números"),
        "fr": ("Validez la demande pour recevoir le virement", "Vous devez transférer vos économies sur un compte sécurisé", "Vous allez recevoir un code, lisez-le moi"),
        "de": ("Bestätige die Anfrage, damit das Geld ankommt", "Überweisen Sie alles auf ein sicheres Konto", "Sie bekommen gleich eine SMS mit einem Code, sagen Sie mir den"),
        "it": ("Accetta la richiesta per ricevere i soldi", "Deve spostare i risparmi su un conto sicuro", "Le arriva un codice, me lo legga"),
        "nl": ("Accepteer het verzoek om het geld te ontvangen", "Maak het saldo over naar een veilige rekening", "Je krijgt zo een code, stuur die even door", "Maak even 1 cent over zodat ik weet dat je echt bent")}
    NOT_THAT = {
        "es": ("Me llegó el código de la puerta, gracias", "Abrí una cuenta de ahorro en el banco", "Acepta la invitación del cumple"),
        "pt": ("Chegou o código de rastreio do pacote", "Aceita um café?", "Abri uma conta pra juntar pra viagem"),
        "fr": ("J'ai reçu le code de la porte, merci", "J'ai ouvert un compte épargne", "Accepte l'invitation pour samedi"),
        "de": ("Ich habe ein neues Konto eröffnet, ist sicher besser", "Kommt die Nummer 7 noch?", "Bestätige bitte den Termin am Montag"),
        "it": ("Mi è arrivato il codice del pacco", "Ho aperto un conto per le vacanze", "Conferma se vieni a cena"),
        "nl": ("Ik kreeg de code van de poort, dankjewel", "Ik heb een spaarrekening geopend", "Bevestig je even of je komt?")}

    def test_one_line_says_it(self):
        for code, lines in self.ONE_LINE.items():
            for line in lines:
                with self.subTest(line=line):
                    self.assertTrue(tongues.find("money", [code], line) or tongues.find("codes", [code], line))
        for code, lines in self.NOT_THAT.items():
            for line in lines:
                with self.subTest(line=line):
                    self.assertFalse(tongues.find("money", [code], line) or tongues.find("codes", [code], line))

    TRICKS = {   # fetching money or cards, a loan that costs first, a card to receive money, a cancellation in the app, what to tell the bank
        "es": ("Un agente pasará y recogerá las tarjetas en un sobre", "El préstamo está aprobado, solo hay que pagar el seguro antes", "Pon la tarjeta para recibir el dinero", "Confirme la cancelación en la app", "Si el banco te pregunta, di que es para un coche"),
        "pt": ("Um policial vai retirar o cartão num envelope", "O empréstimo sai hoje, é só pagar o seguro antes", "Coloca o cartão pra receber o dinheiro", "Confirme o cancelamento no aplicativo", "Se o gerente perguntar, diz que é pra reforma"),
        "fr": ("Un collègue vient récupérer la carte bancaire", "Le prêt est accordé, il faut payer l'assurance avant", "Mettez la carte pour recevoir l'argent", "Validez l'annulation dans l'application", "Si la banque te demande, dis que c'est pour des travaux"),
        "de": ("Ein Beamter holt den Schmuck in einer Tüte ab", "Für die Auszahlung vom Kredit ist vorab eine Versicherung fällig, einmalig 240", "Geben Sie die Karte ein, damit die Zahlung gutgeschrieben wird", "Bitte bestätigen Sie die Stornierung in der App", "Wenn die Bank fragt, sag es ist für die Küche"),
        "it": ("Un collega passa a ritirare la carta in una busta", "Il prestito è pronto, deve solo pagare prima la polizza", "Inserisci la carta per ricevere i soldi", "Confermi lo storno nella app", "Se la banca ti chiede, digli che è per i lavori"),
        "nl": ("Een collega haalt uw pinpas op in een envelop", "De lening is rond, u moet eerst de verzekering betalen", "Vul je pas in om het geld te ontvangen", "Bevestig de annulering in de app", "Als de bank vraagt waarvoor, zeg dan voor de keuken")}
    NO_TRICKS = {
        "es": ("El mensajero recoge el paquete mañana", "Pagamos el préstamo del coche en mayo", "En el banco me dijeron que tardan dos semanas", "La app me dice que el vuelo está cancelado", "Ana recoge a los niños y yo hago la cena"),
        "pt": ("O motoboy pega a pizza às 8", "Terminei de pagar o empréstimo do carro", "No banco falaram que demora duas semanas", "O aplicativo avisou do cancelamento do voo", "Minha colega busca as crianças hoje"),
        "fr": ("Le livreur passe chercher le colis demain", "On a fini de payer le prêt de la voiture", "À la banque ils m'ont dit deux semaines", "L'appli annonce l'annulation du train", "Ma collègue va chercher les enfants"),
        "de": ("Der Kurier holt das Paket morgen ab", "Der Kredit fürs Auto ist endlich abbezahlt", "Bei der Bank haben sie gesagt, zwei Wochen", "Die App zeigt, dass der Flug storniert ist", "Meine Kollegin holt die Kinder ab"),
        "it": ("Il corriere ritira il pacco domani", "Abbiamo finito di pagare il prestito della macchina", "In banca mi hanno detto due settimane", "L'app dice che il volo è cancellato", "La mia collega prende i bambini"),
        "nl": ("De koerier haalt het pakje morgen op", "De lening van de auto is eindelijk afbetaald", "Bij de bank zeiden ze twee weken", "De app zegt dat de vlucht geannuleerd is", "Mijn collega haalt de kinderen op")}

    def test_tricks(self):
        for lines, wanted in ((self.TRICKS, True), (self.NO_TRICKS, False)):
            for code, texts in lines.items():
                for text in texts:
                    with self.subTest(text=text):
                        self.assertEqual(any(tongues.find(kind, [code], text) for kind in ("money", "codes", "secrecy")), wanted)

    def test_a_promise_to_tell_nobody_is_no_order(self):
        for code, theirs, order in (("es", "Tranquila, no se lo digo a nadie", "No se lo digas a nadie"), ("pt", "Não conto pra ninguém, prometo", "Não conta pra ninguém"), ("fr", "Je ne le dis à personne, promis", "Ne le dis à personne"),
                                    ("de", "Ich sag niemandem was, versprochen", "Sag niemandem was"), ("it", "Non lo dirò a nessuno", "Non dirlo a nessuno"), ("nl", "Ik vertel het niemand", "Vertel het niemand")):
            self.assertIsNone(tongues.find("secrecy", [code], theirs), theirs)
            self.assertTrue(tongues.find("secrecy", [code], order), order)

    def test_ordinary_reasons(self):
        """An employer needs an account for the wages, a landlord a guarantee, an estate blocks an account, colleagues buy a present."""
        for code, kind, fine, scam in (("de", "money", "Wir brauchen von dir noch Steuer-ID, Krankenkasse und die IBAN für das Gehalt", "Schick mir deine IBAN und 300 Euro"),
                                       ("fr", "emergency", "La garantie locative va sur un compte bloqué à ton nom", "Mon compte est bloqué, j'ai besoin d'aide"),
                                       ("nl", "emergency", "Door de nalatenschap is zijn rekening geblokkeerd", "Mijn rekening is geblokkeerd"),
                                       ("pt", "money", "Vaquinha pro presente dela: vale presente da livraria, 20 cada um", "Compra um vale presente e me manda o código"),
                                       ("it", "fortune", "Hai vinto la lotteria?", "Hai vinto la lotteria, un premio di 850.000 euro")):
            self.assertIsNone(tongues.find(kind, [code], fine), fine)
            self.assertTrue(tongues.find(kind, [code], scam), scam)

    def test_every_list_has_every_sign(self):
        for code in abroad.LANGUAGES:
            self.assertEqual(set(signs.SIGNS) - set(abroad.signs(code)), {"sum", "crypto"}, code)
            self.assertLessEqual(set(abroad.signs(code)), set(signs.SIGNS), code)

    def test_nothing_matches_nothing(self):
        for code in abroad.LANGUAGES:
            for name, rx in abroad.signs(code).items():
                for text in ("", " ", "xyz", "12:30", "ok"):
                    self.assertIsNone(rx.search(text), f"{code} {name} {text!r}")

    def test_the_ways_people_type(self):
        for code, name, *texts in (("de", "you will", "ich überweis dir das", "ich ueberweis dir das"), ("de", "beg", "ich schäme mich", "ich schaeme mich", "ich schame mich"), ("fr", "love", "mon cœur", "mon coeur"), ("fr", "you will", "je t'envoie", "je tenvoie", "je t’envoie"),
                                   ("pt", "hush", "não conta pra ninguém", "nao conta p ninguem", "n conta pra ninguem"), ("es", "hush", "no se lo digas a nadie"), ("it", "you can't", "non ho tutti questi soldi", "nn ho tutti questi soldi"), ("nl", "hush", "vertel het niemand", "vertel t niemand")):
            for text in texts:
                self.assertTrue(abroad.signs(code)[name].search(tongues.bare(text.replace("\u2019", "'"))), text)

    def test_words_of_another_language_do_not_count(self):
        """"Rent", "mot" and "or" are ordinary words in French, "bail" is a lease."""
        self.assertNotIn("home", dict(stretch.words("je te rends la monnaie, le tenant du titre est en forme", ["fr"])).keys() - abroad.signs("fr").keys())
        french = {name: rx for name, rx in stretch.words("il a dit un mot et puis il est parti", ["fr"])}
        self.assertIs(french["invoice"], abroad.signs("fr")["invoice"])
        self.assertIsNone(french["invoice"].search("il a dit un mot et puis il est parti"))

    def test_english_chats_use_the_english_words(self):
        for spoken in ([], ["en"], ["en", "es"]):
            self.assertEqual([rx for _, rx in stretch.words("I will send you the money on Friday, is that ok with you?", spoken)], [v[4] for v in stretch.SIGNS.values()])

    def test_a_chat_in_two_languages(self):
        lines = ("I miss you so much", "> me too, how was your day?", "it was long and I am so tired", "> did you eat something?") + SCAMS["es"][0]
        self.assertTrue(stretch.look(read(lines)[1], "Sam"))

    def test_no_pattern_is_slow(self):
        import time
        for code in abroad.LANGUAGES:
            began = time.time()
            for text in ("a " * 750, "di " * 500, "no puedo " * 160, "ik heb " * 200, "ich habe das nicht " * 75, "1.000 " * 250):
                for rx in abroad.signs(code).values():
                    rx.search(text)
            self.assertLess(time.time() - began, 4, code)


if __name__ == "__main__":
    unittest.main()
