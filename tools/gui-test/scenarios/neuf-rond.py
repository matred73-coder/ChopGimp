# Banc graphique ChopGimp 4.6.0 : XCF 640x480 neuf (fond blanc) et, si
# PREP_ROND=1, un calque « Rond » (disque rouge de 80 px en 60,200).
import os
from gi.repository import Gimp, Gio, Gegl
img = Gimp.Image.new(640, 480, Gimp.ImageBaseType.RGB)
l = Gimp.Layer.new(img, "Fond", 640, 480, Gimp.ImageType.RGBA_IMAGE, 100, Gimp.LayerMode.NORMAL)
img.insert_layer(l, None, 0)
Gimp.context_set_background(Gegl.Color.new("white"))
l.fill(Gimp.FillType.BACKGROUND)
if os.environ.get("PREP_ROND") == "1":
    r = Gimp.Layer.new(img, "Rond", 640, 480, Gimp.ImageType.RGBA_IMAGE, 100, Gimp.LayerMode.NORMAL)
    img.insert_layer(r, None, 0)
    r.fill(Gimp.FillType.TRANSPARENT)
    img.select_ellipse(Gimp.ChannelOps.REPLACE, 60, 200, 80, 80)
    Gimp.context_set_foreground(Gegl.Color.new("red"))
    r.edit_fill(Gimp.FillType.FOREGROUND)
    Gimp.Selection.none(img)
Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, img, Gio.File.new_for_path(os.environ["PREP_OUT"]), None)
