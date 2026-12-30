"""Well-known tricks that are told in a message or two, by name, in seven languages: the safe account, the code to read out, the card that is needed to receive money.

The words are in tricks.txt. A trick is only what somebody asks for, so the page names it, quotes it and says what to do. Everything happens on this computer.
"""

import functools
import re
from pathlib import Path

import abroad
import tongues

# name in tricks.txt: (level, kind of request as in chat.PATTERNS, what the page calls it, what to do)
TRICKS = {
    "safe account": ("bad", "money", "The \"safe account\" trick", "No bank and no police ever ask you to move money to another account to protect it. End the contact and call the number on your bank card"),
    "read the code": ("bad", "codes", "Wants the code you get by message", "Whoever has that code gets into your account or sends your money. Nobody honest needs it, not even a bank"),
    "approve to cancel": ("bad", "codes", "Wants you to approve a \"cancellation\" in your bank app", "What you approve there is a payment or a login. A bank can cancel without you"),
    "police fetch it": ("bad", "money", "Police or bank staff who come for money, cards or valuables", "Neither ever collects those. Don't open the door, and call the police on the number you look up yourself"),
    "courier fetches it": ("warn", "money", "Somebody is sent to fetch cash, cards or valuables", "What is handed over at the door is gone. If a bank, the police or somebody you never met sends the person, it's a scam"),
    "card to receive": ("bad", "money", "Your card or login is needed \"to receive money\"", "To be paid, an account number is enough. A card number, a PIN or a bank login only lets money out"),
    "accept to receive": ("warn", "money", "You have to accept something \"to receive money\"", "Read what your app says before you accept: a request takes money from you. A few transfer services do ask for it, so check with your bank"),
    "cash machine": ("bad", "money", "Sends you to a cash machine \"to be paid\"", "A cash machine can't take in a payment for you. What you key in there sends your own money"),
    "coin machine": ("bad", "money", "Sends you to a crypto machine", "No authority, bank or company takes payment that way, and what goes in can't be brought back"),
    "one cent": ("warn", "money", "A tiny payment to prove that you are real", "It's about the link: the page behind it can take your bank login. One cent proves nothing"),
    "scan with the bank": ("warn", "money", "Wants you to scan a code with your bank app", "Such a code can add somebody else's phone to your account or approve a payment. Only scan what you asked for yourself"),
    "loan costs first": ("bad", "fortune", "A loan that costs money first", "Real lenders take their costs out of the loan. Whoever wants money first has no loan to give"),
    "pay to withdraw": ("bad", "investment", "You have to pay before you can withdraw", "The balance on that page isn't real, and after this payment comes the next one. Real taxes and fees are taken out of the money"),
    "curse": ("warn", "pressure", "A curse or a ritual that costs money", "Fear is what is sold here, and it always takes one more payment. Talk to somebody you trust about it"),
    "what to tell the bank": ("warn", "secrecy", "Tells you what to say to your bank", "Banks ask because they have seen it before. Tell them the truth, all of it"),
    "asks for leave": ("bad", "story", "Leave from the army or a ship that you have to ask or pay for", "No army and no employer has a fianc\u00e9e or a friend apply for leave, let alone pay for it"),
    "card numbers": ("bad", "money", "Wants the numbers of gift or voucher cards", "Those numbers are cash, and can't be traced. No honest person or company wants to be paid that way"),
    "keeps you from the bank": ("warn", "secrecy", "Wants to keep you from your bank", "That is the call that would stop it. Use the number on your card"),
    "paid too much": ("warn", "mule", "Paid too much, and the rest has to be sent on", "The first payment often turns out to be stolen or bounces days later, and what you sent is gone. Send nothing on before your bank says it is final"),
    "pays per message": ("warn", "money", "A site where every message costs money", "On such sites people are often paid to keep you writing, and never meet anybody. Look up the site's terms"),
    "mentor who trades": ("warn", "investment", "A relative or teacher who knows what to buy", "It's how most fake trading platforms are introduced. The first small profits are paid out to win your trust"),
    "keys after payment": ("warn", "story", "Money first, and the keys come by post", "Don't pay for a home that you, or somebody you trust, haven't been inside. The photos are often taken from another ad"),
    "job costs first": ("warn", "tasks", "A job that costs money first", "Employers don't have you pay for training, papers or equipment. Look up the company and call it yourself"),
    "no protection": ("warn", "money", "Wants a payment without protection for something you buy", "Paid as \"friends and family\", the money can't be claimed back when nothing comes. Pay for goods, or on the spot"),
    "booking check": ("warn", "identity", "A hotel or travel site that wants your card checked again", "Even a message with the right name and dates can be fake, because hotels get hacked. Call the hotel, or look in the site's own app, and leave the link alone"),
    "stranger gives money": ("bad", "fortune", "A stranger who is ill and gives their money away", "Nobody leaves a fortune to somebody they found online. What follows is a fee for a lawyer or a court"),
    "found your money": ("bad", "recovery", "Lost money was \"found\", for a fee", "People who were cheated once are looked for with such offers. The real authorities don't charge for it"),
    "task needs a deposit": ("bad", "tasks", "Paid tasks where you have to put money in", "They pay a little at first. After that every step costs more than the last, and nothing comes back"),
    "refund needs a login": ("bad", "identity", "A refund that needs your card or bank login", "Tax offices and energy companies pay to an account number. They don't ask for a card or a login by message"),
    "short of money": ("warn", "money", "Is short of money and asks you", "Before you send anything to somebody you never met: ask yourself why it is you, and not their family, employer or bank. Money sent to a stranger almost never comes back"),
    "arrest unless paid": ("bad", "threat", "Threatens you with arrest, a fine or deportation", "No police, court, tax or immigration office does that by phone or chat, and \"digital arrest\" doesn't exist. Hang up, and call the office on a number you look up yourself"),
    "bail": ("bad", "money", "Money for bail or a court, because somebody is in trouble", "Call the person on the number you always had, or somebody close to them. No court sends a courier for cash"),
    "recorded you": ("bad", "threat", "Threatens to show a recording of you", "Don't pay, and stop answering. Paying brings the next demand. Keep the messages. What helps is under \"What to do now\""),
    "uses your account": ("bad", "mule", "Wants to use your bank account or card", "It's how stolen money is passed on, and the account holder is the one the police find. Don't lend an account, and send nothing on"),
    "parcels for others": ("bad", "mule", "Parcels to receive, relabel and send on", "Such goods are bought with stolen cards, and your address is the one on them. The wages don't come"),
    "carry a bag": ("bad", "mule", "Wants you to carry a bag for somebody", "People have gone to prison for years for what was hidden in such a bag. Never carry one you didn't pack yourself"),
    "prize costs": ("bad", "fortune", "A prize that costs postage or needs your card", "It's about the card: a small payment there often starts a costly subscription, or empties the card"),
    "fake support": ("bad", "remote", "Technical \"support\" that wants you to press keys or read out numbers", "Microsoft, Apple and banks don't call or write about viruses. With those keys or numbers a stranger gets into your computer"),
    "card to prove age": ("bad", "identity", "Your card is needed \"to prove your age\"", "A card proves no age. It gets charged every month, or its number is sold"),
    "pet with extra costs": ("warn", "money", "A pet you haven't seen, with one cost after another", "First comes the shipping, then a crate, then insurance. Go and see the animal, or leave it"),
    "allowance costs first": ("bad", "story", "Promises you an allowance, but you pay first", "Whoever wants to give you money doesn't need yours first"),
    "you paid": ("info", "paid", "You wrote that you sent money", "If you have never met them, call your bank or the card company today and say it was a scam. The first hours count most, and \"What to do now\" says what else helps"),
}
YOURS = {"pays per message", "you paid"}   # what the reader says counts too
_FRONT_DOOR = re.compile(r"\bdoors?\b")   # "door" is a Dutch word for something else
_CODE_FOR = re.compile(r"\b(?:gate|garage|wi-?fi|router|parcels?|packages?|lockers?|airbnb|hotel|discount|promo\w*|coupon|tickets?|netflix|spotify|disney\w*|hbo|prime|playstation|printer)\b")


@functools.lru_cache(maxsize=None)
def _lists():
    """{language: [(name, pattern)]}, with the "not" lines under the name "not"."""
    out, here = {}, None
    for line in (Path(__file__).parent / "tricks.txt").read_text(encoding="utf-8").splitlines():
        if line.startswith("["):
            code = line.strip("[]")
            here = out[code] = []
        elif ": " in line and not line.startswith("#"):
            name, rx = line.split(": ", 1)
            rx = abroad.plain(rx, code).replace(" ~~ ", r"\b.{0,150}?\b").replace(" ~ ", r"\b.{0,60}?\b")
            here.append((name, re.compile(rf"(?<!\w)(?:{rx})(?!\w)", re.S)))
    return out


def warns(plain, codes):
    """Whether a message warns of a trick or tells what happened to somebody else."""
    return any(name == "not" and rx.search(plain) for code in {"en", *codes} for name, rx in _lists().get(code, ()))


def find(text, codes=(), mine=False):
    """[(name, match)] for every trick in a message, each once. codes: the languages of the chat besides English. mine: the reader wrote it."""
    plain, out = tongues.bare(text.replace("\u2019", "'")), {}
    if len(plain) < 12:
        return []
    for code in ("en", *(c for c in codes if c != "en" and c in _lists())):
        about = None
        for name, rx in _lists()[code]:
            if name == "not" or name in out or (name not in YOURS if mine else name == "you paid") or not (hit := rx.search(plain)):
                continue
            if about is None:   # somebody warns of it or tells what happened to somebody else
                about = any(n == "not" and r.search(plain) for n, r in _lists()[code])
            if about:
                break
            if name == "read the code" and (tongues.YOURS_ALONE.search(plain) or _CODE_FOR.search(plain) or tongues.DOOR.search(plain) or code == "en" and _FRONT_DOOR.search(plain)):
                continue
            out[name] = hit
    return list(out.items())
