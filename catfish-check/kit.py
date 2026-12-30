"""The report kit: ready texts for the police, the bank, the app and the companies behind a site, made only from what is in the case.

Nothing is sent. What the program can't know stands in [brackets] for the reader to fill in. The texts say what happened and what
public lists say. They never call anybody a criminal, because the photos and the name often belong to somebody who knows nothing of it.
"""

import re
from datetime import datetime

from common import host_of, plural

FBI_MOST = 3500          # letters in the FBI's "description of incident" (ic3.gov, 2026)
FBI_PAYMENTS = 10        # transactions on one FBI form
DEMANDS = ("money", "investment", "codes", "remote", "identity", "mule", "threat", "story")
WHAT = {"money": "asked me for money", "investment": "tried to get me to invest", "codes": "asked me for a login code", "remote": "tried to get into my phone or computer", "identity": "asked me for my identity papers or bank details",
        "mule": "asked me to pass on money or parcels", "threat": "threatened me", "story": "told me a story to get money"}
SPOKEN = "(voice message) "
AMOUNT = re.compile(r"(?:[$€£₹]\s?\d[\d,.]*\d|[$€£₹]\s?\d|\b\d[\d,.]*\s?(?:usdt|usdc|btc|eth|usd|eur|gbp|cad|aud|dollars?|euros?|pounds?|bucks|quid)\b)", re.I)
MAIL_HELP = (   # who takes complaints about an address, by the end of the address
    (("gmail.com", "googlemail.com"), "Google", "", "https://support.google.com/mail/contact/abuse"),
    (("proton.me", "protonmail.com", "pm.me"), "Proton", "abuse@proton.me", "https://proton.me/support/report-abuse"),
    (("outlook.com", "hotmail.com", "live.com", "msn.com"), "Microsoft", "abuse@outlook.com", ""),
)
POLICE = (("FTC (US)", "https://reportfraud.ftc.gov/"), ("Report Fraud (UK)", "https://www.reportfraud.police.uk/"), ("Canadian Anti-Fraud Centre", "https://antifraudcentre-centreantifraude.ca/report-signalez-eng.htm"),
          ("ReportCyber (Australia)", "https://www.cyber.gov.au/report-and-recover/report"), ("Every country in the EU (list by Europol)", "https://www.europol.europa.eu/report-a-crime/report-cybercrime-online"), ("India", "https://cybercrime.gov.in/"))


def day(s):
    """2026-12-04T... as "4 December 2026", which nobody reads the wrong way round."""
    try:
        d = datetime.strptime(str(s)[:10], "%Y-%m-%d")
    except ValueError:
        return ""
    return f"{d.day} {d.strftime('%B')} {d.year}"


def quote(text, most=180):
    text, spoken = " ".join(str(text or "").split()), ""
    if text.startswith(SPOKEN):
        text, spoken = text[len(SPOKEN):], "in a voice message, "
    if len(text) > most:
        text = text[:most].rsplit(" ", 1)[0].rstrip(" .,;:") + "…"
    return spoken + '"' + text.replace('"', "'") + '"'


def listed(words):
    words = list(dict.fromkeys(w for w in words if w))
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1] if words else ""


def demands(chat):
    """What they asked for, in the order it came: [(kind, date, their words)], each message once."""
    best = {}
    for p in (chat or {}).get("patterns") or []:
        if p.get("key") not in DEMANDS or p.get("level") not in ("bad", "warn"):
            continue
        for x in p.get("examples") or []:
            old = best.get(x.get("n"))
            rank = (p["level"] == "bad", p["key"] == "threat", p["key"] != "story")
            if not old or rank > old[0]:
                best[x.get("n")] = (rank, p["key"], x.get("at"), (SPOKEN if x.get("spoken") else "") + str(x.get("text")))
    rows = sorted(best.values(), key=lambda b: str(b[2]))
    strong = [r for r in rows if r[0][0]]
    return [(k, at, text) for _, k, at, text in (strong or rows)]


def wanted(chat, most=12):
    """What they did, in words: "asked me for money and threatened me"."""
    ps = [p for p in (chat or {}).get("patterns") or [] if p.get("key") in WHAT and p.get("level") in ("bad", "warn")]
    ps = [p for p in ps if p["level"] == "bad"] or ps
    ps.sort(key=lambda p: (p["key"] != "threat", p.get("n") or 0))   # a threat is what matters most
    return listed(list(dict.fromkeys(WHAT[p["key"]] for p in ps))[:most])


def paid(chat):
    return sorted(((x.get("at"), x.get("text")) for p in (chat or {}).get("patterns") or [] if p.get("key") == "paid" or p.get("trick") == "you paid" for x in p.get("examples") or []), key=lambda x: str(x[0]))


def bad_sites(links):
    """Sites they sent that a list or a safety filter warns of, and the ones that promise what nobody can."""
    return [l for l in links or [] if l.get("domain") and l.get("expanded", True) and not l.get("invite") and l.get("source") != "email" and (l.get("rank") or 10**9) > 100_000
            and any(s.get("level") == "bad" and s.get("tag") == "reports" for s in l.get("signals") or [])]


def money_to(chat, enrich, case):
    """Where the money was to go."""
    found = (chat or {}).get("found") or {}
    values = lambda k: [str(x.get("value")) for x in found.get(k) or []]   # noqa: E731
    out = [f"Account holder: {n}" for n in values("payees")]
    seen = set()
    for a in (enrich or {}).get("ibans") or []:
        number = str(a.get("iban") or "")
        seen.add(re.sub(r"\W", "", number))
        out.append(f"{a.get('what') or 'IBAN'}: {number}" + (f" ({', '.join(x for x in (a.get('bank'), a.get('country')) if x)})" if a.get("bank") or a.get("country") else ""))
    out += [f"IBAN: {v}" for v in values("ibans") if re.sub(r"\W", "", v) not in seen] + [f"US routing number: {v}" for v in values("routings") if v not in seen] + [f"Cash App: {v}" for v in values("cashtags")] + values("payments")
    known = {w.get("address"): w for w in (enrich or {}).get("wallets") or []}
    for v in dict.fromkeys(list(known) + values("wallets") + list(case.get("wallets") or [])):
        chain = (known.get(v) or {}).get("chain")
        out.append("Crypto wallet" + (f" ({chain})" if chain else "") + f": {v}" + (" (a character in it seems wrong, compare it with the message)" if (known.get(v) or {}).get("wrong") else ""))
    return list(dict.fromkeys(out))


def who_they_are(case, chat, enrich):
    """What I know them by."""
    found = (chat or {}).get("found") or {}
    e = enrich or {}
    values = lambda k: [str(x.get("value")) for x in found.get(k) or []]   # noqa: E731
    phones = list(dict.fromkeys(filter(None, [case.get("phone")] + values("phones"))))
    mails = list(dict.fromkeys(filter(None, [case.get("email"), (e.get("headers") or {}).get("from"), (e.get("headers") or {}).get("reply_to")] + values("emails"))))
    rows = [("Name they use", case.get("name")), ("Other names in the chat", listed([x.get("name") for x in (chat or {}).get("called") or [] if x.get("name") and x.get("name") != case.get("name")][:4])),
            ("Username", ", ".join(case.get("usernames") or [])), ("Profile", case.get("profile_url")), ("Phone", ", ".join(dict.fromkeys(phones[:4]))), ("Email", ", ".join(mails[:4])),
            ("Sites and links they sent", ", ".join(dict.fromkeys(l.get("domain") or l.get("input") or "" for l in e.get("links") or [] if l.get("source") != "email"))[:400])]
    return [f"{k}: {v}" for k, v in rows if v]


def checked(enrich):
    """What public lists and registers say about what they sent. Each line names its source."""
    out = []
    for l in (enrich or {}).get("links") or []:
        name = l.get("domain") or l.get("input") or ""
        says = [s["text"] for s in l.get("signals") or [] if s.get("level") == "bad" and s.get("tag") == "reports"][:4]
        if l.get("registered") and (says or l.get("source") == "chat") and (l.get("rank") or 10**9) > 100_000:
            says.append(f"The address was registered on {day(l['registered'])}")
        out += [f"{name}: {s}" for s in says]
    for w in (enrich or {}).get("wallets") or []:
        out += [f"Wallet {w.get('address')}: {s['text']}" for s in w.get("signals") or [] if s.get("level") == "bad" and s.get("tag") == "reports"][:2]
    return out


def opening(case, chat):
    name, where = case.get("name"), case.get("platform") or "[the app or site where you met]"
    text = f"I was in contact with a person on {where}" + (f" who uses the name {name}." if name else ".")
    c = chat or {}
    if c.get("first") and c.get("last"):
        a, b = day(c["first"]), day(c["last"])
        text += f" I have {plural(c.get('count') or 0, 'message')} from {a}" + (f" to {b}." if a != b else ".")
    else:
        text += " It started on [date]."
    said = [f"that their work is \"{case['occupation']}\"" if case.get("occupation") else "", f"that they live in {case['location']}" if case.get("location") else ""]
    if any(said):
        text += f" They told me {listed(said)}."
    return text


def fit(blocks, most):
    """Joins (how important, text). What matters least is left out first when there isn't room for all of it."""
    left = [b for b in blocks if b[1]]
    size = lambda: sum(len(t) + 2 for _, t in left) - 2   # noqa: E731
    while most and size() > most and len(left) > 1:
        low = min(range(len(left)), key=lambda i: (left[i][0], i))
        lines = left[low][1].split("\n")
        if len(lines) > 2:   # a list loses its last line first
            left[low] = (left[low][0], "\n".join(lines[:-1]))
        else:
            left.pop(low)
    text = "\n\n".join(t for _, t in left)
    return text if not most or len(text) <= most else text[:most - 1].rsplit(" ", 1)[0] + "…"


def bullet(title, lines):
    return "\n".join([title] + ["- " + x for x in lines]) if lines else ""


def statement(case, chat, enrich, most=0):
    asked, sent = demands(chat), paid(chat)
    asked_lines = [f"{day(at)}: {quote(text)}" for _, at, text in asked[:12]]
    sent_lines = [f"{day(at)}, I wrote: {quote(text, 120)}" for at, text in sent[:FBI_PAYMENTS]]
    kinds = wanted(chat)
    return fit([
        (9, opening(case, chat)),
        (8, f"This person {kinds}." if kinds else "What happened: [in a few sentences, in the order it happened]"),
        (6, bullet("Their words, by date:", asked_lines)),
        (7, bullet("What I sent:", sent_lines + ["[Total amount, and how you paid]"]) if sent else "I sent: [amount, date and how you paid, or \"nothing\"]"),
        (7, bullet("Where the money was to go:", money_to(chat, enrich, case)[:8])),
        (8, bullet("What I know them by:", who_they_are(case, chat, enrich))),
        (4, bullet("What public lists and registers say:", checked(enrich)[:8])),
        (3, "The name and photos may belong to somebody who has nothing to do with this."),
        (2, "I kept the messages, pictures and files unchanged, with a list of their SHA-256 fingerprints, and can hand them over."),
    ], most)


def transactions(chat, enrich, case):
    sent, to = paid(chat), money_to(chat, enrich, case)
    blocks = []
    for i, (at, text) in enumerate(sent[:FBI_PAYMENTS] or [("", "")], 1):
        money = AMOUNT.search(str(text or ""))
        blocks.append("\n".join([f"Payment {i}", f"Date and time: {day(at) + ' [check the date and add the time]' if at else '[date and time]'}", f"Amount and currency: {money.group(0) + ' [check]' if money else '[amount]'}", "How: [bank transfer, payment app, gift card, cash or crypto]",
                                 "From: [your bank, app or exchange, and the account]", "To: [the account, card or wallet, see below]", "Crypto only: [type of coin, and the transaction hash from your exchange or wallet]"]
                                + ([f"What I wrote that day: {quote(text, 140)}"] if text else [])))
    return "\n\n".join(blocks + [bullet("Accounts and wallets they named:", to)] if to else blocks)


def technical(enrich):
    e, out = enrich or {}, []
    h = e.get("headers") or {}
    if h:
        out.append(bullet("Email they sent" + (f" on {day(h.get('date'))}" if day(h.get("date")) else "") + ":", [f"{f['label']}: {f['value']}" for f in h.get("facts") or [] if f.get("label") in ("From", "Reply-To", "SPF", "DKIM", "DMARC", "First public IP", "Network", "Sender clock")]))
    for l in e.get("links") or []:
        if l.get("domain") and l.get("source") != "email" and l.get("registered"):
            facts = {f["label"]: f["value"] for f in l.get("facts") or []}
            out.append(bullet(f"Site {l['domain']}:", [f"Address they sent: {l.get('input')}"] + ([f"It leads to: {l['final']}"] if l.get("final") and host_of(l["final"]) != host_of("http://" + str(l.get("input")).split("://")[-1]) else [])
                              + [f"{k}: {facts[k]}" for k in ("Registered", "Registrar", "Hosted", "Page title", "Company number on it", "Email on it", "Number on it", "Wallet on it") if facts.get(k)]))
    for w in e.get("wallets") or []:
        out.append(bullet(f"Wallet {w.get('address')}" + (f" ({w['chain']})" if w.get("chain") else "") + ":", [f"{f['label']}: {f['value']}" for f in w.get("facts") or []][:6]))
    return "\n\n".join(x for x in out if x)


def build(case, chat, enrich):
    """{"why": why it is shown, or "", "reports": [...]}. why is empty when nothing in the case calls for a report. The page keeps it closed then."""
    c = chat if chat and not chat.get("error") and not chat.get("needs_them") else {}
    e = enrich or {}
    asked, sent, sites, to = demands(c), paid(c), bad_sites(e.get("links")), money_to(c, e, case)
    strong = [p for p in c.get("patterns") or [] if p.get("key") in DEMANDS and p.get("level") == "bad"]
    threat = any(p["key"] == "threat" for p in strong)
    why = ("They threatened you" if threat else "You wrote that you sent money" if sent and strong else f"In the chat they {listed([WHAT[p['key']] for p in strong][:3]).replace(' me ', ' you ').replace(' my ', ' your ')}".replace("threatened me", "threatened you") if strong
           else f"{sites[0]['domain']} is on a warning list" if sites else "")
    where = case.get("platform") or ""
    name = case.get("name") or "[the name they use]"
    sums = listed([m.group(0) for m in (AMOUNT.search(str(t or "")) for _, t in sent) if m][:5])
    out = []

    def add(key, title, who, text, links=(), mail="", subject="", hint="", most=0):
        if text:
            out.append({"id": key, "title": title, "who": who, "text": text, "links": [{"label": a, "url": b} for a, b in links], "mail": mail, "subject": subject, "hint": hint, "most": most})

    if sent or strong or to:
        add("bank", "Your bank or card company", "Call first, on the number on your card. This is what to say, and what to send afterwards" if sent else "Only if you paid something",
            "\n\n".join(x for x in [
                "I was tricked into a payment and ask you to act today.",
                bullet("The payment:", ["Date and time: " + (listed([day(at) for at, _ in sent][:5]) + " [check]" if sent else "[date and time]"), "Amount: " + (sums + " [check]" if sums else "[amount]"), "From: [your account or card]"] + (["To: [keep only what you paid to]"] + to[:6] if to else ["To: [the account or card]"])),
                bullet("Please:", ["try to call the payment back, and tell the bank that received it that this is about fraud", "stop any further payment to these accounts", "tell me whether my cards and login should be replaced", "give me a case number, and your answer in writing"]),
                f"How it came about: a person I met on {where or '[app or site]'} under the name {name} " + (wanted(c, 3) or "[what they asked for]") + ".",
                "[UK only] This was an authorised push payment scam. Please treat this as my claim for reimbursement.",
            ] if x), hint="The first hours count most")
    add("fbi", "FBI, for people in the US", "The box \"Description of Incident\" takes 3,500 characters", statement(case, c, e, FBI_MOST), [("ic3.gov", "https://www.ic3.gov/")], most=FBI_MOST,
        hint="The form can't be saved halfway and takes no files, so have everything ready first. They never call or write to ask for money, and people who say they are from IC3 are scammers")
    if sent or to:
        add("fbi-money", "FBI: the payments", f"One block for each payment. A form takes {FBI_PAYMENTS}", transactions(c, e, case), [("ic3.gov", "https://www.ic3.gov/")])
    add("fbi-more", "FBI: other information", "Technical details, for the box with that name", technical(e), [("ic3.gov", "https://www.ic3.gov/")])
    add("police", "Police and consumer offices elsewhere", "The same story without a limit. Choose the office of the country you live in", statement(case, c, e), POLICE)
    if to and any("wallet" in x.lower() for x in to):
        coins = [x for x in to if "wallet" in x.lower()]
        add("exchange", "The crypto exchange you paid from", "In its app or on its site, under Support or Help", "\n\n".join([
            "Subject: a wallet used for fraud",
            bullet("The address I was given:" if len(coins) == 1 else "The addresses I was given:", [x.split(": ", 1)[-1] + (f" {x[x.find('('):x.find(')') + 1]}" if "(" in x else "") for x in coins]),
            f"The person who gave me this address used the name {name} on {where or '[app or site]'} and " + (wanted(c, 3) or "[what they asked for]") + ".",
            "My payment: [date and time, amount, coin, transaction hash, or \"I didn't pay\"]",
            "Please mark the address, stop payments to it, and if the coins went to an account at an exchange, ask that exchange to freeze it. The police report number is [number].",
        ]), [("Report the wallet on Chainabuse too", "https://www.chainabuse.com/report")], hint="Exchanges act faster when there is a police report number")
    handle = ", ".join(case.get("usernames") or [])
    add("app", f"{where}, where you met" if where else "The app where you met", "In the app: open their profile, then Report. Do that before you unmatch or block, because the profile can disappear from your list",
        fit([(9, f"This account uses the name {name}" + (f" (username {handle})" if handle else "") + (f", {case['profile_url']}" if case.get("profile_url") else "") + "."), (8, f"The person {wanted(c, 4)}." if asked else "What happened: [in one or two sentences]"),
             (5, "\n".join(f"{day(at)}: {quote(t, 110)}" for _, at, t in asked[:2])), (6, "Please review the account. I can send the messages.")], 500), most=500)
    for s in sites[:3]:
        a = s.get("abuse") or {}
        facts = {f["label"]: f["value"] for f in s.get("facts") or []}
        proof = [x["text"] for x in s.get("signals") or [] if x.get("level") == "bad" and x.get("tag") == "reports"][:5]
        first = next((x for x in (c.get("found") or {}).get("links") or [] if x.get("value") == s.get("input")), None)
        add("site-" + s["domain"], f"The company behind {s['domain']}", (f"{a.get('name') or facts.get('Registrar')} registered the address" if a.get("name") or facts.get("Registrar") else "The company where the address is registered") + (f", phone {a['phone']}" if a.get("phone") else ""), "\n\n".join(x for x in [
            "Hello,",
            f"The domain {s['domain']}" + (f", registered on {day(s['registered'])}," if s.get("registered") else "") + " appears to be used for fraud. A person I met online sent me this address" + (f" on {day(first['at'])}" if first else "") + ".",
            bullet("What public sources say:", proof),
            "Please look into it under your rules on abuse. I can send the messages in which I was sent there.",
        ] if x), [("Tell Google too, so browsers warn people", "https://safebrowsing.google.com/safebrowsing/report_phish/")], mail=a.get("email") or "", subject=f"Abuse report: {s['domain']}",
            hint="Complaints are sometimes passed on to the owner of the site. Write from an address the person doesn't know, and leave out your name")
    addresses = list(dict.fromkeys(filter(None, [case.get("email"), (e.get("headers") or {}).get("reply_to")])))
    for mail in addresses[:2]:
        hit = next((m for m in MAIL_HELP if mail.lower().rsplit("@", 1)[-1] in m[0]), None)
        if hit and (asked or sent):
            add("mail-" + mail.lower(), f"{hit[1]}, about {mail}", "The company that runs this email address", f"The address {mail} is used by a person who " + (wanted(c, 3) or "[what they asked for]") + f". They use the name {name}. Please look into the account. I can send the emails with their headers.",
                [("How to report it there", hit[3])] if hit[3] else (), mail=hit[2], subject=f"Abuse report: {mail}")
    talk = " ".join(str(x.get("text")) for p in c.get("patterns") or [] for x in p.get("examples") or []) + " " + " ".join(str(l.get("input")) for l in e.get("links") or []) + " " + where
    if re.search(r"\btelegram\b|\bt\.me/", talk, re.I) and (asked or sent):
        add("telegram", "Telegram", "In the app: open the chat, tap the name at the top, then Report. Or send it to @notoscam there", f"The account {handle or name} on Telegram " + (wanted(c, 3) or "[what they did]") + ". Please look into it. I can send screenshots.",
            mail="abuse@telegram.org", subject="Report of an account")
    return {"why": why, "reports": out}
