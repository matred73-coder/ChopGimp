#!/usr/bin/env python3
"""
ChopGimp 4.5.0 — brosses libres ajoutées au paquet (module Flatpak
« chopgimp-brushes », voir tools/make_manifest.py).

Une sélection de l'essentiel, sous licence libre uniquement :
  - GIMP Paint Studio (GPS) 2.0, Ramon Miranda — CC-BY-SA 3.0
    https://github.com/draekko-rand/gps-gimp-paint-studio
  - Chaos & Evolutions brush kit, David Revoy / Blender Foundation —
    CC-BY 3.0 (fichier de licence du kit)
    https://www.davidrevoy.com/article29/free-brush-kit-for-chaos-and-evolutions

Les brosses sont rangées par usage : un dossier par catégorie sous
share/gimp/3.0/brushes/ChopGimp-<catégorie> (GIMP en fait une étiquette).
Les doublons, brosses de test, formes techniques et rondes de base (déjà
dans GIMP) sont laissés de côté.

Usage : install_brush_packs.py <dossier GPS> <dossier Revoy> <préfixe>
"""
import os
import shutil
import sys

GPS = {
    "Aérographe et nuages": ["A_Airbrush 100.vbr", "C_Cloud 1.gih", "C_Cloud 2.gih"],
    "Crayon et esquisse": ["A_Nice sketch.gbr", "C_Crayon 1.gbr", "P_Graphite Pencil.gih",
                           "P_Pencil Stroke.gih", "P_RealPencil10x10.gih"],
    "Peinture à l'huile": ["O_Oils 1.gbr", "O_Oil Soft.gbr", "O_Oils Softer.gbr",
                           "R_Rake1.gih", "R_Rake_small.gih"],
    "Couteau et estompe": ["K_Fine Knife.vbr", "S_Smudge Artistic.vbr", "S_Smudge Soft.vbr"],
    "Textures": ["T_Texture_1.gih", "T_Texture_3.gih", "T_Texture_5.gih", "T_Fibers 1.gih",
                 "Sc_Scratches.gbr", "Sc_Scratch.gih"],
    "Nature": ["L_Foliage 1.gih", "L_Leaf 1.gih", "L_Trees.gih", "N_Grass 1.gih",
               "N_Grass 2.gih", "F_Fur 1.gih", "F_Fur 2.gih"],
    "Poussière et éclaboussures": ["D_Dust Particles.gih", "D_Rough dust.gih",
                                   "S_splats 01.gih"],
}

REVOY = {
    "Peinture à l'huile": ["A---1-Blending-brush.vbr", "A-dynamic-brush.gih",
                           "A-dirty-brush.gih", "A-eroded-chinese-anim.gih"],
    "Couteau et estompe": ["A--1-Speed-Knife.vbr", "A-1-Knife-1.vbr",
                           "A-eroded-knife-anim.gih"],
    "Aérographe et nuages": ["A--13b-Airbrush.vbr", "A-cloudy.gih", "A-smoke.gih"],
    "Crayon et esquisse": ["A-crayon.gih"],
    "Textures": ["A-concrete.gih", "A-mineral-cristal.gih", "A-rocks.gih",
                 "A-reptile-skin.gih", "A-wall-texture.gih"],
    "Nature": ["A-leaves.gih", "A-herbs.gih", "A-forest.gih", "A-bamboo-leaves.gih",
               "A-fur.gih"],
    "Poussière et éclaboussures": ["A-splat1.gih"],
    "Étincelles et étoiles": ["A-fairy-dust.gih", "A-sparkle1.gbr", "A-starfield.gih"],
}

CREDITS = """Brosses ajoutées à ChopGimp (sélection, licences libres)

GIMP Paint Studio (GPS) 2.0 — Ramon Miranda et les contributeurs de GPS
  Licence : Creative Commons Attribution - Partage dans les mêmes conditions 3.0
  https://creativecommons.org/licenses/by-sa/3.0/
  Source : https://github.com/draekko-rand/gps-gimp-paint-studio

Chaos & Evolutions brush kit — David REVOY (www.davidrevoy.com),
Blender Foundation (www.blender.org)
  Licence : Creative Commons Attribution 3.0
  https://creativecommons.org/licenses/by/3.0/
  Source : https://www.davidrevoy.com/article29/free-brush-kit-for-chaos-and-evolutions

Les fichiers sont copiés sans modification ; seul leur rangement change
(un dossier par usage).
"""


def install(src_root, mapping, dest_root, missing):
    n = 0
    for category, files in mapping.items():
        dest = os.path.join(dest_root, "ChopGimp-" + category)
        os.makedirs(dest, exist_ok=True)
        for f in files:
            src = os.path.join(src_root, f)
            if not os.path.exists(src):
                missing.append(src)
                continue
            shutil.copy2(src, os.path.join(dest, f))
            n += 1
    return n


def main():
    gps, revoy, prefix = sys.argv[1:4]
    brushes = os.path.join(prefix, "share", "gimp", "3.0", "brushes")
    missing = []
    n = install(os.path.join(gps, "brushes"), GPS, brushes, missing)
    n += install(os.path.join(revoy, "brushes"), REVOY, brushes, missing)
    if missing:
        sys.exit("Brosses introuvables : " + ", ".join(missing))
    lic = os.path.join(prefix, "share", "licenses", "chopgimp-brushes")
    os.makedirs(lic, exist_ok=True)
    with open(os.path.join(lic, "CREDITS.txt"), "w", encoding="utf-8") as f:
        f.write(CREDITS)
    print("%d brosses libres installées" % n)


if __name__ == "__main__":
    main()
