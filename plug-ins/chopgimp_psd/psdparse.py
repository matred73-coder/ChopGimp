# -*- coding: utf-8 -*-
"""
ChopGimp — lecture des informations modifiables d'un fichier PSD / PSB.

Python pur, sans dépendance. Lit uniquement la section « calques » du
fichier : en-tête, ressources utiles, enregistrements de calque et leurs
blocs d'information supplémentaires. Les pixels ne sont jamais lus (on
saute par les longueurs) : un fichier de 400 Mo est analysé en quelques
dixièmes de seconde.

Écrit d'après la spécification Adobe « Photoshop File Formats » et la
structure documentée par psd-tools (MIT).

    psd = parse(chemin)
    psd.width, psd.height, psd.depth, psd.version, psd.resources
    for layer in psd.layers:          # du bas vers le haut, comme le fichier
        layer.id, layer.name, layer.bbox, layer.blocks   # blocs bruts
        layer.text()      -> TextInfo ou None   (TySh)
        layer.shape()     -> ShapeInfo ou None  (vmsk/vsms + vscg/SoCo + vstk)
        layer.effects()   -> dict ou None       (lfx2)
"""
import mmap
import os
import struct

# ─── lecture binaire ────────────────────────────────────────────────────


class Reader:
    def __init__(self, data, pos=0, end=None):
        # data : bytes ou mmap (le découpage d'un mmap renvoie des bytes)
        self.data = data
        self.pos = pos
        self.origin = pos            # référence pour l'alignement des blocs
        self.end = len(data) if end is None else min(end, len(data))

    def read(self, n):
        if self.pos + n > self.end:
            raise ValueError("PSD tronqué (lecture de %d octets en %d)" % (n, self.pos))
        b = self.data[self.pos:self.pos + n]
        self.pos += n
        return b

    def fmt(self, f):
        f = ">" + f
        return struct.unpack(f, self.read(struct.calcsize(f)))

    def u8(self):
        return self.fmt("B")[0]

    def u16(self):
        return self.fmt("H")[0]

    def i16(self):
        return self.fmt("h")[0]

    def u32(self):
        return self.fmt("I")[0]

    def i32(self):
        return self.fmt("i")[0]

    def u64(self):
        return self.fmt("Q")[0]

    def f64(self):
        return self.fmt("d")[0]

    def skip(self, n):
        self.pos += n

    def left(self):
        return self.end - self.pos

    def sub(self, n):
        """Sous-lecteur de n octets (sans copie) ; avance la position."""
        if n < 0 or self.pos + n > self.end:
            raise ValueError("PSD tronqué (bloc de %d octets en %d)" % (n, self.pos))
        r = Reader(self.data, self.pos, self.pos + n)
        self.pos += n
        return r

    def pascal(self, pad):
        n = self.u8()
        s = self.read(n)
        total = n + 1
        if total % pad:
            self.skip(pad - total % pad)
        return s.decode("mac_roman", "replace")

    def unicode(self):
        n = self.u32()
        s = self.read(n * 2).decode("utf-16-be", "replace")
        return s.rstrip("\x00")


# ─── descripteurs Adobe (« Action descriptor ») ─────────────────────────


class Descriptor(dict):
    """dict des éléments (clé → valeur) + classe."""
    classID = ""
    name = ""


class Enum(str):
    """Valeur énumérée : le texte est l'énumération, .type le type."""
    type = ""


class Unit(float):
    """Valeur avec unité (#Pxl, #Prc, #Ang, #Pnt…)."""
    unit = ""


def _key(r):
    n = r.u32()
    return r.read(n if n else 4).decode("latin-1")


MAX_DEPTH = 64


def read_descriptor(r, depth=0):
    if depth > MAX_DEPTH:
        raise ValueError("descripteur trop imbriqué")
    d = Descriptor()
    d.name = r.unicode()
    d.classID = _key(r)
    for _ in range(r.u32()):
        key = _key(r)
        d[key] = _value(r, r.read(4).decode("latin-1"), depth + 1)
    return d


def _value(r, t, depth=0):
    if t in ("Objc", "GlbO"):
        return read_descriptor(r, depth)
    if t == "VlLs":
        return [_value(r, r.read(4).decode("latin-1"), depth + 1) for _ in range(r.u32())]
    if t == "doub":
        return r.f64()
    if t == "UntF":
        u = r.read(4).decode("latin-1")
        v = Unit(r.f64())
        v.unit = u
        return v
    if t == "UnFl":
        r.skip(4)
        return [r.f64() for _ in range(r.u32())]
    if t == "TEXT":
        return r.unicode()
    if t == "enum":
        typ = _key(r)
        v = Enum(_key(r))
        v.type = typ
        return v
    if t == "long":
        return r.i32()
    if t == "comp":
        return r.fmt("q")[0]
    if t == "bool":
        return bool(r.u8())
    if t in ("type", "GlbC"):
        r.unicode()
        return _key(r)
    if t in ("alis", "tdta", "Pth "):
        return r.read(r.u32())
    if t == "obj ":
        items = []
        for _ in range(r.u32()):
            k = r.read(4).decode("latin-1")
            if k == "prop":
                r.unicode(); _key(r); items.append(_key(r))
            elif k == "Clss":
                r.unicode(); items.append(_key(r))
            elif k == "Enmr":
                r.unicode(); _key(r); _key(r); items.append(_key(r))
            elif k == "rele":
                r.unicode(); _key(r); items.append(r.i32())
            elif k in ("Idnt", "indx"):
                items.append(r.i32())
            elif k == "name":
                r.unicode(); _key(r); items.append(r.unicode())
            else:
                raise ValueError("référence inconnue %r" % k)
        return items
    if t == "ObAr":       # tableau d'objets (rare) : on le lit pour le sauter
        r.u32()
        r.unicode(); _key(r)
        out = {}
        for _ in range(r.u32()):
            k = _key(r)
            typ = r.read(4).decode("latin-1")
            if typ == "UnFl":
                r.read(4)
                out[k] = [r.f64() for _ in range(r.u32())]
            else:
                out[k] = _value(r, typ, depth + 1)
        return out
    raise ValueError("type de descripteur inconnu %r" % t)


def descriptor_block(data, version_bytes=4):
    """Bloc « version (4) + version du descripteur (4) + descripteur »."""
    r = Reader(data)
    r.skip(version_bytes)
    r.u32()                     # 16
    return read_descriptor(r)


# ─── EngineData (texte) : syntaxe proche du PostScript ──────────────────


def parse_engine_data(data):
    i, n = 0, len(data)
    ws = b" \t\r\n\x00"
    delim = ws + b"[]<>()/"

    def skip():
        nonlocal i
        while i < n and data[i] in ws:
            i += 1

    def value(depth=0):
        nonlocal i
        skip()
        if i >= n or depth > MAX_DEPTH:
            raise ValueError("EngineData tronqué ou trop imbriqué")
        c = data[i:i + 2]
        if c == b"<<":
            i += 2
            d = {}
            while True:
                skip()
                if i >= n:
                    raise ValueError("EngineData tronqué")
                if data[i:i + 2] == b">>":
                    i += 2
                    return d
                if data[i:i + 1] != b"/":
                    i += 1
                    continue
                i += 1
                j = i
                while i < n and data[i] not in delim:
                    i += 1
                k = data[j:i].decode("latin-1")
                d[k] = value(depth + 1)
        if c[:1] == b"[":
            i += 1
            arr = []
            while True:
                skip()
                if i >= n:
                    raise ValueError("EngineData tronqué")
                if data[i:i + 1] == b"]":
                    i += 1
                    return arr
                arr.append(value(depth + 1))
        if c[:1] == b"(":
            i += 1
            out = bytearray()
            while i < n and data[i:i + 1] != b")":
                if data[i:i + 1] == b"\\":
                    i += 1
                    e = data[i:i + 1]
                    out += {b"n": b"\n", b"r": b"\r", b"t": b"\t"}.get(e, e)
                else:
                    out += data[i:i + 1]
                i += 1
            i += 1
            b = bytes(out)
            if b.startswith(b"\xfe\xff"):
                return b[2:].decode("utf-16-be", "replace")
            return b.decode("latin-1")
        if c[:1] == b"/":
            i += 1
            j = i
            while i < n and data[i] not in delim:
                i += 1
            return "/" + data[j:i].decode("latin-1")
        j = i
        while i < n and data[i] not in delim:
            i += 1
        if i == j:                 # délimiteur isolé (« > », « ) »…) : on l'avale
            i += 1
            return None
        tok = data[j:i].decode("latin-1")
        if tok == "true":
            return True
        if tok == "false":
            return False
        try:
            return int(tok)
        except ValueError:
            try:
                return float(tok)
            except ValueError:
                try:                       # écrit avec une virgule (paramètres régionaux)
                    return float(tok.replace(",", "."))
                except ValueError:
                    return tok

    return value()


# ─── chemins (vmsk / vsms / vsms d'origine) ─────────────────────────────


def parse_path(data, width, height):
    """Retourne (sous-chemins, inversé, plein au départ, désactivé).
    Sous-chemin : (fermé, points), point = (entrée, ancre, sortie) en pixels
    du document. « Plein au départ » : masque « Tout faire apparaître »."""
    r = Reader(data)
    r.u32()                     # version 3
    flags = r.u32()
    subs, cur, closed = [], None, False
    full, ops = False, []
    while r.left() >= 26:
        sel = r.u16()
        if sel in (0, 3):
            r.u16()
            ops.append(r.i16())         # 2 : soustraire ; -1 : suite du précédent
            r.skip(20)
            closed = sel == 0
            cur = []
            subs.append((closed, cur))
        elif sel in (1, 2, 4, 5):
            pts = []
            for _ in range(3):
                y, x = r.i32(), r.i32()
                pts.append((x / 16777216.0 * width, y / 16777216.0 * height))
            if cur is None:
                cur = []
                subs.append((sel in (1, 2), cur))
            cur.append(tuple(pts))
        elif sel == 8:                  # remplissage initial : 1 = tout visible
            full = r.u16() == 1
            r.skip(22)
        else:
            r.skip(24)
    subs = [s for s in subs if s[1]]
    inverted = bool(flags & 1)
    if full and subs and any(o == 2 for o in ops) and all(o in (2, -1) for o in ops):
        inverted = not inverted         # tout visible, moins les tracés
    return subs, inverted, full, bool(flags & 4)


# ─── modèle de données ──────────────────────────────────────────────────

# erreurs possibles sur des données malformées (types inattendus, récursion…)
PARSE_ERRORS = (ValueError, struct.error, KeyError, TypeError, AttributeError,
                IndexError, RecursionError)

LENGTH8_KEYS = {"LMsk", "Lr16", "Lr32", "Layr", "Mt16", "Mt32", "Mtrn", "Alph", "FMsk",
                "lnk2", "FEid", "FXid", "PxSD", "lnkE", "lnk3", "cinf"}


class TextInfo:
    """Texte d'un calque (TySh) ramené à des données simples."""

    def __init__(self):
        self.text = ""
        self.transform = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)   # xx xy yx yy tx ty
        self.bounds = None          # (gauche, haut, droite, bas) relatifs à l'origine
        self.box = None             # cadre de paragraphe (g, h, d, b) ou None (texte de point)
        self.vertical = False
        self.runs = []              # [(longueur, style)] ; style = dict (voir _style)
        self.justification = 0      # 0 gauche, 1 droite, 2 centre, 3+ justifié
        self.warp = None            # (style, courbure %, dist. h %, dist. v %, vertical)
        self.fonts = []             # noms PostScript


class ShapeInfo:
    def __init__(self):
        self.paths = []             # sous-chemins (voir parse_path)
        self.inverted = False
        self.full = False           # sans tracé : tout est visible (sinon rien)
        self.disabled = False       # masque désactivé dans Photoshop
        self.unknown_color = None   # couleur sans valeurs (Pantone…) : son nom
        self.fill = None            # (r, g, b) 0..1, ou None
        self.fill_kind = None       # "solid", "gradient", "pattern" ou None
        self.fill_enabled = True
        self.stroke = None          # dict ou None
        self.is_shape = False       # calque de forme (sinon : masque vectoriel)


def cmyk_naive(c, m, y, k):
    """CMJN 0..1 → sRGB 0..1 sans profil."""
    return ((1 - c) * (1 - k), (1 - m) * (1 - k), (1 - y) * (1 - k))


# conversion CMJN → sRGB ; remplacée par celle d'un profil (chopgimp_psd)
cmyk_to_rgb = cmyk_naive


def lab_to_rgb(L, a, b):
    """Lab de Photoshop (D50, L 0..100) → sRGB 0..1."""
    fy = (L + 16.0) / 116.0
    x, y, z = ((f ** 3 if f > 6 / 29 else (f - 4 / 29) * 3 * (6 / 29) ** 2) * w
               for f, w in ((fy + a / 500.0, 0.96422), (fy, 1.0), (fy - b / 200.0, 0.82521)))
    out = []
    for v in (3.1338561 * x - 1.6168667 * y - 0.4906146 * z,       # Bradford D50 → D65
              -0.9787684 * x + 1.9161415 * y + 0.0334540 * z,
              0.0719453 * x - 0.2289914 * y + 1.4052427 * z):
        v = 12.92 * v if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055
        out.append(min(1.0, max(0.0, v)))
    return tuple(out)


def color_name(d):
    """Nom d'une couleur de nuancier (Pantone…) : elle n'a pas de valeurs."""
    c = d.get("Clr ", d) if isinstance(d, dict) else None
    return str(c.get("Nm  ") or "de nuancier") if isinstance(c, dict) else "inconnue"


def _color(d):
    """Couleur d'un descripteur (RGBC, Grsc, CMYC, LbCl, HSBC) → (r, g, b)
    0..1, ou None (couleur de nuancier sans valeurs)."""
    if not isinstance(d, dict):
        return None
    c = d.get("Clr ", d)
    if not isinstance(c, dict):
        return None
    if "Rd  " in c:
        return tuple(min(1.0, max(0.0, c[k] / 255.0)) for k in ("Rd  ", "Grn ", "Bl  "))
    if "redFloat" in c:
        return (c["redFloat"], c["greenFloat"], c["blueFloat"])
    if "Gry " in c:
        v = 1.0 - c["Gry "] / 100.0
        return (v, v, v)
    if "Cyn " in c:
        return cmyk_to_rgb(*(min(1.0, max(0.0, c[x] / 100.0)) for x in ("Cyn ", "Mgnt", "Ylw ", "Blck")))
    if "Lmnc" in c:
        return lab_to_rgb(c["Lmnc"], c["A   "], c["B   "])
    if "H   " in c:
        import colorsys
        return colorsys.hsv_to_rgb((c["H   "] % 360) / 360.0, c["Strt"] / 100.0, c["Brgh"] / 100.0)
    return None


def _engine_color(v):
    if isinstance(v, dict) and "Values" in v:
        vals = [float(x) for x in v["Values"]]
        kind = v.get("Type", 1)                 # 0 gris, 1 RVB, 2 CMJN
        if kind == 0 and len(vals) >= 2:
            return (vals[1], vals[1], vals[1], vals[0])
        if kind == 2 and len(vals) >= 5:
            return tuple(cmyk_to_rgb(*vals[1:5])) + (vals[0], )
        a, r, g, b = (vals + [0.0, 0.0, 0.0, 0.0])[:4]
        return (r, g, b, a)
    return None


def _style(ssd, fonts):
    st = {}
    if "Font" in ssd and 0 <= ssd["Font"] < len(fonts):
        st["font"] = fonts[ssd["Font"]]
    for k, name in (("FontSize", "size"), ("Tracking", "tracking"), ("Leading", "leading"),
                    ("HorizontalScale", "hscale"), ("VerticalScale", "vscale"),
                    ("BaselineShift", "baseline")):
        if k in ssd:
            st[name] = float(ssd[k])
    for k, name in (("FauxBold", "bold"), ("FauxItalic", "italic"), ("Underline", "underline"),
                    ("Strikethrough", "strike"), ("AutoLeading", "autoleading")):
        if k in ssd:
            st[name] = bool(ssd[k])
    if "FontCaps" in ssd:
        st["caps"] = int(ssd["FontCaps"])
    if "FillColor" in ssd:
        c = _engine_color(ssd["FillColor"])
        if c:
            st["color"] = c
    return st


WARP_STYLES = {
    "warpArc": "arc", "warpArcLower": "arc-lower", "warpArcUpper": "arc-upper",
    "warpArch": "arch", "warpBulge": "bulge", "warpShellLower": "shell-lower",
    "warpShellUpper": "shell-upper", "warpFlag": "flag", "warpWave": "wave",
    "warpFish": "fish", "warpRise": "rise", "warpFisheye": "fisheye",
    "warpInflate": "inflate", "warpSqueeze": "squeeze", "warpTwist": "twist",
}


def _bounds(d):
    if not isinstance(d, dict):
        return None
    try:
        return tuple(float(d[k]) for k in ("Left", "Top ", "Rght", "Btom"))
    except KeyError:
        return None


def parse_tysh(data):
    r = Reader(data)
    r.u16()                     # version 1
    t = TextInfo()
    t.transform = r.fmt("6d")
    r.u16()                     # version du texte (50)
    r.u32()                     # 16
    desc = read_descriptor(r)
    try:
        r.u16()
        r.u32()
        warp = read_descriptor(r)
    except ValueError:
        warp = {}

    t.text = desc.get("Txt ", "")
    t.vertical = str(desc.get("Ornt", "")) == "Vrtc"
    t.bounds = _bounds(desc.get("bounds")) or _bounds(desc.get("boundingBox"))

    ws = str(warp.get("warpStyle", "warpNone"))
    if ws in WARP_STYLES:
        t.warp = (WARP_STYLES[ws], float(warp.get("warpValue", 0.0)),
                  float(warp.get("warpPerspective", 0.0)),
                  float(warp.get("warpPerspectiveOther", 0.0)),
                  str(warp.get("warpRotate", "Hrzn")) == "Vrtc")

    ed = desc.get("EngineData")
    if not isinstance(ed, bytes):
        return t
    try:
        eng = parse_engine_data(ed)
    except (IndexError, ValueError):
        return t
    engine = eng.get("EngineDict", {})
    res = eng.get("ResourceDict", eng.get("DocumentResources", {}))
    fonts = [f.get("Name", "") for f in res.get("FontSet", []) if isinstance(f, dict)]
    t.fonts = fonts

    default = {}
    sheets = res.get("StyleSheetSet", [])
    if sheets and isinstance(sheets[0], dict):
        default = _style(sheets[0].get("StyleSheetData", {}), fonts)

    editor_text = engine.get("Editor", {}).get("Text")
    if isinstance(editor_text, str) and editor_text:
        t.text = editor_text

    srun = engine.get("StyleRun", {})
    lengths = srun.get("RunLengthArray", [])
    for n, run in zip(lengths, srun.get("RunArray", [])):
        st = dict(default)
        st.update(_style(run.get("StyleSheet", {}).get("StyleSheetData", {}), fonts))
        t.runs.append((int(n), st))
    if not t.runs:
        t.runs = [(len(t.text), default)]

    prun = engine.get("ParagraphRun", {}).get("RunArray", [])
    if prun:
        props = prun[0].get("ParagraphSheet", {}).get("Properties", {})
        t.justification = int(props.get("Justification", 0))

    try:
        shape = engine["Rendered"]["Shapes"]["Children"][0]
        if shape.get("ShapeType") == 1:
            box = shape["Cookie"]["Photoshop"]["BoxBounds"]
            t.box = tuple(float(v) for v in box)
    except (KeyError, IndexError, TypeError):
        pass
    return t


def parse_stroke(desc):
    st = {
        "enabled": bool(desc.get("strokeEnabled", False)),
        "fill_enabled": bool(desc.get("fillEnabled", True)),
        "width": float(desc.get("strokeStyleLineWidth", 1.0)),
        "align": {"strokeStyleAlignInside": "inside", "strokeStyleAlignOutside": "outside"}
                 .get(str(desc.get("strokeStyleLineAlignment", "")), "center"),
        "cap": {"strokeStyleRoundCap": "round", "strokeStyleSquareCap": "square"}
               .get(str(desc.get("strokeStyleLineCapType", "")), "butt"),
        "join": {"strokeStyleRoundJoin": "round", "strokeStyleBevelJoin": "bevel"}
                .get(str(desc.get("strokeStyleLineJoinType", "")), "miter"),
        "opacity": float(desc.get("strokeStyleOpacity", 100.0)) / 100.0,
        "dashes": [float(v) for v in desc.get("strokeStyleLineDashSet", []) or []],
        "color": None,
    }
    content = desc.get("strokeStyleContent")
    if isinstance(content, dict):
        st["color"] = _color(content)
        if st["color"] is None:
            st["kind"] = "gradient" if "Grad" in content else "pattern"
            if "Clr " in content:
                st["kind"] = "solid"
                st["unknown_color"] = color_name(content)
    return st


class Layer:
    def __init__(self, psd):
        self.psd = psd
        self.id = None
        self.name = ""
        self.bbox = (0, 0, 0, 0)      # gauche, haut, droite, bas
        self.opacity = 255
        self.blend = "norm"
        self.clipping = False
        self.visible = True
        self.blocks = {}
        self.section = 0              # lsct : 1/2 groupe, 3 fin de groupe
        self.mask = None              # (gauche, haut, droite, bas, couleur par défaut, désactivé)

    def __repr__(self):
        return "<Layer %s %r %s>" % (self.id, self.name, sorted(self.blocks))

    def text(self):
        if "TySh" not in self.blocks:
            return None
        try:
            return parse_tysh(self.blocks["TySh"])
        except PARSE_ERRORS:
            return None

    def shape(self):
        key = "vmsk" if "vmsk" in self.blocks else "vsms" if "vsms" in self.blocks else None
        if key is None:
            return None
        s = ShapeInfo()
        try:
            s.paths, s.inverted, s.full, s.disabled = parse_path(
                self.blocks[key], self.psd.width, self.psd.height)
        except PARSE_ERRORS:
            return None
        if "vscg" in self.blocks:
            kind = self.blocks["vscg"][:4].decode("latin-1")
            s.is_shape = True
            s.fill_kind = {"SoCo": "solid", "GdFl": "gradient", "PtFl": "pattern"}.get(kind)
            if kind == "SoCo":
                try:
                    desc = descriptor_block(self.blocks["vscg"][4:], 0)
                    s.fill = _color(desc)
                    if s.fill is None:
                        s.unknown_color = color_name(desc)
                except PARSE_ERRORS:
                    pass
        elif "SoCo" in self.blocks:
            s.is_shape = True
            s.fill_kind = "solid"
            try:
                desc = descriptor_block(self.blocks["SoCo"], 0)
                s.fill = _color(desc)
                if s.fill is None:
                    s.unknown_color = color_name(desc)
            except PARSE_ERRORS:
                pass
        elif "GdFl" in self.blocks or "PtFl" in self.blocks:
            s.is_shape = True
            s.fill_kind = "gradient" if "GdFl" in self.blocks else "pattern"
        if "vstk" in self.blocks:
            try:
                s.stroke = parse_stroke(descriptor_block(self.blocks["vstk"]))
                s.fill_enabled = s.stroke["fill_enabled"]
            except PARSE_ERRORS:
                pass
        return s

    def effects(self):
        for key in ("lfx2", "lmfx"):
            if key in self.blocks:
                try:
                    return descriptor_block(self.blocks[key])
                except PARSE_ERRORS:
                    return None
        return None


class PSD:
    def __init__(self):
        self.version = 1
        self.width = self.height = 0
        self.depth = 8
        self.mode = 3
        self.resources = {}
        self.layers = []
        self.global_angle = 120
        self.global_altitude = 30
        self.resolution = 72.0
        self.path = None
        self.linked_blocks = []       # (position, longueur) des fichiers incorporés
        self.doc_blocks = {}


def _read_layer_info(r, psd, end):
    psb = psd.version == 2
    count = r.i16()
    count = abs(count)
    layers = []
    for _ in range(count):
        L = Layer(psd)
        top, left, bottom, right = r.fmt("4i")
        L.bbox = (left, top, right, bottom)
        nch = r.u16()
        for _ in range(nch):
            r.i16()
            r.read(8 if psb else 4)               # taille des données du canal
        r.read(4)                               # 8BIM
        L.blend = r.read(4).decode("latin-1")
        L.opacity = r.u8()
        L.clipping = r.u8() == 1
        flags = r.u8()
        L.visible = not (flags & 2)
        r.u8()
        extra = r.u32()
        xend = r.pos + extra
        mlen = r.u32()
        if mlen >= 20:
            mt, ml, mb, mr = r.fmt("4i")
            dc = r.u8()
            mf = r.u8()
            L.mask = (ml, mt, mr, mb, dc, bool(mf & 2))
            r.skip(mlen - 18)
        else:
            r.skip(mlen)
        r.skip(r.u32())                         # plages de fusion
        L.name = r.pascal(4)
        _read_blocks(r, xend, psb, L.blocks)
        r.pos = xend
        if "luni" in L.blocks:
            try:
                L.name = Reader(L.blocks["luni"]).unicode() or L.name
            except ValueError:
                pass
        if "lyid" in L.blocks:
            L.id = struct.unpack(">I", L.blocks["lyid"][:4])[0]
        sec = L.blocks.get("lsct") or L.blocks.get("lsdk")
        if sec and len(sec) >= 4:
            L.section = struct.unpack(">I", sec[:4])[0]
        layers.append(L)
    return layers


def _read_blocks(r, end, psb, out):
    while r.pos + 12 <= end:
        sig = r.read(4)
        if sig not in (b"8BIM", b"8B64"):
            break
        key = r.read(4).decode("latin-1")
        n = r.u64() if (psb and key in LENGTH8_KEYS) else r.u32()
        out[key] = r.read(n) if r.pos + n <= end else r.read(end - r.pos)
        # les blocs sont alignés sur 2 (souvent sur 4) octets
        while r.pos < end and (r.pos - r.origin) % 2:
            r.pos += 1


def parse(path):
    # Le fichier est projeté en mémoire (mmap) : seules les pages réellement
    # lues sont chargées, les pixels des calques ne sont jamais copiés.
    with open(path, "rb") as f:
        if os.fstat(f.fileno()).st_size < 34:
            raise ValueError("pas un fichier PSD")
        with mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as m:
            return _parse_map(m, path)


def _parse_map(m, path):
    r = Reader(m)
    head = r.read(26)
    if head[:4] != b"8BPS":
        raise ValueError("pas un fichier PSD")
    psd = PSD()
    psd.path = path
    (psd.version, ) = struct.unpack(">H", head[4:6])
    psd.height, psd.width = struct.unpack(">II", head[14:22])
    psd.depth, psd.mode = struct.unpack(">HH", head[22:26])
    psb = psd.version == 2

    r.sub(r.u32())                              # données du mode couleur
    _read_resources(r.sub(r.u32()), psd)        # ressources de l'image

    n = r.u64() if psb else r.u32()
    section = r.sub(min(n, r.left()))           # calques et masques
    # info des calques (inclut les pixels des canaux, non copiés grâce au mmap)
    # 4.1.1 : section vide (PSD aplati, sans calque, ex. CMJN de Photoshop)
    ln = (section.u64() if psb else section.u32()) if section.left() >= (8 if psb else 4) else 0
    info = section.sub(min(ln, section.left()))
    if ln:
        psd.layers = _read_layer_info(info, psd, ln)
    # masque global puis blocs de document (Lr16/Lr32 pour 16/32 bits)
    if section.left() >= 4:
        section.sub(min(section.u32(), section.left()))
    doc = {}
    while section.left() >= 12:
        hdr = section.read(8)
        if hdr[:4] not in (b"8BIM", b"8B64"):
            break
        key = hdr[4:8].decode("latin-1")
        ln8 = psb and key in LENGTH8_KEYS
        bl = section.u64() if ln8 else section.u32()
        start = section.pos
        if bl > section.left():
            bl = section.left()                 # bloc tronqué : on s'arrête à la fin
        if key in ("lnk2", "lnkD", "lnk3", "lnkE"):
            psd.linked_blocks.append((start, bl))
        elif key in ("Lr16", "Lr32", "Layr") and not psd.layers:
            sub = Reader(m, start, start + bl)
            psd.layers = _read_layer_info(sub, psd, bl)
        elif bl < (4 << 20) or (key in ("Patt", "Pat2", "Pat3") and bl < (256 << 20)):
            # 3.32.0 : les motifs des incrustations de motif (parse_patterns)
            doc[key] = m[start:start + bl]
        section.pos = min(start + bl + (bl & 1), section.end)
    psd.doc_blocks = doc
    return psd


# ─── 3.32.0 : motifs du document (Patt) ─────────────────────────────────

# motif piégé : « 1 000 000 × 1 000 000 » dans un fichier de quelques octets
MAX_PATTERN = 32 << 20        # pixels d'un motif
MAX_PATTERNS = 64 << 20       # pixels de tous les motifs du fichier
MAX_CHANNELS = 56             # limite de Photoshop


def _unpack_rle(data, w, h):
    """PackBits ligne par ligne (en-tête : longueur de chaque ligne)."""
    r = Reader(data)
    counts = [r.u16() for _ in range(h)]
    out = bytearray()
    for n in counts:
        row = r.read(n)
        i, line = 0, bytearray()
        while i < len(row) and len(line) < w:
            c = row[i]
            i += 1
            if c < 128:
                line += row[i:i + c + 1]
                i += c + 1
            elif c > 128:
                line += bytes([row[i]]) * (257 - c)
                i += 1
        out += bytes(line[:w]).ljust(w, b"\x00")
    return bytes(out)


def _vm_array(r, wanted=True):
    """Un tableau de mémoire virtuelle : (largeur, hauteur, octets 8 bits) ou
    None ; wanted=False : passé sans être décodé."""
    if not r.u32():
        return None
    n = r.u32()
    if not n:
        return None
    if not wanted:
        r.sub(n)
        return None
    end = r.pos + n
    depth = r.u32()
    top, left, bottom, right = r.fmt("4I")
    r.u16()
    comp = r.u8()
    data = r.read(end - r.pos)
    w, h = right - left, bottom - top
    if depth not in (8, 16) or w <= 0 or h <= 0 or w * h > MAX_PATTERN:
        return None
    if comp == 1:
        data = _unpack_rle(data, w * (depth // 8 or 1), h)
    if depth == 16:
        data = data[0::2]
    return w, h, data


def parse_patterns(data):
    """Bloc Patt / Pat2 / Pat3 → {identifiant: (nom, largeur, hauteur, RGBA)}."""
    out = {}
    total = 0
    r = Reader(data)
    while r.left() >= 4:
        n = r.u32()
        if n == 0 or n > r.left():
            break
        sub = r.sub(n)
        r.skip((4 - n % 4) % 4 if r.left() >= (4 - n % 4) % 4 else 0)
        try:
            sub.u32()                                   # version
            mode = sub.u32()
            h, w = sub.fmt("2h")
            name = sub.unicode()
            pid = sub.pascal(1)
            if mode == 2:
                sub.skip(256 * 3 + 4)                   # table des couleurs indexées
            sub.u32()                                   # version de la liste
            end = sub.pos + sub.u32()
            sub.fmt("4I")
            nch = sub.u32()
            if w <= 0 or h <= 0 or w * h > MAX_PATTERN or total + w * h > MAX_PATTERNS or \
               nch > MAX_CHANNELS:
                continue
            chans = [_vm_array(sub, i < 3 or i == nch) for i in range(nch + 2)]
            sub.pos = end
        except PARSE_ERRORS:
            continue
        planes = [c for c in chans[:nch] if c]
        alpha = chans[nch] if len(chans) > nch else None
        if not planes:
            continue
        if mode in (1, 8) or len(planes) < 3:           # niveaux de gris, bichromie
            planes = [planes[0]] * 3
        w, h = planes[0][0], planes[0][1]
        size = w * h
        total += size
        if any(len(p[2]) < size for p in planes[:3]) or (alpha and len(alpha[2]) < size):
            continue
        rgba = bytearray(size * 4)
        for c in range(3):
            rgba[c::4] = planes[c][2][:size]
        rgba[3::4] = alpha[2][:size] if alpha else b"\xff" * size
        out[pid] = (name, w, h, bytes(rgba))
    return out


def document_patterns(psd):
    pats = {}
    for key in ("Patt", "Pat2", "Pat3"):
        if key in psd.doc_blocks:
            try:
                pats.update(parse_patterns(bytes(psd.doc_blocks[key])))
            except PARSE_ERRORS:
                pass
    return pats


def _read_resources(r, psd):
    while r.left() >= 12:
        if r.read(4) != b"8BIM":
            break
        rid = r.u16()
        r.pascal(2)
        n = r.u32()
        data = r.read(n)
        if n & 1:
            r.skip(1)
        psd.resources[rid] = data
    if 1037 in psd.resources:
        psd.global_angle = struct.unpack(">i", psd.resources[1037][:4])[0]
    if 1049 in psd.resources:
        psd.global_altitude = struct.unpack(">i", psd.resources[1049][:4])[0]
    if 1005 in psd.resources:
        psd.resolution = struct.unpack(">I", psd.resources[1005][:4])[0] / 65536.0


# ─── calques de réglage ─────────────────────────────────────────────────

ADJUST_KEYS = ("levl", "curv", "brit", "CgEd", "hue2", "hue ", "blnc", "nvrt", "post", "thrs",
               "expA", "blwh", "mixr", "vibA", "selc", "phfl", "grdm", "clrL")


def _i16(b, o):
    return struct.unpack(">h", b[o:o + 2])[0]


def parse_adjustment(key, data):
    """→ dict décrivant le réglage (« kind » + valeurs), ou None si illisible.
    Les valeurs sont celles de Photoshop (pas encore converties)."""
    try:
        if key == "levl":
            recs = []
            for i in range(4):                      # RVB, R, V, B
                o = 2 + i * 10
                if o + 10 > len(data):
                    break
                ilo, ihi, olo, ohi, g = struct.unpack(">5h", data[o:o + 10])
                recs.append((ilo, ihi, olo, ohi, g / 100.0))
            return {"kind": "levels", "records": recs}
        if key == "curv":
            r = Reader(data)
            r.u8()
            version = r.u16()
            curves = {}
            if version in (1, 4):
                bits = r.u32()
                for ch in range(32):
                    if bits & (1 << ch):
                        n = r.u16()
                        pts = []
                        for _ in range(n):
                            out_, in_ = r.i16(), r.i16()
                            pts.append((in_, out_))
                        if ch < 4:
                            curves[ch] = pts
            return {"kind": "curves", "curves": curves}
        if key == "brit":
            return {"kind": "brightness", "brightness": _i16(data, 0), "contrast": _i16(data, 2),
                    "legacy": True}
        if key == "CgEd":
            d = descriptor_block(data)
            return {"kind": "brightness", "brightness": float(d.get("Brgh", 0)),
                    "contrast": float(d.get("Cntr", 0)), "legacy": bool(d.get("useLegacy", False))}
        if key in ("hue2", "hue "):
            r = Reader(data)
            r.u16()
            colorize = r.u8() == 1
            r.u8()
            ch, cs, cl = r.i16(), r.i16(), r.i16()
            mh, ms, ml = r.i16(), r.i16(), r.i16()
            if colorize:
                return {"kind": "colorize", "hue": ch, "saturation": cs, "lightness": cl}
            return {"kind": "hue-saturation", "hue": mh, "saturation": ms, "lightness": ml}
        if key == "blnc":
            v = struct.unpack(">9h", data[:18])
            return {"kind": "color-balance", "shadows": v[0:3], "midtones": v[3:6],
                    "highlights": v[6:9], "preserve": bool(data[18]) if len(data) > 18 else True}
        if key == "nvrt":
            return {"kind": "invert"}
        if key == "post":
            return {"kind": "posterize", "levels": _i16(data, 0)}
        if key == "thrs":
            return {"kind": "threshold", "level": _i16(data, 0)}
        if key == "expA":
            _, exposure, offset, gamma = struct.unpack(">Hfff", data[:14])
            return {"kind": "exposure", "exposure": exposure, "offset": offset, "gamma": gamma}
        if key == "blwh":
            d = descriptor_block(data)
            return {"kind": "black-white", "red": float(d.get("Rd  ", 40)), "yellow": float(d.get("Yllw", 60)),
                    "green": float(d.get("Grn ", 40)), "cyan": float(d.get("Cyn ", 60)),
                    "blue": float(d.get("Bl  ", 20)), "magenta": float(d.get("Mgnt", 80)),
                    "tint": bool(d.get("useTint", False))}
        if key == "mixr":
            v = struct.unpack(">2H20h", data[:44])
            mono = v[1] == 1
            rows = [v[2 + i * 5: 2 + i * 5 + 5] for i in range(4)]
            return {"kind": "channel-mixer", "mono": mono, "rows": rows}
        if key == "vibA":
            d = descriptor_block(data)
            return {"kind": "vibrance", "vibrance": float(d.get("vibrance", 0)),
                    "saturation": float(d.get("Strt", 0))}
    except PARSE_ERRORS:
        return None
    return {"kind": "unsupported", "key": key}


def layer_adjustment(layer):
    for key in ADJUST_KEYS:
        if key in layer.blocks:
            return parse_adjustment(key, layer.blocks[key])
    return None


Layer.adjustment = layer_adjustment


# ─── objets dynamiques ──────────────────────────────────────────────────


def smart_object(layer):
    """→ dict (uid, transform [8 coins], taille) ou None (SoLd / PlLd)."""
    try:
        if "SoLd" in layer.blocks:
            data = layer.blocks["SoLd"]
            d = descriptor_block(data[4:], 4)          # 'soLD' + version + 16
            corners = [float(v) for v in d.get("Trnf", [])][:8]
            size = d.get("Sz  ", {})
            return {"uid": str(d.get("Idnt", "")), "corners": corners,
                    "width": float(size.get("Wdth", 0)) if isinstance(size, dict) else 0.0,
                    "height": float(size.get("Hght", 0)) if isinstance(size, dict) else 0.0}
        if "PlLd" in layer.blocks:
            r = Reader(layer.blocks["PlLd"])
            r.read(4)
            r.u32()
            uid = r.pascal(1)
            r.u32(); r.u32(); r.u32(); r.u32()
            corners = list(r.fmt("8d"))
            return {"uid": uid, "corners": corners, "width": 0.0, "height": 0.0}
    except PARSE_ERRORS:
        return None
    return None


Layer.smart_object = smart_object


def linked_files(psd):
    """Fichiers incorporés (lnk2/lnkD) : {uid: (nom d'origine, octets)}."""
    out = {}
    if not psd.path:
        return out
    with open(psd.path, "rb") as f:
        size = os.fstat(f.fileno()).st_size
        for pos, length in psd.linked_blocks:
            end = min(pos + length, size)
            f.seek(pos)
            while f.tell() + 8 < end:
                start = f.tell()
                try:
                    (n, ) = struct.unpack(">Q", f.read(8))
                except struct.error:
                    break
                if n <= 0 or start + 8 + n > end:
                    break
                head = f.read(min(n, 4096))
                try:
                    r = Reader(head)
                    kind = r.read(4)
                    r.u32()                              # version
                    uid = r.pascal(1)
                    name = r.unicode()
                    r.read(4); r.read(4)                 # type, créateur
                    dlen = r.u64()
                    has_desc = r.u8()
                    if has_desc:
                        r.u32()
                        read_descriptor(r)
                    # les données doivent tenir dans l'enregistrement
                    if kind == b"liFD" and 0 < dlen <= n - r.pos:
                        f.seek(start + 8 + r.pos)
                        out[uid] = (name, f.read(dlen))
                except PARSE_ERRORS:
                    pass
                nxt = start + 8 + n
                nxt += (4 - nxt % 4) % 4
                f.seek(nxt)
    return out
