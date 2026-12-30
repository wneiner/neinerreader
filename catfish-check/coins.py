"""Crypto addresses: which coin one belongs to, and whether it was copied without a mistake. Nothing here goes online."""
import base64
import binascii
import hashlib
import re

B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
RIPPLE = "rpshnaf39wBUDNEGHJKLM4PQRST7VWXYZ2bcdeCg65jkm8oFqi1tuvAxyz"
BECH = "qpzry9x8gf2tvdw0s3jn54khce6mua7l"
SHAPES = (   # coin, how its addresses look
    ("Bitcoin", r"bc1[a-z0-9]{20,80}|[13][a-km-zA-HJ-NP-Z1-9]{25,34}"),
    ("Ethereum / EVM", r"0x[0-9a-fA-F]{40}"),
    ("Tron", r"T[1-9A-HJ-NP-Za-km-z]{33}"),
    ("Litecoin", r"ltc1[a-z0-9]{20,80}|[LM][a-km-zA-HJ-NP-Z1-9]{25,34}"),
    ("XRP", r"r[1-9A-HJ-NP-Za-km-z]{24,34}"),
    ("Dogecoin", r"D[5-9A-HJ-NP-U][1-9A-HJ-NP-Za-km-z]{32}"),
    ("Monero", r"[48][0-9AB][1-9A-HJ-NP-Za-km-z]{93}"),
    ("Solana", r"[1-9A-HJ-NP-Za-km-z]{43,44}"),
    ("TON", r"(?:EQ|UQ)[A-Za-z0-9_-]{46}"),
    ("Cardano", r"addr1[a-z0-9]{50,110}"),
    ("Stellar", r"G[A-Z2-7]{55}"))


def base58(text, alphabet=B58):
    """The bytes behind a base58 text, or b'' when a character doesn't belong."""
    n = 0
    for ch in text:
        if ch not in alphabet:
            return b""
        n = n * 58 + alphabet.index(ch)
    zeros = len(text) - len(text.lstrip(alphabet[0]))
    return b"\0" * zeros + n.to_bytes((n.bit_length() + 7) // 8, "big")


def _checked(text, versions, alphabet=B58):
    raw = base58(text, alphabet)
    return len(raw) == 25 and raw[0] in versions and hashlib.sha256(hashlib.sha256(raw[:-4]).digest()).digest()[:4] == raw[-4:]


def _bech(text):
    """The number a bech32 text ends up at: 1 for the older kind, 0x2bc830a3 for the newer one, anything else is a mistake."""
    head, _, data = text.rpartition("1")
    if not head or any(c not in BECH for c in data):
        return 0
    chk = 1
    for v in [ord(c) >> 5 for c in head] + [0] + [ord(c) & 31 for c in head] + [BECH.index(c) for c in data]:
        top, chk = chk >> 25, (chk & 0x1FFFFFF) << 5 ^ v
        for i, g in enumerate((0x3B6A57B2, 0x26508E6D, 0x1EA119FA, 0x3D4233DD, 0x2A1462B3)):
            chk ^= g if top >> i & 1 else 0
    return chk


def keccak256(data):
    """Ethereum's own hash. It isn't the SHA-3 that comes with Python."""
    mask, rate = (1 << 64) - 1, 136
    rol = lambda x, n: (x << n | x >> 64 - n) & mask if n else x   # noqa: E731
    pad = rate - len(data) % rate
    data = data + (b"\x81" if pad == 1 else b"\x01" + b"\0" * (pad - 2) + b"\x80")
    a = [[0] * 5 for _ in range(5)]
    for start in range(0, len(data), rate):
        for i in range(rate // 8):
            a[i % 5][i // 5] ^= int.from_bytes(data[start + 8 * i:start + 8 * i + 8], "little")
        lfsr = 1
        for _ in range(24):
            c = [a[x][0] ^ a[x][1] ^ a[x][2] ^ a[x][3] ^ a[x][4] for x in range(5)]
            d = [c[x - 1] ^ rol(c[(x + 1) % 5], 1) for x in range(5)]
            a = [[a[x][y] ^ d[x] for y in range(5)] for x in range(5)]
            x, y, held = 1, 0, a[1][0]
            for t in range(24):
                x, y = y, (2 * x + 3 * y) % 5
                held, a[x][y] = a[x][y], rol(held, (t + 1) * (t + 2) // 2 % 64)
            a = [[a[x][y] ^ (~a[(x + 1) % 5][y] & a[(x + 2) % 5][y]) for y in range(5)] for x in range(5)]
            for j in range(7):
                if lfsr & 1:
                    a[0][0] ^= 1 << (1 << j) - 1
                lfsr = (lfsr << 1 ^ (0x171 if lfsr & 0x80 else 0)) & 0xFF
    return b"".join(a[i % 5][i // 5].to_bytes(8, "little") for i in range(4))


def _crc16(data):
    return binascii.crc_hqx(data, 0)


def coin(address):
    """(coin, right). right is False when the check built into the address says a character is wrong, and None when it has no such check."""
    name = next((n for n, shape in SHAPES if re.fullmatch(shape, address)), "")
    right = None
    if name == "Bitcoin":
        right = _bech(address) == (1 if address[3] == "q" else 0x2BC830A3) if address.startswith("bc1") else _checked(address, (0, 5))
    elif name == "Litecoin":
        right = _bech(address) in (1, 0x2BC830A3) if address.startswith("ltc1") else _checked(address, (0x30, 0x32))
    elif name == "Tron":
        right = _checked(address, (0x41,))
    elif name == "Dogecoin":
        right = _checked(address, (0x1E,))
    elif name == "XRP":
        right = _checked(address, (0,), RIPPLE)
    elif name == "Cardano":
        right = _bech(address) == 1
    elif name == "Solana":
        right = None if len(base58(address)) == 32 else False
    elif name == "Ethereum / EVM":
        body = address[2:]
        if body not in (body.lower(), body.upper()):
            marks = keccak256(body.lower().encode()).hex()
            right = all(c.isdigit() or c.isupper() == (int(m, 16) > 7) for c, m in zip(body, marks))
    elif name == "TON":
        raw = base64.urlsafe_b64decode(address)
        right = _crc16(raw[:-2]) == int.from_bytes(raw[-2:], "big")
    elif name == "Stellar":
        raw = base64.b32decode(address)
        right = _crc16(raw[:-2]) == int.from_bytes(raw[-2:], "little")
    return name, right


def tidy(raw):
    """An address without what is pasted around it: "bitcoin:bc1...?amount=1", quotes, a full stop, a note behind it."""
    text = re.sub(r"[\u200b-\u200f\u2060\ufeff]", "", str(raw)).strip(" \t\r\n\"'`“”‘’«»<>()[]{}.,;:!?*…")
    text = re.sub(r"^[A-Za-z][A-Za-z0-9 ]{1,20}:\s*(?://)?(?:pay-)?", "", text)
    text = re.split(r"[?@\s]", text.strip(), maxsplit=1)[0].strip("\"'“”.,;:!?*…)")
    return text.lower() if re.fullmatch(r"(?:BC1|LTC1|ADDR1)[A-Z0-9]+", text) else text


def in_text(text, wallets):
    """The addresses in a message. wallets is the pattern for the kinds that can't be anything else. A code inside a link, like the one of a shared photo folder, only counts when its own check is right."""
    links = [m.span() for m in re.finditer(r"https?://\S+", text, re.I)]
    about = re.search(r"wallet|address|\bsol\b|solana|btc|bitcoin|\beth\b|usdt|usdc|tether|crypto|coin|litecoin|\bltc\b|doge|monero|\bxmr\b|\bsend|transfer|deposit|adress|direcci|endere|portefeuille|billetera|carteira", text, re.I)
    out = []
    for m in re.finditer(wallets, text):
        address = tidy(m.group(0))
        name, right = coin(address)
        inside = any(a <= m.start() < b for a, b in links)
        if name and (right or right is None and name != "Solana" or right is None and about and not inside or right is False and about and not inside):
            out.append(address)
    return list(dict.fromkeys(out))
