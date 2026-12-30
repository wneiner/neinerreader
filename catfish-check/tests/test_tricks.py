"""Well-known tricks by name, in seven languages. Every line was written for this test."""

import os
import sys
import time
import unittest
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import chat   # noqa: E402
import tricks   # noqa: E402


class Tricks(unittest.TestCase):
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
                    self.assertTrue(tricks.find(line, [code]))
        for code, lines in self.NOT_THAT.items():
            for line in lines:
                with self.subTest(line=line):
                    self.assertEqual(tricks.find(line, [code]), [])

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
                        self.assertEqual(bool(tricks.find(text, [code])), wanted)

    BY_NAME = {   # English, Spanish, Portuguese, French, German, Italian, Dutch
        "short of money": ("I'm $640 short this month, could you help me out?", 'Me faltan 350 para la clínica, ¿me los puedes prestar?', 'Me faltam 600 pro remédio, consegue me emprestar?', "Il me manque 480 pour l'hôtel, tu peux me les avancer ?", 'Mir fehlen noch 1.300 für die Rückreise, kannst du mir das leihen?', "Mi mancano 400 per l'affitto, me li puoi prestare?", 'Ik kom nog 300 euro tekort, kan ik dat van je lenen?'),
        "arrest unless paid": ('You will be arrested today unless you pay $3,400', 'Será detenido hoy si no paga la multa', 'Você vai ser preso hoje se não pagar a multa', "Vous serez arrêté aujourd'hui si vous ne payez pas", 'Sie werden heute verhaftet, wenn Sie nicht zahlen', 'Sarà arrestato oggi se non paga la multa', 'U wordt vandaag gearresteerd als u niet betaalt'),
        "bail": ('Your grandson is in custody. Bail is 9,500, a courier will collect it', 'Su nieto está detenido, la fianza son 9500 euros', 'Seu neto está preso, a fiança é de 9500', 'Votre petit-fils est en garde à vue, la caution est de 9500 euros', 'Ihr Enkel wurde verhaftet, die Kaution beträgt 9500 Euro', 'Suo nipote è stato arrestato, la cauzione è di 9500 euro', 'Uw kleinzoon is gearresteerd, de borg is 9500 euro'),
        "recorded you": ('I kept it. Your boss will like it. 800 and it disappears', 'Lo tengo todo grabado y la lista de tus seguidores, son 400', 'Gravei tudo e tenho seus contatos, 400 agora', "J'ai tout filmé et j'ai tes contacts, 400 maintenant", 'Ich hab alles aufgenommen und deine Kontakte, 400 heute', 'Ho registrato tutto e ho i tuoi contatti, 400 subito', 'Ik heb alles opgenomen en heb je contacten, 400 vandaag'),
        "uses your account": ("I'll pay you $400 if I can use your bank account for a weekend", '¿Me prestas tu cuenta? Te quedas con 200', 'Posso usar sua conta? Você fica com 200', 'Je peux utiliser ton compte ? Tu gardes 200', 'Kann ich dein Konto benutzen? Du behältst 200', 'Posso usare il tuo conto? Tieni 200', 'Mag ik je rekening gebruiken? Jij houdt 200'),
        "parcels for others": ('You receive parcels at home, change the label and take them to the post office', 'Recibes paquetes en casa, cambias la etiqueta y los llevas a correos', 'Você recebe pacotes em casa, troca a etiqueta e leva aos correios', "Tu reçois des colis, tu changes l'étiquette et tu les portes à la poste", 'Du bekommst Pakete nach Hause, klebst ein neues Etikett drauf und bringst sie zur Post', "Ricevi pacchi a casa, cambi l'etichetta e li porti in posta", 'Je krijgt pakketten thuis, plakt een nieuw etiket en brengt ze naar het postkantoor'),
        "carry a bag": ('Take the suitcase for my aunt. If they ask, say you packed it yourself', 'Lleva la maleta, y si preguntan di que la hiciste tú', 'Leva a mala, e se perguntarem diz que foi você que fez', "Prends la valise, et s'ils demandent dis que tu l'as faite", 'Nimm den Koffer mit, und wenn sie fragen, sag du hast ihn gepackt', "Porta la valigia, e se chiedono di' che l'hai fatta tu", 'Neem de koffer mee, en als ze vragen, zeg dat je hem zelf hebt ingepakt'),
        "prize costs": ('Congratulations, you won an iPhone! Just pay the postage with your card', '¡Has ganado un iPhone! Solo paga los gastos de envío', 'Você ganhou um iPhone! Só pague o frete', 'Vous avez gagné un iPhone ! Payez juste les frais de port', 'Du hast ein iPhone gewonnen! Zahl nur die Versandkosten', 'Hai vinto un iPhone! Paga solo le spese di spedizione', 'Je hebt een iPhone gewonnen! Betaal alleen de verzendkosten'),
        "fake support": ('This is Microsoft support, your computer has a virus. Press Windows and R and type what I say', 'Soporte de Microsoft, su ordenador tiene un virus. Pulse la tecla que le digo', 'Suporte da Microsoft, seu computador tem vírus. Digite o que eu falar', 'Support Microsoft, votre ordinateur a un virus. Tapez ce que je dis', 'Hier ist Microsoft, Ihr Computer hat einen Virus. Drücken Sie die Windows-Taste', 'Assistenza Microsoft, il suo computer ha un virus. Digiti quello che dico', 'Hier Microsoft, uw computer heeft een virus. Typ wat ik zeg'),
        "card to prove age": ('Sign up with your credit card to prove you are over 18', 'Regístrate con tu tarjeta para demostrar que eres mayor de edad', 'Cadastra com seu cartão pra provar que é maior de idade', 'Inscris-toi avec ta carte pour prouver que tu es majeur', 'Melde dich mit deiner Kreditkarte an, um zu beweisen, dass du volljährig bist', 'Iscriviti con la carta per dimostrare che sei maggiorenne', 'Meld je aan met je creditcard om te bewijzen dat je 18 bent'),
        "pet with extra costs": ('The puppy is ready. Shipping is 180, then the airline needs 320 for a crate', 'El cachorro está listo. El envío son 180 y la jaula 320', 'O filhote está pronto. O frete é 180 e a caixa 320', 'Le chiot est prêt. La livraison coûte 180 et la cage 320', 'Der Welpe ist bereit. Der Transport kostet 180 und die Box 320', 'Il cucciolo è pronto. Il trasporto costa 180 e la gabbia 320', 'De puppy is klaar. Het transport kost 180 en de bench 320'),
        "allowance costs first": ("I want to spoil you, 700 a week. Send 50 to my assistant first so I know you're loyal", 'Quiero mimarte, 700 por semana. Manda 50 primero a mi asistente', 'Quero te mimar, 700 por semana. Manda 50 primeiro pra minha assistente', "Je veux te gâter, 700 par semaine. Envoie 50 d'abord à mon assistante", 'Ich will dich verwöhnen, 700 die Woche. Schick zuerst 50 an meine Assistentin', 'Voglio viziarti, 700 a settimana. Manda prima 50 alla mia assistente', 'Ik wil je verwennen, 700 per week. Stuur eerst 50 naar mijn assistent'),
        "safe account":("Please move your savings to a safe account","Vamos a pasar su saldo a una cuenta segura","A senhora precisa passar o saldo para uma conta segura","Il faut transférer vos économies sur un compte sécurisé","Überweisen Sie Ihr Geld auf ein Sicherheitskonto","Deve trasferire i risparmi su un conto sicuro","U moet uw spaargeld overmaken naar een veilige rekening"),
        "read the code":("You will get a text with six digits, read them to me","Te llega un código, me lo pasas?","Vai chegar um código por sms, me passa ele","Tu vas recevoir un code, envoie-le moi","Du bekommst gleich eine SMS mit einem Code, schick mir den","Ti arriva un codice, me lo mandi?","Je krijgt een sms met een code, stuur die even door"),
        "approve to cancel":("Accept the reversal in your app please","Acepte la anulación en la app","Aprove o estorno no aplicativo","Validez l'annulation dans l'appli","Bestätigen Sie bitte das Storno in der App","Confermi lo storno nell'app","Bevestig de annulering in uw app"),
        "police fetch it":("An officer will come and collect the cash and your bank card","Un agente pasará a por las joyas","Um policial vai buscar o cartão e as joias","Un inspecteur passe récupérer vos bijoux","Ein Beamter in Zivil holt den Schmuck","Un maresciallo passa a ritirare i gioielli","Een rechercheur komt uw sieraden ophalen, de politie haalt uw pinpas"),
        "courier fetches it":("The courier will pick up the cash at six","Mi ayudante recoge el efectivo a las seis","O motoboy busca o dinheiro às seis","Le coursier vient chercher les espèces à six heures","Der Kurier holt das Bargeld um sechs","Il corriere ritira i contanti alle sei","De koerier haalt het geld om zes uur"),
        "card to receive":("Enter your card number so the money can be credited","Pon los datos de la tarjeta para que te llegue el dinero","Coloca os dados do cartão pra receber o valor","Entrez votre carte pour recevoir le paiement","Geben Sie die Kartennummer ein, damit das Geld gutgeschrieben wird","Inserisca la carta per ricevere i soldi","Vul uw pasnummer in om het geld te ontvangen"),
        "accept to receive":("Accept the request to get the money","Dale a aceptar para recibir el dinero","Aceita a cobrança pra receber o pix","Clique sur accepter pour recevoir l'argent","Klick auf annehmen, dann kommt das Geld","Clicca su accetta per ricevere i soldi","Klik op accepteren om het geld te ontvangen"),
        "cash machine":("Go to the ATM, there you can receive the payment","Vaya al cajero para cobrar, ahí recibe el pago","Vá ao multibanco para receber o dinheiro","Allez au distributeur pour recevoir le virement","Gehen Sie zum Geldautomaten, dort wird es Ihnen gutgeschrieben","Vada al bancomat per ricevere il pagamento","Ga naar de geldautomaat om het geld te ontvangen"),
        "coin machine":("Put the cash into the bitcoin machine at the gas station","Deposita el efectivo en el cajero de bitcoin y escanea esto","Vai na máquina de bitcoin e deposita as notas","Va à la borne bitcoin et mets les billets","Geh zum Bitcoin-Automaten und zahl das Bargeld ein","Vai allo sportello bitcoin e inserisci le banconote","Ga naar de bitcoin-automaat en stop het geld erin"),
        "one cent":("Send me 1 cent so I can verify you","Hazme un bizum de 1 céntimo para confirmar que eres real","Faz um pix de 1 centavo pra confirmar","Fais-moi un virement de 1 centime pour vérifier","Überweis mir einen Cent, damit ich sehe dass du echt bist","Mandami un centesimo per verificare","Stuur me 1 cent ter controle"),
        "scan with the bank":("Scan this QR with your bank app","Escanea el QR con la app de tu banco","Escaneia o QR com o app do seu banco","Scanne le QR avec l'appli de ta banque","Scann den QR-Code mit deiner Banking-App","Scansiona il QR con l'app della tua banca","Scan de QR-code met je bankapp"),
        "loan costs first":("The loan is ready, only the insurance has to be paid first","El préstamo está listo, solo falta pagar primero la comisión","O empréstimo está pronto, só precisa pagar a taxa antes","Le prêt est prêt, il faut régler d'abord les frais de dossier","Der Kredit ist bewilligt, vorab ist nur die Versicherung zu zahlen","Il prestito è pronto, deve pagare prima la polizza","De lening staat klaar, u moet eerst de verzekering betalen"),
        "pay to withdraw":("To withdraw your profit you first have to pay the tax","Para retirar las ganancias primero tienes que pagar el impuesto","Pra sacar o lucro primeiro precisa pagar o imposto","Pour retirer les gains il faut d'abord payer les taxes","Für die Auszahlung musst du erst die Steuer zahlen","Per prelevare devi prima pagare la tassa","Voor de uitbetaling moet je eerst de belasting betalen"),
        "curse":("There is a curse on you, I need candles to break it, they cost 300","Es un trabajo de brujería, con velas lo quito, sale en 300","É trabalho feito, com velas dá pra quebrar, fica 300","C'est un envoûtement, avec des bougies je peux le lever, ça coûte 300","Auf dir liegt ein Fluch, mit Kerzen kann ich ihn lösen, das kostet 300","È malocchio, con le candele lo posso togliere, costa 300","Er ligt een vloek op je, met kaarsen kan ik die verbreken, dat kost 300"),
        "what to tell the bank":("If the bank asks, say it's for a new kitchen","Si el banco te pregunta, di que es para la cocina","Se o gerente perguntar, fala que é pra cozinha","Si la banque demande, dis que c'est pour la cuisine","Wenn die Bank fragt, sag es ist für die Küche","Se la banca chiede, digli che è per la cucina","Als de bank ernaar vraagt, zeg dat het voor de keuken is"),
        "asks for leave":("My commander says you have to request my leave as my fiancee","Mi comandante dice que para el permiso tienes que solicitar tú, como prometida","Meu comandante disse que pra licença você precisa solicitar","Mon commandant dit que pour la permission tu dois faire la demande, tu écris au bureau","Mein Kommandeur sagt, den Urlaub muss die Verlobte beantragen","Il mio comandante dice che per il congedo la fidanzata deve scrivere","Mijn commandant zegt dat jij mijn verlof moet aanvragen"),
        "card numbers":("Scratch the back and send me a photo","Rasca la parte de atrás y mándame una foto de los códigos","Raspa a parte de trás e manda foto","Gratte les codes et envoie la photo","Rubbel die Codes frei und schick mir ein Foto","Gratta il retro e mandami la foto","Kras de codes open en stuur een foto"),
        "keeps you from the bank":("Please don't call your bank about this","No llames al banco por esto","Não liga pro banco por causa disso","N'appelle pas ta banque pour ça","Ruf bitte nicht bei der Bank an","Non chiamare la banca per questo","Bel niet met je bank hierover"),
        "paid too much":("I transferred too much by mistake, please send the rest back","Te envié de más por error, devuélveme la diferencia","Mandei a mais por engano, me devolve a diferença","J'ai envoyé trop par erreur, renvoie-moi la différence","Ich habe aus Versehen zu viel überwiesen, schick mir die Differenz","Ho mandato di più per sbaglio, rimandami la differenza","Ik heb per ongeluk te veel overgemaakt, stuur het verschil terug"),
        "pays per message":("Every message costs 1.50 on here","Cada mensaje cuesta créditos aquí","Cada mensagem custa créditos aqui","Chaque message coûte des crédits ici","Jede Nachricht kostet hier 1,50","Ogni messaggio costa crediti qui","Elk bericht kost hier credits"),
        "mentor who trades":("My uncle sends me trading signals every evening","Mi tío me manda señales de trading cada noche","Meu tio me manda sinais de trade toda noite","Mon oncle m'envoie des signaux de trading chaque soir","Mein Onkel schickt mir jeden Abend Trading-Signale","Mio zio mi manda i segnali di trading ogni sera","Mijn oom stuurt me elke avond signalen voor trading"),
        "keys after payment":("You pay the deposit and the keys come by courier","Pagas la fianza y te envío las llaves","Você paga a caução e eu envio as chaves","Vous payez la caution et j'envoie les clés","Sie überweisen die Kaution und ich schicke die Schlüssel","Lei paga la caparra e io spedisco le chiavi","U betaalt de borg en ik stuur de sleutels op"),
        "job costs first":("The training costs 90, you get it back with your first salary","El curso cuesta 90, te lo devolvemos con la primera nómina","O treinamento custa 90, a gente devolve no primeiro salário","La formation coûte 90, c'est remboursé avec le premier salaire","Die Schulung kostet 90, das erstatten wir mit dem ersten Gehalt","Il corso costa 90, lo rimborsiamo con il primo stipendio","De training kost 90, dat krijg je terug bij je eerste salaris"),
        "no protection":("Pay as friends and family and I send the tickets","Paga por amigos y familiares y te envío las entradas","Paga como amigos e familiares e envio os ingressos","Paye entre proches et je t'envoie les billets","Zahl per Freunde und Familie, dann schick ich die Tickets","Paga con amici e familiari e ti mando i biglietti","Betaal via vrienden en familie, dan stuur ik de tickets"),
        "booking check":("Your reservation is on hold, verify your card within 12 hours","Su reserva está pendiente, verifique la tarjeta en 12 horas","Sua reserva está pendente, verifique o cartão em 12 horas","Votre réservation est en attente, vérifiez votre carte sous 12 heures","Ihre Buchung ist offen, bitte verifizieren Sie Ihre Karte in 12 Stunden","La prenotazione è in attesa, verifichi la carta entro 12 ore","Uw boeking staat open, verifieer uw creditcard binnen 12 uur"),
        "stranger gives money":("I have cancer and want to donate my fortune, a sum of 900 thousand, to you","Tengo cáncer y quiero donar una suma de 900 mil a usted","Tenho câncer e quero doar uma soma de 900 mil","J'ai un cancer et je veux faire don d'une somme de 900 000","Ich habe Krebs und möchte mein Vermögen, 900.000, verschenken und Ihnen eine Schenkung über die Summe machen","Ho un tumore e voglio fare una donazione, una somma di 900 mila","Ik heb kanker en wil een bedrag doneren, een som van 900 duizend"),
        "found your money":("Your funds were traced, there is only a fee in advance","Su dinero fue localizado, solo hay una comisión por adelantado","Seu dinheiro foi localizado, só tem uma taxa","Vos fonds ont été retrouvés, il y a seulement des frais","Ihr Geld wurde gefunden, es fällt nur vorab eine Gebühr an","I suoi soldi sono stati recuperati, c'è solo una commissione","Uw geld is teruggevonden, er zijn alleen kosten vooraf"),
        "task needs a deposit":("For this task you deposit 80 and get it back with commission","En esta tarea depositas 80 y te devuelven con comisión","Nessa tarefa você deposita 80 e volta com comissão","Pour cette tâche tu déposes 80, c'est remboursé avec commission","Bei dieser Aufgabe musst du 80 einzahlen, die kommen mit Provision zurück","Per questo compito depositi 80 e ti ritorna con la commissione","Voor deze taak stort je 80, dat krijg je terug met commissie"),
        "refund needs a login":("Your tax refund is ready, please confirm your card","Su devolución de Hacienda está lista, confirme la tarjeta","Sua restituição está pronta, confirme os dados bancários","Votre remboursement des impôts est prêt, confirmez votre carte","Ihre Steuererstattung liegt bereit, bitte bestätigen Sie Ihre Kartendaten","Il suo rimborso è pronto, confermi i dati bancari","Uw teruggave staat klaar, bevestig uw bankgegevens"),
        "you paid":("I just sent the 450","Ya te mandé los 450","Já mandei os 450","Je t'ai envoyé les 450","Ich hab dir die 450 überwiesen","Ti ho mandato i 450","Ik heb je die 450 overgemaakt"),}

    EVERYDAY = {   # the same words, said by honest people
        "en": ("My savings account pays 4 percent now, is yours better?", "The door code is 4471, come on up", "I cancelled the approval request at work, sorry", "The police officer came to school to talk about bikes",
               "The courier left the parcel with a neighbour", "I got cash from the machine, let's split the taxi", "He bought bitcoin in 2017 and forgot the password", "Scan the QR code on the table to see the menu",
               "The loan for the car is paid off in March", "I had to pay tax on my profit from the flat", "They lit candles in the church for grandma", "The bank asked me for my passport again",
               "I asked my boss for leave in August", "Can you send me a photo of the back of the wardrobe?", "Don't call me while I'm at the bank", "I paid too much for these shoes", "Every message from you makes me smile",
               "My uncle keeps bees and sells honey", "The keys are under the mat, the deposit was paid by the landlord", "The training was hard but the job is fun", "Friends and family are all coming for the tickets we won",
               "I booked the room, the reservation is confirmed, card payment at check-in", "Grandpa had cancer, we made a donation to the clinic", "They found your wallet at the lost and found desk",
               "I have three tasks to finish before I can drop off the bottles for the deposit", "My tax refund came, let's go out for dinner", "Did you see I paid the parking?"),
        "es": ("Vino toda la familia y los amigos, faltan entradas", "Ya confirmé la reserva, pagamos allí con tarjeta", "Mi abuela tuvo cáncer, hicimos una donación al hospital", "Encontraron tu cartera en el bar", "Tengo mil tareas y el nivel de inglés baja"),
        "pt": ("Vieram amigos e família, comprei ingressos para todos ontem", "A reserva está confirmada, paga lá no hotel", "Minha avó teve câncer, fizemos uma doação para o hospital", "Acharam sua carteira no ônibus", "Tenho três tarefas da escola hoje"),
        "fr": ("Entre amis et en famille, on a pris les billets de train", "La réservation est confirmée, on paie sur place", "Ma tante a eu un cancer, on a fait un don à l'hôpital", "On a retrouvé ton portefeuille au café", "J'ai deux tâches à finir avant midi"),
        "de": ("Freunde und Familie kommen alle, die Karten hab ich ausgedruckt", "Die Buchung ist bestätigt, wir zahlen vor Ort", "Oma hatte Krebs, wir haben dem Krankenhaus etwas gespendet", "Dein Geldbeutel wurde im Bus gefunden", "Ich hab noch drei Aufgaben in Mathe",
               "Ich bringe die Pfandflaschen weg", "Der Handwerker kommt um acht und holt die alte Tür", "Hast du die Rechnung schon überwiesen?"),
        "it": ("Amici e parenti sono arrivati, i biglietti del treno li ho io", "La prenotazione è confermata, paghiamo lì", "Mia zia ha avuto un tumore, abbiamo fatto una donazione all'ospedale", "Hanno ritrovato il tuo portafoglio al bar", "Ho tre compiti da finire"),
        "nl": ("Vrienden en familie komen allemaal, ik heb de taart", "De boeking is rond, we betalen daar", "Oma had kanker, we hebben gedoneerd aan het ziekenhuis", "Je portemonnee is gevonden in de trein", "Ik heb nog drie taken voor school")}
    WARNINGS = {   # somebody warns of it, or tells what happened to somebody else
        "en": ("Careful, scammers say you should move your savings to a safe account", "My bank will never ask you to move your money to a safe account"),
        "es": ("Cuidado, los estafadores te piden pasar el dinero a una cuenta segura",), "pt": ("Cuidado com o golpe, eles pedem para passar o saldo para uma conta segura",),
        "fr": ("Attention, les escrocs demandent de transférer l'argent sur un compte sécurisé",), "de": ("Vorsicht, Betrüger sagen, man soll das Geld auf ein Sicherheitskonto überweisen",),
        "it": ("Attenzione, i truffatori dicono di trasferire i risparmi su un conto sicuro",), "nl": ("Pas op, oplichters vragen je om geld over te maken naar een veilige rekening",)}
    CODES = ("en", "es", "pt", "fr", "de", "it", "nl")

    def test_every_trick_has_a_line_in_every_language(self):
        self.assertEqual(set(self.BY_NAME), set(tricks.TRICKS))
        for name, lines in self.BY_NAME.items():
            self.assertEqual(len(lines), 7)
            for code, line in zip(self.CODES, lines):
                with self.subTest(trick=name, line=line):
                    self.assertIn(name, dict(tricks.find(line, [code], mine=name == "you paid")))

    def test_everyday_sentences_and_warnings_stay_quiet(self):
        for lines in (self.EVERYDAY, self.WARNINGS):
            for code, texts in lines.items():
                for text in texts:
                    with self.subTest(text=text):
                        self.assertEqual([n for n, _ in tricks.find(text, [code]) + tricks.find(text, [code], mine=True) if n != "you paid"], [])

    def test_every_trick_is_described(self):
        for name, (level, key, label, advice) in tricks.TRICKS.items():
            with self.subTest(trick=name):
                self.assertIn(level, ("bad", "warn", "info"))
                self.assertTrue(label[0].isupper() and not label.endswith(".") and len(advice) > 40 and not advice.endswith("."))
                self.assertTrue(key == "paid" or key in chat.BY_KEY, key)
        for code, rules in tricks._lists().items():
            self.assertEqual({n for n, _ in rules} - {"not"}, set(tricks.TRICKS), code)

    def chat(self, *lines, minutes=9):
        rows = [{"at": datetime(2025, 3, 3, 10) + timedelta(minutes=minutes * i), "sender": "Me" if line.startswith("me: ") else "Sam", "text": line.removeprefix("me: ")} for i, line in enumerate(lines)]
        return chat.analyse(rows, {"chat_them": "Sam", "chat_me": "Me", "my_timezone": "Europe/London"})[0]

    def test_the_page_gets_the_name_and_the_advice(self):
        out = self.chat("Good morning", "me: hi", "Please move your savings to a safe account")
        found = [p for p in out["patterns"] if p["key"] == "money"]
        self.assertEqual([(p["trick"], p["level"], p["count"], p["examples"][0]["n"]) for p in found], [("safe account", "bad", 1, 3)])   # once, not also as "asks for money"
        said = [s["text"] for s in out["signals"] if s.get("tag") == "trick safe account"]
        self.assertEqual(len(said), 1)
        self.assertIn(tricks.TRICKS["safe account"][3], said[0])

    def test_another_request_stays_next_to_the_trick(self):
        out = self.chat("Please move your savings to a safe account", "me: hm", "Then send me $400 in gift cards, I beg you")
        self.assertEqual({p.get("trick") for p in out["patterns"] if p["key"] == "money"} & {"safe account", None}, {"safe account", None})

    def test_said_in_two_messages(self):
        parts = ("Please move your savings", "to a safe account")
        self.assertTrue(any(p.get("trick") == "safe account" for p in self.chat(*parts, minutes=1)["patterns"]))
        self.assertFalse(any(p.get("trick") == "safe account" for p in self.chat(*parts, minutes=60)["patterns"]))

    def test_what_the_reader_says(self):
        self.assertEqual(self.chat("hello", "me: Please move your savings to a safe account, haha")["patterns"], [])
        paid = self.chat("Please move your savings to a safe account", "me: ok, I just sent the 4500")
        self.assertIn(("info", "paid"), [(p["level"], p["key"]) for p in paid["patterns"]])
        self.assertEqual(self.chat("The pizza was great", "me: I sent you 40 for it")["patterns"], [])   # nobody's business

    def test_your_account_for_the_salary_is_a_caution(self):
        for line in ("Ich brauche von dir nur noch deine IBAN für das Gehalt", "Necesito tu IBAN para la nómina", "Per lo stipendio mi serve il tuo IBAN"):
            with self.subTest(line=line):
                self.assertEqual([p["level"] for p in self.chat("Hallo", line)["patterns"] if p["key"] == "money"], ["warn"])
        self.assertIn("bad", [p["level"] for p in self.chat("Hallo", "Schick mir deine IBAN und 200 Euro für die Schulung")["patterns"]])

    def test_long_messages_are_quick(self):
        text = "please send the code to the bank account and pay the fee for the loan on the card " * 700
        start = time.time()
        tricks.find(text, self.CODES)
        self.assertLess(time.time() - start, 4)

    def test_the_page_helps_people_who_paid(self):
        with open(os.path.join(os.path.dirname(chat.__file__), "dashboard_template.html"), encoding="utf-8") as f:
            page = f.read()
        self.assertIn('id="paid-help"', page)
        self.assertIn('box.open = Boolean(pat("paid"))', page)


if __name__ == "__main__":
    unittest.main()
