"""Finds indicators in text. Works on text only: nothing is ever looked up, resolved or visited."""

import ipaddress
import re
from urllib.parse import urlsplit

TLDS = set(
    "com org net edu gov mil int info biz name io ai app dev cloud online site store shop xyz top club live click link "
    "icu buzz rest work fit tk ml ga cf gq zip mov vip win bid loan men date review stream download support help "
    "services finance bank email website space tech digital world today news agency center zone "
    "example test invalid in uk us eu de fr nl ru cn jp kr au ca br it es se no fi dk ch at be cz ro ua tr ir pk bd "
    "lk np bt sg my th vn id ph hk tw ae sa il za ng ke eg co me tv cc ws su to ly pw".split()
)
# Shared by countless unrelated messages, so they say nothing about an attack.
COMMON_DOMAINS = {
    "google.com", "gmail.com", "microsoft.com", "outlook.com", "office.com", "apple.com", "yahoo.com", "github.com",
    "cloudflare.com", "amazonaws.com", "facebook.com", "linkedin.com", "whatsapp.com", "youtube.com", "w3.org",
}
UPI_HANDLES = r"(?:ybl|ibl|axl|upi|paytm|ok(?:axis|hdfcbank|icici|sbi)|apl|yapl|demoupi)"

URL = re.compile(r"\b(?:https?|ftp)://[^\s<>\"'`]{3,480}", re.I)
EMAIL = re.compile(r"(?<![\w.+-])[\w.+-]{1,64}@(?:[a-z0-9-]{1,63}\.)+[a-z]{2,24}\b", re.I)
UPI = re.compile(rf"(?<![\w.+-])[\w.-]{{2,64}}@{UPI_HANDLES}\b(?!\.\w)", re.I)
IPV4 = re.compile(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.]*\d)")
HASH = re.compile(r"\b(?:[a-f0-9]{64}|[a-f0-9]{40}|[a-f0-9]{32})\b", re.I)
DOMAIN = re.compile(r"(?<![\w@.-])(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+([a-z]{2,24})\b(?!@)", re.I)


def refang(text: str) -> str:
    """Undo the usual ways of making a link unclickable, such as hxxp and [.]"""
    text = re.sub(r"\bhxxp", "http", text, flags=re.I)
    return re.sub(r"\[\.\]|\(\.\)|\[dot\]|\(dot\)", ".", text, flags=re.I).replace("[:]", ":").replace("[@]", "@")


def defang(value: str) -> str:
    return re.sub(r"^http", "hxxp", value.replace(".", "[.]"), flags=re.I)


def hostname(url: str) -> str:
    try:
        return (urlsplit(url).hostname or "").lower().rstrip(".")
    except ValueError:
        return ""


def is_ip(value: str) -> bool:
    try:
        ipaddress.ip_address(value)
        return True
    except ValueError:
        return False


def is_common(domain: str) -> bool:
    return any(domain == common or domain.endswith("." + common) for common in COMMON_DOMAINS)


def normalize(kind: str, value: str) -> str | None:
    """The one spelling stored for an indicator, or None if it is not valid."""
    value = refang(value.strip()).rstrip(".,;:!?)]}>'\"")
    if len(value) > 500 or not value or any(c.isspace() or not c.isprintable() for c in value):
        return None
    if kind == "url":
        host = hostname(value)
        if not URL.fullmatch(value) or not host:
            return None
        parts = urlsplit(value)
        query = f"?{parts.query}" if parts.query else ""
        return f"{parts.scheme.lower()}://{parts.netloc.lower()}{parts.path or '/'}{query}"
    value = value.lower()
    if kind == "ip":
        return str(ipaddress.ip_address(value)) if is_ip(value) else None
    if kind == "domain":
        match = DOMAIN.fullmatch(value)
        return value if match and not is_ip(value) and match[1] in TLDS else None
    pattern = {"hash": HASH, "email": EMAIL, "upi": UPI}.get(kind)
    return value if pattern and pattern.fullmatch(value) else None


def extract(text: str) -> list[dict]:
    text = refang(text)[:50_000]
    found: dict[tuple[str, str], None] = {}

    def add(kind: str, raw: str) -> None:
        if value := normalize(kind, raw):
            found[(kind, value)] = None

    for match in URL.findall(text):
        add("url", match)
        host = hostname(match)
        add("ip" if is_ip(host) else "domain", host)
    rest = URL.sub(" ", text)
    for match in EMAIL.findall(rest):
        add("email", match)
        add("domain", match.rsplit("@", 1)[1])
    rest = EMAIL.sub(" ", rest)
    for match in UPI.findall(rest):
        add("upi", match)
    for match in IPV4.findall(rest):
        add("ip", match)
    for match in HASH.findall(rest):
        add("hash", match)
    for match in DOMAIN.finditer(rest):
        add("domain", match[0])
    ordered = [{"type": kind, "value": value} for kind, value in found]
    return [i for i in ordered if not (i["type"] == "domain" and is_common(i["value"]))][:100]
