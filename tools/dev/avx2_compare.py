# ChopGimp 4.6.0 (12.13) — modes de fusion AVX2 : empreinte du rendu et temps.
# Lancé deux fois par tools/dev/avx2-compare.sh (normal, puis repli forcé
# CHOPGIMP_NO_AVX2=1) : les empreintes doivent être identiques au bit près.
import hashlib, os, time, gi
gi.require_version('Gimp', '3.0'); gi.require_version('Gegl', '0.4')
from gi.repository import Gimp, Gegl
OUT = os.environ["AVX2_OUT"]
def color(r, g, b, a=1.0):
    c = Gegl.Color.new("black"); c.set_rgba(r, g, b, a); return c
W, H = 3001, 2001             # largeur impaire : pixel final hors paire
im = Gimp.Image.new_with_precision(W, H, Gimp.ImageBaseType.RGB, Gimp.Precision.FLOAT_LINEAR)
modes = [Gimp.LayerMode.NORMAL, Gimp.LayerMode.MULTIPLY, Gimp.LayerMode.SCREEN,
         Gimp.LayerMode.OVERLAY, Gimp.LayerMode.NORMAL, Gimp.LayerMode.DIFFERENCE,
         Gimp.LayerMode.NORMAL, Gimp.LayerMode.ADDITION]
bg = Gimp.Layer.new(im, "Fond", W, H, Gimp.ImageType.RGBA_IMAGE, 100, Gimp.LayerMode.NORMAL)
im.insert_layer(bg, None, 0)
Gimp.context_set_foreground(color(0.3, 0.5, 0.7, 0.8)); bg.edit_fill(Gimp.FillType.FOREGROUND)
for i in range(24):
    m = modes[i % len(modes)]
    l = Gimp.Layer.new(im, "C%d" % i, W - 37 * (i % 5), H - 23 * (i % 7),
                       Gimp.ImageType.RGBA_IMAGE, 35 + (i * 7) % 65, m)
    im.insert_layer(l, None, 0)
    l.set_offsets((i * 31) % 200 - 50, (i * 17) % 150 - 40)
    l.fill(Gimp.FillType.TRANSPARENT)
    im.select_ellipse(Gimp.ChannelOps.REPLACE, 20 + i * 9, 15 + i * 7, 2200, 1500)
    Gimp.context_set_foreground(color((i * 0.13) % 1, (i * 0.29) % 1, (i * 0.41) % 1, 0.6 + (i % 4) * 0.1))
    l.edit_fill(Gimp.FillType.FOREGROUND)
    if i % 3 == 0:
        mk = l.create_mask(Gimp.AddMaskType.SELECTION); l.add_mask(mk)
    if i % 4 == 1:
        Gimp.context_set_gradient_fg_transparent()
        l.edit_gradient_fill(Gimp.GradientType.LINEAR, 0, False, 1, 0, False, 0, 0, 600, 400)
    Gimp.Selection.none(im)
times = []
for k in range(5):
    t = time.time()
    v = Gimp.Layer.new_from_visible(im, im, "v")
    b = v.get_buffer(); e = b.get_extent()
    data = bytes(b.get(e, 1.0, "RGBA float", Gegl.AbyssPolicy.NONE))
    times.append(time.time() - t)
    v.delete()
    im.get_layers()[0].set_opacity(50 + k)   # rendu recalculé
open(OUT, "a").write("%s %s %.3f\n" % (os.environ.get("AVX2_TAG", "?"),
                                       hashlib.sha256(data).hexdigest()[:16], sorted(times)[2]))
p = Gimp.get_pdb().lookup_procedure("gimp-quit"); c = p.create_config(); c.set_property("force", True); p.run(c)
