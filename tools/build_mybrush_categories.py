#!/usr/bin/env python3
"""
ChopGimp 4.2.12 — génère config/mybrush-categories.ini : les brosses
MyPaint rangées par usage (liste « Brosse » de la barre d'options du
Pinceau MyPaint, étiquettes du panneau Brosses MyPaint).

Clé d'une brosse : « dossier/nom » du fichier .myb, sans l'extension.
L'ordre des catégories est celui de la liste. Une brosse absente de la
liste (brosses ajoutées par l'utilisateur) va dans « Autres ».

Usage : build_mybrush_categories.py [--check DOSSIER_BROSSES]
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

CATEGORIES = [
    ("Mélange (peinture mouillée)",
     "Pose ta couleur et la mêle à celle déjà peinte : gouache, acrylique, huile.",
     """tanda/acrylic-03-with-water tanda/acrylic-04-with-water tanda/acrylic-05-with-water
        tanda/oil-01-paint tanda/oil-03-paint
        classic/blend+paint classic/smudge+paint classic/impressionism classic/imp_details
        classic/modelling classic/modelling2
        deevad/basic_digital_brush_smudging deevad/basic_digital_knife_smudging
        kaerhon_v1/paint_sm kaerhon_v1/paint_barrr_sm kaerhon_v1/paint_radius_2_sm
        kaerhon_v1/wet_paint_sm kaerhon_v1/Smear_sm kaerhon_v1/smudge_ink(0.7)_sm
        ramon/wet_round ramon/Wet_Direction ramon/Round_Bl"""),
    ("Peinture couvrante",
     "Pose la couleur telle quelle, sans la mélanger au fond.",
     """tanda/acrylic-03-paint tanda/acrylic-04-paint tanda/acrylic-05-paint tanda/oil-06-paint
        classic/brush classic/bulk classic/coarse_bulk_1 classic/coarse_bulk_2 classic/coarse_bulk_3
        classic/knife classic/rounded
        deevad/brush deevad/basic_digital_brush deevad/basic_digital_knife deevad/fill
        deevad/detail_brush_large deevad/detail_brush_large_glazing
        deevad/detail_brush_thin deevad/detail_brush_thin_glazing
        kaerhon_v1/classic_sk kaerhon_v1/classicroundblock_static_c kaerhon_v1/extreme_round_l
        kaerhon_v1/fill_c kaerhon_v1/flat_bar_l
        ramon/100%_Opaque ramon/Round ramon/Delayed_
        experimental/basic experimental/soft"""),
    ("Fondre et étaler (sans couleur)",
     "N'ajoute pas de couleur : étale, fond ou adoucit ce qui est déjà peint (doigt, eau, chiffon).",
     """tanda/acrylic-03-only-water tanda/acrylic-04-only-water tanda/acrylic-05-only-water
        tanda/oil-01-clean tanda/oil-03-clean tanda/oil-06-clean tanda/oil-mop
        tanda/water-01 tanda/water-02 tanda/water-05 tanda/water-06 tanda/charcoal-blur1
        classic/smudge classic/blur classic/blending_knife classic/wet_knife classic/imp_blending
        deevad/blending deevad/grainy_blending deevad/sponge_smudging deevad/only_water_fringe
        kaerhon_v1/airsmudge_a kaerhon_v1/airsmudgeultimate_sk
        ramon/Smear ramon/Blur_Fast ramon/Knife ramon/Classic_Paint ramon/RS_blendOP
        ramon/Grain ramon/Dirty_Noise
        experimental/pick_and_drag
        Dieterle/Blender Dieterle/Dissolver Dieterle/Round#1 Dieterle/Flat2#1 Dieterle/Fan#1
        Dieterle/WateryFlatbrush"""),
    ("Aquarelle",
     "Couleur transparente qui se dilue, avec des bords d'eau.",
     """deevad/thin_watercolor deevad/watercolor_expressive deevad/watercolor_glazing
        deevad/large_watercolor_fringe tanda/watercolor-02-paint tanda/watercolor-02-water"""),
    ("Crayon, fusain, pastel",
     "Trait sec et grainé, pour esquisser et ombrer.",
     """classic/pencil classic/charcoal classic/dry_brush
        deevad/2B_pencil deevad/4H_pencil deevad/chalk
        tanda/pencil-2b tanda/pencil-8b tanda/charcoal-01 tanda/charcoal-03 tanda/charcoal-04
        ramon/2B_pencil ramon/B-pencil ramon/Sketch_1 ramon/P._Shade ramon/Pastel_1
        kaerhon_v1/Sketcher2_sk kaerhon_v1/Dirty_Transparent_sk
        Dieterle/8B_Pencil#1 Dieterle/Pencil-_Left_Handed experimental/subtle_pencil"""),
    ("Encre, stylo, feutre",
     "Trait net pour l'encrage, la calligraphie et les contours.",
     """chopgimp/feutre-use chopgimp/plume-effilee chopgimp/encre-qui-bave chopgimp/encre-seche
        chopgimp/pinceau-encreur chopgimp/stylo-qui-coule
        classic/pen classic/pointy_ink classic/slow_ink classic/textured_ink classic/ink_blot
        classic/calligraphy classic/kabura classic/marker_fat classic/marker_small
        deevad/ballpen deevad/liner deevad/pen deevad/pen-note deevad/soft-dip-pen
        deevad/rigger_brush deevad/rigger_brush_thin
        kaerhon_v1/ink-slowline_s kaerhon_v1/ink_slow_s kaerhon_v1/inkster_l
        ramon/Pen ramon/PenBrush ramon/Thin_Pen ramon/Marker
        tanda/marker-01 tanda/marker-05
        Dieterle/Fountain_SF#1 Dieterle/Fount-offset#1
        experimental/hard_sting experimental/irregular_ink"""),
    ("Aérographe et lumière",
     "Couleur pulvérisée, douce, pour les dégradés et les halos.",
     """deevad/airbrush deevad/spray deevad/spray2
        kaerhon_v1/Airbrush_a kaerhon_v1/airbruch_press_a
        ramon/BigAirbrush ramon/Glow_Airbrush ramon/Beamlight experimental/glow"""),
    ("Textures et effets",
     "Herbe, feuilles, éclaboussures, nuages, fourrure, motifs…",
     """classic/long_grass classic/short_grass classic/puantilism classic/puantilism2
        deevad/rough ramon/Clouds
        tanda/splatter-02 tanda/splatter-04 tanda/texture-03 tanda/texture-06 tanda/texture-12
        experimental/bubble experimental/DNA_brush experimental/fur experimental/hard_blot
        experimental/leaves experimental/particules_3 experimental/sewing experimental/small_blot
        experimental/soft_irregular experimental/spaced-blot experimental/speed_blot
        experimental/track
        Dieterle/arrow#1 Dieterle/Flight_Feathers Dieterle/Tail_Feathers Dieterle/Tail_Feathers2
        Dieterle/HalfTone#1 Dieterle/HalfToneCMY#1 Dieterle/Posterizer Dieterle/Splash"""),
    ("Pixel art",
     "Pixels nets, sans lissage.",
     """experimental/1pixel experimental/pixel_hardink experimental/pixelblocking"""),
    ("Gommes",
     "Effacent au lieu de peindre.",
     """classic/ink_eraser deevad/kneaded_eraser deevad/kneaded_eraser_large
        deevad/large_hard_eraser deevad/thin_hard_eraser
        ramon/Hard_Eraser ramon/Soft_Eraser Dieterle/Eraser experimental/particules_eraser"""),
]


def main():
    seen = {}
    out = ["# Brosses MyPaint par catégorie — ChopGimp",
           "# Généré par tools/build_mybrush_categories.py, ne pas modifier à la main.",
           ""]
    for name, desc, brushes in CATEGORIES:
        keys = brushes.split()
        for k in keys:
            if k in seen:
                sys.exit("%s est dans « %s » et « %s »" % (k, seen[k], name))
            seen[k] = name
        out += ["[%s]" % name, "description=%s" % desc,
                "brushes=%s" % ";".join(keys), ""]

    if len(sys.argv) == 3 and sys.argv[1] == "--check":
        base = sys.argv[2]
        found = set()
        for d in sorted(os.listdir(base)):
            if os.path.isdir(os.path.join(base, d)):
                for f in os.listdir(os.path.join(base, d)):
                    if f.endswith(".myb"):
                        found.add("%s/%s" % (d, f[:-4]))
        missing = sorted(found - set(seen))
        unknown = sorted(set(seen) - found)
        print("brosses : %d, rangées : %d" % (len(found), len(found & set(seen))))
        for k in missing:
            print("non rangée :", k)
        for k in unknown:
            print("absente :", k)
        sys.exit(1 if missing or unknown else 0)

    with open(os.path.join(ROOT, "config", "mybrush-categories.ini"), "w") as f:
        f.write("\n".join(out))


if __name__ == "__main__":
    main()
