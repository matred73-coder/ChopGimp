"""ChopGimp — lecture des brosses Photoshop (.abr) et Procreate (.brush,
.brushset) et écriture en brosse GIMP + dynamique + motif + préréglage.

Sans GIMP (numpy seulement) : testable à part.

Une brosse importée donne :
  brushes/<pack>/<nom>.gbr ou .vbr  la pointe (angle et arrondi fixes inclus)
  dynamics/<pack>/<nom>.gdyn        pression, inclinaison, hasard…
  patterns/<pack>/<nom>.png         le grain (texture de papier)
  tool-presets/<pack>/<nom>.gtp     le tout, plus taille, opacité, dispersion
"""
import io
import math
import os
import plistlib
import re
import struct
import zipfile
import zlib

import numpy as np

import descripteur as D        # à côté de ce fichier

MAX_TIP = 1500           # px, plus grand côté d'une pointe
MAX_GRAIN = 1024         # px, côté d'un grain (les motifs restent en mémoire)
MAX_PIXELS = 120000000   # garde-fou contre les fichiers abîmés


class ImportError_(Exception):
    """Fichier illisible, message pour l'utilisateur."""


class Var:
    """Variation d'un réglage. control : None, 'pressure', 'tilt', 'fade',
    'direction', 'rotation', 'wheel' ; low : valeur au plus bas (0..1) ;
    jitter : part de hasard (0..1)."""
    def __init__(self, control=None, low=0.0, jitter=0.0):
        self.control, self.low, self.jitter = control, low, jitter

    def __bool__(self):
        return bool(self.control or self.jitter > 0.005)


class Brush:
    def __init__(self, name):
        self.name = name
        self.tip = None              # uint8 (h, l), 255 = peint ; None = ronde
        self.hardness = 1.0
        self.size = 50.0
        self.spacing = 25.0          # %
        self.angle = 0.0             # degrés, sens inverse des aiguilles
        self.roundness = 1.0
        self.flip_x = self.flip_y = False
        self.v_size, self.v_opacity = Var(), Var()
        self.v_angle, self.v_round = Var(), Var()
        self.v_scatter = Var()
        self.scatter = 0.0           # en diamètres
        self.count = 1.0
        self.opacity = self.flow = 1.0
        self.mode = "normal"
        self.grain = None            # uint8, clair = peint
        self.grain_key = None        # deux brosses au même grain le partagent
        self.grain_strength = 1.0
        self.lost = []               # réglages sans équivalent


# ─── images ────────────────────────────────────────────────────────────

def resize(a, w, h):
    """Réduction par moyenne, agrandissement bilinéaire."""
    w, h = max(1, int(round(w))), max(1, int(round(h)))

    def axis(a, n):
        m = a.shape[0]
        if n == m:
            return a
        if n < m:
            c = np.concatenate([np.zeros((1,) + a.shape[1:]), np.cumsum(a, axis=0)])
            e = np.linspace(0, m, n + 1)
            i = np.minimum(e.astype(int), m - 1)
            f = (e - i)[:, None]
            s = c[i] + f * (c[i + 1] - c[i])
            return np.diff(s, axis=0) * n / m
        p = np.clip((np.arange(n) + 0.5) * m / n - 0.5, 0, m - 1)
        i = p.astype(int)
        f = (p - i)[:, None]
        return a[i] * (1 - f) + a[np.minimum(i + 1, m - 1)] * f

    out = axis(a.astype(np.float64), h)
    return np.clip(axis(out.T, w).T + 0.5, 0, 255).astype(np.uint8)


def rotate(a, degrees):
    """Rotation dans le sens inverse des aiguilles, cadre agrandi."""
    if abs(degrees) % 360 < 0.05:
        return a
    t = math.radians(degrees)
    c, s = math.cos(t), math.sin(t)
    h, w = a.shape
    W = int(math.ceil(abs(w * c) + abs(h * s)))
    H = int(math.ceil(abs(w * s) + abs(h * c)))
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    x -= (W - 1) / 2.0
    y -= (H - 1) / 2.0
    sx = x * c - y * s + (w - 1) / 2.0 + 1
    sy = x * s + y * c + (h - 1) / 2.0 + 1
    p = np.pad(a, 1).astype(np.float32)
    ok = (sx >= 0) & (sy >= 0) & (sx < w + 1) & (sy < h + 1)
    sx, sy = np.where(ok, sx, 0), np.where(ok, sy, 0)
    i, j = sx.astype(int), sy.astype(int)
    fx, fy = sx - i, sy - j
    i1, j1 = np.minimum(i + 1, w + 1), np.minimum(j + 1, h + 1)
    v = ((p[j, i] * (1 - fx) + p[j, i1] * fx) * (1 - fy)
         + (p[j1, i] * (1 - fx) + p[j1, i1] * fx) * fy)
    return np.clip(v * ok + 0.5, 0, 255).astype(np.uint8)


def _period(a):
    """Longueur de coupe (axe 0) où le grain se raccorde le mieux : une
    trame régulière est coupée sur un nombre entier de motifs."""
    band = 24
    step = max(1, a.shape[1] // 400)
    f = a[:, ::step].astype(np.float32)
    top = min(MAX_GRAIN, a.shape[0] - band)
    lengths = range(int(top * 0.6), top + 1)
    return min(lengths, key=lambda n: (float(np.abs(f[n:n + band] - f[:band]).mean()), -n))


def tile(a, scale):
    """Grain à l'échelle, MAX_GRAIN au plus ; un grain trop grand est coupé
    et ses bords sont fondus pour qu'il se raccorde."""
    if scale > 1:
        # seul ce qui restera après la coupe est agrandi (mémoire)
        keep = int(math.ceil((MAX_GRAIN + 64) / scale)) + 1
        a = a[:keep, :keep]
    h, w = a.shape
    a = resize(a, max(8, w * scale), max(8, h * scale))
    for _ in range(2):
        if a.shape[0] > MAX_GRAIN:
            n = _period(a) if a.shape[0] > MAX_GRAIN + 24 else MAX_GRAIN
            f = min(24, a.shape[0] - n)
            t = ((np.arange(f) + 0.5) / f)[:, None]
            out = a[:n].astype(np.float64)
            out[:f] = a[:f] * t + a[n:n + f] * (1 - t)
            a = np.clip(out + 0.5, 0, 255).astype(np.uint8)
        a = a.T
    return a


def adjust(a, brightness=0, contrast=0):
    """Luminosité (-150..150) et contraste (-50..100) : des courbes qui
    gardent le noir et le blanc, comme Photoshop (le grain ne sature pas)."""
    v = np.arange(256) / 255.0
    if brightness > 0:
        v = v ** (2 ** (-brightness / 75.0))
    elif brightness < 0:
        v = 1 - (1 - v) ** (2 ** (brightness / 75.0))
    if contrast > 0:
        g = 3.0 * min(contrast, 100) / 100.0
        v = 0.5 + 0.5 * np.tanh(g * (2 * v - 1)) / math.tanh(g)
    elif contrast < 0:
        v = 0.5 + (v - 0.5) * (1 + max(contrast, -50) / 100.0)
    return (np.clip(v, 0, 1) * 255 + 0.5).astype(np.uint8)[a]


def threshold(a):
    """Mélange maximal : presque un seuil."""
    v = np.clip((np.arange(256) - 127.5) * 4 + 127.5, 0, 255)
    return (v + 0.5).astype(np.uint8)[a]


def is_flat(a):
    return float(a.std()) < 2.0


def png_gray(a):
    h, w = a.shape
    raw = np.zeros((h, w + 1), np.uint8)
    raw[:, 1:] = a

    def ch(t, b):
        return struct.pack(">I", len(b)) + t + b + struct.pack(">I", zlib.crc32(t + b))
    return (b"\x89PNG\r\n\x1a\n" + ch(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 0, 0, 0, 0))
            + ch(b"IDAT", zlib.compress(raw.tobytes(), 6)) + ch(b"IEND", b""))


def _packbits(data, w, h, bpp):
    """h longueurs de lignes (16 bits) puis les lignes compressées."""
    row = w * bpp
    lens = struct.unpack(">%dH" % h, data[:2 * h])
    pos, out = 2 * h, bytearray()
    for n in lens:
        line, end = bytearray(), pos + n
        while pos < end and len(line) < row:
            c = data[pos]
            pos += 1
            if c < 128:
                line += data[pos:pos + c + 1]
                pos += c + 1
            elif c > 128:
                line += data[pos:pos + 1] * (257 - c)
                pos += 1
        pos = end
        out += bytes(line[:row]).ljust(row, b"\0")
    return bytes(out)


def _channel(data, w, h, depth, compressed):
    if w < 1 or h < 1 or w * h > MAX_PIXELS or depth not in (8, 16):
        raise ValueError("dimensions %d × %d, %d bits" % (w, h, depth))
    n = depth // 8
    raw = _packbits(data, w, h, n) if compressed else data[:w * h * n]
    if len(raw) < w * h * n:
        raise ValueError("image tronquée")
    # 16 bits gros-boutiste : l'octet de poids fort suffit
    return np.frombuffer(raw, np.uint8)[::n].reshape(h, w).copy()


# ─── Photoshop ─────────────────────────────────────────────────────────

def _abr_tips(b, subversion):
    """Bloc samp → {identifiant: pointe}."""
    tips, pos = {}, 0
    head = 47 if subversion == 1 else 301
    while pos + 4 <= len(b):
        n = struct.unpack(">I", b[pos:pos + 4])[0]
        d = b[pos + 4:pos + 4 + n]
        pos += 4 + n + (-n % 4)
        if n < head + 19:
            continue
        key = d[1:1 + d[0]].decode("latin-1")
        t, l, bo, r, depth, comp = struct.unpack(">iiiihB", d[head:head + 19])
        try:
            tips[key] = _channel(d[head + 19:], r - l, bo - t, depth, comp)
        except (ValueError, struct.error):
            pass
    return tips


class _Patterns:
    """Bloc patt, décodé à la demande (souvent plus de 100 Mo)."""
    def __init__(self, b):
        self.b, self.at = b, {}
        pos = 0
        while pos + 4 <= len(b):
            n = struct.unpack(">I", b[pos:pos + 4])[0]
            if n < 20:
                break
            try:
                r = D.Reader(b, pos + 4, min(pos + 4 + n, len(b)))
                r.u32()
                mode = r.u32()
                r.skip(4)
                r.unicode()
                ident = r.read(r.u8()).decode("latin-1")
                self.at[ident] = (mode, r.pos, pos + 4 + n)
            except (ValueError, struct.error, EOFError):
                pass
            pos += 4 + n + (-n % 4)

    def get(self, ident):
        if ident not in self.at:
            return None
        mode, pos, end = self.at[ident]
        b = self.b
        if mode == 2:
            pos += 256 * 3 + 4               # couleurs indexées : non lues
            return None
        _ver, _len, t, l, bo, r, chans = struct.unpack(">IIiiiiI", b[pos:pos + 28])
        w, h = r - l, bo - t
        pos += 28
        planes = []
        for _ in range(3 if mode == 3 else 1):
            written, n = struct.unpack(">II", b[pos:pos + 8])
            if not written or n < 23:
                break
            depth, t, l, bo, r, _d2, comp = struct.unpack(">IiiiiHB", b[pos + 8:pos + 31])
            planes.append(_channel(b[pos + 31:pos + 8 + n], r - l, bo - t, depth, comp))
            pos += 8 + n
        if not planes:
            return None
        if len(planes) == 3:
            v = 0.299 * planes[0] + 0.587 * planes[1] + 0.114 * planes[2]
            return (v + 0.5).astype(np.uint8)
        return planes[0]


PS_CONTROL = {1: "fade", 2: "pressure", 3: "tilt", 4: "wheel", 5: "direction",
              6: "direction", 7: "rotation"}
PS_MODE = {"Nrml": "normal", "Dslv": "dissolve", "Mltp": "multiply", "Drkn": "darken-only",
           "Lghn": "lighten-only", "Scrn": "screen", "Ovrl": "overlay", "Bhnd": "behind"}


def _ps_var(d, low=None):
    if not isinstance(d, dict):
        return Var()
    if low is None:
        low = d.get("Mnm ", 0.0)
    return Var(PS_CONTROL.get(d.get("bVTy", 0)), low / 100.0, d.get("jitter", 0.0) / 100.0)


def _ps_brush(p, tips, patterns, grains):
    t = p.get("Brsh") or {}
    b = Brush((p.get("Nm  ") or t.get("Nm  ") or "Brosse").strip("\0 "))
    b.size = max(1.0, float(t.get("Dmtr", 50.0)))
    b.spacing = float(t.get("Spcn", 25.0)) if t.get("Intr", True) else 5.0
    b.angle = float(t.get("Angl", 0.0))
    b.roundness = float(t.get("Rndn", 100.0)) / 100.0
    b.flip_x, b.flip_y = bool(t.get("flipX")), bool(t.get("flipY"))
    b.hardness = float(t.get("Hrdn", 100.0)) / 100.0
    if "sampledData" in t:
        b.tip = tips.get(t["sampledData"].strip("\0 "))
        if b.tip is None:
            raise ValueError("pointe absente du fichier")
    elif t.classID not in ("computedBrush", ""):
        b.lost.append("pointe 3D (poils, érodable), remplacée par une ronde")

    if p.get("useTipDynamics"):
        b.v_size = _ps_var(p.get("szVr"), p.get("minimumDiameter", 0.0))
        b.v_angle = _ps_var(p.get("angleDynamics"))
        b.v_round = _ps_var(p.get("roundnessDynamics"), p.get("minimumRoundness", 0.0))
        if p.get("flipX") or p.get("flipY"):
            b.lost.append("retournement au hasard")

    if p.get("useScatter"):
        sc = p.get("scatterDynamics") or {}
        b.scatter = sc.get("jitter", 0.0) / 100.0
        b.v_scatter = Var(PS_CONTROL.get(sc.get("bVTy", 0)))
        b.count = max(1.0, float(p.get("Cnt ", 1.0)))
        if (p.get("countDynamics") or {}).get("bVTy") or \
                (p.get("countDynamics") or {}).get("jitter"):
            b.lost.append("nombre de touches variable")

    opts = p.get("toolOptions") or {}
    b.opacity = opts.get("Opct", 100) / 100.0
    b.flow = opts.get("flow", 100) / 100.0
    b.mode = PS_MODE.get(str(opts.get("Md  ", "Nrml")))
    if b.mode is None:
        b.mode = "normal"
        b.lost.append("mode de fusion")
    if p.get("usePaintDynamics"):
        op, fl = _ps_var(p.get("opVr")), _ps_var(p.get("prVr"))
        # opacité et flux : une seule sortie dans GIMP, la plus parlante
        b.v_opacity = op if op.control else (fl if fl.control else (op or fl))

    if p.get("useTexture") and isinstance(p.get("Txtr"), dict):
        ident = p["Txtr"].get("Idnt", "").strip("\0 ")
        blend = str(p.get("textureBlendMode", "Mltp"))
        # Soustraction : c'est le noir du motif qui laisse passer la peinture
        invert = bool(p.get("InvT")) != (blend in ("Sbtr", "blendSubtraction"))
        scale = max(1.0, float(p.get("textureScale", 100.0))) / 100.0
        bri, con = p.get("textureBrightness", 0), p.get("textureContrast", 0)
        hard = blend in ("hardMix", "HrdM")
        key = (ident, round(scale, 3), bri, con, invert, hard)
        if key not in grains:
            a = patterns.get(ident) if patterns else None
            if a is not None:
                a = adjust(tile(a, scale), bri, con)
                if hard:
                    a = threshold(a)
                if invert:
                    a = 255 - a
            grains[key] = a
        if grains[key] is None:
            b.lost.append("texture (motif absent ou illisible)")
        elif is_flat(grains[key]):
            pass                                # motif uni : aucun effet
        else:
            b.grain, b.grain_key = grains[key], key
            b.grain_strength = float(p.get("textureDepth", 100.0)) / 100.0
            if p.get("TxtC") and (p.get("textureDepthDynamics") or {}).get("bVTy"):
                b.lost.append("profondeur de texture selon la pression")

    if (p.get("dualBrush") or {}).get("useDualBrush"):
        b.lost.append("double forme")
    if p.get("useColorDynamics"):
        b.lost.append("variation de couleur")
    if p.get("Wtdg"):
        b.lost.append("bords humides")
    if p.get("Nose"):
        b.lost.append("bruit")
    return b


def read_abr(data):
    """→ ([Brush], [(nom, erreur)])"""
    if len(data) < 12:
        raise ImportError_("fichier trop court")
    version, sub = struct.unpack(">HH", data[:4])
    if version in (1, 2):
        return _read_abr_old(data, version, sub)
    if version not in (6, 7, 9, 10) or sub not in (1, 2):
        raise ImportError_("version de fichier .abr inconnue (%d.%d)" % (version, sub))
    blocks, pos = {}, 4
    while pos + 12 <= len(data) and data[pos:pos + 4] == b"8BIM":
        key, n = data[pos + 4:pos + 8], struct.unpack(">I", data[pos + 8:pos + 12])[0]
        blocks[key] = data[pos + 12:pos + 12 + n]
        pos += 12 + n + (-n % 4)
    tips = _abr_tips(blocks.get(b"samp", b""), sub)
    out, bad, presets = [], [], []
    if b"desc" in blocks:
        try:
            r = D.Reader(blocks[b"desc"])
            r.u32()
            presets = D.read_descriptor(r).get("Brsh") or []
        except (ValueError, struct.error, EOFError):
            presets = []
    if not presets:                     # réglages illisibles : les pointes seules
        for i, tip in enumerate(tips.values()):
            b = Brush("Brosse %d" % (i + 1))
            b.tip, b.size = tip, float(max(tip.shape))
            b.lost.append("réglages illisibles")
            out.append(b)
        return out, bad
    patterns, grains = _Patterns(blocks.get(b"patt", b"")), {}
    for p in presets:
        if not isinstance(p, dict) or not isinstance(p.get("Brsh"), dict):
            continue
        try:
            out.append(_ps_brush(p, tips, patterns, grains))
        except (ValueError, KeyError, TypeError, struct.error) as e:
            bad.append((str(p.get("Nm  ", "?")).strip("\0 "), str(e)))
    return out, bad


def _read_abr_old(data, version, count):
    """Photoshop ≤ 6 : espacement seulement."""
    out, bad, pos = [], [], 4
    for i in range(count):
        if pos + 6 > len(data):
            break
        kind, n = struct.unpack(">HI", data[pos:pos + 6])
        d = data[pos + 6:pos + 6 + n]
        pos += 6 + n
        b = Brush("Brosse %d" % (i + 1))
        try:
            if kind == 1:
                _m, sp, dia, rnd, ang, hard = struct.unpack(">IHHHhH", d[:14])
                b.spacing, b.size, b.angle = sp, max(1, dia), ang
                b.roundness, b.hardness = rnd / 100.0, hard / 100.0
            elif kind == 2:
                r = D.Reader(d)
                r.u32()
                b.spacing = r.u16()
                if version == 2:
                    b.name = r.unicode().strip("\0 ") or b.name
                r.skip(1 + 8)
                t, l, bo, ri = (r.i32() for _ in range(4))
                depth, comp = r.i16(), r.u8()
                b.tip = _channel(d[r.pos:], ri - l, bo - t, depth, comp)
                b.size = float(max(b.tip.shape))
            else:
                continue
            out.append(b)
        except (ValueError, struct.error, EOFError) as e:
            bad.append((b.name, str(e)))
    return out, bad


# ─── Procreate ─────────────────────────────────────────────────────────

PROCREATE_SIZE = 400.0     # px pour maxSize = 1 (approché : dépend de la toile)
PROCREATE_MODE = {0: "normal", 1: "multiply", 2: "screen", 11: "overlay"}


def _archive(data):
    """Brush.archive (NSKeyedArchiver) → dict simple."""
    a = plistlib.loads(data)
    objs = a["$objects"]

    def val(v):
        if isinstance(v, plistlib.UID):
            v = objs[v.data]
            if v == "$null":
                return None
        return v
    root = objs[a["$top"]["root"].data]
    return {k: val(v) for k, v in root.items()}


def orient(a, code):
    """Orientation EXIF (1 à 8) notée par Procreate pour ses images."""
    if a is None or code not in (2, 3, 4, 5, 6, 7, 8):
        return a
    return {2: lambda: a[:, ::-1], 3: lambda: a[::-1, ::-1], 4: lambda: a[::-1],
            5: lambda: a.T, 6: lambda: a[::-1].T, 7: lambda: a[::-1, ::-1].T,
            8: lambda: a[:, ::-1].T}[code]()


def _procreate_brush(z, folder, names, load_image):
    def image(name):
        path = folder + name
        if path not in names:
            return None
        if z.getinfo(path).file_size > 100000000:
            raise ValueError("image trop lourde")
        return load_image(z.read(path))

    s = _archive(z.read(folder + "Brush.archive"))

    def num(key, default=0.0):
        v = s.get(key, default)
        return float(v) if isinstance(v, (int, float)) else default

    b = Brush(str(s.get("name") or "Brosse"))
    b.tip = orient(image("Shape.png"), s.get("shapeOrientation"))
    if b.tip is None:
        if s.get("bundledShapePath") and "Hard" not in str(s["bundledShapePath"]):
            b.lost.append("forme de la bibliothèque Procreate, remplacée par une ronde")
    elif s.get("shapeInverted"):
        b.tip = 255 - b.tip
    b.size = max(2.0, num("maxSize", 0.2) * PROCREATE_SIZE)
    b.spacing = max(2.0, num("plotSpacing") * 100.0)
    b.angle = math.degrees(num("shapeAngle"))
    b.roundness = min(1.0, max(0.05, num("shapeRoundness", 1.0)))
    b.opacity = min(1.0, max(0.05, num("maxOpacity", 1.0)))
    b.flow = min(1.0, max(0.05, num("dynamicsGlazedFlow", 1.0)))
    b.mode = PROCREATE_MODE.get(s.get("blendMode", 0), "normal")

    def var(pressure, tilt, jitter):
        p, t = num(pressure), num(tilt)
        if abs(p) > 0.02:
            if p < 0:
                b.lost.append("pression inversée")
                return Var(None, 0.0, num(jitter))
            return Var("pressure", max(0.0, 1.0 - p), num(jitter))
        if t > 0.02:
            return Var("tilt", max(0.0, 1.0 - t), num(jitter))
        return Var(None, 0.0, num(jitter))
    b.v_size = var("dynamicsPressureSize", "dynamicsTiltSize", "dynamicsJitterSize")
    b.v_opacity = var("dynamicsPressureOpacity", "dynamicsTiltOpacity",
                      "dynamicsJitterOpacity")
    # shapeRotation 1 = suit le trait ; shapeScatter = rotation au hasard
    b.v_angle = Var("direction" if num("shapeRotation") > 0.5 else None, 0.0,
                    1.0 if s.get("shapeRandomise") else min(1.0, num("shapeScatter")))
    low = num("dynamicsPressureShapeRoundnessMinimum", 1.0)
    if low < 0.98 and num("dynamicsPressureShapeRoundness", 1.0) < 0.98:
        b.v_round = Var("pressure", low)
    b.scatter = num("plotJitter")
    if num("shapeCount") > 0:
        b.count = 1 + round(num("shapeCount") * 15)

    grain = orient(image("Grain.png"), s.get("textureOrientation"))
    depth = num("grainDepth", 1.0)
    if grain is None:
        if s.get("bundledGrainPath"):
            b.lost.append("grain de la bibliothèque Procreate")
    elif depth > 0.01:
        # échelle de Procreate : 0 à 10 environ, relative à la toile (approché)
        scale = min(1.0, max(0.12, num("textureScale", 1.0) * 0.25))
        grain = adjust(tile(grain, scale), num("textureBrightness") * 150,
                       num("textureContrast") * (100 if num("textureContrast") > 0 else 50))
        if s.get("textureInverted"):
            grain = 255 - grain
        if not is_flat(grain):
            b.grain, b.grain_key, b.grain_strength = grain, folder, min(1.0, depth)
        if num("textureMovement", 1.0) < 0.98:
            b.lost.append("grain qui suit le trait (il reste fixé sur la toile)")

    if num("wetEdgesAmount") > 0.01 or num("burntEdgesAmount") > 0.01:
        b.lost.append("bords humides ou brûlés")
    if num("dynamicsMix") > 0.01 or num("dynamicsWetAccumulation") > 0.9:
        b.lost.append("mélange humide")
    if any(num("dynamicsJitter" + k) > 0.01 for k in
           ("Hue", "Saturation", "Lightness", "Darkness", "StrokeHue", "StrokeSaturation",
            "StrokeLightness", "StrokeDarkness")):
        b.lost.append("variation de couleur")
    if any(n.startswith(folder + "Sub") for n in names):
        b.lost.append("double forme")
    return b


def read_procreate(path, load_image):
    out, bad = [], []
    with zipfile.ZipFile(path) as z:
        names = set(z.namelist())
        folders = [n[:-len("Brush.archive")] for n in z.namelist()
                   if n.endswith("Brush.archive") and not n.startswith("__MACOSX")
                   and not re.search(r"(^|/)(Reset|Sub\d*)/", n)]
        order = []
        if "brushset.plist" in names:
            try:
                order = plistlib.loads(z.read("brushset.plist")).get("brushes", [])
            except Exception:
                pass
        rank = {n + "/": i for i, n in enumerate(order)}
        folders.sort(key=lambda f: rank.get(f, len(rank)))
        for f in folders:
            try:
                b = _procreate_brush(z, f, names, load_image)
                if not b.name.startswith("\U0001F4C1"):    # 📁 : un simple intertitre
                    out.append(b)
            except Exception as e:
                bad.append((f.strip("/") or os.path.basename(path), str(e)))
    return out, bad


# ─── écriture ──────────────────────────────────────────────────────────

def file_name(name):
    s = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', "-", name).strip(" .-")
    return s[:80] or "brosse"


def _q(s):
    return '"%s"' % re.sub(r"[\x00-\x1f]", " ", s).replace("\\", "\\\\").replace('"', '\\"')


def gbr(name, tip, spacing):
    h, w = tip.shape
    n = name.encode("utf-8") + b"\0"
    return (struct.pack(">IIIII4sI", 28 + len(n), 2, w, h, 1, b"GIMP",
                        int(min(max(round(spacing), 1), 5000))) + n + tip.tobytes())


def vbr(name, size, hardness, roundness, angle, spacing):
    """Pointe ronde : une brosse calculée de GIMP, nette à toute taille."""
    n = name.encode("utf-8")[:250].decode("utf-8", "ignore")
    return "GIMP-VBR\n1.5\n%s\ncircle\n%.6f\n%.6f\n2\n%.6f\n%.6f\n%.6f\n" % (
        n, min(max(spacing, 1.0), 5000.0), min(max(size / 2.0, 0.5), 1000.0),
        min(max(hardness, 0.0), 1.0), min(max(1.0 / max(roundness, 0.05), 1.0), 20.0),
        angle % 180.0)


INPUTS = ("pressure", "velocity", "direction", "tilt", "wheel", "rotation", "random", "fade")


def _curve(name, a, b):
    y = np.linspace(min(max(a, 0), 1), min(max(b, 0), 1), 256)
    return ("    (%s-curve\n        (curve-type smooth)\n        (n-points 2)\n"
            "        (points 4 0.000000 %.6f 1.000000 %.6f)\n        (n-samples 256)\n"
            "        (samples 256 %s))" % (name, y[0], y[-1], " ".join("%.6f" % v for v in y)))


def _output(name, curves):
    out = ["(%s-output" % name]
    out += ["    (use-%s %s)" % (i, "yes" if i in curves else "no") for i in INPUTS]
    out += [_curve(i, *curves[i]) for i in INPUTS if i in curves]
    return "\n".join(out) + ")"


def _linear(v, lost, what):
    """Courbes d'une sortie taille ou opacité. GIMP fait la moyenne des
    entrées : un petit hasard à côté de la pression empêcherait le trait de
    s'affiner, il est laissé de côté."""
    c = {}
    if v.control in ("pressure", "wheel", "tilt", "rotation"):
        c[v.control] = (v.low, 1.0)
    elif v.control == "fade":
        c["fade"] = (1.0, v.low)
    if v.jitter > 0.005:
        if not c:
            c["random"] = (max(1.0 - v.jitter, v.low), 1.0)
        elif v.jitter >= 0.4:
            c["random"] = (max(1.0 - v.jitter, v.low), 1.0)
        elif v.jitter > 0.1:
            lost.append("petite variation au hasard (%s)" % what)
    return c


def convert(b):
    """Brush → (pointe ou None si ronde, angle, espacement, sorties de
    dynamique, options)."""
    tip, grow = b.tip, 1.0
    if tip is not None:
        if tip.size == 0 or not tip.any():
            raise ValueError("pointe vide")
        if b.flip_x:
            tip = tip[:, ::-1]
        if b.flip_y:
            tip = tip[::-1]
        h, w = tip.shape
        k = min(1.0, MAX_TIP / max(h, w))
        if k < 1 or b.roundness < 0.995:
            tip = resize(tip, w * k, h * k * max(b.roundness, 0.02))
    out, opts, angle = {}, {}, b.angle

    size = _linear(b.v_size, b.lost, "taille")
    if size:
        out["size"] = size
    opac = _linear(b.v_opacity, b.lost, "opacité")
    if opac:
        out["opacity"] = opac

    v = b.v_angle
    if v.control and not (v.jitter >= 0.5 and v.control != "direction"):
        c = "pressure" if v.control == "pressure" else v.control
        out["angle"] = {c: (0.0, 1.0)}
        if v.jitter > 0.05:
            b.lost.append("angle au hasard autour de la direction")
    elif v.jitter > 0.005:
        j = min(v.jitter, 1.0)
        out["angle"] = {"random": (0.0, j)}
        if j < 0.995:
            angle -= 180.0 * j              # le hasard reste centré sur l'angle

    v = b.v_round
    if v:
        low = max(v.low, 0.05, 0.0 if v.control else 1.0 - v.jitter)
        if low < 0.98:
            c = v.control if v.control in ("pressure", "tilt", "wheel", "fade") else "random"
            out["aspect-ratio"] = {c: (1.0, 0.0) if c in ("pressure", "wheel") else (0.0, 1.0)}
            opts["brush-aspect-ratio"] = 20.0 * (1.0 - low)

    if tip is not None:
        before = max(tip.shape)
        tip = rotate(tip, angle)
        # la rotation agrandit le cadre ; GIMP mesure la taille sur le cadre
        grow = max(tip.shape) / float(before)

    spacing = b.spacing
    if b.count > 1.5:                       # n touches par pas = pas n fois plus court
        spacing = max(1.0, spacing / b.count)
    opts["brush-size"] = min(max(b.size * grow, 1.0), 10000.0)
    if b.scatter > 0.005:
        opts["use-jitter"] = True
        opts["jitter-amount"] = min(b.scatter, 50.0)
        if b.v_scatter.control == "pressure":
            out["jitter"] = {"pressure": (0.0, 1.0)}
    opts["opacity"] = min(1.0, max(0.01, b.opacity * b.flow))
    if b.flow < 0.99:                       # le flux s'accumule dans le trait
        opts["application-mode"] = "incremental"
    return tip, angle, spacing / grow, out, opts


class Writer:
    """Écrit les brosses d'un pack dans le dossier de configuration."""
    def __init__(self, root, pack):
        self.root = root
        self.pack = pack
        self.used, self.files, self.grains = set(), [], {}
        base, i = file_name(pack), 2
        self.dir = base
        while any(os.path.exists(os.path.join(root, k, self.dir))
                  for k in ("brushes", "dynamics", "patterns", "tool-presets")):
            self.dir = "%s (%d)" % (base, i)      # jamais d'écrasement
            i += 1
        self.label = self.dir

    def _write(self, kind, name, data):
        d = os.path.join(self.root, kind, self.dir)
        os.makedirs(d, exist_ok=True)
        path = os.path.join(d, name)
        with open(path, "wb") as f:
            f.write(data if isinstance(data, bytes) else data.encode("utf-8"))
        self.files.append(path)

    def add(self, b):
        tip, angle, spacing, outputs, opts = convert(b)
        name, fn, i = b.name, file_name(b.name), 2
        while fn.lower() in self.used:
            # le numéro après la coupe : deux noms très longs restent distincts
            name = "%s (%d)" % (b.name, i)
            fn = "%s (%d)" % (file_name(b.name), i)
            i += 1
        self.used.add(fn.lower())
        full = "%s — %s" % (name, self.label)    # nom unique dans GIMP

        if tip is None:
            self._write("brushes", fn + ".vbr",
                        vbr(full, b.size, b.hardness, b.roundness, angle, spacing))
        else:
            self._write("brushes", fn + ".gbr", gbr(full, tip, spacing))
        if outputs:
            text = ["# GIMP dynamics file", "", "(name %s)" % _q(full)]
            text += [_output(o, outputs.get(o, {})) for o in
                     ("opacity", "size", "angle", "aspect-ratio", "jitter")]
            self._write("dynamics", fn + ".gdyn",
                        "\n".join(text) + "\n\n# end of GIMP dynamics file\n")
        pattern = None
        if b.grain is not None and b.grain_strength > 0.01:
            pattern = self.grains.get(b.grain_key)
            if pattern is None:
                pattern = "%s — grain %d.png" % (file_name(self.label), len(self.grains) + 1)
                self._write("patterns", pattern, png_gray(b.grain))
                self.grains[b.grain_key] = pattern

        o = ['(tool "gimp-paintbrush-tool")', "(brush %s)" % _q(full)]
        if outputs:
            o.append("(dynamics %s)" % _q(full))
        o.append("(dynamics-enabled %s)" % ("yes" if outputs else "no"))
        o.append("(paint-mode %s)" % b.mode)
        o.append("(brush-hardness 1.000000)")
        for k, v in opts.items():
            o.append("(%s %s)" % (k, "yes" if v is True else v if isinstance(v, str)
                                  else "%.6f" % v))
        if pattern:
            o += ["(pattern %s)" % _q(pattern), "(paper-texture yes)",
                  "(paper-strength %.6f)" % min(1.0, b.grain_strength),
                  "(paper-scale 1.000000)"]
        self._write("tool-presets", fn + ".gtp",
                    "# GIMP tool preset file — ChopGimp, brosse importée\n\n"
                    '(icon-name "gimp-tool-paintbrush")\n(name %s)\n'
                    '(tool-options "GimpPaintOptions"\n    %s)\n'
                    "(use-fg-bg no)\n(use-opacity-paint-mode yes)\n(use-brush yes)\n"
                    "(use-dynamics %s)\n(use-mypaint-brush no)\n(use-gradient no)\n"
                    "(use-pattern %s)\n(use-palette no)\n(use-font no)\n\n"
                    "# end of GIMP tool preset file\n"
                    % (_q(full), "\n    ".join(o), "yes" if outputs else "no",
                       "yes" if pattern else "no"))
        return full
