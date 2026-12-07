"""Bouwt de Wysevision-handleiding (PDF, A4) met reportlab."""
import os

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (BaseDocTemplate, CondPageBreak, Flowable, Frame, Image, KeepTogether,
                                NextPageTemplate, PageBreak, PageTemplate, Paragraph, Spacer, Table,
                                TableStyle)
from reportlab.platypus.tableofcontents import TableOfContents

from content import CHAPTERS, VERSION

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
LINE = colors.HexColor("#d9dee5")
ROW = colors.HexColor("#f4f6f9")

W, H = A4
M = 22 * mm

body = ParagraphStyle("body", fontName="Inter", fontSize=10.5, leading=15.5, textColor=INK, spaceAfter=7)
lead = ParagraphStyle("lead", parent=body, fontSize=12, leading=18, textColor=INK, spaceAfter=10)
h1 = ParagraphStyle("h1", fontName="Inter-ExtraBold", fontSize=26, leading=31, textColor=INK, spaceAfter=10)
h2 = ParagraphStyle("h2", fontName="Inter-Bold", fontSize=15, leading=20, textColor=INK, spaceBefore=14,
                    spaceAfter=6, keepWithNext=1)
h3 = ParagraphStyle("h3", fontName="Inter-SemiBold", fontSize=11.5, leading=16, textColor=INK, spaceBefore=8,
                    spaceAfter=3, keepWithNext=1)
cap = ParagraphStyle("cap", fontName="Inter-Italic", fontSize=8.5, leading=12, textColor=GREY, spaceBefore=3,
                     spaceAfter=12)
bullet = ParagraphStyle("bul", parent=body, leftIndent=14, bulletIndent=2, spaceAfter=3)
cell = ParagraphStyle("cell", fontName="Inter", fontSize=8.8, leading=12, textColor=INK)
cellh = ParagraphStyle("cellh", fontName="Inter-SemiBold", fontSize=9, leading=12.5, textColor=colors.white)
code = ParagraphStyle("code", fontName="Courier", fontSize=9, leading=12.5, textColor=INK)
box = ParagraphStyle("box", parent=body, fontSize=10, leading=14.5, spaceAfter=0)


class ChapterMark(Flowable):
    """Groot hoofdstuknummer met een turkooizen streep."""
    def __init__(self, num):
        super().__init__()
        self.num = num

    def wrap(self, aw, ah):
        self.aw = aw
        return aw, 46

    def draw(self):
        c = self.canv
        c.setFillColor(TEAL)
        c.setFont("Inter-ExtraBold", 13)
        c.drawString(0, 28, f"HOOFDSTUK {self.num}")
        c.rect(0, 12, 34, 4, fill=1, stroke=0)


class Doc(BaseDocTemplate):
    def __init__(self, path):
        super().__init__(path, pagesize=A4, leftMargin=M, rightMargin=M, topMargin=24 * mm, bottomMargin=20 * mm,
                         title="Wysevision handleiding", author="Xanceit Software",
                         subject=f"Handleiding Wysevision {VERSION}")
        frame = Frame(M, 20 * mm, W - 2 * M, H - 44 * mm, id="f", leftPadding=0, rightPadding=0,
                      topPadding=0, bottomPadding=0)
        self.addPageTemplates([PageTemplate("cover", [Frame(0, 0, W, H, id="c")], onPage=cover_page),
                               PageTemplate("body", [frame], onPage=body_page)])

    def afterFlowable(self, fl):
        if isinstance(fl, Paragraph):
            st = fl.style.name
            if st == "h1":
                text = fl.getPlainText()
                key = "h1-" + str(self.seq.nextf("h1"))
                self.canv.bookmarkPage(key)
                self.canv.addOutlineEntry(text, key, 0)
                self.notify("TOCEntry", (0, text, self.page, key))
            elif st == "h2":
                text = fl.getPlainText()
                key = "h2-" + str(self.seq.nextf("h2"))
                self.canv.bookmarkPage(key)
                self.canv.addOutlineEntry(text, key, 1, closed=True)
                self.notify("TOCEntry", (1, text, self.page, key))


def cover_page(c, doc):
    c.saveState()
    c.setFillColor(NAVY)
    c.rect(0, 0, W, H, fill=1, stroke=0)
    c.setFillColor(colors.HexColor("#0f2a2c"))
    c.circle(W - 40 * mm, H - 50 * mm, 95 * mm, fill=1, stroke=0)
    c.drawImage(os.path.join(HERE, "img/mark.png"), M, H - 62 * mm, 24 * mm, 24 * mm, mask="auto")
    c.setFillColor(colors.white)
    c.setFont("Inter-Bold", 26)
    c.drawString(M + 30 * mm, H - 50 * mm, "Wyse")
    c.setFillColor(TEAL_L)
    c.drawString(M + 30 * mm + pdfmetrics.stringWidth("Wyse", "Inter-Bold", 26), H - 50 * mm, "vision")
    c.setFillColor(colors.white)
    c.setFont("Inter-ExtraBold", 44)
    c.drawString(M, H - 120 * mm, "Handleiding")
    c.setFont("Inter", 15)
    c.setFillColor(colors.HexColor("#a7b4c4"))
    c.drawString(M, H - 133 * mm, "Je eigen tv-ontvanger voor tvheadend")
    c.drawImage(os.path.join(HERE, "img/18-menu.jpg"), M, 62 * mm, W - 2 * M, (W - 2 * M) * 9 / 16)
    c.setStrokeColor(colors.HexColor("#263040"))
    c.rect(M, 62 * mm, W - 2 * M, (W - 2 * M) * 9 / 16, fill=0, stroke=1)
    c.setFillColor(colors.HexColor("#a7b4c4"))
    c.setFont("Inter", 10)
    c.drawString(M, 28 * mm, f"Versie {VERSION}  ·  december 2026")
    c.drawRightString(W - M, 28 * mm, "Xanceit Software")
    c.restoreState()


def body_page(c, doc):
    c.saveState()
    c.setStrokeColor(LINE)
    c.setLineWidth(0.6)
    c.line(M, H - 15 * mm, W - M, H - 15 * mm)
    c.setFont("Inter-SemiBold", 8)
    c.setFillColor(INK)
    c.drawString(M, H - 12.5 * mm, "Wysevision")
    c.setFont("Inter", 8)
    c.setFillColor(GREY)
    c.drawRightString(W - M, H - 12.5 * mm, f"Handleiding · versie {VERSION}")
    c.drawRightString(W - M, 11 * mm, str(doc.page))
    c.restoreState()


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def rich(s):
    """**vet**, `code` en _cursief_ naar reportlab-opmaak."""
    import re
    s = esc(s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
    s = re.sub(r"(?<![\w*])\*(?!\*)(.+?)(?<!\*)\*(?![\w*])", r"<i>\1</i>", s)
    s = re.sub(r"`(.+?)`", r'<font name="Courier" size="9.5">\1</font>', s)
    return s


def callout(kind, text):
    bg, fg, label = {"tip": (TEAL_BG, TEAL, "TIP"), "let": (AMBER_BG, AMBER, "LET OP"),
                     "info": (ROW, GREY, "GOED OM TE WETEN")}[kind]
    p = Paragraph(f'<font name="Inter-Bold" color="{fg.hexval()}" size="8.5">{label}</font><br/>{rich(text)}', box)
    t = Table([[p]], colWidths=[W - 2 * M])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), bg), ("LINEBEFORE", (0, 0), (0, -1), 3, fg),
                           ("LEFTPADDING", (0, 0), (-1, -1), 12), ("RIGHTPADDING", (0, 0), (-1, -1), 12),
                           ("TOPPADDING", (0, 0), (-1, -1), 9), ("BOTTOMPADDING", (0, 0), (-1, -1), 10)]))
    return [Spacer(1, 4), t, Spacer(1, 10)]


def table(rows, widths=None):
    head, *rest = rows
    data = [[Paragraph(rich(x), cellh) for x in head]] + [[Paragraph(rich(x), cell) for x in r] for r in rest]
    tw = W - 2 * M
    if widths:
        widths = [tw * w for w in widths]
    t = Table(data, colWidths=widths, repeatRows=1)
    st = [("BACKGROUND", (0, 0), (-1, 0), INK), ("VALIGN", (0, 0), (-1, -1), "TOP"),
          ("LINEBELOW", (0, 1), (-1, -1), 0.4, LINE), ("LEFTPADDING", (0, 0), (-1, -1), 6),
          ("RIGHTPADDING", (0, 0), (-1, -1), 6), ("TOPPADDING", (0, 0), (-1, -1), 4),
          ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]
    for i in range(1, len(data)):
        if i % 2 == 0:
            st.append(("BACKGROUND", (0, i), (-1, i), ROW))
    t.setStyle(TableStyle(st))
    return [Spacer(1, 4), t, Spacer(1, 10)]


def shot(name, caption, width=0.62, flat=False):
    path = os.path.join(HERE, "img", name + (".jpg" if "." not in name else ""))
    from PIL import Image as PI
    iw, ih = PI.open(path).size
    w = (W - 2 * M) * width
    h = w * ih / iw
    img = Image(path, w, h)
    t = Table([[img]], colWidths=[w])
    t.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.6, LINE), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                           ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 0),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 0)]))
    t.hAlign = "CENTER"
    c = ParagraphStyle("capc", parent=cap, alignment=1)
    parts = [Spacer(1, 4), t, Paragraph(rich(caption), c)]
    return parts if flat else [KeepTogether(parts)]


def codeblock(lines):
    ps = [Paragraph(esc(l).replace(" ", "&nbsp;") or "&nbsp;", code) for l in lines]
    t = Table([[p] for p in ps], colWidths=[W - 2 * M])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), ROW), ("LEFTPADDING", (0, 0), (-1, -1), 10),
                           ("TOPPADDING", (0, 0), (-1, -1), 1), ("BOTTOMPADDING", (0, 0), (-1, -1), 1),
                           ("TOPPADDING", (0, 0), (-1, 0), 7), ("BOTTOMPADDING", (0, -1), (-1, -1), 7)]))
    return [Spacer(1, 2), t, Spacer(1, 10)]


def render(items):
    return _render(items)


def _render(items):
    out = []
    skip = False
    for n, it in enumerate(items):
        if skip:
            skip = False
            continue
        nxt = items[n + 1][0] if n + 1 < len(items) else None
        if it[0] in ("h2", "h3") and nxt == "img":     # kop nooit los onderaan een pagina boven een afbeelding
            im = items[n + 1]
            out.append(KeepTogether([Paragraph(esc(it[1]), h2 if it[0] == "h2" else h3)]
                                    + shot(im[1], im[2], im[3] if len(im) > 3 else 0.62, flat=True)))
            skip = True
            continue
        kind = it[0]
        if kind == "p":
            st = ParagraphStyle("bodyk", parent=body, keepWithNext=1) if nxt in ("img", "table", "code") else body
            out.append(Paragraph(rich(it[1]), st))
        elif kind == "lead":
            out.append(Paragraph(rich(it[1]), lead))
        elif kind == "h2":
            out += [CondPageBreak(24 * mm), Paragraph(esc(it[1]), h2)]
        elif kind == "h3":
            out += [CondPageBreak(25 * mm), Paragraph(esc(it[1]), h3)]
        elif kind == "ul":
            out += [Paragraph(rich(x), bullet, bulletText="•") for x in it[1]] + [Spacer(1, 6)]
        elif kind == "ol":
            start = it[2] if len(it) > 2 else 1
            out += [Paragraph(rich(x), bullet, bulletText=f"{i}.") for i, x in enumerate(it[1], start)]
            out.append(Spacer(1, 6))
        elif kind == "table":
            out += table(it[1], it[2] if len(it) > 2 else None)
        elif kind in ("tip", "let", "info"):
            out += callout(kind, it[1])
        elif kind == "img":
            out += shot(it[1], it[2], it[3] if len(it) > 3 else 0.62)
        elif kind == "code":
            out += codeblock(it[1])
    return out


def build(path):
    doc = Doc(path)
    story = [NextPageTemplate("body"), PageBreak()]
    toc = TableOfContents()
    toc.levelStyles = [
        ParagraphStyle("t0", fontName="Inter-SemiBold", fontSize=10, leading=13, leftIndent=0, spaceBefore=4),
        ParagraphStyle("t1", fontName="Inter", fontSize=8.5, leading=11, leftIndent=14, textColor=GREY),
    ]
    toc.dotsMinLevel = 0
    story += [Paragraph("Inhoud", ParagraphStyle("toch", parent=h1)), Spacer(1, 6), toc, PageBreak()]
    for i, (title, items) in enumerate(CHAPTERS, 1):
        story += [ChapterMark(i), Paragraph(esc(title), h1)]
        story += render(items)
        if i < len(CHAPTERS):
            story.append(PageBreak())
    doc.multiBuild(story)


if __name__ == "__main__":
    build(os.path.join(HERE, "..", "Wysevision-handleiding.pdf"))
    print("klaar")
