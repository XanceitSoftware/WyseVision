import sys
from fontTools.ttLib import TTFont, newTable
from fontTools.pens.cu2quPen import Cu2QuPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
def glyphs_to_quadratic(glyphs, max_err=1.0, reverse_direction=True):
    quad = {}
    for name in glyphs.keys():
        g = glyphs[name]
        pen = TTGlyphPen(glyphs)
        g.draw(Cu2QuPen(pen, max_err, reverse_direction=reverse_direction))
        quad[name] = pen.glyph()
    return quad
def otf_to_ttf(src, dst):
    f = TTFont(src)
    gs = f.getGlyphSet()
    order = f.getGlyphOrder()
    quad = glyphs_to_quadratic(gs)
    f["loca"] = newTable("loca")
    f["glyf"] = glyf = newTable("glyf")
    glyf.glyphOrder = order
    glyf.glyphs = quad
    del f["CFF "]
    if "VORG" in f: del f["VORG"]
    glyf.compile(f)
    f["maxp"] = maxp = newTable("maxp"); maxp.tableVersion = 0x00010000
    for a in ("maxZones","maxTwilightPoints","maxStorage","maxFunctionDefs","maxInstructionDefs","maxStackElements","maxSizeOfInstructions","maxComponentElements"):
        setattr(maxp, a, 0)
    maxp.maxZones = 1
    post = f["post"]; post.formatType = 2.0; post.extraNames = []; post.mapping = {}; post.glyphOrder = order
    f.sfntVersion = "\x00\x01\x00\x00"
    f.save(dst)
import os
os.makedirs(os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts"), exist_ok=True)
for w in ["Regular","Medium","SemiBold","Bold","ExtraBold","Italic"]:
    otf_to_ttf(f"/usr/share/fonts/opentype/inter/Inter-{w}.otf",
               os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts", f"Inter-{w}.ttf"))
print("ok")
