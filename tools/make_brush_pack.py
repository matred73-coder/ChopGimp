#!/usr/bin/env python3
"""ChopGimp 4.5.11 — pack « Encres et grains » (créations originales, 2026).

Génère les 6 encres MyPaint (mypaint/chopgimp/*.myb) et les 5 textures de
papier (patterns/ChopGimp *.png, 256 px, raccord sans couture) sous <sortie>.
Rendu stable (graine 4511). Les fichiers livrés sont dans data/mypaint-brushes
et data/patterns ; les aperçus *_prev.png des encres ont été rendus à part
(libmypaint) ; les préréglages des 12 brosses viennent de
tools/build_brush_library.py.

    python3 tools/make_brush_pack.py <sortie>
"""
import json, math, os, random, struct, sys, zlib
OUT = sys.argv[1]
for sub in ("mypaint/chopgimp", "patterns"):
    os.makedirs(os.path.join(OUT, sub), exist_ok=True)
random.seed(4511)

# ── 6 encres MyPaint (originales) ──────────────────────────────────────
GATE = {"pressure": [[0.0, 0.0], [0.02, 0.0], [0.02, 1.0], [1.0, 1.0]]}   # rien sans pression
def brush(desc, s):
    base = {"anti_aliasing": (1.0, {}), "color_v": (0.0, {}), "opaque_multiply": (0.0, GATE),
            "opaque_linearize": (0.9, {}), "dabs_per_actual_radius": (5.0, {})}
    base.update(s)
    return {"comment": "MyPaint brush file", "group": "", "parent_brush_name": "", "version": 3,
            "description": desc, "notes": "ChopGimp — brosse originale (2026), licence du projet ChopGimp",
            "settings": {k: {"base_value": v[0], "inputs": v[1]} for k, v in base.items()}}
INKS = {
 "feutre-use": brush("Feutre usé : trait un peu sec, bords irréguliers", {
    "radius_logarithmic": (1.4, {}), "hardness": (0.5, {}), "opaque": (1.0, {"random": [[0, -0.3], [1, 0]]}),
    "radius_by_random": (0.15, {}), "offset_by_random": (0.08, {}), "tracking_noise": (0.1, {}),
    "elliptical_dab_ratio": (1.6, {}), "elliptical_dab_angle": (45.0, {})}),
 "plume-effilee": brush("Plume effilée : fine en effleurant, large en appuyant", {
    "radius_logarithmic": (1.35, {"pressure": [[0, -1.3], [1, 0.3]]}), "hardness": (0.95, {}), "opaque": (1.0, {}),
    "elliptical_dab_ratio": (2.4, {}), "elliptical_dab_angle": (30.0, {}), "dabs_per_actual_radius": (6.0, {}),
    "slow_tracking": (1.5, {})}),
 "encre-qui-bave": brush("Encre qui bave : le trait s'élargit et file quand on ralentit", {
    "radius_logarithmic": (1.3, {"speed1": [[0, 0.55], [4, -0.35]]}), "hardness": (0.6, {}), "opaque": (1.0, {}),
    "smudge": (0.25, {}), "smudge_length": (0.8, {}), "offset_by_random": (0.15, {}), "radius_by_random": (0.2, {})}),
 "encre-seche": brush("Encre sèche : le trait se casse et accroche le papier", {
    "radius_logarithmic": (0.75, {}), "hardness": (1.0, {}), "dabs_per_actual_radius": (12.0, {}),
    "opaque": (1.0, {"random": [[0, -1.0], [0.35, -1.0], [0.36, 0.0], [1, 0.0]]}),
    "offset_by_random": (1.7, {}), "radius_by_random": (0.3, {})}),
 "pinceau-encreur": brush("Pinceau encreur : pleins et déliés, s'affine en vitesse", {
    "radius_logarithmic": (1.7, {"pressure": [[0, -1.6], [1, 0.45]], "speed1": [[0, 0], [6, -0.3]]}),
    "hardness": (0.85, {}), "opaque": (1.0, {}), "slow_tracking": (2.0, {})}),
 "stylo-qui-coule": brush("Stylo qui coule : trait fin avec des taches d'encre", {
    "radius_logarithmic": (0.9, {"random": [[0, 0], [0.993, 0], [0.995, 0.9], [1, 1.2]]}),
    "hardness": (0.85, {}), "opaque": (1.0, {}), "dabs_per_actual_radius": (4.0, {})}),
}
for name, d in INKS.items():
    json.dump(d, open(os.path.join(OUT, "mypaint", "chopgimp", name + ".myb"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)

# ── 5 textures de papier (originales, raccord sans couture) ────────────
N = 256
def png_gray(path, px):
    raw = b"".join(b"\x00" + bytes(px[y * N:(y + 1) * N]) for y in range(N))
    def ch(t, b): return struct.pack(">I", len(b)) + t + b + struct.pack(">I", zlib.crc32(t + b) & 0xffffffff)
    open(path, "wb").write(b"\x89PNG\r\n\x1a\n" + ch(b"IHDR", struct.pack(">IIBBBBB", N, N, 8, 0, 0, 0, 0))
                           + ch(b"IDAT", zlib.compress(raw, 9)) + ch(b"IEND", b""))
def clamp(v): return max(0, min(255, int(v)))
def value_noise(cell):
    g = N // cell; grid = [[random.random() for _ in range(g)] for _ in range(g)]
    out = []
    for y in range(N):
        for x in range(N):
            fx, fy = x / cell, y / cell; x0, y0 = int(fx), int(fy); tx, ty = fx - x0, fy - y0
            tx, ty = tx * tx * (3 - 2 * tx), ty * ty * (3 - 2 * ty)
            a = grid[y0 % g][x0 % g]; b = grid[y0 % g][(x0 + 1) % g]
            c = grid[(y0 + 1) % g][x0 % g]; d = grid[(y0 + 1) % g][(x0 + 1) % g]
            out.append((a * (1 - tx) + b * tx) * (1 - ty) + (c * (1 - tx) + d * tx) * ty)
    return out
fin = [clamp(255 * (0.5 * random.random() + 0.5 * v)) for v in value_noise(2)]
png_gray(os.path.join(OUT, "patterns", "ChopGimp grain fin.png"), fin)
ep = value_noise(8); ep2 = value_noise(2)
png_gray(os.path.join(OUT, "patterns", "ChopGimp grain epais.png"), [clamp(255 * min(1, max(0, (0.7 * a + 0.3 * b - 0.25) * 2.0))) for a, b in zip(ep, ep2)])
pts = [(random.random() * N, random.random() * N) for _ in range(38)]
cr = []
for y in range(N):
    for x in range(N):
        ds = sorted(min((x - px + dx) ** 2 + (y - py + dy) ** 2 for dx in (-N, 0, N) for dy in (-N, 0, N)) for px, py in pts)
        e = math.sqrt(ds[1]) - math.sqrt(ds[0])
        cr.append(clamp(255 - 140 * min(1, e / 3.5) + (random.random() - 0.5) * 90))   # fissures claires = peintes
png_gray(os.path.join(OUT, "patterns", "ChopGimp craquele.png"), cr)
du = [15] * (N * N)   # fond sombre = pas de peinture
for _ in range(2600):
    cx, cy, r = random.randrange(N), random.randrange(N), random.choice((0, 0, 1, 1, 2))
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            if dx * dx + dy * dy <= r * r:
                du[((cy + dy) % N) * N + (cx + dx) % N] = 245
png_gray(os.path.join(OUT, "patterns", "ChopGimp poussiere.png"), du)
cols = value_noise(4)[:N]; tr = []
rows = [random.random() for _ in range(N)]
for y in range(N):
    for x in range(N):
        tr.append(clamp(255 * min(1, max(0, (cols[x] - 0.35) * 2.2 + (rows[y] - 0.5) * 0.25 + (random.random() - 0.5) * 0.2))))
png_gray(os.path.join(OUT, "patterns", "ChopGimp trame.png"), tr)
print("ok")
