"""Thema kiezen met een voorbeeld, en eigen thema's maken (Instellingen › Weergave › Thema)."""
from . import themes as T

EXTRA_ACCENTS = [("#ffe14d", "Geel"), ("#e3263b", "Rood"), ("#ff7ab6", "Magenta"), ("#b48cff", "Lila"),
                 ("#ffffff", "Wit")]
ROWS = 7                     # zichtbare regels in de lijst
NEW = "+nieuw"

EDIT_ROWS = [("name", "Naam"), ("hue", "Kleur"), ("level", "Helderheid"), ("accent", "Accentkleur"),
             ("panel", "Panelen"), ("contrast", "Tekst"), ("save", "Opslaan")]
EDIT_TABLES = {"hue": T.HUES, "level": T.LEVELS, "panel": T.PANELS, "contrast": T.CONTRASTS}


def accent_list(theme_accent, current=None):
    """Accentkleuren om uit te kiezen: die van het thema eerst, dan de vaste."""
    from .settings import ACCENTS
    out = [(theme_accent, "Van het thema")]
    for a, label in ACCENTS + EXTRA_ACCENTS:
        if a.lower() not in [x.lower() for x, _ in out]:
            out.append((a, label))
    if current and current.lower() not in [x.lower() for x, _ in out]:
        out.append((current, "Eigen kleur"))
    return out


def all_accents():
    """Alle accentkleuren voor een eigen thema, ook die van de vaste thema's."""
    out = [a for a, _ in accent_list("#4fd1c5")]
    for t in T.THEMES.values():
        if t["accent"].lower() not in [x.lower() for x in out]:
            out.append(t["accent"])
    return out


def swatches(t):
    return [T.hex_of(t["bg"]), T.hex_of(t["cell"]), T.hex_of(t["text"]), t["accent"]]


def colors(t):
    """De kleuren die het voorbeeld nodig heeft, als gewone lijsten (vergelijkbaar in de vm)."""
    keys = ("bg", "text", "text2", "text3", "line", "row_sel", "cell", "chip", "border", "cell_text", "on_accent")
    out = {k: tuple(t[k]) for k in keys}
    out["panel_alpha"] = t["panel_alpha"]
    return out


def _accent_name(a):
    from .settings import ACCENTS
    for c, label in ACCENTS + EXTRA_ACCENTS:
        if c.lower() == a.lower():
            return label
    for t in T.THEMES.values():
        if t["accent"].lower() == a.lower():
            return t["name"]
    return "Eigen kleur"


class ThemePickMixin:
    def _init_themepick(self):
        self.tp = None           # themakiezer
        self.te = None           # bewerken van een eigen thema

    # -- kiezer --------------------------------------------------------------
    def open_themes(self, select=None):
        self.close_overlay()
        names = T.all_names()
        cur = select or self.settings["theme"]
        sel = names.index(cur) if cur in names else 0
        accent = self.settings["accent"] if cur == self.settings["theme"] else T.get(cur)["accent"]
        self.tp = {"sel": sel, "accent": accent, "confirm": None, "msg": ""}
        self.overlay = "themes"
        self.dirty = True

    def tp_rows(self):
        names = T.all_names()
        if len(T.CUSTOM) < T.MAX_CUSTOM:
            names.append(NEW)
        return names

    def tp_current(self):
        rows = self.tp_rows()
        return rows[max(0, min(self.tp["sel"], len(rows) - 1))]

    def key_themes(self, key):
        tp = self.tp
        rows = self.tp_rows()
        name = self.tp_current()
        self.dirty = True
        if key != "DELETE":
            tp["confirm"] = None
        tp["msg"] = ""
        if key in ("UP", "DOWN", "CHUP", "CHDN"):
            step = {"UP": -1, "DOWN": 1, "CHUP": -ROWS, "CHDN": ROWS}[key]
            if key in ("UP", "DOWN"):
                tp["sel"] = (tp["sel"] + step) % len(rows)
            else:
                tp["sel"] = max(0, min(len(rows) - 1, tp["sel"] + step))
            new = self.tp_current()
            if new != NEW:
                tp["accent"] = T.get(new)["accent"]
        elif key in ("LEFT", "RIGHT") and name != NEW:
            accs = [a for a, _ in accent_list(T.get(name)["accent"], tp["accent"])]
            i = accs.index(tp["accent"]) if tp["accent"] in accs else 0
            tp["accent"] = accs[(i + (1 if key == "RIGHT" else -1)) % len(accs)]
        elif key == "OK":
            if name == NEW:
                return self.theme_new()
            self.change_setting("theme", name)
            if tp["accent"] != T.get(name)["accent"]:
                self.change_setting("accent", tp["accent"])
            self.boot_theme_dirty = True
            self.close_overlay()
            self.open_settings_at("Weergave")
        elif key in ("BACK", "MENU"):
            self.close_overlay()
            self.open_settings_at("Weergave")
        elif key == "HOME":
            self.close_overlay()
            self.open_home()
        elif key in ("TH_EDIT", "FAV") and T.is_custom(name):
            self.theme_edit(name)
        elif key == "TH_NEW":
            self.theme_new(copy_of=name if name != NEW else None)
        elif key == "DELETE" and T.is_custom(name):
            if tp["confirm"] != name:
                tp["confirm"] = name
                tp["msg"] = "Nog een keer op rood om %s te verwijderen" % T.get(name)["name"]
                return
            self.theme_delete(name)

    def theme_delete(self, name):
        specs = dict(self.settings["custom_themes"])
        specs.pop(name, None)
        self.settings.set("custom_themes", specs)
        T.set_custom(specs)
        if self.settings["theme"] == name:
            self.change_setting("theme", T.DEFAULT)
            self.boot_theme_dirty = True
        self.tp["confirm"] = None
        self.tp["sel"] = min(self.tp["sel"], len(self.tp_rows()) - 1)
        new = self.tp_current()
        if new != NEW:
            self.tp["accent"] = T.get(new)["accent"]

    # -- eigen thema -----------------------------------------------------------
    def theme_new(self, copy_of=None):
        specs = self.settings["custom_themes"]
        if len(specs) >= T.MAX_CUSTOM:
            self.tp["msg"] = "Je hebt al %d eigen thema's; verwijder er eerst een" % T.MAX_CUSTOM
            return
        n = len(specs) + 1
        spec = T.new_spec("Mijn thema %d" % n if n > 1 else "Mijn thema", self.tp["accent"])
        if copy_of and T.is_custom(copy_of) and copy_of in specs:
            spec = dict(specs[copy_of], name=specs[copy_of]["name"] + " (2)")
        self.te = {"id": T.free_id(specs), "spec": spec, "row": 1, "new": True}
        self.overlay = "themeedit"
        self.dirty = True

    def theme_edit(self, name):
        spec = dict(self.settings["custom_themes"].get(name) or T.new_spec())
        self.te = {"id": name, "spec": spec, "row": 1, "new": False}
        self.overlay = "themeedit"
        self.dirty = True

    def key_themeedit(self, key):
        te = self.te
        spec = te["spec"]
        field = EDIT_ROWS[te["row"]][0]
        self.dirty = True
        if key in ("UP", "DOWN"):
            te["row"] = (te["row"] + (1 if key == "DOWN" else -1)) % len(EDIT_ROWS)
        elif key in ("LEFT", "RIGHT"):
            step = 1 if key == "RIGHT" else -1
            if field in EDIT_TABLES:
                keys = [r[0] for r in EDIT_TABLES[field]]
                i = keys.index(spec.get(field)) if spec.get(field) in keys else 1
                spec[field] = keys[(i + step) % len(keys)]
            elif field == "accent":
                accs = all_accents()
                i = accs.index(spec["accent"]) if spec["accent"] in accs else -1
                spec["accent"] = accs[(i + step) % len(accs)]
        elif key == "OK":
            if field == "name":
                return self.open_field_input("theme_name")
            self.theme_save()
        elif key in ("BACK", "MENU"):
            self.te = None
            self.overlay = "themes"
        elif key == "HOME":
            self.te = None
            self.close_overlay()
            self.open_home()

    def theme_save(self):
        te = self.te
        specs = dict(self.settings["custom_themes"])
        specs[te["id"]] = dict(te["spec"])
        self.settings.set("custom_themes", specs)
        T.set_custom(specs)
        self.change_setting("theme", te["id"])     # meteen gebruiken, met zijn eigen accentkleur
        self.boot_theme_dirty = True
        self.te = None
        self.open_themes(select=self.settings["theme"])
        self.tp["msg"] = "Opgeslagen en in gebruik"

    # naam typen gaat via het gewone tekstveld (ook vanaf je telefoon)
    def te_name_initial(self):
        return self.te["spec"].get("name", "") if self.te else ""

    def te_after_name(self, value):
        if self.te:
            self.te["spec"]["name"] = value
            self.overlay = "themeedit"
            self.te["row"] = 0
        self.dirty = True

    def te_field_back(self):
        self.overlay = "themeedit" if self.te else None
        if not self.te:
            self.open_themes()
        self.dirty = True

    # -- beeld -------------------------------------------------------------------
    def _vm_themes(self):
        tp = self.tp
        rows = self.tp_rows()
        sel = max(0, min(tp["sel"], len(rows) - 1))
        top = max(0, min(sel - ROWS // 2, len(rows) - ROWS))
        cur = self.settings["theme"]
        items = []
        for i in range(top, min(len(rows), top + ROWS)):
            key = rows[i]
            if key == NEW:
                items.append({"new": True, "name": "Nieuw eigen thema", "sel": i == sel,
                              "desc": "Kies zelf kleur, helderheid en accent"})
                continue
            t = T.get(key)
            items.append({"name": t["name"], "desc": t["desc"], "sw": swatches(t), "sel": i == sel,
                          "current": key == cur, "custom": T.is_custom(key)})
        name = rows[sel]
        v = {"items": items, "top": top, "count": len(rows), "msg": tp["msg"], "new": name == NEW,
             "custom": T.is_custom(name), "full": len(T.CUSTOM) >= T.MAX_CUSTOM}
        if name != NEW:
            t = T.get(name)
            v.update(pv=colors(t), pv_name=t["name"], accent=tp["accent"],
                     accents=[{"c": a, "own": j == 0, "sel": a == tp["accent"]}
                              for j, (a, _) in enumerate(accent_list(t["accent"], tp["accent"]))])
        return v

    def _vm_themeedit(self):
        te = self.te
        spec = te["spec"]
        t = T.derive(spec)
        rows = []
        for i, (field, label) in enumerate(EDIT_ROWS):
            if field == "name":
                val = t["name"]
            elif field == "accent":
                val = _accent_name(spec["accent"])
            elif field == "save":
                val = ""
            else:
                val = T._opt(EDIT_TABLES[field], spec.get(field))[1]
            rows.append({"field": field, "label": label, "value": val, "sel": i == te["row"],
                         "pos": self._te_pos(field, spec)})
        return {"title": "Nieuw eigen thema" if te["new"] else "Eigen thema bewerken", "rows": rows,
                "pv": colors(t), "pv_name": t["name"], "accent": spec["accent"], "sw": swatches(t)}

    @staticmethod
    def _te_pos(field, spec):
        """Hoeveelste keuze van hoeveel (voor de puntjes onder een regel)."""
        if field in EDIT_TABLES:
            keys = [r[0] for r in EDIT_TABLES[field]]
            return [keys.index(spec.get(field)) if spec.get(field) in keys else 1, len(keys)]
        if field == "accent":
            accs = all_accents()
            return [accs.index(spec["accent"]) if spec["accent"] in accs else 0, len(accs)]
        return None
