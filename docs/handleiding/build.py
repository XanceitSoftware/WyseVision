"""Bouwt het Wysevision-boek (A4 en 17 x 24 cm) met reportlab.

    python3 build.py            # beide uitvoeren
    python3 build.py thuis      # Wysevision-handleiding.pdf: om zelf te printen, met omslag
    python3 build.py drukkerij  # druk/binnenwerk.pdf + druk/omslag.pdf: 3 mm afloop,
                                #   hoofdstukken rechts, gespiegelde marges, losse omslag met rug

Opties voor de drukkerij (omgevingsvariabelen):
    RUG_MM_PER_PAGINA=0.05      # papierdikte per pagina (90 g/m² ≈ 0,05 mm); vraag het je drukker
    SNIJTEKENS=1                # snijtekens buiten de afloop (alleen als de drukker erom vraagt)
"""
import os
import re
import sys

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.platypus import (BaseDocTemplate, CondPageBreak, Flowable, Frame, Image, KeepTogether,
                                NextPageTemplate, PageBreak, PageTemplate, Paragraph, Spacer, Table,
                                TableStyle)
from reportlab.platypus.doctemplate import ActionFlowable
from reportlab.platypus.tableofcontents import SimpleIndex, TableOfContents

from content import BOOK, GLOSSARY, INDEX_TERMS, VERSION

HERE = os.path.dirname(os.path.abspath(__file__))
F = os.path.join(HERE, "fonts")
for name, file in [("Inter", "Regular"), ("Inter-Medium", "Medium"), ("Inter-SemiBold", "SemiBold"),
                   ("Inter-Bold", "Bold"), ("Inter-ExtraBold", "ExtraBold"), ("Inter-Italic", "Italic")]:
    pdfmetrics.registerFont(TTFont(name, os.path.join(F, f"Inter-{file}.ttf")))
pdfmetrics.registerFontFamily("Inter", normal="Inter", bold="Inter-Bold", italic="Inter-Italic",
                              boldItalic="Inter-Bold")

NAVY = colors.HexColor("#080b10")
INK = colors.HexColor("#141b26")
TEAL = colors.HexColor("#1aa597")       # donkerder turkoois: leesbaar op wit
TEAL_L = colors.HexColor("#4fd1c5")
TEAL_BG = colors.HexColor("#e8f7f5")
AMBER_BG = colors.HexColor("#fff4e0")
AMBER = colors.HexColor("#b26a00")
GREY = colors.HexColor("#5b6675")
SOFT = colors.HexColor("#a7b4c4")
LINE = colors.HexColor("#d9dee5")
ROW = colors.HexColor("#f4f6f9")

W, H = A4
KLEIN = os.environ.get("BOEKMAAT") == "170x240"      # proef: boekformaat 17 x 24 cm in plaats van A4
if KLEIN:
    W, H = 170 * mm, 240 * mm


class Layout:
    """Maten voor één uitvoer. Drukkerij: afloop rondom en gespiegelde marges (binnen breder)."""
    def __init__(self, mode):
        self.mode = mode
        self.print = mode == "drukkerij"
        self.B = 3 * mm if self.print else 0
        self.inner = 25 * mm if self.print else 22 * mm
        self.outer = 19 * mm if self.print else 22 * mm
        self.top, self.bottom = 24 * mm, 20 * mm
        if KLEIN:
            self.inner = 21 * mm if self.print else 18 * mm
            self.outer = 15 * mm if self.print else 18 * mm
            self.top, self.bottom = 20 * mm, 18 * mm
        self.TW = W - self.inner - self.outer          # tekstbreedte
        self.PW, self.PH = W + 2 * self.B, H + 2 * self.B

    def left(self, page):
        """Linkermarge (vanaf de rand van het A4-vlak): rechterpagina = oneven = binnenkant links."""
        if not self.print:
            return self.inner
        return self.inner if page % 2 == 1 else self.outer


L = Layout("thuis")

# -- stijlen ---------------------------------------------------------------------
body = ParagraphStyle("body", embeddedHyphenation=1, fontName="Inter", fontSize=10 if KLEIN else 10.5, leading=14.5 if KLEIN else 15.5,
                      textColor=INK, spaceAfter=6 if KLEIN else 7)
lead = ParagraphStyle("lead", parent=body, fontSize=12, leading=18, textColor=INK, spaceAfter=10)
h1 = ParagraphStyle("h1", fontName="Inter-ExtraBold", fontSize=26, leading=31, textColor=INK, spaceAfter=10)
h2 = ParagraphStyle("h2", fontName="Inter-Bold", fontSize=15, leading=20, textColor=INK, spaceBefore=14,
                    spaceAfter=6, keepWithNext=1)
h3 = ParagraphStyle("h3", fontName="Inter-SemiBold", fontSize=11.5, leading=16, textColor=INK, spaceBefore=8,
                    spaceAfter=3, keepWithNext=1)
cap = ParagraphStyle("cap", fontName="Inter-Italic", fontSize=8.5, leading=12, textColor=GREY, spaceBefore=3,
                     spaceAfter=12, alignment=1)
bullet = ParagraphStyle("bul", parent=body, leftIndent=14, bulletIndent=2, spaceAfter=3)
cell = ParagraphStyle("cell", fontName="Inter", fontSize=8.8, leading=12, textColor=INK, embeddedHyphenation=1)
cellh = ParagraphStyle("cellh", fontName="Inter-SemiBold", fontSize=9, leading=12.5, textColor=colors.white,
                       embeddedHyphenation=1)
code = ParagraphStyle("code", fontName="Courier", fontSize=9, leading=12.5, textColor=INK, leftIndent=16,
                      firstLineIndent=-16)       # te lange regel: verder op de volgende, iets ingesprongen
box = ParagraphStyle("box", parent=body, fontSize=10, leading=14.5, spaceAfter=0)
dt = ParagraphStyle("dt", parent=body, fontName="Inter-Bold", spaceAfter=1, keepWithNext=1)
dd = ParagraphStyle("dd", parent=body, leftIndent=14, spaceAfter=8)
qst = ParagraphStyle("q", parent=body, fontName="Inter-SemiBold", fontSize=11, leading=15.5, spaceBefore=6,
                     spaceAfter=2, keepWithNext=1, textColor=INK)
toc_h = ParagraphStyle("toch", parent=h1)

# -- verwijzingen en register --------------------------------------------------------------
CHAPTER_NO = {}          # titel → hoofdstuknummer
for kind, *rest in BOOK:
    if kind == "chapter":
        CHAPTER_NO[rest[0]] = len(CHAPTER_NO) + 1
CHAPTER_NO["Woordenlijst"] = len(CHAPTER_NO) + 1
_INDEX = [(term, re.compile(pat, re.I)) for term, pat in INDEX_TERMS]
INDEX_SEEN = set()       # per hoofdstuk telt elk trefwoord één keer: het register blijft overzichtelijk


BREAK_SLASH = '/<font size="0.1"> </font>'      # breekplek na een / zonder zichtbare spatie


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def ref(m):
    title = m.group(1)
    if title not in CHAPTER_NO:
        raise SystemExit(f"Onbekende verwijzing [[{title}]]")
    n = CHAPTER_NO[title]
    return f'<a href="#ch-{n}" color="{TEAL.hexval()}">hoofdstuk {n}</a>'


def rich(s, index=True):
    """**vet**, *cursief*, `code`, [[Hoofdstuktitel]] → 'hoofdstuk N', plus registertags."""
    plain = s
    s = esc(s)
    # lange paden en adressen mogen na een / afbreken (onzichtbare breekruimte), niet midden in een woord
    s = re.sub(r"[^\s<>]{18,}", lambda m: m.group(0).replace("/", BREAK_SLASH) if "/" in m.group(0) else m.group(0), s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
    s = re.sub(r"(?<![\w*])\*(?!\*)(.+?)(?<!\*)\*(?![\w*])", r"<i>\1</i>", s)
    s = re.sub(r"`(.+?)`", r'<font name="Courier" size="9.5">\1</font>', s)
    s = re.sub(r"\[\[(.+?)\]\]", ref, s)
    if index:
        hits = [t for t, rx in _INDEX if t not in INDEX_SEEN and rx.search(plain)]
        INDEX_SEEN.update(hits)
        s = "".join(f'<index item="{esc(t)}"/>' for t in hits) + s
    return s


# -- losse onderdelen ------------------------------------------------------------------------
class ChapterMark(Flowable):
    """'HOOFDSTUK 3' met een turkooizen streep."""
    def __init__(self, label):
        super().__init__()
        self.label = label

    def wrap(self, aw, ah):
        return aw, 46

    def draw(self):
        c = self.canv
        doc = getattr(c, "_doctemplate", None)
        if doc is not None:
            doc.page_opened = True             # op deze pagina begint een hoofdstuk: geen kopregel
        c.setFillColor(TEAL)
        c.setFont("Inter-ExtraBold", 13)
        c.drawString(0, 28, self.label)
        c.rect(0, 12, 34, 4, fill=1, stroke=0)


def trim(story):
    """Tussenruimte aan het eind van een hoofdstuk weghalen: anders kan die alleen op een nieuwe pagina belanden."""
    while story and isinstance(story[-1], Spacer):
        story.pop()
    return story


class NewChapter(ActionFlowable):
    """Nieuwe pagina voor een hoofdstuk of deel; bij de drukkerij altijd een rechterpagina."""
    def __init__(self, opener="chapter"):
        ActionFlowable.__init__(self, ("newChapter", opener))


class Part(Flowable):
    """Een deelpagina: tekent zelf het donkere vlak (tot in de afloop)."""
    def __init__(self, num, title, intro, chapters):
        super().__init__()
        self.num, self.title, self.intro, self.chapters = num, title, intro, chapters

    def wrap(self, aw, ah):
        return aw, ah - 1

    def draw(self):
        c = self.canv
        c.saveState()
        x0, y0 = c.absolutePosition(0, 0)
        c.translate(-x0, -y0)                       # terug naar de hoek van de pagina
        c.setFillColor(NAVY)
        c.rect(0, 0, L.PW, L.PH, fill=1, stroke=0)
        c.setFillColor(colors.HexColor("#0f2a2c"))
        c.circle(L.PW - 30 * mm, 70 * mm, 110 * mm, fill=1, stroke=0)
        x = L.B + L.left(c.getPageNumber())
        top = L.B + H - 70 * mm
        c.setFillColor(TEAL_L)
        c.setFont("Inter-ExtraBold", 14)
        c.drawString(x, top, f"DEEL {self.num}")
        c.rect(x, top - 12, 34, 4, fill=1, stroke=0)
        c.setFillColor(colors.white)
        c.setFont("Inter-ExtraBold", 40)
        c.drawString(x, top - 58, self.title)
        p = Paragraph(esc(self.intro), ParagraphStyle("pi", parent=lead, textColor=SOFT, fontSize=13, leading=20))
        w, h = p.wrap(L.TW * 0.85, 200 * mm)
        p.drawOn(c, x, top - 80 - h)
        yy = top - 110 - h
        c.setFont("Inter-SemiBold", 10.5)
        for n, t in self.chapters:
            c.setFillColor(TEAL_L)
            c.drawString(x, yy, str(n))
            c.setFillColor(colors.white)
            c.drawString(x + 10 * mm, yy, t)
            yy -= 17
        c.restoreState()


class Doc(BaseDocTemplate):
    def __init__(self, path):
        super().__init__(path, pagesize=(L.PW, L.PH), leftMargin=L.inner, rightMargin=L.outer,
                         topMargin=L.top, bottomMargin=L.bottom, title="Wysevision – het boek",
                         author="Xanceit Software", subject=f"Handleiding Wysevision {VERSION}")
        self.chapter_title = ""
        self.opener = False
        self._blank_next = False
        self.blank = False

        def frames(n=1):
            gap = 8 * mm
            fw = (L.TW - gap * (n - 1)) / n
            out = []
            for i in range(n):
                f = Frame(0, L.B + L.bottom, fw, H - L.top - L.bottom, leftPadding=0, rightPadding=0,
                          topPadding=0, bottomPadding=0, id=f"f{i}")
                f.ox = i * (fw + gap)              # plaats binnen het tekstvlak
                out.append(f)
            return out
        # Drukkerij: geen kaft in het binnenwerk (die zit er als omslag omheen); pagina 1 is de titelpagina.
        self.addPageTemplates(([] if L.print else [
            PageTemplate("cover", [Frame(0, 0, L.PW, L.PH, id="c")], onPage=cover_page)]) + [
            PageTemplate("plain", frames(), onPage=lambda c, d: None),
            PageTemplate("part", frames(), onPage=lambda c, d: None),
            PageTemplate("body", frames(), onPage=body_page, onPageEnd=body_page_head),
        ])

    def handle_documentBegin(self):
        self.chapter_title = "Inhoud"            # multiBuild bouwt meerdere keren: elke keer opnieuw beginnen
        super().handle_documentBegin()

    # frames per pagina verschuiven: gespiegelde marges bij de drukkerij
    def handle_pageBegin(self):
        nxt = self.page + 1
        for f in self.pageTemplate.frames:
            if hasattr(f, "ox"):
                f._x1 = L.B + L.left(nxt) + f.ox
                f._geom()
        self.blank, self._blank_next = self._blank_next, False
        self.page_opened = False
        self.opener, self._opener_next = getattr(self, "_opener_next", False), False
        super().handle_pageBegin()

    def handle_newChapter(self, opener):
        started = getattr(self, "frame", None) is not None and self.page > 0 and not self.frame._atTop
        if started or self.page == 0:
            self.handle_pageBreak()
        if L.print and (self.page + 1) % 2 == 0:       # komende pagina is een linkerpagina: één leeg
            self._blank_next = True
            self.handle_pageBreak()
        self._opener_next = True
        if opener == "part":
            self.handle_nextPageTemplate(opener)

    def afterFlowable(self, fl):
        if isinstance(fl, Part):
            key = f"part-{fl.num}"
            self.canv.bookmarkPage(key)
            self.canv.addOutlineEntry(f"Deel {fl.num}  {fl.title}", key, 0)
            self.notify("TOCEntry", (0, f"Deel {fl.num} · {fl.title}", self.page, key))
            return
        if isinstance(fl, Paragraph):
            st = fl.style.name
            if st == "h1":
                text = fl.getPlainText()
                n = CHAPTER_NO.get(text)
                key = f"ch-{n}" if n else "h1-" + str(self.seq.nextf("h1"))
                self.chapter_title = text
                self.canv.bookmarkPage(key)
                self.canv.addOutlineEntry(text, key, 1)
                self.notify("TOCEntry", (1, f"{n}  {text}" if n else text, self.page, key))
            elif st == "h2":
                text = fl.getPlainText()
                key = "h2-" + str(self.seq.nextf("h2"))
                self.canv.bookmarkPage(key)
                self.canv.addOutlineEntry(text, key, 2, closed=True)
                self.notify("TOCEntry", (2, text, self.page, key))


def cover_art(c, ox=0, oy=0, full_w=None, full_h=None, bleed=0):
    """Voorkant; ox/oy = linkeronderhoek van het A4-vlak op het canvas."""
    c.saveState()
    c.setFillColor(NAVY)
    c.rect(ox - bleed, oy - bleed, (full_w or W) + 2 * bleed, (full_h or H) + 2 * bleed, fill=1, stroke=0)
    # ontworpen op A4; een kleiner boek (17 x 24 heeft bijna dezelfde verhouding) krijgt het geheel verkleind
    sc = W / A4[0]
    c.translate(ox, oy)
    c.scale(sc, sc)
    ox = oy = 0
    W_, H_ = A4
    p = c.beginPath()
    p.rect(-bleed / sc, -bleed / sc, (full_w or W) / sc + 2 * bleed / sc, (full_h or H) / sc + 2 * bleed / sc)
    c.clipPath(p, stroke=0, fill=0)
    c.setFillColor(colors.HexColor("#0f2a2c"))
    c.circle(ox + W_ - 40 * mm, oy + H_ - 50 * mm, 95 * mm, fill=1, stroke=0)
    m = 22 * mm
    c.drawImage(os.path.join(HERE, "img/mark.png"), ox + m, oy + H_ - 62 * mm, 24 * mm, 24 * mm, mask="auto")
    c.setFillColor(colors.white)
    c.setFont("Inter-Bold", 26)
    c.drawString(ox + m + 30 * mm, oy + H_ - 50 * mm, "Wyse")
    c.setFillColor(TEAL_L)
    c.drawString(ox + m + 30 * mm + pdfmetrics.stringWidth("Wyse", "Inter-Bold", 26), oy + H_ - 50 * mm, "vision")
    c.setFillColor(colors.white)
    c.setFont("Inter-ExtraBold", 44)
    c.drawString(ox + m, oy + H_ - 118 * mm, "Het complete")
    c.drawString(ox + m, oy + H_ - 136 * mm, "handboek")
    c.setFont("Inter", 15)
    c.setFillColor(SOFT)
    c.drawString(ox + m, oy + H_ - 150 * mm, "Je eigen tv-ontvanger met tvheadend")
    c.drawString(ox + m, oy + H_ - 157 * mm, "Kijken, instellen en beheren")
    iw = W_ - 2 * m
    c.drawImage(os.path.join(HERE, "img/18-menu.jpg"), ox + m, oy + 38 * mm, iw, iw * 9 / 16)
    c.setStrokeColor(colors.HexColor("#263040"))
    c.rect(ox + m, oy + 38 * mm, iw, iw * 9 / 16, fill=0, stroke=1)
    c.setFillColor(SOFT)
    c.setFont("Inter", 10)
    c.drawString(ox + m, oy + 24 * mm, f"Versie {VERSION}  ·  december 2026")
    c.drawRightString(ox + W_ - m, oy + 24 * mm, "Xanceit Software")
    c.restoreState()


def cover_page(c, doc):
    cover_art(c)


def body_page(c, doc):
    doc.head_page = doc.page                  # paginanummer bij het begin: de kop aan het eind hoort bij deze pagina
    if doc.blank:
        return
    c.saveState()
    x0 = L.B + L.left(doc.page)
    x1 = x0 + L.TW
    right_page = doc.page % 2 == 1
    c.setFont("Inter", 8)
    c.setFillColor(GREY)
    yb = L.B + 11 * mm
    if L.print and not right_page:
        c.drawString(x0, yb, str(doc.page))
    else:
        c.drawRightString(x1, yb, str(doc.page))
    c.restoreState()


def body_page_head(c, doc):
    """Kopregel, getekend als de pagina vol is: dan weten we of er een hoofdstuk op begon."""
    if doc.blank or doc.opener or getattr(doc, "page_opened", False):
        return
    page = c.getPageNumber()                  # de pagina die nu wordt afgesloten
    c.saveState()
    x0 = L.B + L.left(page)
    x1 = x0 + L.TW
    right_page = page % 2 == 1
    if True:                                  # (inspringing zoals voorheen)
        y = L.B + H - 15 * mm
        c.setStrokeColor(LINE)
        c.setLineWidth(0.6)
        c.line(x0, y, x1, y)
        c.setFont("Inter-SemiBold", 8)
        c.setFillColor(INK)
        if L.print and not right_page:
            c.drawString(x0, y + 2.5 * mm, "Wysevision")
            c.setFont("Inter", 8)
            c.setFillColor(GREY)
            c.drawRightString(x1, y + 2.5 * mm, f"Versie {VERSION}")
        else:
            c.drawString(x0, y + 2.5 * mm, "Wysevision")
            c.setFont("Inter", 8)
            c.setFillColor(GREY)
            c.drawRightString(x1, y + 2.5 * mm, doc.chapter_title)
    c.restoreState()


# -- blokken ------------------------------------------------------------------------------------
def callout(kind, text):
    bg, fg, label = {"tip": (TEAL_BG, TEAL, "TIP"), "let": (AMBER_BG, AMBER, "LET OP"),
                     "info": (ROW, GREY, "GOED OM TE WETEN")}[kind]
    p = Paragraph(f'<font name="Inter-Bold" color="{fg.hexval()}" size="8.5">{label}</font><br/>{rich(text)}', box)
    t = Table([[p]], colWidths=[L.TW])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), bg), ("LINEBEFORE", (0, 0), (0, -1), 3, fg),
                           ("LEFTPADDING", (0, 0), (-1, -1), 12), ("RIGHTPADDING", (0, 0), (-1, -1), 12),
                           ("TOPPADDING", (0, 0), (-1, -1), 9), ("BOTTOMPADDING", (0, 0), (-1, -1), 10)]))
    return [Spacer(1, 4), t, Spacer(1, 10)]


def soft_hyphens(text, room, st):
    """Woorden die niet in een smalle kolom passen een afbreekplek geven (Nederlandse lettergrepen),
    zodat ze met een streepje afbreken in plaats van ergens midden in het woord."""
    if room is None:
        return text
    try:
        import pyphen
    except ImportError:
        return text
    dic = pyphen.Pyphen(lang="nl_NL")
    from reportlab.pdfbase.pdfmetrics import stringWidth

    def fix(m):
        w = m.group(0)
        if stringWidth(w, st.fontName, st.fontSize) <= room or "-" in w:
            return w
        return dic.inserted(w, hyphen="\u00ad")
    return re.sub(r"[A-Za-zÀ-ÿ\-]{8,}", fix, text)


def fit_columns(rows, widths):
    """Een kolom minstens zo breed als zijn langste woord (als dat kan): ruimte lenen van de breedste kolom.
    Zo breken korte kolommen in het kleine boekformaat niet midden in een woord."""
    from reportlab.pdfbase.pdfmetrics import stringWidth
    widths = list(widths)
    for i in range(len(widths)):
        words = [w for r in rows for w in re.sub(r"[*`\[\]]", "", str(r[i])).split() if "/" not in w]
        need = max((stringWidth(w, "Inter-SemiBold" if r is rows[0] else "Inter", 9) for r in rows
                    for w in re.sub(r"[*`\[\]]", "", str(r[i])).split() if "/" not in w), default=0) + 13
        if widths[i] >= need:
            continue
        j = max(range(len(widths)), key=lambda k: widths[k] if k != i else -1)
        give = min(need - widths[i], widths[j] * 0.25)
        widths[i] += give
        widths[j] -= give
    return widths


def table(rows, widths=None, total=None):
    head, *rest = rows
    if widths:
        widths = [(total or L.TW) * w for w in widths]
        widths = fit_columns(rows, widths)
    room = [w - 12 for w in widths] if widths else [None] * len(head)
    data = [[Paragraph(soft_hyphens(rich(x, False), room[i], cellh), cellh) for i, x in enumerate(head)]] + \
           [[Paragraph(soft_hyphens(rich(x), room[i], cell), cell) for i, x in enumerate(r)] for r in rest]
    t = Table(data, colWidths=widths, repeatRows=1)
    st = [("BACKGROUND", (0, 0), (-1, 0), INK), ("VALIGN", (0, 0), (-1, -1), "TOP"),
          ("LINEBELOW", (0, 1), (-1, -1), 0.4, LINE), ("LEFTPADDING", (0, 0), (-1, -1), 6),
          ("RIGHTPADDING", (0, 0), (-1, -1), 6), ("TOPPADDING", (0, 0), (-1, -1), 4),
          ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]
    for i in range(1, len(data)):
        if i % 2 == 0:
            st.append(("BACKGROUND", (0, i), (-1, i), ROW))
    t.setStyle(TableStyle(st))
    if len(data) <= 9:                         # kleine tabel: niet over twee pagina's breken
        return [KeepTogether([Spacer(1, 4), t]), Spacer(1, 10)]
    return [Spacer(1, 4), t, Spacer(1, 10)]


def _img(name, w):
    path = os.path.join(HERE, "img", name + (".jpg" if "." not in name else ""))
    from PIL import Image as PI
    iw, ih = PI.open(path).size
    img = Image(path, w, w * ih / iw)
    t = Table([[img]], colWidths=[w])
    t.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.6, LINE), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                           ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 0),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 0)]))
    return t


def shot(name, caption, width=0.62, flat=False):
    if KLEIN:
        width = min(1.0, width * 1.3)            # smallere bladspiegel: schermen iets breder, even groot leesbaar
    t = _img(name, L.TW * width)
    t.hAlign = "CENTER"
    parts = [Spacer(1, 4), t, Paragraph(rich(caption, False), cap)]
    return parts if flat else [KeepTogether(parts)]


def shot2(a, b, caption, width=1.0):
    """Twee schermen naast elkaar, met één onderschrift."""
    w = (L.TW * width - 6 * mm) / 2
    t = Table([[_img(a, w), _img(b, w)]], colWidths=[w + 3 * mm, w + 3 * mm])
    t.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                           ("ALIGN", (0, 0), (0, 0), "LEFT"), ("ALIGN", (1, 0), (1, 0), "RIGHT")]))
    return [KeepTogether([Spacer(1, 4), t, Paragraph(rich(caption, False), cap)])]


def shot3(a, b, c, caption, width=0.9):
    """Drie schermen naast elkaar (bijvoorbeeld een telefoon), met één onderschrift."""
    gap = 5 * mm
    w = (L.TW * width - 2 * gap) / 3
    t = Table([[_img(a, w), _img(b, w), _img(c, w)]], colWidths=[w + gap, w + gap, w])
    t.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                           ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    t.hAlign = "CENTER"
    return [KeepTogether([Spacer(1, 4), t, Paragraph(rich(caption, False), cap)])]


def codeblock(lines):
    def keep(ln):                            # inspringing en dubbele spaties houden, gewone spaties mogen breken
        lead = len(ln) - len(ln.lstrip(" "))
        body_ = re.sub(r"  +", lambda m: "&nbsp;" * len(m.group(0)), esc(ln.lstrip(" ")))
        body_ = re.sub(r"[^\s]{30,}", lambda m: m.group(0).replace("/", BREAK_SLASH), body_)
        return "&nbsp;" * lead + body_
    ps = [Paragraph(keep(ln) or "&nbsp;", code) for ln in lines]
    t = Table([[p] for p in ps], colWidths=[L.TW])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), ROW), ("LEFTPADDING", (0, 0), (-1, -1), 10),
                           ("TOPPADDING", (0, 0), (-1, -1), 1), ("BOTTOMPADDING", (0, 0), (-1, -1), 1),
                           ("TOPPADDING", (0, 0), (-1, 0), 7), ("BOTTOMPADDING", (0, -1), (-1, -1), 7)]))
    return [Spacer(1, 2), t, Spacer(1, 10)]


def timeline(rows):
    """Tijdlijn: tijd | rail met stip | versie en wat er gebeurde. Mijlpalen vet, met een volle stip."""
    tst = ParagraphStyle("tl_t", parent=body, fontSize=8.5, leading=11, textColor=GREY, alignment=2)
    xst = ParagraphStyle("tl_x", parent=body, fontSize=9, leading=12)
    data, styles = [], []
    for i, (tm, ver, text, major) in enumerate(rows):
        v = f'<font name="Inter-Bold" color="#{TEAL.hexval()[2:]}">{esc(ver)}</font>&nbsp;&nbsp;' if ver else ""
        body_txt = f"<b>{rich(text, False)}</b>" if major else rich(text, False)
        data.append([Paragraph(esc(tm), tst), Dot(major), Paragraph(v + body_txt, xst)])
    t = Table(data, colWidths=[13 * mm, 7 * mm, L.TW - 20 * mm])
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 2),
                           ("RIGHTPADDING", (0, 0), (-1, -1), 4), ("TOPPADDING", (0, 0), (-1, -1), 2.5),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
                           ("LEFTPADDING", (2, 0), (2, -1), 9),
                           ("LINEAFTER", (1, 0), (1, -1), 1.2, TEAL)]))      # de rail, zonder gaten
    return [Spacer(1, 2), t, Spacer(1, 8)]


class Dot(Flowable):
    """Stip op een doorlopende lijn (de rail van de tijdlijn)."""

    def __init__(self, major):
        super().__init__()
        self.major = major

    def wrap(self, aw, ah):
        self.aw = aw
        return aw, 10

    def draw(self):
        c = self.canv
        x = self.aw + 4                               # midden op de rail (rechterrand van de cel)
        c.setStrokeColor(TEAL)
        c.setLineWidth(1.2)
        c.setFillColor(TEAL if self.major else colors.white)
        r = 3.2 if self.major else 2.4
        c.circle(x, 6, r, fill=1, stroke=1)


def first_chunk(flows):
    """Hoeveel ruimte het begin van wat er na een kop komt nodig heeft: een blok dat niet breekt helemaal,
    van een lange tabel de kopregel en drie rijen, van een alinea drie regels."""
    need = 0
    for f in flows:
        if isinstance(f, KeepTogether):
            return need + min(sum(g.wrap(L.TW, H)[1] + g.getSpaceBefore() + g.getSpaceAfter()
                                  for g in f._content), H * 0.6)
        w, h = f.wrap(L.TW, H)
        if isinstance(f, Spacer):
            need += h
            continue
        if isinstance(f, Table) and getattr(f, "_rowHeights", None) and len(f._rowHeights) > 4:
            return need + sum(f._rowHeights[:4])
        if isinstance(f, Paragraph):
            return need + min(h, 3 * f.style.leading)
        return need + min(h, H * 0.6)
    return need


def render(items):
    out = []
    skip = False
    for n, it in enumerate(items):
        if skip:
            skip = False
            continue
        nxt = items[n + 1][0] if n + 1 < len(items) else None
        if it[0] in ("h2", "h3") and nxt in ("img", "img2"):   # kop nooit los boven een afbeelding
            im = items[n + 1]
            head = [Paragraph(esc(it[1]), h2 if it[0] == "h2" else h3)]
            if im[0] == "img":
                out.append(KeepTogether(head + shot(im[1], im[2], im[3] if len(im) > 3 else 0.62, flat=True)))
            else:
                out.append(KeepTogether(head + shot2(im[1], im[2], im[3], im[4] if len(im) > 4 else 1.0)))
            skip = True
            continue
        kind = it[0]
        if kind == "p":
            st = ParagraphStyle("bodyk", parent=body, keepWithNext=1) if nxt in ("img", "img2", "img3", "table", "code") else body
            out.append(Paragraph(rich(it[1]), st))
        elif kind == "lead":
            out.append(Paragraph(rich(it[1]), lead))
        elif kind in ("h2", "h3"):
            head = Paragraph(esc(it[1]), h2 if kind == "h2" else h3)
            follow = render([items[n + 1]]) if n + 1 < len(items) and nxt not in ("h2", "h3") else []
            need = head.wrap(L.TW, H)[1] + (h2 if kind == "h2" else h3).spaceBefore + first_chunk(follow)
            out += [CondPageBreak(max(need, 24 * mm)), head] + follow   # kop nooit los onderaan een pagina
            skip = bool(follow)
        elif kind == "ul":
            out += [Paragraph(rich(x), bullet, bulletText="•") for x in it[1]] + [Spacer(1, 6)]
        elif kind == "ol":
            start = it[2] if len(it) > 2 else 1
            out += [Paragraph(rich(x), bullet, bulletText=f"{i}.") for i, x in enumerate(it[1], start)]
            out.append(Spacer(1, 6))
        elif kind == "table":
            out += table(it[1], it[2] if len(it) > 2 else None)
        elif kind == "table2":                # twee kleine tabellen naast elkaar
            half = (L.TW - 8 * mm) / 2
            a = table(it[1], it[2], half)[0]
            b = table(it[3], it[4], half)[0]
            a = a._content[1] if isinstance(a, KeepTogether) else a
            b = b._content[1] if isinstance(b, KeepTogether) else b
            t = Table([[a, b]], colWidths=[half + 8 * mm, half])
            t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                                   ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))
            out += [Spacer(1, 4), t, Spacer(1, 10)]
        elif kind in ("tip", "let", "info"):
            out += callout(kind, it[1])
        elif kind == "img":
            out += shot(it[1], it[2], it[3] if len(it) > 3 else 0.62)
        elif kind == "img2":
            out += shot2(it[1], it[2], it[3], it[4] if len(it) > 4 else 1.0)
        elif kind == "img3":
            out += shot3(it[1], it[2], it[3], it[4], it[5] if len(it) > 5 else 0.9)
        elif kind == "timeline":
            out += timeline(it[1])
        elif kind == "code":
            out += codeblock(it[1])
        elif kind == "qa":                    # vraag en antwoord
            out.append(KeepTogether([Paragraph(rich(it[1], False), qst)] +
                                    [Paragraph(rich(a), body) for a in it[2:]]))
        elif kind == "dl":                    # begrippen
            for term, text in it[1]:
                out.append(KeepTogether([Paragraph(rich(term, False), dt), Paragraph(rich(text), dd)]))
        elif kind == "break":
            out.append(PageBreak())
        else:
            raise SystemExit(f"Onbekend blok {kind!r}")
    return out


class KeepTOC(TableOfContents):
    """Inhoudsopgave die een deel of hoofdstuk nooit los onderaan een pagina laat staan: een regel van
    niveau 0 of 1 blijft samen met de regel(s) eronder, tot en met de eerste gewone regel."""

    def wrap(self, availWidth, availHeight):
        super().wrap(availWidth, availHeight)
        from ast import literal_eval
        from reportlab.pdfbase.pdfmetrics import stringWidth
        PITCH, DOTSIZE = 5.0, 8                 # puntjes op een vast raster: recht onder elkaar op elke regel

        def entry_end(canv, kind, label):
            page, level, key = label.split(",")
            page, level, key = int(page), int(level), literal_eval(key)
            style = self.getLevelStyle(level)
            y = canv._curr_tx_info["cur_y"]
            x = canv._curr_tx_info["cur_x"]
            pw = stringWidth(str(page), style.fontName, style.fontSize)
            canv.saveState()
            if level >= self.dotsMinLevel:
                start = (int((x + 6) / PITCH) + 1) * PITCH
                stop = availWidth - stringWidth("888", style.fontName, style.fontSize) - 6
                canv.setFillColor(GREY)
                canv.setFont("Inter", DOTSIZE)
                d = start
                while d <= stop:
                    canv.drawCentredString(d, y, ".")
                    d += PITCH
            canv.setFont(style.fontName, style.fontSize)
            canv.setFillColor(style.textColor)
            canv.drawRightString(availWidth, y, str(page))
            if key:
                canv.linkRect("", key, (availWidth - pw, y, availWidth, y + style.leading), relative=1)
            canv.restoreState()
        self.canv.setNamedCB("drawTOCEntryEnd", entry_end)
        entries = self._lastEntries if self._lastEntries is not None else self._entries
        rows, r = [], 0                       # per regel: (eerste rij, laatste rij) in de tabel
        for level, _text, _page, _key in entries:
            first = r
            if self.getLevelStyle(level).spaceBefore:
                r += 1
            rows.append((first, r))
            r += 1
        cmds = []
        for i, (level, *_rest) in enumerate(entries):
            if level >= 2 or i + 1 >= len(entries):
                continue
            j = i + 1
            while j + 1 < len(entries) and entries[j][0] < 2:   # deel → hoofdstuk → eerste onderwerp
                j += 1
            cmds.append(("NOSPLIT", (0, rows[i][0]), (-1, rows[j][1])))
        # en geen eenzame laatste regel van een hoofdstuk bovenaan de volgende pagina
        for i in range(1, len(entries)):
            if entries[i][0] == 2 and (i + 1 == len(entries) or entries[i + 1][0] < 2) and entries[i - 1][0] == 2:
                cmds.append(("NOSPLIT", (0, rows[i - 1][0]), (-1, rows[i][1])))
        if cmds:
            self._table.setStyle(TableStyle(cmds))
            self.width, self.height = self._table.wrapOn(self.canv, availWidth, availHeight)
        return self.width, self.height


def title_pages():
    """Titelpagina en colofon (vóór de inhoud)."""
    tp = ParagraphStyle("tp", parent=h1, fontSize=34, leading=40)
    out = [NextPageTemplate("plain"), PageBreak()] if not L.print else [NextPageTemplate("plain")]
    k = H / A4[1]                                 # ruimtes meeschalen met de boekmaat
    out += [Spacer(1, 60 * mm * k), Paragraph("Wysevision", tp),
            Paragraph("Het complete handboek", ParagraphStyle("ts", parent=lead, fontSize=16, leading=22)),
            Spacer(1, 6 * mm),
            Paragraph("Je eigen tv-ontvanger met tvheadend: kijken, instellen en beheren", lead),
            Spacer(1, 70 * mm * k),
            Paragraph(f"Versie {VERSION}", body), Paragraph("Xanceit Software", body), PageBreak()]
    small = ParagraphStyle("col", parent=body, fontSize=8.5, leading=12.5, textColor=GREY)
    colofon = [
        f"<b>Wysevision – het complete handboek</b><br/>Beschrijft Wysevision {VERSION}. Uitgave december 2026.",
        "Wysevision is een tv-ontvanger voor tvheadend op de Dell Wyse 3040. Broncode en nieuwste versie: "
        "github.com/XanceitSoftware/WyseVision.",
        "De schermafbeeldingen gebruiken verzonnen zenders, programma's en logo's. Elke gelijkenis met bestaande "
        "zenders of programma's berust op toeval. Dell, Wyse, Spotify, YouTube, Twitch, Tailscale en andere "
        "genoemde namen zijn merken van hun eigenaren; Wysevision is niet aan hen verbonden.",
        "Gezet in Inter (SIL Open Font License).",
        "Deze handleiding is met zorg samengesteld. Software verandert; controleer bij twijfel de versie op je "
        "Wyse onder Instellingen → Systeem.",
    ]
    out += [AtBottom([Paragraph(x, small) for x in colofon])]
    return out


class AtBottom(Flowable):
    """Een blok onderaan de pagina, hoe groot die ook is (het colofon)."""
    def __init__(self, flows):
        super().__init__()
        self.flows = flows

    def wrap(self, aw, ah):
        self.aw, self.ah = aw, ah
        self.sizes = [f.wrap(aw, ah) for f in self.flows]
        need = sum(h + f.getSpaceBefore() + f.getSpaceAfter() for f, (_w, h) in zip(self.flows, self.sizes))
        return aw, max(need, ah - 1)

    def draw(self):
        y = 0
        for f, (_w, h) in reversed(list(zip(self.flows, self.sizes))):
            y += f.getSpaceAfter()
            f.drawOn(self.canv, 0, y)
            y += h + f.getSpaceBefore()


def build(path, mode):
    global L
    L = Layout(mode)
    doc = Doc(path)
    story = []
    if L.print:
        doc.pageTemplate = doc.pageTemplates[0]       # binnenwerk begint met de titelpagina ("plain")
        story += title_pages()
    else:
        story += title_pages()                        # na de omslag (pagina 1)
    toc = KeepTOC()
    toc.levelStyles = [
        ParagraphStyle("t0", fontName="Inter-ExtraBold", fontSize=10.5, leading=14, spaceBefore=10, textColor=TEAL),
        ParagraphStyle("t1", fontName="Inter-SemiBold", fontSize=10, leading=13, leftIndent=0, spaceBefore=3),
        ParagraphStyle("t2", fontName="Inter", fontSize=8.5, leading=11, leftIndent=16, textColor=GREY),
    ]
    toc.dotsMinLevel = 1
    story += [NewChapter(), NextPageTemplate("body"), Paragraph("Inhoud", toc_h), Spacer(1, 6), toc]
    chap = 0
    for n, entry in enumerate(BOOK):
        kind = entry[0]
        if kind == "part":
            _, num, title, intro = entry
            chapters = []
            k = 0
            for e in BOOK[n + 1:]:
                if e[0] == "part":
                    break
                k += 1
                chapters.append((chap + k, e[1]))
            trim(story)
            story += [NewChapter("part"), Part(num, title, intro, chapters), NextPageTemplate("body")]
        else:
            _, title, items = entry
            chap += 1
            INDEX_SEEN.clear()
            trim(story)
            story += [NewChapter(), ChapterMark(f"HOOFDSTUK {chap}"), Paragraph(esc(title), h1)]
            story += render(items)
    # woordenlijst en register
    chap += 1
    INDEX_SEEN.clear()
    trim(story)
    story += [NewChapter(), ChapterMark(f"HOOFDSTUK {chap}"), Paragraph("Woordenlijst", h1)]
    story += render([("lead", "Begrippen die in dit boek voorkomen, in gewone woorden uitgelegd.")]
                    + [("dl", sorted(GLOSSARY, key=lambda x: x[0].lower()))])
    index = SimpleIndex(dot=" . ", headers=True)
    index.setup(style=ParagraphStyle("ix", fontName="Inter", fontSize=8.8, leading=12, textColor=INK),
                dot=" . ", tableStyle=[("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                                       ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 1)])
    index.headers = True
    trim(story)
    story += [NewChapter(), Paragraph("Register", h1),
              Paragraph("Trefwoorden met de pagina's waar ze in een hoofdstuk voor het eerst aan bod komen.", lead),
              index]
    doc.multiBuild(story, canvasmaker=index.getCanvasMaker(canvasmaker=_Canvas))
    return doc.page


class _Canvas(rl_canvas.Canvas):
    """Bij SNIJTEKENS=1: snijtekens in de hoeken (buiten het A4-vlak, op de afloop)."""
    def showPage(self):
        if L.print and os.environ.get("SNIJTEKENS") == "1":
            self.saveState()
            self.setStrokeColor(colors.black)
            self.setLineWidth(0.25)
            b = L.B
            for x, y in ((b, b), (b + W, b), (b, b + H), (b + W, b + H)):
                sx = -1 if x == b else 1
                sy = -1 if y == b else 1
                self.line(x, y + sy * 0.5 * mm, x, y + sy * b)
                self.line(x + sx * 0.5 * mm, y, x + sx * b, y)
            self.restoreState()
        super().showPage()


def build_cover(path, pages):
    """Losse omslag voor de drukkerij: achterkant, rug en voorkant, met 3 mm afloop."""
    b = 3 * mm
    spine = max(3 * mm, pages * float(os.environ.get("RUG_MM_PER_PAGINA", "0.05")) * mm)
    cw, ch = 2 * W + spine + 2 * b, H + 2 * b
    c = rl_canvas.Canvas(path, pagesize=(cw, ch))
    c.setTitle("Wysevision – omslag")
    c.setFillColor(NAVY)
    c.rect(0, 0, cw, ch, fill=1, stroke=0)
    # voorkant rechts
    cover_art(c, ox=b + W + spine, oy=b)
    # rug
    c.saveState()
    c.translate(b + W + spine / 2, b + H / 2)
    c.rotate(-90)
    fs = min(12, spine / mm * 2.2)
    if spine > 6 * mm:
        c.setFillColor(colors.white)
        c.setFont("Inter-Bold", fs)
        c.drawCentredString(0, -fs / 3, f"Wysevision  ·  het complete handboek  ·  versie {VERSION}")
    c.restoreState()
    # achterkant links (ontworpen op A4, net als de voorkant geschaald)
    c.saveState()
    sc = W / A4[0]
    c.translate(b, b)
    c.scale(sc, sc)
    b_keep, b = b, 0
    m = 22 * mm
    x = b + m
    c.setFillColor(colors.white)
    c.setFont("Inter-ExtraBold", 22)
    c.drawString(x, b + A4[1] - 50 * mm, "Tv kijken zoals jij het wilt")
    text = ("Wysevision maakt van een kleine Dell Wyse 3040 een complete tv-ontvanger voor je tvheadend-server. "
            "Dit handboek neemt je mee van het installeren tot het dagelijks gebruik: zappen met de minigids, "
            "pauzeren en terugspoelen, opnemen, de tv-gids, radio, YouTube, Twitch, Spotify en teletekst. "
            "Voor beheerders staat erin hoe je tvheadend zelf opzet, hoe je de Wyse op afstand beheert, en hoe je "
            "onderweg je eigen zenders kijkt.")
    p = Paragraph(text, ParagraphStyle("back", parent=lead, textColor=SOFT, fontSize=12.5, leading=19.5))
    w, h = p.wrap(A4[0] - 2 * m, 120 * mm)
    p.drawOn(c, x, b + A4[1] - 62 * mm - h)
    c.drawImage(os.path.join(HERE, "img/04-tvgids.jpg"), x, b + 70 * mm, A4[0] - 2 * m, (A4[0] - 2 * m) * 9 / 16)
    c.setFillColor(SOFT)
    c.setFont("Inter", 9)
    c.drawString(x, b + 24 * mm, f"Versie {VERSION}  ·  github.com/XanceitSoftware/WyseVision")
    c.restoreState()
    b = b_keep
    c.showPage()
    c.save()
    return spine


def build_cover_hardcover(path, spine_mm, pages=0):
    """Hardcover-omslag volgens Drukwerknodig (A4 staand): (472 + rug) x 343 mm, geen afloop, geen snijtekens.
    Het ontwerp zelf staat in cover_hc.py."""
    import cover_hc
    cw, ch = 2 * cover_hc.PANEL_W + spine_mm + 2 * cover_hc.WRAP, cover_hc.PANEL_H + 2 * cover_hc.WRAP
    c = rl_canvas.Canvas(path, pagesize=(cw * mm, ch * mm))
    c.setTitle("Wysevision – hardcover omslag")
    cover_hc.draw(c, spine_mm, VERSION, pages, 9, "github.com/XanceitSoftware/WyseVision",
                  "https://github.com/XanceitSoftware/WyseVision")
    if os.environ.get("HULPLIJNEN") == "1":               # alleen voor controle, nooit naar de drukker
        w, p, h = cover_hc.WRAP * mm, cover_hc.PANEL_W * mm, cover_hc.PANEL_H * mm
        c.setStrokeColor(colors.red)
        c.setLineWidth(0.4)
        c.setDash(3, 3)
        c.rect(w, w, cw * mm - 2 * w, h, fill=0, stroke=1)
        c.line(w + p, 0, w + p, ch * mm)
        c.line(w + p + spine_mm * mm, 0, w + p + spine_mm * mm, ch * mm)
        hg = cover_hc.HINGE * mm
        c.setStrokeColor(colors.orange)
        c.line(w + p - hg, 0, w + p - hg, ch * mm)
        c.line(w + p + spine_mm * mm + hg, 0, w + p + spine_mm * mm + hg, ch * mm)
    c.showPage()
    c.save()
    return cw, ch


def pad_to_four(path, pages):
    """Binnenwerk aanvullen tot een veelvoud van 4 pagina's (nodig voor de meeste bindwijzen)."""
    extra = -pages % 4
    if not extra:
        return pages
    try:
        from pypdf import PdfReader, PdfWriter
    except ImportError:
        print(f"let op: {pages} pagina's; installeer pypdf om aan te vullen tot een veelvoud van 4")
        return pages
    r = PdfReader(path)
    w = PdfWriter(clone_from=r)
    for _ in range(extra):
        w.add_blank_page(width=L.PW, height=L.PH)
    with open(path, "wb") as f:
        w.write(f)
    return pages + extra


if __name__ == "__main__":
    modes = sys.argv[1:] or ["thuis", "drukkerij"]
    if not os.environ.get("BOEKMAAT"):            # altijd ook het boek in 17 x 24 cm (eigen proces: andere maten)
        import subprocess
        klein = subprocess.Popen([sys.executable, __file__] + modes, env=dict(os.environ, BOEKMAAT="170x240"),
                                 stdout=subprocess.PIPE, text=True)
    if "thuis" in modes:
        n = build(os.path.join(HERE, "..", "Wysevision-handleiding-170x240.pdf" if KLEIN else
                               "Wysevision-handleiding.pdf"), "thuis")
        print(f"thuis: {n} pagina's")
    if "drukkerij" in modes:
        out = os.path.join(HERE, "..", "druk-170x240" if KLEIN else "druk")
        os.makedirs(out, exist_ok=True)
        n = build(os.path.join(out, "binnenwerk.pdf"), "drukkerij")
        n = pad_to_four(os.path.join(out, "binnenwerk.pdf"), n)
        spine = build_cover(os.path.join(out, "omslag.pdf"), n)
        print(f"drukkerij: {n} pagina's, rug {spine / mm:.1f} mm")
        if os.environ.get("RUG_MM") and KLEIN:
            print("hardcover-omslag 17x24: nog niet, eerst de maten van de drukker")
        elif os.environ.get("RUG_MM"):                     # rugdikte uit de calculator van de drukker
            cw, ch = build_cover_hardcover(os.path.join(out, "omslag-hardcover.pdf"), float(os.environ["RUG_MM"]), n)
            print(f"hardcover-omslag: {cw:.1f} x {ch:.1f} mm (rug {os.environ['RUG_MM']} mm)")
    if not os.environ.get("BOEKMAAT"):
        for line in klein.communicate()[0].splitlines():
            if line != "klaar":
                print("17x24 " + line)
        if klein.returncode:
            sys.exit("17x24: mislukt")
    print("klaar")
