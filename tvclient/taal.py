"""Talen: Nederlands (de basis), Engels, Fries en Duits.

Wysevision vertaalt op het moment van tekenen: alles wat de Painter tekent of meet, gaat door tr().
De code zelf blijft Nederlands; de vertalingen staan in talen/teksten.txt, per tekst een blok:

    nl: Opnames
    en: Recordings
    fy: Opnames
    de: Aufnahmen

Wisselende teksten gebruiken plaatshouders: {a}, {b}, … in alle regels, bijvoorbeeld
"nl: Zender {a} bestaat niet". Wat een plaatshouder vangt, wordt zelf ook vertaald als dat kan
("Begint om {a}" met "morgen 20:00"). Ontbreekt een vertaling, dan blijft het Nederlands staan.
"""
import functools
import os
import re

# "Nederlands" met een harde spatie: als taalnaam nooit vertalen, als audiotaal wel ("Dutch")
LANGS = [("nl", "Nederlands\u00a0"), ("en", "English"), ("fy", "Frysk"), ("de", "Deutsch")]
OTHER = ("en", "fy", "de")          # de talen naast het Nederlands
FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "talen", "teksten.txt")
# Eigen verbeteringen (bijvoorbeeld van het Fries) op de Wyse zelf; gaan voor en blijven bij updates staan
LOCAL = "/var/lib/tvclient/talen/teksten.txt"

_lang = "nl"
_exact = {}          # taal → {nl: vertaling}
_patterns = {}       # taal → [(regex, namen, vertaling)]
_KEEP = {name for _, name in LANGS}      # de namen van de talen zelf nooit vertalen

DAYS = {
    "en": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
    "fy": ["moandei", "tiisdei", "woansdei", "tongersdei", "freed", "sneon", "snein"],
    "de": ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"],
}
NL_DAYS = ["maandag", "dinsdag", "woensdag", "donderdag", "vrijdag", "zaterdag", "zondag"]
NL_DAYS_SHORT = ["ma", "di", "wo", "do", "vr", "za", "zo"]
SHORT = {"en": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
         "fy": ["mo", "ti", "wo", "to", "fr", "so", "si"],
         "de": ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]}
NL_MONTHS = ["januari", "februari", "maart", "april", "mei", "juni", "juli", "augustus", "september",
             "oktober", "november", "december"]
NL_MONTHS_SHORT = ["jan", "feb", "mrt", "apr", "mei", "jun", "jul", "aug", "sep", "okt", "nov", "dec"]
MONTHS = {
    "en": ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
           "November", "December"],
    "fy": ["jannewaris", "febrewaris", "maart", "april", "maaie", "juny", "july", "augustus", "septimber",
           "oktober", "novimber", "desimber"],
    "de": ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober",
           "November", "Dezember"],
}
MONTHS_SHORT = {"en": ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
                "fy": ["jan", "feb", "mrt", "apr", "maa", "jun", "jul", "aug", "sep", "okt", "nov", "des"],
                "de": ["Jan", "Feb", "Mär", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"]}
_DATE_WORDS = {}
for _l in OTHER:
    w = {}
    for i, d in enumerate(NL_DAYS):
        w[d] = DAYS[_l][i]
        w[d.capitalize()] = DAYS[_l][i].capitalize()
    for i, d in enumerate(NL_DAYS_SHORT):
        w[d] = SHORT[_l][i]
        w[d.capitalize()] = SHORT[_l][i].capitalize()
    for i, m in enumerate(NL_MONTHS):
        w[m] = MONTHS[_l][i]
        w[m.capitalize()] = MONTHS[_l][i].capitalize()
    for i, m in enumerate(NL_MONTHS_SHORT):
        w.setdefault(m, MONTHS_SHORT[_l][i])
    rel = {"en": ("today", "tomorrow", "yesterday"), "fy": ("hjoed", "moarn", "juster"),
           "de": ("heute", "morgen", "gestern")}[_l]
    for nl, t in zip(("vandaag", "morgen", "gisteren"), rel):
        w[nl] = t
        w[nl.capitalize()] = t.capitalize()
    _DATE_WORDS[_l] = w
_DATE_RX = re.compile(r"\b(" + "|".join(sorted(_DATE_WORDS["en"], key=len, reverse=True)) + r")\b")
# Een datum: alleen datumwoorden, cijfers en tekens als "·", ":" en "-" (geen andere woorden)
_DATE_ONLY = re.compile(r"^(?:\s|[0-9:.,·\-–/]|" + _DATE_RX.pattern + r")+$")
_SEPS = (" · ", "  ·  ", " — ", "  ")


def load(paths=(FILE, LOCAL)):
    """Leest teksten.txt (en daarna de eigen verbeteringen). Een fout in een blok breekt niets: dat
    blok wordt overgeslagen."""
    exact = {lang: {} for lang in OTHER}
    pats = {lang: {} for lang in OTHER}         # per sjabloon: de laatste (eigen verbetering) wint
    blocks = []
    for path in ([paths] if isinstance(paths, str) else paths):
        try:
            with open(path, encoding="utf-8") as f:
                blocks += f.read().split("\n\n")
        except OSError:
            pass
    for block in blocks:
        entry = {}
        for line in block.splitlines():
            if line.startswith("#") or ":" not in line:
                continue
            k, _, v = line.partition(":")
            if k.strip() in ("nl",) + OTHER:
                entry[k.strip()] = v[1:] if v.startswith(" ") else v
        nl = entry.get("nl")
        if not nl:
            continue
        for lang in OTHER:
            t = entry.get(lang)
            if not t:
                continue
            if re.search(r"\{[a-j]\}", nl):
                names = re.findall(r"\{([a-j])\}", nl)
                rx = "^" + re.sub(r"\\\{([a-j])\\\}", lambda m: "(?P<%s>.*?)" % m.group(1), re.escape(nl)) + "$"
                try:
                    pats[lang][nl] = (re.compile(rx, re.S), names, t, len(re.sub(r"\{[a-j]\}", "", nl)))
                except re.error:
                    continue
            else:
                exact[lang][nl] = t
    pats = {lang: sorted(d.values(), key=lambda p: -p[3]) for lang, d in pats.items()}   # specifiekste eerst
    _exact.clear()
    _exact.update(exact)
    _patterns.clear()
    _patterns.update(pats)
    tr.cache_clear()


def set_language(code):
    global _lang
    code = code if code in ("nl",) + OTHER else "nl"
    if code != _lang:
        _lang = code
        tr.cache_clear()
    if code != "nl" and not _exact:
        load()


def language():
    return _lang


@functools.lru_cache(maxsize=8192)
def tr(s):
    """Vertaal een tekst naar de gekozen taal; onbekend blijft zoals het is."""
    if _lang == "nl" or not s or s in _KEEP:
        return s
    return _tr(s, 0)


def _tr(s, depth):
    hit = _exact[_lang].get(s)
    if hit is not None:
        return hit
    core = s.strip()
    if core != s and core:                       # spaties eromheen behouden
        t = _tr(core, depth)
        if t != core:
            i = s.index(core)
            return s[:i] + t + s[i + len(core):]
    for rx, names, out, _ in _patterns[_lang]:
        m = rx.match(s)
        if m:
            vals = {n: (_tr(m.group(n), depth + 1) if depth < 3 else m.group(n)) for n in names}
            try:
                return out.format(**vals)
            except (KeyError, IndexError, ValueError):
                return s
    for sep in _SEPS:                            # "Vandaag · 20:00": de stukken los vertalen
        if sep in s and depth < 3:
            parts = s.split(sep)
            return sep.join(_tr(p, depth + 1) if p else p for p in parts)
    if s.isupper() and len(s) > 1 and depth < 3:      # "OPNAME", "INGEPLAND": als gewone tekst vertalen
        for v in (s.lower(), s.capitalize()):
            t = _tr(v, depth + 1)
            if t != v:
                return t.upper()
    if s.endswith("…") and len(s) > 1:
        t = _tr(s[:-1], depth + 1)
        if t != s[:-1]:
            return t + "…"
    if _DATE_ONLY.match(s):
        words = _DATE_WORDS[_lang]
        return _DATE_RX.sub(lambda m: words.get(m.group(1), m.group(1)), s)
    return s
