#!/usr/bin/env python3
"""ChopGimp 4.5.11 — bibliothèque de brosses unique (Pinceau + Pinceau MyPaint).

Écrit :
  config/brush-library.ini         les « Essentielles » par usage et les brosses
                                   masquées (lu par
                                   app/display/chopgimp-brushes.c, installé dans
                                   etc/gimp/3.0)
  presets/tool-presets/Pack-*.gtp  les 12 brosses du pack « Encres et grains »

Entrées : config/brush-essentials.txt (le choix validé, « famille:nom »),
config/mybrush-categories.ini (catégories des brosses MyPaint).

    python3 tools/build_brush_library.py
"""
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG = os.path.join(ROOT, "config")
PRESETS = os.path.join(ROOT, "presets", "tool-presets")

# brosses classiques de GIMP → catégorie d'usage (mêmes noms que MyPaint)
GIMP_CAT = [
    (r"^1\. Pixel|^Pixel \(1x1", "Pixel art"),
    (r"^2\. |^Acrylic|^Bristles|^Oils", "Peinture couvrante"),
    (r"^Chalk|^Charcoal|^Pencil", "Crayon, fusain, pastel"),
    (r"^Hatch Pen", "Encre, stylo, feutre"),
]
GIMP_DEFAULT_CAT = "Textures et effets"

# brosses de GIMP qui ne sont plus montrées (gadgets ; toujours dans le
# panneau Brosses)
HIDDEN = ["gimp:Wilber", "gimp:GEGL goat", "gimp:z Pepper"]

# « Basic » de GIMP (dossier brushes/Basic), en tête de la liste comme dans
# l'ancien menu (demande de l'utilisateur, 2026-12-22) ; elles n'ont plus
# d'autre catégorie
BASIC_CAT = "Basic"
BASIC_DESC = ("Les brosses de base de GIMP : pixel, blocs, rondes de dureté 25 à 100 %, "
              "étoile.")
BASIC = ["1. Pixel", "Pixel (1x1 square)", "2. Block 01", "2. Block 02", "2. Block 03",
         "2. Hardness 025", "2. Hardness 050", "2. Hardness 075", "2. Hardness 100",
         "2. Star"]

PACK_CAT = "Encres et grains"
PACK_DESC = ("Le pack ChopGimp : 6 encres (💧 MyPaint, sensibles à la pression) "
             "et 6 grains de papier fixés sur la toile.")

# ── pack « Encres et grains » ──────────────────────────────────────────
# encres : (fichier, nom affiché, rayon) ; le rayon est celui de la brosse
INKS = [
    ("feutre-use",      "Feutre usé",      1.4),
    ("plume-effilee",   "Plume effilée",   1.35),
    ("encre-qui-bave",  "Encre qui bave",  1.3),
    ("encre-seche",     "Encre sèche",     0.75),
    ("pinceau-encreur", "Pinceau encreur", 1.7),
    ("stylo-qui-coule", "Stylo qui coule", 0.9),
]
# grains : (fichier, nom, pointe, taille, motif, force, échelle) ; la texture
# de papier peint là où le motif est clair
GRAINS = [
    ("grain-fin",     "Grain fin",     "2. Hardness 050", 44, "ChopGimp grain fin.png",   0.90, 1.0),
    ("grain-epais",   "Grain épais",   "2. Hardness 050", 44, "ChopGimp grain epais.png", 0.95, 1.0),
    ("craquele",      "Craquelé",      "2. Hardness 075", 44, "ChopGimp craquele.png",    1.00, 1.0),
    ("poussiere",     "Poussière",     "2. Hardness 050", 44, "ChopGimp poussiere.png",   1.00, 1.0),
    ("trame",         "Trame",         "2. Hardness 075", 44, "ChopGimp trame.png",       0.90, 1.0),
    ("ombrage-dense", "Ombrage dense", "2. Hardness 075", 48, "ChopGimp grain epais.png", 0.55, 1.5),
]

USE_TAIL = """(use-fg-bg no)
(use-brush {brush})
(use-dynamics {brush})
(use-mypaint-brush {mypaint})
(use-gradient no)
(use-pattern {pattern})
(use-palette no)
(use-font no)

# end of GIMP tool preset file
"""


def gtp_mypaint(name, mybrush, radius, comment):
    return ("# GIMP tool preset file — ChopGimp 4.5.11 (%s)\n"
            "# Généré par tools/build_brush_library.py\n\n"
            "(icon-name \"gimp-tool-mypaint-brush\")\n"
            "(name \"%s\")\n"
            "(tool-options \"GimpMybrushOptions\"\n"
            "    (tool \"gimp-mypaint-brush-tool\")\n"
            "    (mybrush \"%s\")\n"
            "    (radius %.6f)\n"
            "    (opacity 1.000000))\n"
            % (comment, name, mybrush, radius)
            + USE_TAIL.format(brush="no", mypaint="yes", pattern="no"))


def gtp_grain(name, tip, size, pattern, strength, scale):
    return ("# GIMP tool preset file — ChopGimp 4.5.11 (pack Encres et grains)\n"
            "# Généré par tools/build_brush_library.py\n\n"
            "(icon-name \"gimp-tool-paintbrush\")\n"
            "(name \"%s\")\n"
            "(tool-options \"GimpPaintOptions\"\n"
            "    (tool \"gimp-paintbrush-tool\")\n"
            "    (brush \"%s\")\n"
            "    (dynamics \"Pressure Opacity\")\n"
            "    (dynamics-enabled yes)\n"
            "    (brush-size %.6f)\n"
            "    (brush-hardness 1.000000)\n"
            "    (opacity 1.000000)\n"
            "    (pattern \"%s\")\n"
            "    (paper-texture yes)\n"
            "    (paper-strength %.6f)\n"
            "    (paper-scale %.6f))\n"
            % (name, tip, size, pattern, strength, scale)
            + USE_TAIL.format(brush="yes", mypaint="no", pattern="yes"))


def write(path, text):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def read_categories():
    """[(nom, description, {dossier/nom})] de config/mybrush-categories.ini."""
    cats, cur = [], None
    for line in open(os.path.join(CONFIG, "mybrush-categories.ini"), encoding="utf-8"):
        line = line.strip()
        if line.startswith("[") and line.endswith("]"):
            cur = [line[1:-1], "", set()]
            cats.append(cur)
        elif cur and line.startswith("description="):
            cur[1] = line.split("=", 1)[1]
        elif cur and line.startswith("brushes="):
            cur[2].update(b for b in line.split("=", 1)[1].split(";") if b)
    return cats


def main():
    cats = read_categories()
    order = [BASIC_CAT, PACK_CAT] + [c[0] for c in cats]
    desc = {BASIC_CAT: BASIC_DESC, PACK_CAT: PACK_DESC}
    desc.update({c[0]: c[1] for c in cats})
    items = {name: [] for name in order}

    # 0. Basic, en tête
    items[BASIC_CAT] = ["gimp:" + n for n in BASIC]

    # 1. le pack
    for f, name, radius in INKS:
        write(os.path.join(PRESETS, "Pack-%s.gtp" % f),
              gtp_mypaint(name, f.replace("-", " "), radius, "pack Encres et grains"))
        items[PACK_CAT].append("preset:" + name)
    for f, name, tip, size, pattern, strength, scale in GRAINS:
        write(os.path.join(PRESETS, "Pack-%s.gtp" % f),
              gtp_grain(name, tip, size, pattern, strength, scale))
        items[PACK_CAT].append("preset:" + name)

    # 2. les Essentielles, dans l'ordre du choix
    missing = []
    for line in open(os.path.join(CONFIG, "brush-essentials.txt"), encoding="utf-8"):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        family, name = line.split(":", 1)
        if family == "gimp" and name in BASIC:
            continue
        if family == "mypaint":
            cat = next((c[0] for c in cats if name in c[2]), None)
        else:
            cat = next((c for rx, c in GIMP_CAT if re.search(rx, name)), GIMP_DEFAULT_CAT)
        if cat is None:
            missing.append(line)
            continue
        items[cat].append(line)
    if missing:
        raise SystemExit("sans catégorie : %s" % ", ".join(missing))

    out = ["# Bibliothèque de brosses — ChopGimp 4.5.11",
           "# Généré par tools/build_brush_library.py, ne pas modifier à la main.",
           "# Chaque groupe (sauf [ChopGimp]) = une catégorie des « Essentielles »",
           "# du menu Brosse ; brushes = « mypaint:dossier/nom », « gimp:Nom »",
           "# ou « preset:Nom » (préréglage d'outil).", "",
           "[ChopGimp]",
           "hidden=" + ";".join(HIDDEN), ""]
    total = 0
    for name in order:
        if not items[name]:
            continue
        total += len(items[name])
        out += ["[%s]" % name, "description=" + desc[name],
                "brushes=" + ";".join(items[name]), ""]
    write(os.path.join(CONFIG, "brush-library.ini"), "\n".join(out))
    print("config/brush-library.ini : %d brosses dans %d catégories, %d préréglages écrits"
          % (total, sum(1 for n in order if items[n]), len(INKS) + len(GRAINS)))


if __name__ == "__main__":
    main()
