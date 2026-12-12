# ChopGimp 4.5.10 — gros XCF de test pour l'ouverture « sans geler »
# (tools/dev/load-stall-test.sh).
#
# 3975×3875, 47 calques à la taille de l'image, chacun avec un bloc de bruit
# (peu compressible) de ~1400×1400 px à une place différente : ~360 Mo,
# comme le fichier qui faisait apparaître « ChopGimp ne répond pas ».
# Tirage à graine fixe. Lancer dans gimp-console (python-fu-eval) :
#   BIG_OUT=/chemin/big.xcf gimp-console-3.2 -i --batch-interpreter=python-fu-eval \
#     -b "exec(open('tools/dev/make_big_xcf.py').read())"
import os, random
import gi
gi.require_version('Gimp', '3.0'); gi.require_version('Gegl', '0.4')
from gi.repository import Gimp, Gio, Gegl

OUT = os.environ["BIG_OUT"]
W, H, N, B = 3975, 3875, 47, 1400
rnd = random.Random(4510)
im = Gimp.Image.new(W, H, Gimp.ImageBaseType.RGB)
for i in range(N):
    l = Gimp.Layer.new(im, "Calque %d" % (i + 1), B, B, Gimp.ImageType.RGBA_IMAGE,
                       100, Gimp.LayerMode.NORMAL)
    im.insert_layer(l, None, 0)
    c = Gegl.Color.new("black")
    c.set_rgba(rnd.random(), rnd.random(), rnd.random(), 1.0)
    Gimp.context_set_foreground(c)
    l.fill(Gimp.FillType.FOREGROUND)
    f = Gimp.DrawableFilter.new(l, "gegl:noise-hurl", "bruit")
    cfg = f.get_config()
    cfg.set_property("pct-random", 100.0)
    cfg.set_property("seed", i)
    f.update(); l.merge_filter(f)
    l.set_offsets(rnd.randrange(0, W - B), rnd.randrange(0, H - B))
    l.resize_to_image_size()
Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, im, Gio.File.new_for_path(OUT), None)
im.delete()
print("BIG_XCF_OK", OUT)
pdb = Gimp.get_pdb()
pdb.lookup_procedure("gimp-quit").run(pdb.lookup_procedure("gimp-quit").create_config())
