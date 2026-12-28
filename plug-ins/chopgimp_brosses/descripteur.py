"""Descripteurs Photoshop (repris de chopgimp_psd/psdparse.py, même code)."""
import struct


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


