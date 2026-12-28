#!/usr/bin/env python3
"""Fichiers d'essai pour « Importer des brosses » : un .abr (Photoshop, 2
brosses) et un .brushset (Procreate, 1 brosse), créés de zéro.

    python3 tools/fixtures/make_brushes.py <dossier>
"""
import os
import plistlib
import struct
import sys
import zipfile
import zlib


def _u(s):
    return struct.pack(">I", len(s) + 1) + (s + "\0").encode("utf-16-be")


def _k(s):
    return struct.pack(">I", 0 if len(s) == 4 else len(s)) + s.encode()


def _v(v):
    if isinstance(v, tuple) and v[0] == "obj":
        return b"Objc" + _d(v[1], v[2])
    if isinstance(v, tuple) and v[0] == "enum":
        return b"enum" + _k("BlnM") + _k(v[1])
    if isinstance(v, tuple):
        return b"UntF" + v[1].encode() + struct.pack(">d", v[0])
    if isinstance(v, bool):
        return b"bool" + bytes([v])
    if isinstance(v, int):
        return b"long" + struct.pack(">i", v)
    if isinstance(v, str):
        return b"TEXT" + _u(v)
    return b"VlLs" + struct.pack(">I", len(v)) + b"".join(_v(x) for x in v)


def _d(cls, items):
    return _u("") + _k(cls) + struct.pack(">I", len(items)) + \
        b"".join(_k(k) + _v(v) for k, v in items.items())


def _var(control, jitter):
    return ("obj", "brVr", {"bVTy": control, "fStp": 25, "jitter": (jitter, "#Prc"),
                            "Mnm ": (0.0, "#Prc")})


def abr():
    w, h = 24, 12
    tip = b"\xff" * (w * h)
    ident = "00000000-0000-0000-0000-000000000001"
    body = (bytes([36]) + ident.encode()).ljust(301, b"\0") + \
        struct.pack(">iiiihB", 0, 0, h, w, 8, 0) + tip
    samp = struct.pack(">I", len(body)) + body + b"\0" * (-len(body) % 4)
    # motif 16 × 16 : moitié gauche blanche, moitié droite noire
    # assez de bords pour être une trame, pas les jointures d'une photo répétée
    n = 128
    pix = (b"\xff" * 8 + b"\0" * 8) * (n // 16) * n
    pid = "00000000-0000-0000-0000-000000000002"
    chan = struct.pack(">IiiiiHB", 8, 0, 0, n, n, 8, 0) + pix
    vma = struct.pack(">iiiiI", 0, 0, n, n, 24) + struct.pack(">II", 1, len(chan)) + chan
    pat = struct.pack(">IIhh", 1, 1, n, n) + _u("Rayures") + bytes([36]) + pid.encode() + \
        struct.pack(">II", 3, len(vma)) + vma
    patt = struct.pack(">I", len(pat)) + pat + b"\0" * (-len(pat) % 4)
    textured = {
        "Nm  ": "Essai texture",
        "Brsh": ("obj", "sampledBrush", {
            "Dmtr": (40.0, "#Pxl"), "Angl": (0.0, "#Ang"), "Rndn": (100.0, "#Prc"),
            "Spcn": (30.0, "#Prc"), "Intr": True, "sampledData": ident}),
        "useTipDynamics": True, "minimumDiameter": (20.0, "#Prc"),
        "minimumRoundness": (25.0, "#Prc"), "szVr": _var(2, 0.0),
        "angleDynamics": _var(0, 100.0), "roundnessDynamics": _var(0, 0.0),
        "useScatter": True, "Cnt ": 2, "bothAxes": True,
        "scatterDynamics": _var(0, 150.0), "countDynamics": _var(0, 0.0),
        "useTexture": True, "textureBlendMode": ("enum", "Mltp"),
        "textureDepth": (100.0, "#Prc"), "textureScale": (100.0, "#Prc"),
        "Txtr": ("obj", "Ptrn", {"Nm  ": "Rayures", "Idnt": pid}),
        "toolOptions": ("obj", "PbTl", {"flow": 50, "Opct": 80, "Md  ": ("enum", "Mltp")})}
    simple = {"Nm  ": "Essai rond", "Brsh": ("obj", "computedBrush", {
        "Dmtr": (30.0, "#Pxl"), "Hrdn": (50.0, "#Prc"), "Angl": (0.0, "#Ang"),
        "Rndn": (100.0, "#Prc"), "Spcn": (25.0, "#Prc"), "Intr": True})}
    desc = struct.pack(">I", 16) + _d("null", {"Brsh": [("obj", "brushPreset", textured),
                                                        ("obj", "brushPreset", simple)]})
    out = struct.pack(">HH", 10, 2)
    for key, b in ((b"samp", samp), (b"patt", patt), (b"desc", desc)):
        out += b"8BIM" + key + struct.pack(">I", len(b)) + b + b"\0" * (-len(b) % 4)
    return out


def _png(w, h, f):
    raw = b"".join(b"\0" + bytes(f(x, y) for x in range(w)) for y in range(h))

    def ch(t, b):
        return struct.pack(">I", len(b)) + t + b + struct.pack(">I", zlib.crc32(t + b))
    return b"\x89PNG\r\n\x1a\n" + ch(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 0, 0, 0, 0)) + \
        ch(b"IDAT", zlib.compress(raw)) + ch(b"IEND", b"")


def brushset(path):
    root = {"name": plistlib.UID(2), "maxSize": 0.25, "plotSpacing": 0.1, "plotJitter": 0.5,
            "dynamicsPressureSize": 0.75, "shapeRotation": 1.0, "maxOpacity": 1.0,
            "grainDepth": 0.8, "textureScale": 4.0, "textureInverted": True}
    arch = plistlib.dumps({"$archiver": "NSKeyedArchiver", "$version": 100000,
                           "$top": {"root": plistlib.UID(1)},
                           "$objects": ["$null", root, "Essai Procreate"]},
                          fmt=plistlib.FMT_BINARY)
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("brushset.plist", plistlib.dumps({"name": "Essai", "brushes": ["A"]}))
        z.writestr("A/Brush.archive", arch)
        z.writestr("A/Shape.png", _png(32, 32, lambda x, y: 255 if 4 < x < 28 else 0))
        z.writestr("A/Grain.png", _png(64, 64, lambda x, y: 255 if x // 8 % 2 else 0))


def write(folder):
    os.makedirs(folder, exist_ok=True)
    a, b = os.path.join(folder, "essai-ps.abr"), os.path.join(folder, "essai-procreate.brushset")
    with open(a, "wb") as f:
        f.write(abr())
    brushset(b)
    return a, b


if __name__ == "__main__":
    print("\n".join(write(sys.argv[1])))
